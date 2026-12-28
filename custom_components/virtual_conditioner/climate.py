"""Climate entity: a thermostat that drives an air conditioner over IR."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    ATTR_TARGET_TEMP_HIGH,
    ATTR_TARGET_TEMP_LOW,
    PRESET_AWAY,
    PRESET_BOOST,
    PRESET_NONE,
    PRESET_SLEEP,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_TEMPERATURE,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import (
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from . import RuntimeData, merged_config
from .const import (
    CONF_AWAY_COOL,
    CONF_AWAY_HEAT,
    CONF_BOOST_DELTA,
    CONF_BOOST_OFF_DELTA,
    CONF_COLD_TOLERANCE,
    CONF_COMMANDS,
    CONF_FEEDBACK_RETRIES,
    CONF_FEEDBACK_SENSOR,
    CONF_FEEDBACK_TIMEOUT,
    CONF_FOLLOW_REMOTE,
    CONF_HOT_TOLERANCE,
    CONF_HUMIDITY_SENSOR,
    CONF_HVAC_MODES,
    CONF_MAX_TEMP,
    CONF_MIN_CYCLE,
    CONF_MIN_TEMP,
    CONF_POWERFUL_INTERVAL,
    CONF_POWERFUL_UNTIL_TARGET,
    CONF_REMOTE,
    CONF_REMOTE_CHANGE_DELAY,
    CONF_SLEEP_COOL,
    CONF_SLEEP_HEAT,
    CONF_TEMP_SENSOR,
    CONF_TEMP_STEP,
    CONF_WINDOW_DELAY,
    CONF_WINDOW_SENSORS,
    DEFAULT_TARGET_COOL,
    DEFAULT_TARGET_HEAT,
    DOMAIN,
    FAN_AUTO,
    FAN_BOOST,
    FAN_NORMAL,
    LEVEL_NORMAL,
    MODE_COOL,
    MODE_HEAT,
    SERVICE_RESEND,
    SERVICE_SET_ACTUAL_STATE,
    SIGNAL_UPDATE,
    SLOT_COOL_BOOST,
    SLOT_HEAT_BOOST,
    SLOT_OFF,
    SLOT_POWERFUL,
    VERSION,
    slot_for,
)
from .controller import Decision, Params, Snapshot, decide
from .ir import IrCommand, async_send

try:
    import probatio as vol
except ImportError:  # Home Assistant < 2026
    import voluptuous as vol

_LOGGER = logging.getLogger(__name__)

TICK = timedelta(seconds=60)
# Pause between a full-state code and the "Powerful" one, so the unit takes both.
POWERFUL_DELAY = 2.0

PROBLEM_NO_FEEDBACK = "no_feedback"
PROBLEM_SEND_FAILED = "send_failed"
PROBLEM_MISSING_COMMAND = "missing_command"
PROBLEM_NO_TEMPERATURE = "no_temperature"

ATTR_TARGET_COOL = "target_temp_cool"
ATTR_TARGET_HEAT = "target_temp_heat"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[RuntimeData],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the climate entity from a config entry."""
    async_add_entities([VirtualConditionerClimate(entry)])

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(SERVICE_RESEND, None, "async_resend")
    platform.async_register_entity_service(
        SERVICE_SET_ACTUAL_STATE,
        {
            vol.Required("running"): cv.boolean,
            vol.Optional("mode"): vol.In([MODE_COOL, MODE_HEAT]),
        },
        "async_set_actual_state",
    )


def _float_state(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    try:
        return float(state.state)
    except ValueError:
        return None


def _temperature_state(state: State | None) -> float | None:
    """Read a temperature sensor in Celsius, the unit of this thermostat."""
    value = _float_state(state)
    if value is None:
        return None
    unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
    if unit not in TemperatureConverter.VALID_UNITS:
        return value
    return TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS)


