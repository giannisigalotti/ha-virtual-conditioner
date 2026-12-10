"""Pure thermostat decision logic (no Home Assistant dependencies).

Kept free of Home Assistant imports so it can be reasoned about and tested in
isolation. The climate entity feeds it a snapshot of the world and applies the
returned decision by sending IR commands.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .const import (
    FAN_AUTO,
    FAN_BOOST,
    LEVEL_BOOST,
    LEVEL_NORMAL,
    MODE_COOL,
    MODE_HEAT,
)

HVAC_OFF = "off"
HVAC_COOL = "cool"
HVAC_HEAT = "heat"
HVAC_HEAT_COOL = "heat_cool"


@dataclass(frozen=True, slots=True)
class Params:
    """Tuning parameters."""

    cold_tolerance: float = 0.3
    hot_tolerance: float = 0.3
    min_cycle_seconds: float = 300
    boost_delta: float = 1.5
    # Back to normal when closer than this (hysteresis with boost_delta).
    boost_off_delta: float = 1.0
    has_boost_cool: bool = False
    has_boost_heat: bool = False
    powerful_until_target: bool = True

    def has_boost(self, mode: str) -> bool:
        """Return True if a boost command exists for the mode."""
        return self.has_boost_cool if mode == MODE_COOL else self.has_boost_heat


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Everything the controller needs to take a decision."""

    hvac_mode: str
    current: float | None
    target_cool: float
    target_heat: float
    running: bool
    running_mode: str | None
    level: str | None
    fan_mode: str
    window_open: bool
    seconds_since_change: float
    powerful: bool = False


@dataclass(frozen=True, slots=True)
class Decision:
    """What the air conditioner should be doing."""

    on: bool
    mode: str | None = None
    level: str | None = None
    reason: str = ""
    # The unit should be in its "Powerful" mode (command repeated by the entity).
    powerful: bool = False
    # The powerful request is over (target reached): the entity leaves it.
    end_powerful: bool = False

    def same_as(self, snap: Snapshot) -> bool:
        """Return True if applying this decision would change nothing."""
        if not self.on:
            return not snap.running
        return (
            snap.running and snap.running_mode == self.mode and snap.level == self.level
        )


def _allowed_modes(hvac_mode: str) -> tuple[str, ...]:
    if hvac_mode == HVAC_COOL:
        return (MODE_COOL,)
    if hvac_mode == HVAC_HEAT:
        return (MODE_HEAT,)
    if hvac_mode == HVAC_HEAT_COOL:
        return (MODE_COOL, MODE_HEAT)
    return ()


def _wants(mode: str, snap: Snapshot, params: Params, running_in_mode: bool) -> bool:
    """Return whether the unit should run in ``mode`` (with hysteresis)."""
    cur = snap.current
    assert cur is not None
    if mode == MODE_COOL:
        target = snap.target_cool
        if running_in_mode:
            return cur > target - params.cold_tolerance
        return cur >= target + params.hot_tolerance
    target = snap.target_heat
    if running_in_mode:
        return cur < target + params.hot_tolerance
    return cur <= target - params.cold_tolerance


def _level(mode: str, snap: Snapshot, params: Params, keep_running: bool) -> str:
    """Choose the power level for a running unit."""
    if not params.has_boost(mode):
        return LEVEL_NORMAL
    if snap.fan_mode == FAN_BOOST:
        return LEVEL_BOOST
    if snap.fan_mode != FAN_AUTO:
        return LEVEL_NORMAL
    assert snap.current is not None
    if mode == MODE_COOL:
        delta = snap.current - snap.target_cool
    else:
        delta = snap.target_heat - snap.current
    currently_boost = keep_running and snap.level == LEVEL_BOOST
    # Two thresholds so the level does not flap around a single one.
    threshold = (
        min(params.boost_off_delta, params.boost_delta)
        if currently_boost
        else params.boost_delta
    )
    return LEVEL_BOOST if delta >= threshold else LEVEL_NORMAL


def _satisfied(mode: str, snap: Snapshot, params: Params) -> bool:
    """Return whether the room has reached the target for ``mode``."""
    cur = snap.current
    assert cur is not None
    if mode == MODE_COOL:
        return cur <= snap.target_cool - params.cold_tolerance
    return cur >= snap.target_heat + params.hot_tolerance


def _powerful_mode(snap: Snapshot, allowed: tuple[str, ...]) -> str | None:
    """Pick the mode to run at full power."""
    if snap.running and snap.running_mode in allowed:
        return snap.running_mode
    if len(allowed) == 1:
        return allowed[0]
    cur = snap.current
    assert cur is not None
    if cur >= snap.target_cool:
        return MODE_COOL
    if cur <= snap.target_heat:
        return MODE_HEAT
    return None


def _decide_powerful(
    snap: Snapshot, params: Params, allowed: tuple[str, ...]
) -> Decision:
    """Run flat out, ignoring the hysteresis, until the target is reached."""
    mode = _powerful_mode(snap, allowed)
    if mode is None or (
        params.powerful_until_target and _satisfied(mode, snap, params)
    ):
        return replace(decide(replace(snap, powerful=False), params), end_powerful=True)
    if not snap.running and snap.seconds_since_change < params.min_cycle_seconds:
        return Decision(False, reason="min_cycle")
    level = LEVEL_BOOST if params.has_boost(mode) else LEVEL_NORMAL
    return Decision(True, mode, level, "powerful", powerful=True)


def decide(snap: Snapshot, params: Params) -> Decision:
    """Return what the unit should do now."""
    if snap.hvac_mode == HVAC_OFF:
        return Decision(False, reason="hvac_off")
    if snap.window_open:
        return Decision(False, reason="window_open")

    allowed = _allowed_modes(snap.hvac_mode)
    if not allowed:
        return Decision(False, reason="unsupported_mode")

    running_ok = snap.running and snap.running_mode in allowed

    if snap.current is None:
        # No reading: hold whatever is compatible with the selected mode.
        if running_ok:
            return Decision(True, snap.running_mode, snap.level, "no_temperature")
        return Decision(False, reason="no_temperature")

    if snap.powerful:
        return _decide_powerful(snap, params, allowed)

    if running_ok:
        mode = snap.running_mode
        assert mode is not None
        keep = _wants(mode, snap, params, running_in_mode=True)
        if not keep and snap.seconds_since_change < params.min_cycle_seconds:
            return Decision(True, mode, snap.level, "min_cycle")
        if keep:
            return Decision(True, mode, _level(mode, snap, params, True), "running")
        # Fall through: this mode is satisfied; in heat_cool maybe the other
        # one is needed (very unusual, but handle it).
        candidates = [m for m in allowed if m != mode]
    else:
        candidates = list(allowed)

    for mode in candidates:
        if _wants(mode, snap, params, running_in_mode=False):
            # Respect the minimum off time (protects the compressor). A unit
            # still running in another mode is switched over immediately.
            if (
                not snap.running
                and snap.seconds_since_change < params.min_cycle_seconds
            ):
                return Decision(False, reason="min_cycle")
            return Decision(True, mode, _level(mode, snap, params, False), "start")

    return Decision(False, reason="target_reached")
