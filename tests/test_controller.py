"""Unit tests for the pure decision logic."""

from __future__ import annotations

from dataclasses import replace

from custom_components.virtual_conditioner.controller import Params, Snapshot, decide

P = Params(
    cold_tolerance=0.3,
    hot_tolerance=0.3,
    min_cycle_seconds=300,
    boost_delta=1.5,
    has_boost_cool=True,
    has_boost_heat=True,
)

BASE = Snapshot(
    hvac_mode="cool",
    current=24.0,
    target_cool=24.0,
    target_heat=21.0,
    running=False,
    running_mode=None,
    level=None,
    fan_mode="auto",
    window_open=False,
    seconds_since_change=10_000,
)


def test_off_mode_turns_off_even_within_min_cycle() -> None:
    snap = replace(
        BASE, hvac_mode="off", running=True, running_mode="cool", seconds_since_change=5
    )
    assert decide(snap, P).on is False


def test_cool_starts_above_hot_tolerance() -> None:
    assert decide(replace(BASE, current=24.2), P).on is False
    d = decide(replace(BASE, current=24.3), P)
    assert (d.on, d.mode, d.level) == (True, "cool", "normal")


def test_cool_boost_when_far_from_target() -> None:
    d = decide(replace(BASE, current=25.6), P)
    assert (d.mode, d.level) == ("cool", "boost")


def test_boost_hysteresis_keeps_boost_until_closer() -> None:
    running = replace(BASE, running=True, running_mode="cool", level="boost")
    assert decide(replace(running, current=25.1), P).level == "boost"
    assert decide(replace(running, current=24.9), P).level == "normal"


def test_no_boost_command_means_normal() -> None:
    params = replace(P, has_boost_cool=False)
    assert decide(replace(BASE, current=30), params).level == "normal"


def test_forced_levels() -> None:
    snap = replace(BASE, current=24.5)
    assert decide(replace(snap, fan_mode="boost"), P).level == "boost"
    assert decide(replace(snap, current=29, fan_mode="normal"), P).level == "normal"


def test_cool_keeps_running_until_cold_tolerance() -> None:
    running = replace(BASE, running=True, running_mode="cool", level="normal")
    assert decide(replace(running, current=23.8), P).on is True
    assert decide(replace(running, current=23.7), P).on is False


def test_min_cycle_delays_stop_and_restart() -> None:
    running = replace(
        BASE, running=True, running_mode="cool", level="normal", seconds_since_change=60
    )
    d = decide(replace(running, current=23.0), P)
    assert (d.on, d.reason) == (True, "min_cycle")
    stopped = replace(BASE, current=26.0, seconds_since_change=60)
    d = decide(stopped, P)
    assert (d.on, d.reason) == (False, "min_cycle")


def test_heat_mode() -> None:
    snap = replace(BASE, hvac_mode="heat", current=20.7)
    d = decide(snap, P)
    assert (d.on, d.mode, d.level) == (True, "heat", "normal")
    assert decide(replace(snap, current=19.0), P).level == "boost"
    running = replace(snap, running=True, running_mode="heat", level="normal")
    assert decide(replace(running, current=21.2), P).on is True
    assert decide(replace(running, current=21.3), P).on is False


def test_heat_cool_picks_the_right_side() -> None:
    snap = replace(BASE, hvac_mode="heat_cool", target_heat=20.0, target_cool=25.0)
    assert decide(replace(snap, current=22.0), P).on is False
    assert decide(replace(snap, current=19.5), P).mode == "heat"
    assert decide(replace(snap, current=25.5), P).mode == "cool"


def test_mode_switch_while_running_is_immediate() -> None:
    snap = replace(
        BASE,
        hvac_mode="heat",
        current=19.0,
        running=True,
        running_mode="cool",
        seconds_since_change=5,
    )
    d = decide(snap, P)
    assert (d.on, d.mode) == (True, "heat")


def test_window_open_turns_off() -> None:
    snap = replace(
        BASE,
        current=28,
        running=True,
        running_mode="cool",
        window_open=True,
        seconds_since_change=1,
    )
    assert decide(snap, P).on is False


def test_missing_temperature_holds_state() -> None:
    running = replace(
        BASE, current=None, running=True, running_mode="cool", level="normal"
    )
    assert decide(running, P).on is True
    assert decide(replace(BASE, current=None), P).on is False


def test_same_as() -> None:
    running = replace(
        BASE, current=26, running=True, running_mode="cool", level="boost"
    )
    assert decide(running, P).same_as(running)


def test_powerful_in_heat_cool_picks_the_needed_mode() -> None:
    hot = replace(BASE, hvac_mode="heat_cool", current=26.0, powerful=True)
    cold = replace(BASE, hvac_mode="heat_cool", current=19.0, powerful=True)
    assert (decide(hot, P).mode, decide(hot, P).powerful) == ("cool", True)
    assert (decide(cold, P).mode, decide(cold, P).level) == ("heat", "boost")


def test_powerful_ends_inside_the_range() -> None:
    snap = replace(BASE, hvac_mode="heat_cool", current=22.5, powerful=True)
    decision = decide(snap, P)
    assert decision.end_powerful is True
    assert decision.on is False


def test_boost_falls_back_to_normal_below_its_own_threshold() -> None:
    params = replace(P, boost_delta=2.0, boost_off_delta=0.8)
    running = replace(BASE, running=True, running_mode="cool", level="boost")
    assert decide(replace(running, current=25.0), params).level == "boost"  # +1.0
    assert decide(replace(running, current=24.7), params).level == "normal"  # +0.7
    stopped = replace(BASE, current=25.5)  # +1.5 from off: below 2.0, normal
    assert decide(stopped, params).level == "normal"
