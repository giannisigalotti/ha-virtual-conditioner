"""Tests for the guided configuration and the options."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.virtual_conditioner.config_flow import suggest_command
from custom_components.virtual_conditioner.const import DOMAIN
from custom_components.virtual_conditioner.ir import (
    IrCommand,
    LearnResult,
    list_commands,
)

CF = "custom_components.virtual_conditioner.config_flow"

# The codes really stored on the user's Broadlink for the upstairs unit.
BROADLINK_CODES = {
    "CondizionatoreSu": {"Normale": "a", "Powerful": "b", "Rapido": "c", "Spegni": "d"},
    "CondizionatoreSuCaldo": {"Normale": "e", "Rapido": "f", "Spegni": "g"},
    "Velux": {"ApriFinestra": "h", "Stop": "i"},
}

USER_INPUT = {
    "name": "Soggiorno",
    "remote": "remote.broadlink",
    "temperature_sensor": "sensor.temp",
    "hvac_modes": ["cool", "heat"],
}


@pytest.fixture(autouse=True)
def states(hass: HomeAssistant) -> None:
    hass.states.async_set("remote.broadlink", "on")
    hass.states.async_set("sensor.temp", "22")


@pytest.fixture(autouse=True)
def no_setup():
    with patch(
        "custom_components.virtual_conditioner.async_setup_entry", return_value=True
    ):
        yield


async def start(
    hass: HomeAssistant, user_input: dict[str, Any] = USER_INPUT
) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], dict(user_input)
    )


def suggested(result: dict[str, Any]) -> dict[str, Any]:
    return {
        str(k): k.description["suggested_value"]
        for k in result["data_schema"].schema
        if k.description and "suggested_value" in k.description
    }


def test_suggestions_match_existing_broadlink_names() -> None:
    known = list_commands(BROADLINK_CODES)
    pick = {
        s: suggest_command(s, known).key
        for s in (
            "cool_normal",
            "cool_boost",
            "heat_normal",
            "heat_boost",
            "powerful",
            "off",
        )
    }
    assert pick == {
        "cool_normal": "CondizionatoreSu/Normale",
        "cool_boost": "CondizionatoreSu/Rapido",
        "heat_normal": "CondizionatoreSuCaldo/Normale",
        "heat_boost": "CondizionatoreSuCaldo/Rapido",
        "powerful": "CondizionatoreSu/Powerful",
        "off": "CondizionatoreSu/Spegni",
    }


def test_powerful_is_not_mistaken_for_boost() -> None:
    known = list_commands({"Clima": {"Powerful": "x", "Normale": "y", "Off": "z"}})
    assert suggest_command("cool_boost", known) is None
    assert suggest_command("powerful", known).key == "Clima/Powerful"


def test_parse_command() -> None:
    assert IrCommand.parse(" Clima Sala / Normale ") == IrCommand(
        "Clima Sala", "Normale"
    )
    with pytest.raises(ValueError):
        IrCommand.parse("Normale")


async def test_requires_a_mode(hass: HomeAssistant) -> None:
    result = await start(hass, {**USER_INPUT, "hvac_modes": []})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"hvac_modes": "no_modes"}


async def test_existing_codes(hass: HomeAssistant) -> None:
    result = await start(hass)
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "codes"

    with patch(
        f"{CF}.async_get_learned_codes", AsyncMock(return_value=BROADLINK_CODES)
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "codes_existing"}
        )
        assert result["step_id"] == "codes_existing"
        assert result["description_placeholders"]["found"] == "9"
        values = suggested(result)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], values
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Soggiorno"
    assert result["data"]["commands"]["heat_boost"] == {
        "device": "CondizionatoreSuCaldo",
        "command": "Rapido",
    }
    assert "name" not in result["data"]


async def test_existing_codes_typed_by_hand(hass: HomeAssistant) -> None:
    result = await start(hass, {**USER_INPUT, "hvac_modes": ["cool"]})
    with patch(f"{CF}.async_get_learned_codes", AsyncMock(return_value=None)):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "codes_existing"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"cool_normal": "senza-slash", "off": "Clima/Off"}
        )
        assert result["errors"] == {"cool_normal": "invalid_command"}
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"cool_normal": "Clima/On", "off": "Clima/Off"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert set(result["data"]["commands"]) == {"cool_normal", "off"}


async def _progress(hass: HomeAssistant, flow_id: str) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_configure(
        flow_id, {"next_step_id": "learn_start"}
    )
    while result["type"] is FlowResultType.SHOW_PROGRESS:
        await hass.async_block_till_done()
        result = await hass.config_entries.flow.async_configure(flow_id)
    return result


async def test_guided_learning(hass: HomeAssistant) -> None:
    learn = AsyncMock(return_value=LearnResult.LEARNED)
    send = AsyncMock()
    with patch(f"{CF}.async_learn", learn), patch(f"{CF}.async_send", send):
        result = await start(hass, {**USER_INPUT, "hvac_modes": ["cool"]})
        flow_id = result["flow_id"]
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"next_step_id": "codes_learn"}
        )
        assert result["step_id"] == "codes_learn"
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"ir_device": "Soggiorno"}
        )

        # 1/4 cool_normal (required: no skip)
        assert result["step_id"] == "learn_prepare"
        assert result["menu_options"] == ["learn_start"]
        assert result["description_placeholders"]["total"] == "4"
        result = await _progress(hass, flow_id)
        assert result["step_id"] == "learn_ok"
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"next_step_id": "learn_test"}
        )
        assert result["step_id"] == "learn_tested"
        send.assert_awaited_once()
        assert send.call_args.args[2] == IrCommand("Soggiorno", "cool_normal")
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"next_step_id": "learn_next"}
        )

        # 2/4 cool_boost (optional: skip it)
        assert result["menu_options"] == ["learn_start", "learn_skip"]
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"next_step_id": "learn_skip"}
        )

        # 3/4 powerful (optional: skip it too)
        assert result["description_placeholders"]["command"] == "powerful"
        assert result["menu_options"] == ["learn_start", "learn_skip"]
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"next_step_id": "learn_skip"}
        )

        # 4/4 off
        assert result["description_placeholders"]["command"] == "off"
        result = await _progress(hass, flow_id)
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"next_step_id": "learn_next"}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["commands"] == {
        "cool_normal": {"device": "Soggiorno", "command": "cool_normal"},
        "off": {"device": "Soggiorno", "command": "off"},
    }
    assert result["data"]["ir_device"] == "Soggiorno"
    assert learn.await_count == 2


async def test_learning_failure_offers_retry(hass: HomeAssistant) -> None:
    learn = AsyncMock(side_effect=[LearnResult.FAILED, LearnResult.UNVERIFIED])
    with patch(f"{CF}.async_learn", learn):
        result = await start(hass, {**USER_INPUT, "hvac_modes": ["cool"]})
        flow_id = result["flow_id"]
        await hass.config_entries.flow.async_configure(
            flow_id, {"next_step_id": "codes_learn"}
        )
        await hass.config_entries.flow.async_configure(flow_id, {"ir_device": "Clima"})
        result = await _progress(hass, flow_id)
        assert result["step_id"] == "learn_failed"
        result = await _progress(hass, flow_id)
        assert result["step_id"] == "learn_ok"
        assert result["description_placeholders"]["status"].startswith("ℹ️")


async def test_options_settings(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Soggiorno",
        data={
            "remote": "remote.broadlink",
            "temperature_sensor": "sensor.temp",
            "hvac_modes": ["cool"],
            "commands": {
                "cool_normal": {"device": "C", "command": "N"},
                "off": {"device": "C", "command": "O"},
            },
        },
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "settings"}
    )
    values = suggested(result)
    values["min_cycle_minutes"] = 8
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], values
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["min_cycle_minutes"] == 8


async def test_options_adding_heat_asks_for_codes(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Soggiorno",
        data={
            "remote": "remote.broadlink",
            "temperature_sensor": "sensor.temp",
            "hvac_modes": ["cool"],
            "commands": {
                "cool_normal": {"device": "C", "command": "N"},
                "off": {"device": "C", "command": "O"},
            },
        },
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "sensors"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "remote": "remote.broadlink",
            "temperature_sensor": "sensor.temp",
            "hvac_modes": ["cool", "heat"],
        },
    )
    assert result["step_id"] == "codes"
    codes = {**BROADLINK_CODES, "C": {"N": "1", "O": "2"}}
    with patch(f"{CF}.async_get_learned_codes", AsyncMock(return_value=codes)):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "codes_existing"}
        )
        values = suggested(result)
        # Already configured commands are kept, missing ones are suggested.
        assert values["cool_normal"] == "C/N"
        assert values["heat_normal"] == "CondizionatoreSuCaldo/Normale"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], values
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["hvac_modes"] == ["cool", "heat"]
    assert entry.data["commands"]["heat_normal"]["device"] == "CondizionatoreSuCaldo"


async def test_existing_codes_rejects_names_missing_on_remote(
    hass: HomeAssistant,
) -> None:
    result = await start(hass, {**USER_INPUT, "hvac_modes": ["cool"]})
    with patch(
        f"{CF}.async_get_learned_codes", AsyncMock(return_value=BROADLINK_CODES)
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "codes_existing"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "cool_normal": "CondizionatoreSu/Normal",
                "off": "CondizionatoreSu/Spegni",
            },
        )
    assert result["errors"] == {"cool_normal": "unknown_command"}