class VirtualConditionerClimate(ClimateEntity, RestoreEntity):
    """Thermostat controlling an IR air conditioner."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_translation_key = "virtual_conditioner"
    # Home Assistant 2026.11 renamed the temperature members to native_*; the
    # old names are kept as aliases for older versions (when both exist, the
    # native ones win and no deprecation warning is logged).
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, entry: ConfigEntry[RuntimeData]) -> None:
        """Initialize from the config entry."""
        cfg = merged_config(entry)
        self._entry = entry
        self._cfg = cfg
        self._remote: str = cfg[CONF_REMOTE]
        self._temp_sensor: str = cfg[CONF_TEMP_SENSOR]
        self._humidity_sensor: str | None = cfg.get(CONF_HUMIDITY_SENSOR) or None
        self._feedback_sensor: str | None = cfg.get(CONF_FEEDBACK_SENSOR) or None
        self._window_sensors: list[str] = list(cfg.get(CONF_WINDOW_SENSORS) or [])
        self._follow_remote: bool = bool(cfg[CONF_FOLLOW_REMOTE])
        self._commands: dict[str, IrCommand] = {
            slot: IrCommand.from_dict(value)
            for slot, value in (cfg.get(CONF_COMMANDS) or {}).items()
            if value
        }

        modes: list[str] = list(cfg[CONF_HVAC_MODES])
        self._modes = modes
        hvac_modes = [HVACMode.OFF]
        if MODE_COOL in modes:
            hvac_modes.append(HVACMode.COOL)
        if MODE_HEAT in modes:
            hvac_modes.append(HVACMode.HEAT)
        if MODE_COOL in modes and MODE_HEAT in modes:
            hvac_modes.append(HVACMode.HEAT_COOL)
        self._attr_hvac_modes = hvac_modes

        self._params = Params(
            cold_tolerance=float(cfg[CONF_COLD_TOLERANCE]),
            hot_tolerance=float(cfg[CONF_HOT_TOLERANCE]),
            min_cycle_seconds=float(cfg[CONF_MIN_CYCLE]) * 60,
            boost_delta=float(cfg[CONF_BOOST_DELTA]),
            boost_off_delta=float(cfg[CONF_BOOST_OFF_DELTA]),
            has_boost_cool=SLOT_COOL_BOOST in self._commands and MODE_COOL in modes,
            has_boost_heat=SLOT_HEAT_BOOST in self._commands and MODE_HEAT in modes,
            powerful_until_target=bool(cfg[CONF_POWERFUL_UNTIL_TARGET]),
        )
        presets = [PRESET_NONE, PRESET_AWAY, PRESET_SLEEP]
        if SLOT_POWERFUL in self._commands:
            presets.append(PRESET_BOOST)
        self._attr_preset_modes = presets
        features = (
            ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.TURN_ON
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.PRESET_MODE
        )
        if HVACMode.HEAT_COOL in hvac_modes:
            features |= ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
        if self._params.has_boost_cool or self._params.has_boost_heat:
            features |= ClimateEntityFeature.FAN_MODE
            self._attr_fan_modes = [FAN_AUTO, FAN_NORMAL, FAN_BOOST]
        self._attr_supported_features = features
        self._attr_min_temp = float(cfg[CONF_MIN_TEMP])
        self._attr_max_temp = float(cfg[CONF_MAX_TEMP])
        self._attr_target_temperature_step = float(cfg[CONF_TEMP_STEP])
        self._attr_precision = 0.1
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Virtual Conditioner",
            model="IR thermostat",
            sw_version=VERSION,
        )

        # User-facing state
        self._hvac_mode: HVACMode = HVACMode.OFF
        self._last_on_mode: HVACMode = (
            hvac_modes[1] if len(hvac_modes) > 1 else HVACMode.OFF
        )
        self._target_cool = DEFAULT_TARGET_COOL
        self._target_heat = DEFAULT_TARGET_HEAT
        self._preset = PRESET_NONE
        self._fan_mode = FAN_AUTO
        self._current: float | None = None
        self._humidity: float | None = None

        # What we believe the unit is doing
        self._running = False
        self._running_mode: str | None = None
        self._level: str | None = None
        self._last_change: datetime = dt_util.utcnow() - timedelta(days=1)
        self._last_command: str | None = None
        self._reason = ""
        self._powerful_sent_at: datetime | None = None

        # Feedback & windows
        self._feedback: bool | None = None
        self._expect: bool | None = None
        self._retries_left = 0
        self._cancel_feedback_check: Callable[[], None] | None = None
        self._cancel_external_check: Callable[[], None] | None = None
        self._window_open = False
        self._cancel_window_timer: Callable[[], None] | None = None

        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ props
    @property
    def hvac_mode(self) -> HVACMode:
        """Return the selected mode."""
        return self._hvac_mode

    @property
    def native_current_temperature(self) -> float | None:
        """Return the room temperature."""
        return self._current

    current_temperature = native_current_temperature  # HA < 2026.11

    @property
    def current_humidity(self) -> float | None:
        """Return the room humidity."""
        return self._humidity

    def _effective_targets(self) -> tuple[float, float]:
        """Return (cool, heat) targets honoring the preset."""
        if self._preset == PRESET_AWAY:
            return float(self._cfg[CONF_AWAY_COOL]), float(self._cfg[CONF_AWAY_HEAT])
        if self._preset == PRESET_SLEEP:
            return float(self._cfg[CONF_SLEEP_COOL]), float(self._cfg[CONF_SLEEP_HEAT])
        return self._target_cool, self._target_heat

    def _single_mode(self) -> HVACMode:
        """Return the mode whose single target is shown (cool/heat)."""
        mode = (
            self._hvac_mode if self._hvac_mode != HVACMode.OFF else self._last_on_mode
        )
        return mode

    @property
    def native_target_temperature(self) -> float | None:
        """Return the target for cool/heat."""
        cool, heat = self._effective_targets()
        mode = self._single_mode()
        if mode == HVACMode.HEAT_COOL:
            return None
        return heat if mode == HVACMode.HEAT else cool

    target_temperature = native_target_temperature  # HA < 2026.11

    @property
    def native_target_temperature_low(self) -> float | None:
        """Return the heating target in heat_cool."""
        if self._single_mode() != HVACMode.HEAT_COOL:
            return None
        return self._effective_targets()[1]

    target_temperature_low = native_target_temperature_low  # HA < 2026.11

    @property
    def native_target_temperature_high(self) -> float | None:
        """Return the cooling target in heat_cool."""
        if self._single_mode() != HVACMode.HEAT_COOL:
            return None
        return self._effective_targets()[0]

    target_temperature_high = native_target_temperature_high  # HA < 2026.11

    @property
    def preset_mode(self) -> str:
        """Return the preset."""
        return self._preset

    @property
    def fan_mode(self) -> str | None:
        """Return the power level policy."""
        if not self.supported_features & ClimateEntityFeature.FAN_MODE:
            return None
        return self._fan_mode

    def _mode_of_running_unit(self) -> str | None:
        if self._running_mode:
            return self._running_mode
        if self._hvac_mode == HVACMode.COOL:
            return MODE_COOL
        if self._hvac_mode == HVACMode.HEAT:
            return MODE_HEAT
        return None

    @property
    def hvac_action(self) -> HVACAction:
        """Return what the unit is actually doing."""
        if self._feedback_sensor and self._feedback is not None:
            is_running = self._feedback
        else:
            is_running = self._running
        if is_running:
            mode = self._mode_of_running_unit()
            if mode == MODE_COOL:
                return HVACAction.COOLING
            if mode == MODE_HEAT:
                return HVACAction.HEATING
            return HVACAction.FAN
        return HVACAction.OFF if self._hvac_mode == HVACMode.OFF else HVACAction.IDLE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose internals for the card and for automations."""
        problem = self._entry.runtime_data.problem
        return {
            "running": self._running,
            "running_mode": self._running_mode,
            "power_level": self._level,
            "feedback": None
            if self._feedback is None
            else ("on" if self._feedback else "off"),
            "feedback_pending": self._expect is not None,
            "window_open": self._window_open,
            "problem": problem,
            "last_command": self._last_command,
            "decision": self._reason,
            "powerful": self._preset == PRESET_BOOST,
            "powerful_interval": float(self._cfg[CONF_POWERFUL_INTERVAL]),
            "powerful_sent_at": self._powerful_sent_at.isoformat()
            if self._powerful_sent_at
            else None,
            ATTR_TARGET_COOL: self._target_cool,
            ATTR_TARGET_HEAT: self._target_heat,
            "has_feedback_sensor": bool(self._feedback_sensor),
            "has_window_sensors": bool(self._window_sensors),
        }

    # ------------------------------------------------------------- lifecycle
    async def async_added_to_hass(self) -> None:
        """Restore state, subscribe to sensors, start the control loop."""
        await super().async_added_to_hass()

        if (last := await self.async_get_last_state()) is not None:
            if last.state in self._attr_hvac_modes:
                self._hvac_mode = HVACMode(last.state)
            attrs = last.attributes
            for attr, name in (
                (ATTR_TARGET_COOL, "_target_cool"),
                (ATTR_TARGET_HEAT, "_target_heat"),
            ):
                if isinstance(attrs.get(attr), (int, float)):
                    setattr(self, name, float(attrs[attr]))
            if attrs.get("preset_mode") in self._attr_preset_modes:
                self._preset = attrs["preset_mode"]
            if attrs.get("fan_mode") in (FAN_AUTO, FAN_NORMAL, FAN_BOOST):
                self._fan_mode = attrs["fan_mode"]
            self._running = bool(attrs.get("running", False))
            self._running_mode = attrs.get("running_mode")
            self._level = attrs.get("power_level")
            self._last_command = attrs.get("last_command")
        if self._hvac_mode != HVACMode.OFF:
            self._last_on_mode = self._hvac_mode

        hass = self.hass
        self._current = _temperature_state(hass.states.get(self._temp_sensor))
        if self._humidity_sensor:
            self._humidity = _float_state(hass.states.get(self._humidity_sensor))
        if self._feedback_sensor:
            self._feedback = self._read_feedback(hass.states.get(self._feedback_sensor))
            if self._feedback is not None:
                # The flap tells the truth about the unit after a restart.
                self._running = self._feedback
                if not self._running:
                    self._running_mode = self._level = None
        self._window_open = self._any_window_open()

        self.async_on_remove(
            async_track_state_change_event(
                hass, [self._temp_sensor], self._on_temperature
            )
        )
        if self._humidity_sensor:
            self.async_on_remove(
                async_track_state_change_event(
                    hass, [self._humidity_sensor], self._on_humidity
                )
            )
        if self._feedback_sensor:
            self.async_on_remove(
                async_track_state_change_event(
                    hass, [self._feedback_sensor], self._on_feedback
                )
            )
        if self._window_sensors:
            self.async_on_remove(
                async_track_state_change_event(
                    hass, self._window_sensors, self._on_window
                )
            )
        self.async_on_remove(async_track_time_interval(hass, self._on_tick, TICK))
        self.async_on_remove(self._cancel_timers)

        @callback
        def _started(_hass: HomeAssistant) -> None:
            self.hass.async_create_task(self._async_control())

        self.async_on_remove(async_at_started(hass, _started))

    @callback
    def _cancel_timers(self) -> None:
        if self._cancel_feedback_check:
            self._cancel_feedback_check()
            self._cancel_feedback_check = None
        if self._cancel_window_timer:
            self._cancel_window_timer()
            self._cancel_window_timer = None
        self._cancel_external()

    @callback
    def _cancel_external(self) -> None:
        if self._cancel_external_check:
            self._cancel_external_check()
            self._cancel_external_check = None

    # ------------------------------------------------------------ listeners
    @callback
    def _on_temperature(self, event: Event[EventStateChangedData]) -> None:
        self._current = _temperature_state(event.data["new_state"])
        if self._current is None:
            self._set_problem(PROBLEM_NO_TEMPERATURE)
        elif self._entry.runtime_data.problem == PROBLEM_NO_TEMPERATURE:
            self._set_problem(None)
        self.hass.async_create_task(self._async_control())
        self.async_write_ha_state()

    @callback
    def _on_humidity(self, event: Event[EventStateChangedData]) -> None:
        self._humidity = _float_state(event.data["new_state"])
        self.async_write_ha_state()

    @callback
    def _on_tick(self, _now: datetime) -> None:
        self.hass.async_create_task(self._async_control())

    @staticmethod
    def _read_feedback(state: State | None) -> bool | None:
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        return state.state == STATE_ON

    @callback
    def _on_feedback(self, event: Event[EventStateChangedData]) -> None:
        new = self._read_feedback(event.data["new_state"])
        self._feedback = new
        if new is None:
            self.async_write_ha_state()
            return

        if self._expect is not None:
            if new == self._expect:
                self._clear_expectation()
        elif new != self._running:
            self._schedule_external_change(new)
        else:
            self._cancel_external()  # it was only a brief movement
        if (
            new == self._running
            and self._entry.runtime_data.problem == PROBLEM_NO_FEEDBACK
        ):
            # The unit finally obeyed (maybe late, after the last retry).
            self._set_problem(None)
        self.async_write_ha_state()

    @callback
    def _schedule_external_change(self, running: bool) -> None:
        """Adopt an unrequested flap change only if it lasts (not a blip)."""
        self._cancel_external()
        delay = float(self._cfg[CONF_REMOTE_CHANGE_DELAY])

        @callback
        def _confirm(_now: datetime | None = None) -> None:
            self._cancel_external_check = None
            if (
                self._expect is None
                and self._feedback == running
                and self._running != running
            ):
                self._on_external_change(running)
                self.async_write_ha_state()

        if delay <= 0:
            _confirm()
        else:
            self._cancel_external_check = async_call_later(self.hass, delay, _confirm)

    @callback
    def _on_external_change(self, running: bool) -> None:
        """Adopt a state change made outside us: original remote, power cut..."""
        _LOGGER.info(
            "%s: unit turned %s outside Home Assistant",
            self.entity_id,
            "on" if running else "off",
        )
        self._running = running
        self._last_change = dt_util.utcnow()
        if not running:
            self._running_mode = self._level = None
            if self._follow_remote and self._hvac_mode != HVACMode.OFF:
                self._hvac_mode = HVACMode.OFF
            if self._preset == PRESET_BOOST:
                self._preset = PRESET_NONE
            self._powerful_sent_at = None
        else:
            if self._follow_remote and self._hvac_mode == HVACMode.OFF:
                self._hvac_mode = self._last_on_mode
            mode = self._mode_of_running_unit()
            self._running_mode = mode
            self._level = LEVEL_NORMAL if mode else None
        if self._entry.runtime_data.problem == PROBLEM_NO_FEEDBACK:
            self._set_problem(None)

    def _any_window_open(self) -> bool:
        return any(
            (s := self.hass.states.get(e)) is not None and s.state == STATE_ON
            for e in self._window_sensors
        )

    @callback
    def _on_window(self, _event: Event[EventStateChangedData]) -> None:
        if self._cancel_window_timer:
            self._cancel_window_timer()
            self._cancel_window_timer = None
        if not self._any_window_open():
            if self._window_open:
                self._window_open = False
                self.hass.async_create_task(self._async_control())
                self.async_write_ha_state()
            return
        if self._window_open:
            return
        delay = float(self._cfg[CONF_WINDOW_DELAY])

        @callback
        def _confirm(_now: datetime | None = None) -> None:
            self._cancel_window_timer = None
            if self._any_window_open():
                self._window_open = True
                self.hass.async_create_task(self._async_control())
                self.async_write_ha_state()

        if delay <= 0:
            _confirm()
        else:
            self._cancel_window_timer = async_call_later(self.hass, delay, _confirm)

    # ---------------------------------------------------------- user actions
    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set the operating mode."""
        if hvac_mode not in self._attr_hvac_modes:
            raise ServiceValidationError(f"Unsupported mode {hvac_mode}")
        self._hvac_mode = hvac_mode
        if hvac_mode != HVACMode.OFF:
            self._last_on_mode = hvac_mode
        elif self._preset == PRESET_BOOST:
            self._preset = PRESET_NONE
        await self._async_control()
        self.async_write_ha_state()

    async def async_turn_on(self) -> None:
        """Turn on in the last used mode."""
        await self.async_set_hvac_mode(self._last_on_mode)

    async def async_turn_off(self) -> None:
        """Turn off."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set target temperature(s)."""
        if (mode := kwargs.get(ATTR_HVAC_MODE)) is not None:
            if mode not in self._attr_hvac_modes:
                raise ServiceValidationError(f"Unsupported mode {mode}")
            self._hvac_mode = HVACMode(mode)
            if self._hvac_mode != HVACMode.OFF:
                self._last_on_mode = self._hvac_mode

        if self._preset in (PRESET_AWAY, PRESET_SLEEP):
            # Editing a temperature leaves the preset, starting from its values.
            self._target_cool, self._target_heat = self._effective_targets()
            self._preset = PRESET_NONE

        step = self.target_temperature_step or 0.5
        if (temp := kwargs.get(ATTR_TEMPERATURE)) is not None:
            if self._single_mode() == HVACMode.HEAT:
                self._target_heat = float(temp)
            else:
                self._target_cool = float(temp)
        low = kwargs.get(ATTR_TARGET_TEMP_LOW)
        high = kwargs.get(ATTR_TARGET_TEMP_HIGH)
        if low is not None:
            self._target_heat = float(low)
        if high is not None:
            self._target_cool = float(high)
        if (
            low is not None or high is not None
        ) and self._target_heat > self._target_cool - step:
            if low is not None and high is None:
                self._target_cool = self._target_heat + step
            else:
                self._target_heat = self._target_cool - step

        await self._async_control()
        self.async_write_ha_state()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Select a preset."""
        if preset_mode not in self._attr_preset_modes:
            raise ServiceValidationError(f"Unsupported preset {preset_mode}")
        self._preset = preset_mode
        if preset_mode == PRESET_BOOST and self._hvac_mode == HVACMode.OFF:
            # "Max power" on a unit that is off means: switch it on.
            self._hvac_mode = self._last_on_mode
        await self._async_control()
        self.async_write_ha_state()

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Select the power level policy."""
        if fan_mode not in (self._attr_fan_modes or []):
            raise ServiceValidationError(f"Unsupported fan mode {fan_mode}")
        self._fan_mode = fan_mode
        await self._async_control()
        self.async_write_ha_state()

    async def async_resend(self) -> None:
        """Send again the command matching the current state."""
        async with self._lock:
            if self._running and self._running_mode:
                slot = slot_for(self._running_mode, self._level or LEVEL_NORMAL)
            else:
                slot = SLOT_OFF
            await self._async_send_slot(slot)
            if self._feedback_sensor:
                self._expect_feedback(self._running)
            if self._running and self._preset == PRESET_BOOST:
                await asyncio.sleep(POWERFUL_DELAY)
                if await self._async_send_slot(SLOT_POWERFUL):
                    self._powerful_sent_at = dt_util.utcnow()
        self.async_write_ha_state()

    async def async_set_actual_state(
        self, running: bool, mode: str | None = None
    ) -> None:
        """Tell the thermostat what the unit is really doing (no IR sent)."""
        async with self._lock:
            self._clear_expectation()
            self._running = running
            self._running_mode = (
                (mode or self._mode_of_running_unit()) if running else None
            )
            self._level = LEVEL_NORMAL if running else None
            self._last_change = dt_util.utcnow()
        await self._async_control()
        self.async_write_ha_state()

    # --------------------------------------------------------------- control
    def _snapshot(self) -> Snapshot:
        cool, heat = self._effective_targets()
        return Snapshot(
            hvac_mode=str(self._hvac_mode),
            current=self._current,
            target_cool=cool,
            target_heat=heat,
            running=self._running,
            running_mode=self._running_mode,
            level=self._level,
            fan_mode=self._fan_mode,
            window_open=self._window_open,
            seconds_since_change=(dt_util.utcnow() - self._last_change).total_seconds(),
            powerful=self._preset == PRESET_BOOST,
        )

    async def _async_control(self) -> None:
        """Evaluate the controller and apply its decision."""
        async with self._lock:
            snap = self._snapshot()
            decision = decide(snap, self._params)
            if decision.end_powerful:
                _LOGGER.info("%s: target reached, leaving max power", self.entity_id)
                self._preset = PRESET_NONE
            changed = decision.end_powerful or decision.reason != self._reason
            self._reason = decision.reason
            sent = False
            if not decision.same_as(snap):
                sent = await self._async_apply(decision)
                changed = True
            if await self._async_powerful(decision, sent):
                changed = True
        if changed:
            self.async_write_ha_state()

    async def _async_powerful(self, decision: Decision, base_sent: bool) -> bool:
        """Keep the unit's "Powerful" mode on (it expires after a while)."""
        if decision.powerful and self._running:
            now = dt_util.utcnow()
            interval = float(self._cfg[CONF_POWERFUL_INTERVAL]) * 60
            due = (
                base_sent  # a full-state code just cancelled it on the unit
                or self._powerful_sent_at is None
                or (
                    interval > 0
                    and (now - self._powerful_sent_at).total_seconds() >= interval
                )
            )
            if not due:
                return False
            if base_sent:
                await asyncio.sleep(POWERFUL_DELAY)
            if await self._async_send_slot(SLOT_POWERFUL):
                self._powerful_sent_at = dt_util.utcnow()
            return True
        if self._powerful_sent_at is None:
            return False
        self._powerful_sent_at = None
        if self._running and self._running_mode and not base_sent:
            # Leaving max power: the full-state code puts the unit back to normal.
            await self._async_send_slot(
                slot_for(self._running_mode, self._level or LEVEL_NORMAL)
            )
        return True

    async def _async_apply(self, decision: Decision) -> bool:
        if decision.on:
            assert decision.mode is not None
            slot = slot_for(decision.mode, decision.level or LEVEL_NORMAL)
        else:
            slot = SLOT_OFF
        if not await self._async_send_slot(slot):
            return False

        on_off_changed = self._running != decision.on
        mode_changed = decision.on and self._running_mode != decision.mode
        self._running = decision.on
        self._running_mode = decision.mode if decision.on else None
        self._level = (decision.level or LEVEL_NORMAL) if decision.on else None
        if on_off_changed or mode_changed:
            self._last_change = dt_util.utcnow()
        if self._feedback_sensor and on_off_changed:
            self._expect_feedback(decision.on)
        return True

    async def _async_send_slot(self, slot: str) -> bool:
        cmd = self._commands.get(slot)
        if cmd is None:
            _LOGGER.error("%s: no IR command configured for '%s'", self.entity_id, slot)
            self._set_problem(PROBLEM_MISSING_COMMAND)
            return False
        try:
            await async_send(self.hass, self._remote, cmd)
        except (HomeAssistantError, ValueError) as err:
            # Broadlink raises ValueError for a code it does not know.
            _LOGGER.warning("%s: sending %s failed: %s", self.entity_id, cmd.key, err)
            self._set_problem(PROBLEM_SEND_FAILED)
            return False
        self._last_command = slot
        if self._entry.runtime_data.problem in (
            PROBLEM_SEND_FAILED,
            PROBLEM_MISSING_COMMAND,
        ):
            self._set_problem(None)
        return True

    # -------------------------------------------------------------- feedback
    @callback
    def _clear_expectation(self) -> None:
        self._expect = None
        if self._cancel_feedback_check:
            self._cancel_feedback_check()
            self._cancel_feedback_check = None

    @callback
    def _expect_feedback(self, on: bool, retries: int | None = None) -> None:
        """Wait for the flap sensor to confirm; resend if it does not."""
        self._clear_expectation()
        self._cancel_external()
        if self._feedback == on:
            return
        self._expect = on
        self._retries_left = (
            int(self._cfg[CONF_FEEDBACK_RETRIES]) if retries is None else retries
        )
        self._cancel_feedback_check = async_call_later(
            self.hass,
            float(self._cfg[CONF_FEEDBACK_TIMEOUT]),
            self._on_feedback_timeout,
        )

    @callback
    def _on_feedback_timeout(self, _now: datetime) -> None:
        self._cancel_feedback_check = None
        expected = self._expect
        if expected is None or self._feedback == expected:
            self._expect = None
            return
        if self._retries_left > 0:
            retries = self._retries_left - 1
            _LOGGER.info(
                "%s: unit did not confirm, resending (%d retries left)",
                self.entity_id,
                retries,
            )
            self.hass.async_create_task(self._async_retry(expected, retries))
            return
        _LOGGER.warning("%s: unit does not respond to IR commands", self.entity_id)
        self._expect = None
        self._set_problem(PROBLEM_NO_FEEDBACK)
        self.async_write_ha_state()

    async def _async_retry(self, expected: bool, retries: int) -> None:
        async with self._lock:
            if self._running != expected:
                return  # the decision changed meanwhile
            if expected and self._running_mode:
                slot = slot_for(self._running_mode, self._level or LEVEL_NORMAL)
            else:
                slot = SLOT_OFF
            if await self._async_send_slot(slot):
                self._expect_feedback(expected, retries)
                # A full-state code cancels max power: the next tick resends it.
                self._powerful_sent_at = None
        self.async_write_ha_state()

    # --------------------------------------------------------------- problem
    @callback
    def _set_problem(self, problem: str | None) -> None:
        runtime = self._entry.runtime_data
        if runtime.problem == problem:
            return
        runtime.problem = problem
        async_dispatcher_send(self.hass, SIGNAL_UPDATE.format(self._entry.entry_id))
