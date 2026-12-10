"""Tests for learning through a Broadlink-like remote."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, ServiceCall

from custom_components.virtual_conditioner.ir import (
    IrCommand,
    LearnResult,
    async_get_learned_codes,
    async_learn,
)


class FakeBroadlink:
    """Mimics the Broadlink remote entity: codes live in ``_codes``."""

    def __init__(self) -> None:
        self._codes: dict[str, dict[str, str]] = {"Clima": {"off": "OLD"}}
        self.next_code: str | None = None


class FakeComponent:
    def __init__(self, entity: FakeBroadlink) -> None:
        self.entity = entity

    def get_entity(self, entity_id: str) -> FakeBroadlink | None:
        return self.entity if entity_id == "remote.rm" else None


def install(hass: HomeAssistant) -> FakeBroadlink:
    remote = FakeBroadlink()
    hass.data["remote"] = FakeComponent(remote)

    async def learn(call: ServiceCall) -> None:
        if remote.next_code is not None:  # a button was pressed in time
            for cmd in call.data["command"]:
                remote._codes.setdefault(call.data["device"], {})[cmd] = (
                    remote.next_code
                )

    hass.services.async_register("remote", "learn_command", learn)
    return remote


async def test_learned(hass: HomeAssistant) -> None:
    remote = install(hass)
    remote.next_code = "NEW"
    assert (
        await async_learn(hass, "remote.rm", IrCommand("Clima", "cool_normal"))
        == LearnResult.LEARNED
    )
    codes = await async_get_learned_codes(hass, "remote.rm")
    assert codes["Clima"]["cool_normal"] == "NEW"


async def test_timeout_is_failure(hass: HomeAssistant) -> None:
    install(hass)
    assert (
        await async_learn(hass, "remote.rm", IrCommand("Clima", "cool_normal"))
        == LearnResult.FAILED
    )


async def test_relearn_same_name_without_press_is_unverified(
    hass: HomeAssistant,
) -> None:
    install(hass)
    # The old code is still there: we cannot tell, the user must test it.
    assert (
        await async_learn(hass, "remote.rm", IrCommand("Clima", "off"))
        == LearnResult.UNVERIFIED
    )


async def test_relearn_replaces_code(hass: HomeAssistant) -> None:
    remote = install(hass)
    remote.next_code = "FRESH"
    assert (
        await async_learn(hass, "remote.rm", IrCommand("Clima", "off"))
        == LearnResult.LEARNED
    )
