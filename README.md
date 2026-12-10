# Virtual Conditioner

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![Validate](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/validate.yml/badge.svg)](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/validate.yml)
[![Tests](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/tests.yml/badge.svg)](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/tests.yml)

*[Italiano](README.it.md)*

A Home Assistant integration that turns an **infrared-controlled air conditioner** (for example through a Broadlink) into a proper smart thermostat. It is one integration, set up entirely from the UI. It includes a step-by-step wizard to learn the IR codes and a ready-made dashboard card.

## Features

- **One `climate` entity** with Off / Cool / Heat / Auto (heat + cool with a target range).
- **Two power levels** per mode (*normal* and *boost*): with the fan mode on *Auto* it sends the boost code while the room is far from the target, then switches to normal as it gets close.
- **Confirmation from a "unit running" sensor** (optional), such as a contact sensor on the air flap. After every command it waits for confirmation and **resends the code** if none comes. If the unit still does not respond, it raises a **problem** (`binary_sensor.<name>_problem`).
- **Follows the original remote**: if the unit is switched off (or on) by hand, the thermostat adopts the change instead of fighting it.
- **Windows and doors**: when a window stays open longer than N seconds the unit pauses, and it resumes when the window closes.
- **Compressor protection**: configurable minimum on/off time.
- **Presets** Home / Away / Sleep, with separate remembered targets for heating and cooling.
- **Dashboard card** `custom:virtual-conditioner-card`, registered automatically on every dashboard and shipped with a visual editor. No resources to add by hand.

## Requirements

- Home Assistant 2025.2 or newer (tested on 2026.10).
- A `remote` entity that supports `remote.send_command`. For guided learning it must also support `remote.learn_command`. Broadlink works well: learned codes are verified and listed for you.
- A room temperature sensor. Optional: humidity sensor, "unit running" sensor, window/door sensors.

## Installation

### HACS (recommended)

1. HACS → ⋮ menu → **Custom repositories** → add this repository's URL with category **Integration**.
2. Search for **Virtual Conditioner**, install it and **restart Home Assistant**.

### Manual

Copy `custom_components/virtual_conditioner` into `config/custom_components/` and restart Home Assistant.

## Setup

**Settings → Devices & services → Add integration → Virtual Conditioner.**

1. **Devices**: name, IR remote, temperature sensor, optional humidity, "unit running" and window sensors, and the supported modes.
2. **IR codes**, in one of two ways:
   - **Guided learning**: for each command it explains how to set up the original remote, puts the Broadlink in learning mode (30 seconds) and checks that a code arrived. It then lets you **try it on the unit right away** before moving on. Boost commands are optional and can be skipped.
   - **Codes already learned**: pick the commands already stored on the remote from a list. Fields are pre-filled when the names make it clear (for example `AC/Normal`, `AC/Boost`, `AC/Off`).

The commands are:

| Command | Used when |
|---|---|
| Cool – normal | cooling close to the target |
| Cool – boost *(optional)* | the room is much warmer than the target |
| Heat – normal | heating close to the target |
| Heat – boost *(optional)* | the room is much colder than the target |
| Power off | switching the unit off |

> **Why a few codes are enough:** air conditioner remotes send the *whole state* every time (mode, temperature, fan). A "Cool 24 °C fan auto" code always puts the unit back in exactly that state.

After setup, **Configure** on the integration lets you change the thermostat settings, sensors and modes. You can also re-learn or change the IR codes there.

### Thermostat settings

| Option | Default | Meaning |
|---|---|---|
| Cold / hot tolerance | 0.3 °C | hysteresis around the target |
| Minimum on/off time | 5 min | protects the compressor |
| Boost when farther than | 1.5 °C | threshold for the boost code (fan mode Auto) |
| Wait for confirmation | 90 s | time the "unit running" sensor has to confirm a command |
| Resend attempts | 2 | resends before raising a problem |
| Window open delay | 30 s | ignores short openings |
| Away / Sleep | 28/16 °C, 26/18 °C | preset targets (cool/heat) |
| Follow the original remote | on | adopt manual on/off changes |

## The card

It loads automatically: add a card and search for **Virtual Conditioner**, or in YAML:

```yaml
type: custom:virtual-conditioner-card
entity: climate.living_room
name: Living room   # optional
```

The card shows:
- room temperature and humidity;
- the target, or the range in Auto;
- modes, power level and presets;
- the flap state;
- alerts for an open window or a unit that does not respond, with a **Resend** button.

Repeated taps on +/− are grouped into a single command, so the unit only beeps once.

The card is registered when the integration loads. After installing from HACS, restart, add the integration and reload the page.

## Services

| Service | Purpose |
|---|---|
| `virtual_conditioner.resend_command` | resend the code that matches the current state |
| `virtual_conditioner.set_actual_state` | tell the thermostat what the unit is really doing, without sending anything. Useful without a "unit running" sensor, after using the original remote. |

Attributes useful in automations: `running`, `running_mode`, `power_level`, `feedback`, `window_open`, `problem`, `last_command`, `decision`.

## Migrating from a YAML thermostat

This applies if your unit is driven today by `generic_thermostat` or `dual_smart_thermostat`, plus template switches and a script that sends the IR codes:

1. Install the integration and add an air conditioner with **Use codes already learned on the remote**. The commands stored on your Broadlink are listed and pre-selected when their names make it clear.
2. If you have a sensor that tells whether the unit is on (a contact on the flap, a power-metering plug…), choose it as the **unit running sensor**.
3. Try the new thermostat from the card. While both exist, **do not turn on both thermostats** for the same unit.
4. Remove the old thermostat, the template switches, the script and the related automations, then restart.
5. To keep the same entity ID, rename the new entity under *Settings → Entities* once the old one is gone. Otherwise, update your automations and dashboards.

## Development

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/python -m pytest
```

There is a local development instance with a fake Broadlink that learns codes and simulates the flap:

```bash
.venv/bin/hass -c dev/config
```

Then open http://localhost:8124. The UI texts are generated with `python3 scripts/build_translations.py`.
