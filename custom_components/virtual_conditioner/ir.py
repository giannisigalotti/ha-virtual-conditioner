"""Helpers around ``remote`` entities: send and learn IR codes.

Learning and sending go through the standard ``remote.learn_command`` /
``remote.send_command`` actions, so any remote integration that supports them
works. Nothing here reads the remote integration's own data.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging

from homeassistant.components.remote import DOMAIN as REMOTE_DOMAIN
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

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


class LearnResult:
    """Outcome of a learning attempt."""

    UNVERIFIED = "unverified"  # the call ended: ask the user to test the code
    FAILED = "failed"  # the remote reported an error


async def async_learn(hass: HomeAssistant, remote: str, cmd: IrCommand) -> str:
    """Put the remote in learning mode for ``cmd`` and report the outcome.

    The remote integration shows its own "press the button now" notification;
    the call returns once a code was received or the remote gave up. The
    standard action does not say which, so a finished call is never trusted:
    the wizard asks the user to test the code.
    """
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
    return LearnResult.UNVERIFIED
