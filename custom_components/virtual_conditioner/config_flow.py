"""Guided configuration: sensors, then IR codes (learned or already known)."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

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
    CONF_IR_DEVICE,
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
    DEFAULTS,
    DOMAIN,
    MODE_COOL,
    MODE_HEAT,
    OPTIONAL_SLOTS,
    SLOT_COOL_BOOST,
    SLOT_COOL_NORMAL,
    SLOT_HEAT_BOOST,
    SLOT_HEAT_NORMAL,
    SLOT_OFF,
    SLOT_POWERFUL,
    slots_for_modes,
)
from .ir import (
    IrCommand,
    LearnResult,
    async_get_learned_codes,
    async_learn,
    async_send,
    list_commands,
)

try:
    import probatio as vol
except ImportError:  # Home Assistant < 2026
    import voluptuous as vol

_LOGGER = logging.getLogger(__name__)

# --- Texts shown inside step descriptions (per slot) -------------------------
# Kept here rather than in translations because they are inserted as
# placeholders into one shared learning step.
SLOT_LABELS = {
    "it": {
        SLOT_COOL_NORMAL: "Freddo – normale",
        SLOT_COOL_BOOST: "Freddo – rapido",
        SLOT_HEAT_NORMAL: "Caldo – normale",
        SLOT_HEAT_BOOST: "Caldo – rapido",
        SLOT_POWERFUL: "Massima potenza (Powerful)",
        SLOT_OFF: "Spegnimento",
    },
    "en": {
        SLOT_COOL_NORMAL: "Cool – normal",
        SLOT_COOL_BOOST: "Cool – boost",
        SLOT_HEAT_NORMAL: "Heat – normal",
        SLOT_HEAT_BOOST: "Heat – boost",
        SLOT_POWERFUL: "Max power (Powerful)",
        SLOT_OFF: "Power off",
    },
}

SLOT_INSTRUCTIONS = {
    "it": {
        SLOT_COOL_NORMAL: (
            "Imposta sul telecomando originale: **modalità FREDDO**, la temperatura che usi "
            "di solito (es. **24°C**) e **ventola AUTO**.\n\n"
            "Trucco: porta il telecomando a 23°C *prima* di iniziare, poi durante "
            "l'apprendimento premi **▲** una volta. Il codice registrato conterrà lo stato "
            "completo (freddo, 24°C, ventola auto)."
        ),
        SLOT_COOL_BOOST: (
            "Comando usato quando la stanza è molto più calda del desiderato. Imposta: "
            "**FREDDO**, temperatura bassa (es. **18°C**), **ventola al massimo**.\n\n"
            "Facoltativo: se lo salti verrà usato sempre il comando normale."
        ),
        SLOT_HEAT_NORMAL: (
            "Imposta: **modalità CALDO**, la temperatura di comfort (es. **21°C**) e "
            "**ventola AUTO**.\n\nAnche qui: prepara un grado in meno e durante "
            "l'apprendimento premi **▲** una volta."
        ),
        SLOT_HEAT_BOOST: (
            "Comando usato quando la stanza è molto più fredda del desiderato. Imposta: "
            "**CALDO**, temperatura alta (es. **26°C**), **ventola al massimo**.\n\n"
            "Facoltativo."
        ),
        SLOT_POWERFUL: (
            "Il tasto che attiva la **massima potenza** per qualche minuto (si chiama "
            "*Powerful*, *Turbo*, *Jet*…). Con il condizionatore **acceso**, durante "
            "l'apprendimento premi quel tasto.\n\n"
            "Lo userai con il profilo **Massima potenza**: il comando viene reinviato "
            "periodicamente, così non si stacca dopo pochi minuti.\n\nFacoltativo."
        ),
        SLOT_OFF: (
            "Con il telecomando che mostra il condizionatore **acceso**, durante "
            "l'apprendimento premi il tasto **OFF / spegnimento**."
        ),
    },
    "en": {
        SLOT_COOL_NORMAL: (
            "On the original remote set: **COOL mode**, your usual temperature (e.g. "
            "**24°C**) and **AUTO fan**.\n\nTip: set the remote to 23°C *before* starting, "
            "then press **▲** once while learning. The learned code carries the full state "
            "(cool, 24°C, auto fan)."
        ),
        SLOT_COOL_BOOST: (
            "Used when the room is much warmer than wanted. Set: **COOL**, a low "
            "temperature (e.g. **18°C**), **maximum fan**.\n\n"
            "Optional: if skipped, the normal command is always used."
        ),
        SLOT_HEAT_NORMAL: (
            "Set: **HEAT mode**, your comfort temperature (e.g. **21°C**) and **AUTO fan**."
            "\n\nAgain: prepare one degree lower and press **▲** once while learning."
        ),
        SLOT_HEAT_BOOST: (
            "Used when the room is much colder than wanted. Set: **HEAT**, a high "
            "temperature (e.g. **26°C**), **maximum fan**.\n\nOptional."
        ),
        SLOT_POWERFUL: (
            "The button that switches on **maximum power** for a few minutes (called "
            "*Powerful*, *Turbo*, *Jet*…). With the unit **on**, press it while "
            "learning.\n\nUsed by the **Max power** preset: the command is resent "
            "periodically so it does not switch off after a few minutes.\n\nOptional."
        ),
        SLOT_OFF: (
            "With the remote showing the unit **on**, press the **OFF** button while "
            "learning."
        ),
    },
}

LEARN_STATUS = {
    "it": {
        LearnResult.LEARNED: "✅ Codice ricevuto e salvato sul telecomando.",
        LearnResult.UNVERIFIED: (
            "ℹ️ Il telecomando non permette di verificare il codice: provalo per essere sicuro."
        ),
    },
    "en": {
        LearnResult.LEARNED: "✅ Code received and stored on the remote.",
        LearnResult.UNVERIFIED: "ℹ️ The remote cannot confirm the code: test it to be sure.",
    },
}


def _lang(hass: HomeAssistant) -> str:
    return "it" if (hass.config.language or "").startswith("it") else "en"


# --- Heuristics to pre-fill already learned commands --------------------------
_HEAT_WORDS = re.compile(r"cald|heat|risc|warm|hot", re.I)
# Patterns in priority order: the first one that matches wins.
_BOOST_WORDS = (re.compile(r"rapid|boost|fast|forte", re.I),)
_POWERFUL_WORDS = re.compile(r"power|turbo|jet|max", re.I)
_NORMAL_WORDS = (
    re.compile(r"normal|comfort", re.I),
    re.compile(r"eco|auto|accend|^on$", re.I),
)
_OFF_WORDS = re.compile(r"spegn|off|stop", re.I)


def suggest_command(slot: str, commands: list[IrCommand]) -> IrCommand | None:
    """Guess which learned command fits a slot (e.g. 'CondizionatoreSuCaldo/Rapido')."""
    if not commands:
        return None
    if slot == SLOT_OFF:
        offs = [c for c in commands if _OFF_WORDS.search(c.command)]
        cool_offs = [c for c in offs if not _HEAT_WORDS.search(c.device)]
        return (cool_offs or offs or [None])[0]
    if slot == SLOT_POWERFUL:
        strong = [c for c in commands if _POWERFUL_WORDS.search(c.command)]
        cool_first = [c for c in strong if not _HEAT_WORDS.search(c.device)]
        return (cool_first or strong or [None])[0]
    want_heat = slot in (SLOT_HEAT_NORMAL, SLOT_HEAT_BOOST)
    want_boost = slot in (SLOT_COOL_BOOST, SLOT_HEAT_BOOST)
    for pattern in _BOOST_WORDS if want_boost else _NORMAL_WORDS:
        for cmd in commands:
            is_heat = bool(
                _HEAT_WORDS.search(cmd.device) or _HEAT_WORDS.search(cmd.command)
            )
            if (
                is_heat == want_heat
                and pattern.search(cmd.command)
                and not _OFF_WORDS.search(cmd.command)
            ):
                return cmd
    return None


def _number(
    min_v: float, max_v: float, step: float, unit: str | None = None
) -> NumberSelector:
    config = NumberSelectorConfig(
        min=min_v, max=max_v, step=step, mode=NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


def sensors_schema(include_name: bool) -> vol.Schema:
    """Build the schema for the devices/sensors step."""
    fields: dict[Any, Any] = {}
    if include_name:
        fields[vol.Required(CONF_NAME)] = TextSelector()
    fields.update(
        {
            vol.Required(CONF_REMOTE): EntitySelector(
                EntitySelectorConfig(domain="remote")
            ),
            vol.Required(CONF_TEMP_SENSOR): EntitySelector(
                EntitySelectorConfig(domain="sensor", device_class="temperature")
            ),
            vol.Optional(CONF_HUMIDITY_SENSOR): EntitySelector(
                EntitySelectorConfig(domain="sensor", device_class="humidity")
            ),
            vol.Optional(CONF_FEEDBACK_SENSOR): EntitySelector(
                EntitySelectorConfig(domain=["binary_sensor", "input_boolean"])
            ),
            vol.Optional(CONF_WINDOW_SENSORS): EntitySelector(
                EntitySelectorConfig(domain="binary_sensor", multiple=True)
            ),
            vol.Required(CONF_HVAC_MODES): SelectSelector(
                SelectSelectorConfig(
                    options=[MODE_COOL, MODE_HEAT],
                    multiple=True,
                    mode=SelectSelectorMode.LIST,
                    translation_key=CONF_HVAC_MODES,
                )
            ),
        }
    )
    return vol.Schema(fields)


def validate_sensors(hass: HomeAssistant, user_input: dict[str, Any]) -> dict[str, str]:
    """Return form errors for the devices/sensors step."""
    errors: dict[str, str] = {}
    if not user_input.get(CONF_HVAC_MODES):
        errors[CONF_HVAC_MODES] = "no_modes"
    if hass.states.get(user_input[CONF_REMOTE]) is None:
        errors[CONF_REMOTE] = "entity_not_found"
    if hass.states.get(user_input[CONF_TEMP_SENSOR]) is None:
        errors[CONF_TEMP_SENSOR] = "entity_not_found"
    return errors


class IrCodesFlowMixin:
    """Steps shared by config and options flows to configure the IR codes.

    The host flow provides ``hass``, ``_remote``, ``_modes``, ``_name`` and
    ``_commands`` and implements ``_async_codes_done``.
    """

    hass: HomeAssistant
    _remote: str
    _modes: list[str]
    _name: str
    _commands: dict[str, dict[str, str]]
    _ir_device: str | None = None
    _slots: list[str]
    _slot_index: int = 0
    _learn_task: asyncio.Task[str] | None = None
    _learn_result: str | None = None
    _test_error: str | None = None

    async def _async_codes_done(self) -> ConfigFlowResult:
        raise NotImplementedError

    # ----------------------------------------------------------------- choose
    async def async_step_codes(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask how to provide the IR codes."""
        return self.async_show_menu(  # type: ignore[attr-defined]
            step_id="codes",
            menu_options=["codes_learn", "codes_existing"],
            description_placeholders={"remote": self._remote},
        )

    # --------------------------------------------------------------- existing
    async def async_step_codes_existing(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick commands already learned on the remote (or type them)."""
        slots = slots_for_modes(self._modes)
        errors: dict[str, str] = {}

        known = list_commands(await async_get_learned_codes(self.hass, self._remote))
        known_keys = {c.key for c in known}

        if user_input is not None:
            commands: dict[str, dict[str, str]] = {}
            for slot in slots:
                raw = (user_input.get(slot) or "").strip()
                if not raw:
                    if slot not in OPTIONAL_SLOTS:
                        errors[slot] = "required"
                    continue
                try:
                    cmd = IrCommand.parse(raw)
                except ValueError:
                    errors[slot] = "invalid_command"
                    continue
                if known_keys and cmd.key not in known_keys:
                    # The remote lists its codes: a name it lacks is a typo.
                    errors[slot] = "unknown_command"
                    continue
                commands[slot] = cmd.as_dict()
            if not errors:
                self._commands = commands
                return await self._async_codes_done()

        options = [
            SelectOptionDict(value=c.key, label=f"{c.device} → {c.command}")
            for c in known
        ]
        fields: dict[Any, Any] = {}
        suggested: dict[str, str] = {}
        for slot in slots:
            current = self._commands.get(slot)
            guess = IrCommand.from_dict(current) if current else None
            if guess is None or (known_keys and guess.key not in known_keys):
                # Not configured yet, or no longer on the remote: suggest one.
                guess = suggest_command(slot, known)
            if guess:
                suggested[slot] = guess.key
            marker = vol.Optional if slot in OPTIONAL_SLOTS else vol.Required
            fields[marker(slot)] = SelectSelector(
                SelectSelectorConfig(
                    options=options, custom_value=True, mode=SelectSelectorMode.DROPDOWN
                )
            )
        schema = vol.Schema(fields)
        if user_input is not None:
            suggested.update({k: v for k, v in user_input.items() if v})
        schema = self.add_suggested_values_to_schema(schema, suggested)  # type: ignore[attr-defined]
        found = f"{len(known)}" if known else "0"
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="codes_existing",
            data_schema=schema,
            errors=errors,
            description_placeholders={"found": found, "remote": self._remote},
        )

    # ------------------------------------------------------------------ learn
    async def async_step_codes_learn(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the name under which codes are stored, then start the wizard."""
        if user_input is not None:
            self._ir_device = user_input[CONF_IR_DEVICE].strip()
            self._slots = slots_for_modes(self._modes)
            self._slot_index = 0
            return await self.async_step_learn_prepare()
        default = (
            self._ir_device
            or re.sub(r"\W+", "", self._name.title())
            or "Condizionatore"
        )
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="codes_learn",
            data_schema=vol.Schema(
                {vol.Required(CONF_IR_DEVICE, default=default): TextSelector()}
            ),
            description_placeholders={"remote": self._remote},
        )

    def _slot(self) -> str:
        return self._slots[self._slot_index]

    def _placeholders(self) -> dict[str, str]:
        lang = _lang(self.hass)
        slot = self._slot()
        return {
            "step": str(self._slot_index + 1),
            "total": str(len(self._slots)),
            "slot": SLOT_LABELS[lang][slot],
            "instructions": SLOT_INSTRUCTIONS[lang][slot],
            "device": self._ir_device or "",
            "command": slot,
            "remote": self._remote,
            "status": LEARN_STATUS[lang].get(self._learn_result or "", ""),
            "error": self._test_error or "",
        }

    async def async_step_learn_prepare(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Explain how to prepare the original remote for this command."""
        options = ["learn_start"]
        if self._slot() in OPTIONAL_SLOTS:
            options.append("learn_skip")
        return self.async_show_menu(  # type: ignore[attr-defined]
            step_id="learn_prepare",
            menu_options=options,
            description_placeholders=self._placeholders(),
        )

    async def async_step_learn_start(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Put the remote in learning mode and wait for the button press."""
        if self._learn_task is None:
            cmd = IrCommand(self._ir_device or "virtual_conditioner", self._slot())
            self._learn_task = self.hass.async_create_task(
                async_learn(self.hass, self._remote, cmd)
            )
        if not self._learn_task.done():
            return self.async_show_progress(  # type: ignore[attr-defined]
                step_id="learn_start",
                progress_action="learning",
                progress_task=self._learn_task,
                description_placeholders=self._placeholders(),
            )
        try:
            self._learn_result = self._learn_task.result()
        except Exception:
            _LOGGER.exception("Unexpected error while learning")
            self._learn_result = LearnResult.FAILED
        finally:
            self._learn_task = None
        if self._learn_result == LearnResult.FAILED:
            return self.async_show_progress_done(next_step_id="learn_failed")  # type: ignore[attr-defined]
        self._commands[self._slot()] = IrCommand(
            self._ir_device or "virtual_conditioner", self._slot()
        ).as_dict()
        return self.async_show_progress_done(next_step_id="learn_ok")  # type: ignore[attr-defined]

    async def async_step_learn_failed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Nothing was received."""
        options = ["learn_start"]
        if self._slot() in OPTIONAL_SLOTS:
            options.append("learn_skip")
        return self.async_show_menu(  # type: ignore[attr-defined]
            step_id="learn_failed",
            menu_options=options,
            description_placeholders=self._placeholders(),
        )

    async def async_step_learn_ok(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Code stored: offer to test it on the unit."""
        return self.async_show_menu(  # type: ignore[attr-defined]
            step_id="learn_ok",
            menu_options=["learn_test", "learn_next", "learn_start"],
            description_placeholders=self._placeholders(),
        )

    async def async_step_learn_test(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Send the code so the user can watch the unit react."""
        self._test_error = None
        cmd = IrCommand.from_dict(self._commands[self._slot()])
        try:
            await async_send(self.hass, self._remote, cmd)
        except (HomeAssistantError, ValueError) as err:
            self._test_error = str(err) or type(err).__name__
        if self._test_error:
            return await self.async_step_learn_test_failed()
        return await self.async_step_learn_tested()

    async def async_step_learn_tested(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask whether the unit reacted to the test command."""
        return self.async_show_menu(  # type: ignore[attr-defined]
            step_id="learn_tested",
            menu_options=["learn_next", "learn_test", "learn_start"],
            description_placeholders=self._placeholders(),
        )

    async def async_step_learn_test_failed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Tell the user the test command could not be sent."""
        return self.async_show_menu(  # type: ignore[attr-defined]
            step_id="learn_test_failed",
            menu_options=["learn_next", "learn_test", "learn_start"],
            description_placeholders=self._placeholders(),
        )

    async def async_step_learn_skip(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Skip an optional command."""
        self._commands.pop(self._slot(), None)
        return await self.async_step_learn_next()

    async def async_step_learn_next(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Move on to the next command, or finish."""
        self._learn_result = None
        self._test_error = None
        self._slot_index += 1
        if self._slot_index < len(self._slots):
            return await self.async_step_learn_prepare()
        return await self._async_codes_done()


class VirtualConditionerConfigFlow(IrCodesFlowMixin, ConfigFlow, domain=DOMAIN):
    """Create a virtual air conditioner."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._data: dict[str, Any] = {}
        self._commands = {}
        self._name = ""
        self._remote = ""
        self._modes = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return VirtualConditionerOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Name, remote and sensors."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_sensors(self.hass, user_input)
            if not errors:
                self._name = user_input.pop(CONF_NAME).strip()
                self._data = user_input
                self._remote = user_input[CONF_REMOTE]
                self._modes = list(user_input[CONF_HVAC_MODES])
                return await self.async_step_codes()
        schema = self.add_suggested_values_to_schema(
            sensors_schema(include_name=True),
            user_input or {CONF_HVAC_MODES: [MODE_COOL, MODE_HEAT]},
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def _async_codes_done(self) -> ConfigFlowResult:
        data = {**self._data, CONF_COMMANDS: self._commands}
        if self._ir_device:
            data[CONF_IR_DEVICE] = self._ir_device
        return self.async_create_entry(title=self._name, data=data)


class VirtualConditionerOptionsFlow(IrCodesFlowMixin, OptionsFlow):
    """Change settings, sensors or IR codes of an existing air conditioner."""

    def _cfg(self) -> dict[str, Any]:
        return {**DEFAULTS, **self.config_entry.data, **self.config_entry.options}

    def _init_state(self) -> None:
        cfg = self._cfg()
        self._name = self.config_entry.title
        self._remote = cfg[CONF_REMOTE]
        self._modes = list(cfg[CONF_HVAC_MODES])
        self._commands = dict(cfg.get(CONF_COMMANDS) or {})
        self._ir_device = cfg.get(CONF_IR_DEVICE)
        self._options = dict(self.config_entry.options)

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the main menu."""
        self._init_state()
        return self.async_show_menu(
            step_id="init", menu_options=["settings", "sensors", "codes"]
        )

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Thermostat tuning."""
        if user_input is not None:
            return self.async_create_entry(data={**self._options, **user_input})
        cfg = self._cfg()
        schema = vol.Schema(
            {
                vol.Required(CONF_MIN_TEMP): _number(5, 30, 0.5, "°C"),
                vol.Required(CONF_MAX_TEMP): _number(15, 35, 0.5, "°C"),
                vol.Required(CONF_TEMP_STEP): SelectSelector(
                    SelectSelectorConfig(
                        options=["0.1", "0.5", "1.0"], mode=SelectSelectorMode.LIST
                    )
                ),
                vol.Required(CONF_COLD_TOLERANCE): _number(0, 3, 0.1, "°C"),
                vol.Required(CONF_HOT_TOLERANCE): _number(0, 3, 0.1, "°C"),
                vol.Required(CONF_MIN_CYCLE): _number(0, 60, 1, "min"),
                vol.Required(CONF_BOOST_DELTA): _number(0.5, 10, 0.1, "°C"),
                vol.Required(CONF_BOOST_OFF_DELTA): _number(0, 10, 0.1, "°C"),
                vol.Required(CONF_FEEDBACK_TIMEOUT): _number(10, 600, 5, "s"),
                vol.Required(CONF_FEEDBACK_RETRIES): _number(0, 5, 1),
                vol.Required(CONF_REMOTE_CHANGE_DELAY): _number(0, 900, 5, "s"),
                vol.Required(CONF_WINDOW_DELAY): _number(0, 600, 5, "s"),
                vol.Required(CONF_AWAY_COOL): _number(16, 32, 0.5, "°C"),
                vol.Required(CONF_AWAY_HEAT): _number(5, 25, 0.5, "°C"),
                vol.Required(CONF_SLEEP_COOL): _number(16, 32, 0.5, "°C"),
                vol.Required(CONF_SLEEP_HEAT): _number(5, 25, 0.5, "°C"),
                vol.Required(CONF_FOLLOW_REMOTE): BooleanSelector(),
                vol.Required(CONF_POWERFUL_INTERVAL): _number(0, 240, 1, "min"),
                vol.Required(CONF_POWERFUL_UNTIL_TARGET): BooleanSelector(),
            }
        )
        values = {k: cfg[k] for k in DEFAULTS}
        values[CONF_TEMP_STEP] = str(float(cfg[CONF_TEMP_STEP]))
        return self.async_show_form(
            step_id="settings",
            data_schema=self.add_suggested_values_to_schema(schema, values),
        )

    async def async_step_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change remote, sensors and modes."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_sensors(self.hass, user_input)
            if not errors:
                for key in (CONF_HUMIDITY_SENSOR, CONF_FEEDBACK_SENSOR):
                    user_input.setdefault(key, None)
                user_input.setdefault(CONF_WINDOW_SENSORS, [])
                self._options.update(user_input)
                self._remote = user_input[CONF_REMOTE]
                self._modes = list(user_input[CONF_HVAC_MODES])
                missing = [
                    s
                    for s in slots_for_modes(self._modes)
                    if s not in OPTIONAL_SLOTS and s not in self._commands
                ]
                if missing:
                    return await self.async_step_codes()
                return self.async_create_entry(data=self._options)
        values = {k: v for k, v in self._cfg().items() if v not in (None, [])}
        if user_input is not None:
            values.update(user_input)
        return self.async_show_form(
            step_id="sensors",
            data_schema=self.add_suggested_values_to_schema(
                sensors_schema(include_name=False), values
            ),
            errors=errors,
        )

    async def _async_codes_done(self) -> ConfigFlowResult:
        data = {**self.config_entry.data, CONF_COMMANDS: self._commands}
        if self._ir_device:
            data[CONF_IR_DEVICE] = self._ir_device
        self.hass.config_entries.async_update_entry(self.config_entry, data=data)
        return self.async_create_entry(data=self._options)
