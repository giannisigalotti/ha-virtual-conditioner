"""Virtual Conditioner: a thermostat for air conditioners driven over IR."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import logging
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import CARD_FILENAME, CARD_URL, CARD_URL_BASE, DEFAULTS, DOMAIN, VERSION

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.CLIMATE, Platform.BINARY_SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_FRONTEND_REGISTERED = f"{DOMAIN}_frontend_registered"


@dataclass(slots=True)
class RuntimeData:
    """State shared between the entities of one config entry."""

    problem: str | None = None


type VirtualConditionerConfigEntry = ConfigEntry[RuntimeData]


def merged_config(entry: ConfigEntry) -> dict[str, Any]:
    """Return defaults overlaid with entry data and options."""
    return {**DEFAULTS, **entry.data, **entry.options}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the bundled Lovelace card and load it in every dashboard."""
    await _async_register_frontend(hass)
    return True


async def _async_register_frontend(hass: HomeAssistant) -> None:
    if hass.data.get(_FRONTEND_REGISTERED) or getattr(hass, "http", None) is None:
        return
    from homeassistant.components.frontend import add_extra_js_url  # noqa: PLC0415
    from homeassistant.components.http import StaticPathConfig  # noqa: PLC0415

    path = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL_BASE, str(path), cache_headers=False)]
    )
    if "frontend" in hass.config.components:
        # A content hash in the URL makes browsers (and the frontend's service
        # worker cache) fetch the card again whenever the file changes.
        content = await hass.async_add_executor_job((path / CARD_FILENAME).read_bytes)
        digest = hashlib.sha256(content).hexdigest()[:10]
        add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}-{digest}")
    hass.data[_FRONTEND_REGISTERED] = True
    _LOGGER.debug("Registered %s at %s", CARD_FILENAME, CARD_URL)


async def async_setup_entry(
    hass: HomeAssistant, entry: VirtualConditionerConfigEntry
) -> bool:
    """Set up one air conditioner."""
    entry.runtime_data = RuntimeData()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: VirtualConditionerConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
