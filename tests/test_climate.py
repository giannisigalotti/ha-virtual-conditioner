"""Integration tests for the climate entity inside a real Home Assistant."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.climate import HVACAction, HVACMode
from homeassistant.core import HomeAssistant, ServiceCall
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.virtual_conditioner.const import DOMAIN

ENTITY = "climate.soggiorno"
PROBLEM = "binary_sensor.soggiorno_problem"

COMMANDS = {
    "cool_normal": {"device": "Clima", "command": "FreddoNormale"},
    "cool_boost": {"device": "Clima", "command": "FreddoRapido"},
    "heat_normal": {"device": "ClimaCaldo", "command": "Normale"},
    "off": {"device": "Clima", "command": "Spegni"},
}


def make_entry(**overrides: Any) -> MockConfigEntry:
    data = {
        "remote": "remote.broadlink",
        "temperature_sensor": "sensor.temp",
        "humidity_sensor": "sensor.hum",
        "feedback_sensor": "binary_sensor.flap",
        "window_sensors": ["binary_sensor.window"],
        "hvac_modes": ["cool", "heat"],
        "commands": COMMANDS,
    }
    data.update(overrides.pop("data", {}))
    options = {"min_cycle_minutes": 0, "window_delay": 0, **overrides}
    return MockConfigEntry(domain=DOMAIN, title="Soggiorno", data=data, options=options)


@pytest.fixture
async def setup(hass: HomeAssistant):
    """Return a coroutine that sets up the integration and mocks IR sending."""

    async def _setup(
        entry: MockConfigEntry | None = None, temp: str = "24.0"
    ) -> list[ServiceCall]:
        hass.states.async_set("remote.broadlink", "on")
        hass.states.async_set("sensor.temp", temp)
        hass.states.async_set("sensor.hum", "55")
        hass.states.async_set("binary_sensor.flap", "off")
        hass.states.async_set("binary_sensor.window", "off")
        entry = entry or make_entry()
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        # Replace the real remote action with a recorder.
        return async_mock_service(hass, "remote", "send_command")

    return _setup


def sent(calls: list[ServiceCall]) -> list[str]:
    return [f"{c.data['device']}/{c.data['command']}" for c in calls]


async def set_mode(hass: HomeAssistant, mode: str, **extra: Any) -> None:
    await hass.services.async_call(
        "climate",
        "set_hvac_mode",
        {"entity_id": ENTITY, "hvac_mode": mode},
        blocking=True,
    )
    if extra:
        await hass.services.async_call(
            "climate", "set_temperature", {"entity_id": ENTITY, **extra}, blocking=True
        )
    await hass.async_block_till_done()


async def test_entities_and_attributes(hass: HomeAssistant, setup) -> None:
    await setup()
    state = hass.states.get(ENTITY)
    assert state.state == HVACMode.OFF
    assert state.attributes["hvac_modes"] == ["off", "cool", "heat", "heat_cool"]
    assert state.attributes["fan_modes"] == ["auto", "normal", "boost"]
    assert state.attributes["current_humidity"] == 55
    assert hass.states.get(PROBLEM).state == "off"


async def test_cooling_cycle_with_boost(hass: HomeAssistant, setup) -> None:
    calls = await setup(temp="26.0")
    await set_mode(hass, "cool", temperature=24)
    assert sent(calls) == ["Clima/FreddoRapido"]

    hass.states.async_set("binary_sensor.flap", "on")
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY)
    assert state.attributes["hvac_action"] == HVACAction.COOLING
    assert state.attributes["power_level"] == "boost"

    hass.states.async_set("sensor.temp", "24.8")  # closer: back to normal
    await hass.async_block_till_done()
    assert sent(calls)[-1] == "Clima/FreddoNormale"

    hass.states.async_set("sensor.temp", "23.6")  # target reached
    await hass.async_block_till_done()
    assert sent(calls)[-1] == "Clima/Spegni"


async def test_heating_without_boost_uses_normal(hass: HomeAssistant, setup) -> None:
    calls = await setup(temp="18.0")
    await set_mode(hass, "heat", temperature=21)
    assert sent(calls) == ["ClimaCaldo/Normale"]


async def test_feedback_retry_then_problem(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    calls = await setup(make_entry(feedback_timeout=60, feedback_retries=1), temp="27")
    await set_mode(hass, "cool", temperature=24)
    assert len(calls) == 1
    assert hass.states.get(ENTITY).attributes["feedback_pending"] is True

    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == 2  # resent once
    assert hass.states.get(PROBLEM).state == "off"

    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == 2
    assert hass.states.get(PROBLEM).state == "on"
    assert hass.states.get(ENTITY).attributes["problem"] == "no_feedback"

    hass.states.async_set("binary_sensor.flap", "on")  # finally running
    await hass.async_block_till_done()
    assert hass.states.get(PROBLEM).state == "off"


async def test_feedback_confirmation_cancels_retry(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    calls = await setup(make_entry(feedback_timeout=60), temp="27")
    await set_mode(hass, "cool", temperature=24)
    hass.states.async_set("binary_sensor.flap", "on")
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=120))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == 1


async def test_window_open_pauses(hass: HomeAssistant, setup) -> None:
    calls = await setup(temp="27")
    await set_mode(hass, "cool", temperature=24)
    hass.states.async_set("binary_sensor.window", "on")
    await hass.async_block_till_done()
    assert sent(calls)[-1] == "Clima/Spegni"
    assert hass.states.get(ENTITY).attributes["window_open"] is True
    hass.states.async_set("binary_sensor.window", "off")
    await hass.async_block_till_done()
    assert sent(calls)[-1] == "Clima/FreddoRapido"


async def test_original_remote_turns_off(hass: HomeAssistant, setup) -> None:
    calls = await setup(temp="27")
    await set_mode(hass, "cool", temperature=24)
    hass.states.async_set("binary_sensor.flap", "on")
    await hass.async_block_till_done()
    # Someone switches the unit off with the original remote.
    hass.states.async_set("binary_sensor.flap", "off")
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY)
    assert state.state == HVACMode.OFF
    assert len(calls) == 1  # we did not fight it


async def test_min_cycle_protects_compressor(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    calls = await setup(
        make_entry(min_cycle_minutes=5, data={"feedback_sensor": None}), temp="27"
    )
    await set_mode(hass, "cool", temperature=24)
    assert len(calls) == 1
    hass.states.async_set("sensor.temp", "23")
    await hass.async_block_till_done()
    assert len(calls) == 1  # too early to stop
    freezer.tick(timedelta(minutes=6))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert sent(calls)[-1] == "Clima/Spegni"


async def test_heat_cool_range(hass: HomeAssistant, setup) -> None:
    calls = await setup(temp="19")
    await set_mode(hass, "heat_cool", target_temp_low=20, target_temp_high=25)
    state = hass.states.get(ENTITY)
    assert state.attributes["target_temp_low"] == 20
    assert state.attributes["target_temp_high"] == 25
    assert sent(calls) == ["ClimaCaldo/Normale"]


async def test_presets_and_restart_memory(hass: HomeAssistant, setup) -> None:
    await setup(temp="22")
    await set_mode(hass, "cool", temperature=23)
    await hass.services.async_call(
        "climate",
        "set_preset_mode",
        {"entity_id": ENTITY, "preset_mode": "away"},
        blocking=True,
    )
    assert hass.states.get(ENTITY).attributes["temperature"] == 28
    await hass.services.async_call(
        "climate",
        "set_preset_mode",
        {"entity_id": ENTITY, "preset_mode": "none"},
        blocking=True,
    )
    assert hass.states.get(ENTITY).attributes["temperature"] == 23
    # Cool and heat targets are remembered separately.
    await set_mode(hass, "heat", temperature=20.5)
    await set_mode(hass, "cool")
    assert hass.states.get(ENTITY).attributes["temperature"] == 23


async def test_missing_command_reports_problem(hass: HomeAssistant, setup) -> None:
    commands = {k: v for k, v in COMMANDS.items() if k != "heat_normal"}
    await setup(make_entry(data={"commands": commands}), temp="15")
    await set_mode(hass, "heat", temperature=21)
    assert hass.states.get(PROBLEM).state == "on"


async def test_card_is_served(hass: HomeAssistant, setup, hass_client) -> None:
    await setup()
    client = await hass_client()
    resp = await client.get("/virtual_conditioner_static/virtual-conditioner-card.js")
    assert resp.status == 200
    assert "virtual-conditioner-card" in await resp.text()


async def test_unknown_code_on_remote_reports_problem(
    hass: HomeAssistant, setup
) -> None:
    await setup(temp="27")

    async def broken(call: ServiceCall) -> None:
        raise ValueError("Command not found")  # what Broadlink does

    hass.services.async_register("remote", "send_command", broken)
    await set_mode(hass, "cool", temperature=24)  # must not raise to the user
    assert hass.states.get(PROBLEM).state == "on"
    assert hass.states.get(ENTITY).attributes["problem"] == "send_failed"
    assert hass.states.get(ENTITY).attributes["running"] is False
