"""A fake IR blaster that learns codes and simulates an AC flap sensor.

- learn_command: shows a notification, "receives" a code after 3 s and keeps
  it in ``_codes`` like the real Broadlink entity does.
- send_command: an 'off' command closes the flap after 3 s, anything else
  opens it (binary_sensor.fake_ac_flap).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.remote import RemoteEntity, RemoteEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.storage import Store

_LOGGER = logging.getLogger(__name__)

PRELOADED = {
    "CondizionatoreSu": {
        "Normale": "x1",
        "Powerful": "x2",
        "Rapido": "x3",
        "Spegni": "x4",
    },
    "CondizionatoreSuCaldo": {"Normale": "y1", "Rapido": "y2", "Spegni": "y3"},
}


async def async_setup_platform(
    hass: HomeAssistant,
    config,
    async_add_entities: AddEntitiesCallback,
    discovery_info=None,
) -> None:
    flap = FakeFlap()
    async_add_entities([FakeRemote(flap)])
    # The flap is a binary_sensor: add it through that platform's component.
    from homeassistant.helpers.entity_component import EntityComponent  # noqa: PLC0415
    from homeassistant.setup import async_setup_component  # noqa: PLC0415

    await async_setup_component(hass, "binary_sensor", {})
    component: EntityComponent = hass.data["binary_sensor"]
    await component.async_add_entities([flap])


class FakeFlap(BinarySensorEntity):
    _attr_name = "Fake AC flap"
    _attr_unique_id = "fake_ac_flap"
    _attr_should_poll = False
    _attr_is_on = False

    def set(self, on: bool) -> None:
        self._attr_is_on = on
        self.async_write_ha_state()


class FakeRemote(RemoteEntity):
    _attr_name = "Fake Broadlink"
    _attr_unique_id = "fake_broadlink"
    _attr_is_on = True
    _attr_should_poll = False
    _attr_supported_features = RemoteEntityFeature.LEARN_COMMAND

    def __init__(self, flap: FakeFlap) -> None:
        self._flap = flap
        self._codes: dict[str, dict[str, str]] = {
            k: dict(v) for k, v in PRELOADED.items()
        }
        self._attr_extra_state_attributes = {"last_sent": None}

    async def async_added_to_hass(self) -> None:
        # Persist codes across restarts, like the real Broadlink does.
        self._store = Store(self.hass, 1, "fake_broadlink_codes")
        self._codes.update(await self._store.async_load() or {})

    async def async_learn_command(self, **kwargs: Any) -> None:
        device = kwargs["device"]
        for command in kwargs["command"]:
            persistent_notification.async_create(
                self.hass,
                f"Press the '{command}' button.",
                title="Learn command",
                notification_id="fake_learn",
            )
            await asyncio.sleep(3)
            persistent_notification.async_dismiss(
                self.hass, notification_id="fake_learn"
            )
            self._codes.setdefault(device, {})[command] = f"FAKE-{device}-{command}"
            await self._store.async_save(self._codes)
            _LOGGER.info("Learned %s/%s", device, command)

    async def async_send_command(self, command, **kwargs: Any) -> None:
        device = kwargs.get("device")
        for cmd in command:
            if cmd not in self._codes.get(device, {}):
                raise ValueError(f"Command not found: {device}/{cmd}")
            _LOGGER.info("IR -> %s/%s", device, cmd)
            self._attr_extra_state_attributes = {"last_sent": f"{device}/{cmd}"}
            self.async_write_ha_state()
            is_off = cmd.lower() in ("off", "spegni")
            self.hass.loop.call_later(3, self._flap.set, not is_off)
