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
        entry: MockConfigEntry | None = None,
        temp: str = "24.0",
        temp_unit: str | None = None,
    ) -> list[ServiceCall]:
        hass.states.async_set("remote.broadlink", "on")
        hass.states.async_set(
            "sensor.temp",
            temp,
            {"unit_of_measurement": temp_unit} if temp_unit else {},
        )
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


async def test_fahrenheit_sensor_is_converted(hass: HomeAssistant, setup) -> None:
    calls = await setup(temp="72", temp_unit="°F")
    assert hass.states.get(ENTITY).attributes["current_temperature"] == 22.2
    await set_mode(hass, "cool", temperature=24)
    assert sent(calls) == []  # 72 °F is a cool room, not 72 °C

    hass.states.async_set("sensor.temp", "80", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).attributes["current_temperature"] == 26.7
    assert sent(calls) == ["Clima/FreddoRapido"]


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


async def test_original_remote_turns_off(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    calls = await setup(temp="27")
    await set_mode(hass, "cool", temperature=24)
    hass.states.async_set("binary_sensor.flap", "on")
    await hass.async_block_till_done()
    # Someone switches the unit off with the original remote.
    hass.states.async_set("binary_sensor.flap", "off")
    await hass.async_block_till_done()
    # Not adopted at once: the flap must stay closed for a while (60 s).
    assert hass.states.get(ENTITY).state == HVACMode.COOL
    freezer.tick(timedelta(seconds=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY)
    assert state.state == HVACMode.OFF
    assert len(calls) == 1  # we did not fight it


async def test_brief_flap_movement_is_ignored(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    calls = await setup(temp="27")
    await set_mode(hass, "cool", temperature=24)
    hass.states.async_set("binary_sensor.flap", "on")
    await hass.async_block_till_done()
    # The flap closes for 20 s (defrost, a bump...) and opens again.
    hass.states.async_set("binary_sensor.flap", "off")
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=20))
    async_fire_time_changed(hass)
    hass.states.async_set("binary_sensor.flap", "on")
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=120))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY)
    assert state.state == HVACMode.COOL
    assert state.attributes["running"] is True
    assert len(calls) == 1


async def test_slow_flap_gets_its_time(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry(feedback_timeout=120)
    calls = await setup(entry, temp="27")
    await set_mode(hass, "cool", temperature=24)
    # The flap takes 100 s to open: within the allowed time, no resend.
    freezer.tick(timedelta(seconds=100))
    async_fire_time_changed(hass)
    hass.states.async_set("binary_sensor.flap", "on")
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=60))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == 1
    assert hass.states.get(PROBLEM).state == "off"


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


POWERFUL_COMMANDS = {
    **COMMANDS,
    "powerful": {"device": "Clima", "command": "Powerful"},
}


async def set_preset(hass: HomeAssistant, preset: str) -> None:
    await hass.services.async_call(
        "climate",
        "set_preset_mode",
        {"entity_id": ENTITY, "preset_mode": preset},
        blocking=True,
    )


@pytest.fixture
def no_powerful_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip the pause between the full-state code and Powerful."""
    monkeypatch.setattr(
        "custom_components.virtual_conditioner.climate.POWERFUL_DELAY", 0
    )


async def test_max_power_preset_only_with_its_command(
    hass: HomeAssistant, setup
) -> None:
    await setup()
    assert "boost" not in hass.states.get(ENTITY).attributes["preset_modes"]


async def test_max_power_is_resent_until_target(
    hass: HomeAssistant, setup, freezer: FrozenDateTimeFactory, no_powerful_delay
) -> None:
    calls = await setup(make_entry(data={"commands": POWERFUL_COMMANDS}), temp="27")
    await set_mode(hass, "cool", temperature=24)
    await set_mode(hass, "off")
    calls.clear()

    # Max power on a unit that is off switches it on, then sends Powerful.
    await set_preset(hass, "boost")
    state = hass.states.get(ENTITY)
    assert state.state == "cool"
    assert state.attributes["preset_mode"] == "boost"
    assert state.attributes["powerful"] is True
    assert sent(calls) == ["Clima/FreddoRapido", "Clima/Powerful"]
    hass.states.async_set("binary_sensor.flap", "on")  # the unit confirms
    await hass.async_block_till_done()

    # Not resent before the interval (30 min by default)...
    freezer.tick(timedelta(minutes=29))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert sent(calls) == ["Clima/FreddoRapido", "Clima/Powerful"]
    # ...and resent after it, without touching the full-state code.
    freezer.tick(timedelta(minutes=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert sent(calls)[2:] == ["Clima/Powerful"]

    # Changing the target does not leave max power.
    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": ENTITY, "temperature": 23},
        blocking=True,
    )
    assert hass.states.get(ENTITY).attributes["preset_mode"] == "boost"

    # Room at the target: max power ends and the thermostat takes over.
    hass.states.async_set("sensor.temp", "22.6")
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY)
    assert state.attributes["preset_mode"] == "none"
    assert state.attributes["powerful"] is False
    assert sent(calls)[-1] == "Clima/Spegni"


async def test_leaving_max_power_restores_normal_code(
    hass: HomeAssistant, setup, no_powerful_delay
) -> None:
    calls = await setup(make_entry(data={"commands": POWERFUL_COMMANDS}), temp="27")
    await set_mode(hass, "cool", temperature=24)
    await set_preset(hass, "boost")
    calls.clear()
    await set_preset(hass, "none")
    # The full-state code takes the unit out of Powerful.
    assert sent(calls) == ["Clima/FreddoRapido"]
    assert hass.states.get(ENTITY).attributes["running"] is True


async def test_max_power_ignores_hysteresis_when_asked(
    hass: HomeAssistant, setup, no_powerful_delay
) -> None:
    entry = make_entry(
        data={"commands": POWERFUL_COMMANDS}, powerful_until_target=False
    )
    calls = await setup(entry, temp="23")
    await set_mode(hass, "cool", temperature=24)  # already cool enough: idle
    assert calls == []
    await set_preset(hass, "boost")
    assert sent(calls) == ["Clima/FreddoRapido", "Clima/Powerful"]
    # Turning the thermostat off also ends max power.
    await set_mode(hass, "off")
    assert hass.states.get(ENTITY).attributes["preset_mode"] == "none"
    assert sent(calls)[-1] == "Clima/Spegni"


def test_native_temperature_members_are_provided() -> None:
    """Home Assistant 2026.11+ warns unless the native_* member is present too."""
    from custom_components.virtual_conditioner.climate import (
        VirtualConditionerClimate,
    )

    members = vars(VirtualConditionerClimate)
    for legacy, native in (
        ("_attr_temperature_unit", "_attr_native_temperature_unit"),
        ("current_temperature", "native_current_temperature"),
        ("target_temperature", "native_target_temperature"),
        ("target_temperature_low", "native_target_temperature_low"),
        ("target_temperature_high", "native_target_temperature_high"),
    ):
        assert native in members, native
        if legacy in members:
            assert members[legacy] is members[native] or legacy.startswith("_attr")
