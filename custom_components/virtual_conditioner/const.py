"""Constants for the Virtual Conditioner integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "virtual_conditioner"
VERSION: Final = "0.2.1"

# --- Config entry data -------------------------------------------------------
CONF_REMOTE: Final = "remote"
CONF_TEMP_SENSOR: Final = "temperature_sensor"
CONF_HUMIDITY_SENSOR: Final = "humidity_sensor"
CONF_FEEDBACK_SENSOR: Final = "feedback_sensor"
CONF_WINDOW_SENSORS: Final = "window_sensors"
CONF_HVAC_MODES: Final = "hvac_modes"
CONF_COMMANDS: Final = "commands"
CONF_IR_DEVICE: Final = "ir_device"

# --- Tuning options ----------------------------------------------------------
CONF_MIN_TEMP: Final = "min_temp"
CONF_MAX_TEMP: Final = "max_temp"
CONF_TEMP_STEP: Final = "target_temp_step"
CONF_COLD_TOLERANCE: Final = "cold_tolerance"
CONF_HOT_TOLERANCE: Final = "hot_tolerance"
CONF_MIN_CYCLE: Final = "min_cycle_minutes"
CONF_BOOST_DELTA: Final = "boost_delta"
CONF_BOOST_OFF_DELTA: Final = "boost_off_delta"
CONF_FEEDBACK_TIMEOUT: Final = "feedback_timeout"
CONF_FEEDBACK_RETRIES: Final = "feedback_retries"
CONF_REMOTE_CHANGE_DELAY: Final = "remote_change_delay"
CONF_WINDOW_DELAY: Final = "window_delay"
CONF_AWAY_COOL: Final = "away_cool"
CONF_AWAY_HEAT: Final = "away_heat"
CONF_SLEEP_COOL: Final = "sleep_cool"
CONF_SLEEP_HEAT: Final = "sleep_heat"
CONF_FOLLOW_REMOTE: Final = "follow_remote"
CONF_POWERFUL_INTERVAL: Final = "powerful_interval"
CONF_POWERFUL_UNTIL_TARGET: Final = "powerful_until_target"

DEFAULTS: Final[dict[str, float | int | bool]] = {
    CONF_MIN_TEMP: 16.0,
    CONF_MAX_TEMP: 30.0,
    CONF_TEMP_STEP: 0.5,
    CONF_COLD_TOLERANCE: 0.3,
    CONF_HOT_TOLERANCE: 0.3,
    CONF_MIN_CYCLE: 5,
    CONF_BOOST_DELTA: 1.5,
    CONF_BOOST_OFF_DELTA: 1.0,
    # A flap can take a while to open or close: be patient before resending.
    CONF_FEEDBACK_TIMEOUT: 90,
    CONF_FEEDBACK_RETRIES: 2,
    # A flap change nobody asked for must last this long before it counts
    # (brief movements, defrost cycles in heating...).
    CONF_REMOTE_CHANGE_DELAY: 60,
    CONF_WINDOW_DELAY: 30,
    CONF_AWAY_COOL: 28.0,
    CONF_AWAY_HEAT: 16.0,
    CONF_SLEEP_COOL: 26.0,
    CONF_SLEEP_HEAT: 18.0,
    CONF_FOLLOW_REMOTE: True,
    # Many units leave their "Powerful" mode after some minutes: resend it.
    CONF_POWERFUL_INTERVAL: 30,
    CONF_POWERFUL_UNTIL_TARGET: True,
}

DEFAULT_TARGET_COOL: Final = 24.0
DEFAULT_TARGET_HEAT: Final = 21.0

# --- Operating modes / IR command slots --------------------------------------
MODE_COOL: Final = "cool"
MODE_HEAT: Final = "heat"

LEVEL_NORMAL: Final = "normal"
LEVEL_BOOST: Final = "boost"

FAN_AUTO: Final = "auto"
FAN_NORMAL: Final = LEVEL_NORMAL
FAN_BOOST: Final = LEVEL_BOOST

SLOT_COOL_NORMAL: Final = "cool_normal"
SLOT_COOL_BOOST: Final = "cool_boost"
SLOT_HEAT_NORMAL: Final = "heat_normal"
SLOT_HEAT_BOOST: Final = "heat_boost"
SLOT_POWERFUL: Final = "powerful"
SLOT_OFF: Final = "off"

ALL_SLOTS: Final = (
    SLOT_COOL_NORMAL,
    SLOT_COOL_BOOST,
    SLOT_HEAT_NORMAL,
    SLOT_HEAT_BOOST,
    SLOT_POWERFUL,
    SLOT_OFF,
)
OPTIONAL_SLOTS: Final = frozenset({SLOT_COOL_BOOST, SLOT_HEAT_BOOST, SLOT_POWERFUL})

# Which mode a slot belongs to (None = always needed).
SLOT_MODE: Final[dict[str, str | None]] = {
    SLOT_COOL_NORMAL: MODE_COOL,
    SLOT_COOL_BOOST: MODE_COOL,
    SLOT_HEAT_NORMAL: MODE_HEAT,
    SLOT_HEAT_BOOST: MODE_HEAT,
    SLOT_POWERFUL: None,
    SLOT_OFF: None,
}


def slot_for(mode: str, level: str) -> str:
    """Return the command slot for a mode and power level."""
    return f"{mode}_{level}"


def slots_for_modes(modes: list[str]) -> list[str]:
    """Return the command slots needed for the given modes, in learning order."""
    return [s for s in ALL_SLOTS if SLOT_MODE[s] is None or SLOT_MODE[s] in modes]


# --- Frontend ----------------------------------------------------------------
CARD_FILENAME: Final = "virtual-conditioner-card.js"
CARD_URL_BASE: Final = f"/{DOMAIN}_static"
CARD_URL: Final = f"{CARD_URL_BASE}/{CARD_FILENAME}"

SIGNAL_UPDATE: Final = f"{DOMAIN}_update_{{}}"

SERVICE_RESEND: Final = "resend_command"
SERVICE_SET_ACTUAL_STATE: Final = "set_actual_state"
