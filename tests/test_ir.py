"""Tests for learning through a remote entity."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError

from custom_components.virtual_conditioner.ir import (
    IrCommand,
    LearnResult,
    async_learn,
)


async def test_finished_learning_is_never_trusted(hass: HomeAssistant) -> None:
    """The standard action does not say whether a code arrived: user must test."""
    calls: list[ServiceCall] = []

    async def learn(call: ServiceCall) -> None:
        calls.append(call)

    hass.services.async_register("remote", "learn_command", learn)
    assert (
        await async_learn(hass, "remote.rm", IrCommand("Clima", "cool_normal"))
        == LearnResult.UNVERIFIED
    )
    assert calls[0].data == {
        "entity_id": "remote.rm",
        "device": "Clima",
        "command": ["cool_normal"],
        "command_type": "ir",
    }


async def test_remote_error_is_failure(hass: HomeAssistant) -> None:
    async def learn(call: ServiceCall) -> None:
        raise HomeAssistantError("boom")

    hass.services.async_register("remote", "learn_command", learn)
    assert (
        await async_learn(hass, "remote.rm", IrCommand("Clima", "off"))
        == LearnResult.FAILED
    )


async def test_value_error_is_failure(hass: HomeAssistant) -> None:
    async def learn(call: ServiceCall) -> None:
        raise ValueError("remote is off")

    hass.services.async_register("remote", "learn_command", learn)
    assert (
        await async_learn(hass, "remote.rm", IrCommand("Clima", "off"))
        == LearnResult.FAILED
    )
