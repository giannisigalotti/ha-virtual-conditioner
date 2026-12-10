"""Helpers around ``remote`` entities: send, learn and list learned IR codes.

Learning and sending go through the standard ``remote.learn_command`` /
``remote.send_command`` actions, so any remote integration that supports them
works. Broadlink gets extra comfort: we can read the codes it has stored to
confirm a learning attempt and to offer already-learned commands in a list.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.components.remote import DOMAIN as REMOTE_DOMAIN
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

_LOGGER = logging.getLogger(__name__)

SEPARATOR = "/"


@dataclass(frozen=True, slots=True)
class IrCommand:
    """A command known to a remote: ``device`` + ``command`` name."""

    device: str
    command: str

    @property
    def key(self) -> str:
        """Serialized form used in select boxes."""
        return f"{self.device}{SEPARATOR}{self.command}"

    @classmethod
    def parse(cls, value: str) -> IrCommand:
        """Parse ``device/command``; raise ValueError if malformed."""
        device, sep, command = value.strip().rpartition(SEPARATOR)
        if not sep or not device.strip() or not command.strip():
            raise ValueError(value)
        return cls(device.strip(), command.strip())

    def as_dict(self) -> dict[str, str]:
        """Return a JSON-serializable dict."""
        return {"device": self.device, "command": self.command}

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> IrCommand:
        """Build from a stored dict."""
        return cls(data["device"], data["command"])


async def async_send(hass: HomeAssistant, remote: str, cmd: IrCommand) -> None:
    """Send a learned command through a remote entity."""
    await hass.services.async_call(
        REMOTE_DOMAIN,
        "send_command",
        {ATTR_ENTITY_ID: remote, "device": cmd.device, "command": cmd.command},
        blocking=True,
    )


async def async_get_learned_codes(
    hass: HomeAssistant, remote: str
) -> dict[str, dict[str, Any]] | None:
    """Return ``{device: {command: code}}`` stored by the remote, if readable.

    Returns None when the remote does not expose its codes (non-Broadlink).
    """
    entity = None
    component = hass.data.get(REMOTE_DOMAIN)
    if component is not None and hasattr(component, "get_entity"):
        entity = component.get_entity(remote)
    codes = getattr(entity, "_codes", None)
    if isinstance(codes, dict) and codes:
        return {dev: dict(cmds) for dev, cmds in codes.items()}

    # Fallback: Broadlink keeps codes in .storage/broadlink_remote_<id>_codes.
    entry = er.async_get(hass).async_get(remote)
    if entry is None or entry.platform != "broadlink":
        return codes if isinstance(codes, dict) else None
    store: Store[dict[str, dict[str, Any]]] = Store(
        hass, 1, f"broadlink_remote_{entry.unique_id}_codes"
    )
    try:
        return await store.async_load() or {}
    except HomeAssistantError:
        _LOGGER.debug("Could not read Broadlink codes for %s", remote)
        return None


def list_commands(codes: dict[str, dict[str, Any]] | None) -> list[IrCommand]:
    """Flatten learned codes into a sorted list of commands."""
    if not codes:
        return []
    return sorted(
        (IrCommand(dev, cmd) for dev, cmds in codes.items() for cmd in cmds),
        key=lambda c: (c.device.lower(), c.command.lower()),
    )


class LearnResult:
    """Outcome of a learning attempt."""

    LEARNED = "learned"  # verified: a new code is stored
    UNVERIFIED = "unverified"  # remote gave no way to check: ask the user to test
    FAILED = "failed"  # nothing received / remote error


async def async_learn(hass: HomeAssistant, remote: str, cmd: IrCommand) -> str:
    """Put the remote in learning mode for ``cmd`` and report the outcome.

    The remote integration shows its own "press the button now" notification;
    the call returns once a code was received or the remote timed out
    (Broadlink: 30 seconds).
    """
    before = await async_get_learned_codes(hass, remote)
    old_code = (before or {}).get(cmd.device, {}).get(cmd.command)
    try:
        await hass.services.async_call(
            REMOTE_DOMAIN,
            "learn_command",
            {
                ATTR_ENTITY_ID: remote,
                "device": cmd.device,
                "command": [cmd.command],
                "command_type": "ir",
            },
            blocking=True,
        )
    except (HomeAssistantError, ValueError) as err:
        _LOGGER.warning("Learning %s failed: %s", cmd.key, err)
        return LearnResult.FAILED

    after = await async_get_learned_codes(hass, remote)
    if after is None:
        return LearnResult.UNVERIFIED
    new_code = after.get(cmd.device, {}).get(cmd.command)
    if new_code is None:
        return LearnResult.FAILED
    if old_code is not None and new_code == old_code:
        # Same code as before: either re-learned identically or nothing
        # happened. Let the user confirm with a test.
        return LearnResult.UNVERIFIED
    return LearnResult.LEARNED
