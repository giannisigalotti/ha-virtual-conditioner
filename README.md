# Virtual Conditioner

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![Validate](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/validate.yml/badge.svg)](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/validate.yml)
[![Tests](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/tests.yml/badge.svg)](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/tests.yml)

*[Italiano](README.it.md)*

A Home Assistant integration that turns an **air conditioner with no smart control of its own** into a proper smart thermostat. It works through the infrared codes of the unit's remote, for example with a Broadlink. It is one integration, set up entirely from the UI. It includes a step-by-step wizard to learn the IR codes and a ready-made dashboard card.

## Why

Most air conditioners in our homes have no Wi-Fi, no app and no API: the only way to talk to them is their infrared remote. Their own thermostat then relies on a sensor *inside the unit*, high on the wall and in the airflow. That sensor reads the air around the unit, not the temperature where you sit, so the room is often too cold or too warm even when the unit thinks it is at the target.

Virtual Conditioner takes a different approach. **The thermostat runs in Home Assistant, not in the unit's firmware:**

- **Any thermometer, anywhere in the room**: by the sofa, on the desk, away from the unit. The temperature it regulates is the one you actually feel.
- **The unit only receives a few IR codes** (cool, heat, boost, off), recorded once from its original remote. No hardware changes, no cloud, no extra electronics inside the unit.
- **Optional feedback** from a cheap contact sensor on the air flap, or a power-metering plug. It tells the thermostat whether the unit really obeyed. This closes the loop that infrared alone leaves open.

The result behaves like a native smart air conditioner: one `climate` entity, presets, automations, voice assistants and dashboards, all on hardware you already own.

## Features

- **One `climate` entity** with Off / Cool / Heat / Auto (heat + cool with a target range).
- **Two power levels** per mode (*normal* and *boost*): with the fan mode on *Auto* it sends the boost code while the room is far from the target, then switches to normal as it gets close.
- **Confirmation from a "unit running" sensor** (optional), such as a contact sensor on the air flap. After every command it waits for confirmation and **resends the code** if none comes. If the unit still does not respond, it raises a **problem** (`binary_sensor.<name>_problem`).
- **Follows the original remote**: if the unit is switched off (or on) by hand, the thermostat adopts the change instead of fighting it.
- **Windows and doors**: when a window stays open longer than N seconds the unit pauses, and it resumes when the window closes.
- **Compressor protection**: configurable minimum on/off time.
- **Max power** preset for units with a *Powerful / Turbo / Jet* button. That mode usually switches itself off after some minutes, so the command is **resent periodically** (every 30 minutes by default). By default max power ends when the room reaches the target.
- **Presets** Home / Away / Sleep, with separate remembered targets for heating and cooling.
- **Dashboard card** `custom:virtual-conditioner-card`: Home Assistant's own thermostat dial, plus a status line for the flap, power level, max power, open windows and problems. A compact view, built on Home Assistant's tile card, fits small spaces and opens the full card in a dialog. It is registered automatically on every dashboard and has a visual editor. No resources to add by hand.

## Requirements

- Home Assistant 2025.2 or newer (tested on 2026.10).
- A `remote` entity that supports `remote.send_command`. For guided learning it must also support `remote.learn_command`. Broadlink works well.
- A room temperature sensor. Optional: humidity sensor, "unit running" sensor, window/door sensors.

## Installation

The quickest way, on any version, is this button: it opens the repository in
your Home Assistant and offers to add it.

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=giannisigalotti&repository=ha-virtual-conditioner&category=integration)

### Marketplace (Home Assistant 2026.11 or later)

Since 2026.11 HACS is built into Home Assistant as the **Marketplace**.

1. *Settings → Marketplace*. On the first visit, read and accept the warning.
2. *Add from link*, *GitHub link*
   `https://github.com/giannisigalotti/ha-virtual-conditioner`, then *Add*. If asked, choose
   *Integration* as *Type*. Adding a repository needs a GitHub connection: the
   Marketplace asks for it the first time.
3. Open **Virtual Conditioner**, select *Install* and **restart Home Assistant**.

### HACS (Home Assistant 2026.10 or earlier)

1. HACS → ⋮ menu → **Custom repositories** → add this repository's URL with category **Integration**.
2. Search for **Virtual Conditioner**, install it and **restart Home Assistant**.

### Manual

Copy `custom_components/virtual_conditioner` into `config/custom_components/` and restart Home Assistant.

## Setup

**Settings → Devices & services → Add integration → Virtual Conditioner.**

1. **Devices**: name, IR remote, temperature sensor, optional humidity, "unit running" and window sensors, and the supported modes.
2. **IR codes**, in one of two ways:
   - **Guided learning**: for each command it explains how to set up the original remote, puts the Broadlink in learning mode (30 seconds) and then lets you **try the code on the unit right away** before moving on: the remote does not say whether a code arrived, so the test is what confirms it. Boost commands are optional and can be skipped.
   - **Codes already learned**: type the name of each command already stored on the remote as `device/command` (for example `AC/Normal`, `AC/Boost`, `AC/Off`). Commands already used by other entries on the same remote are offered in a list. To find the saved names, open the remote's code file (Broadlink: `.storage/broadlink_remote_*_codes`): the first-level keys are the devices, the keys inside them the commands. A wrong name shows up when you try the command.

The commands are:

| Command | Used when |
|---|---|
| Cool – normal | cooling close to the target |
| Cool – boost *(optional)* | the room is much warmer than the target |
| Heat – normal | heating close to the target |
| Heat – boost *(optional)* | the room is much colder than the target |
| Max power – Powerful/Turbo *(optional)* | the **Max power** preset; sent on top of the mode code |
| Power off | switching the unit off |

> **Why a few codes are enough:** air conditioner remotes send the *whole state* every time (mode, temperature, fan). A "Cool 24 °C fan auto" code always puts the unit back in exactly that state.

After setup, **Configure** on the integration lets you change the thermostat settings, sensors and modes. You can also re-learn or change the IR codes there.

### Thermostat settings

| Option | Default | Meaning |
|---|---|---|
| Threshold below / above the target | 0.3 °C | when the unit stops and starts again around the target. Example: target 24 °C in cooling → stops at 23.7 °C, starts again at 24.3 °C |
| Minimum on/off time | 5 min | protects the compressor |
| Switch to boost beyond | 1.5 °C | with power Auto, the boost code is used when the room is farther than this from the target |
| Back to normal within | 1.0 °C | with power Auto, back to the normal code when the room gets closer than this |
| Time for the flap to move | 90 s | after each command, how long the flap has to open or close before the code is resent. Slow flaps can take many seconds: be generous |
| Resend attempts | 2 | resends before raising a problem |
| Accept manual changes after | 60 s | an unrequested flap change (original remote, defrost…) counts only if it lasts this long |
| Window open delay | 30 s | ignores short openings |
| Away / Sleep | 28/16 °C, 26/18 °C | preset targets (cool/heat) |
| Follow the original remote | on | adopt manual on/off changes |
| Max power – resend every | 30 min | how often the Powerful command is sent again (0 = once). If the button toggles on your unit, use more than the unit's own Powerful duration |
| Max power – stop at the target | on | end max power when the room reaches the target |

## The card

It loads automatically: add a card and search for **Virtual Conditioner**, or in YAML:

```yaml
type: custom:virtual-conditioner-card
entity: climate.living_room
name: Living room     # optional
show_modes: true      # optional
show_power: true      # optional
show_presets: true    # optional
```

The card is built around Home Assistant's own thermostat dial, so it looks and behaves like the native controls. Below the dial it shows the modes, the power level (Auto / Normal / Boost) and the presets, including the rocket for max power. A status line then adds:
- the flap state;
- the current power level;
- for max power, the time of the next resend;
- alerts for an open window or a unit that does not respond, with a **Resend** button.

### Compact view

Turn on **Compact view (no dial)** in the editor, or `compact: true` in YAML, for a small card built on Home Assistant's own tile card: icon, name and a state line such as *Cool · 26 °C · Boost*. Tapping it opens the full card, dial included, in Home Assistant's own dialog (a bottom sheet on phones).

```yaml
type: custom:virtual-conditioner-card
entity: climate.living_room
compact: true
icon: mdi:air-conditioner   # optional
show_temperature: false     # optional: target temperature buttons
show_modes: true            # optional: mode buttons
show_power: false           # optional: power buttons
show_presets: false         # optional: preset buttons
show_status: true           # optional: power in use in the state line
layout: default             # optional: default, horizontal or vertical
```

With `layout: default` the controls sit under the name; `vertical` also puts the icon above the name. `horizontal` is the long view: it takes the whole width and lines up name and controls on a single row, wrapping onto more rows where there is no room, as on a phone.

The state line also tells when the unit is paused by an open window or has a problem; the dialog then shows the alert and the **Resend** button.

The entity also works with the standard thermostat card and the more-info dialog.

The card is registered when the integration loads. After installing from HACS, restart, add the integration and reload the page.

## Services

| Service | Purpose |
|---|---|
| `virtual_conditioner.resend_command` | resend the code that matches the current state |
| `virtual_conditioner.set_actual_state` | tell the thermostat what the unit is really doing, without sending anything. Useful without a "unit running" sensor, after using the original remote. |

Attributes useful in automations: `running`, `running_mode`, `power_level`, `feedback`, `window_open`, `problem`, `last_command`, `decision`.

## Migrating from a YAML thermostat

This applies if your unit is driven today by `generic_thermostat` or `dual_smart_thermostat`, plus template switches and a script that sends the IR codes:

1. Install the integration and add an air conditioner with **Use codes already learned on the remote**. Type the names of the commands already stored on your Broadlink as `device/command`; the codes stay on the Broadlink and are not learned again.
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

## More integrations
Other Home Assistant integrations by the same author are listed on the [GitHub profile](https://github.com/giannisigalotti).
