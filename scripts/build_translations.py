"""Generate strings.json and translations/*.json from one source.

The IR-code steps are shared between the config flow and the options flow, so
they are written once here. Run: python3 scripts/build_translations.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "virtual_conditioner"

T = {
    "en": {
        "sensors": {
            "name": "Name",
            "remote": "IR remote (e.g. Broadlink)",
            "temperature_sensor": "Room temperature sensor",
            "humidity_sensor": "Room humidity sensor (optional)",
            "feedback_sensor": "Unit running sensor (optional)",
            "window_sensors": "Window / door sensors (optional)",
            "hvac_modes": "Supported modes",
        },
        "sensors_desc": {
            "remote": "The remote entity that sends (and learns) the infrared codes.",
            "feedback_sensor": "A sensor that is ON while the unit is really running, e.g. a contact sensor on the air flap. Used to confirm each command and resend it if needed.",
            "window_sensors": "While any of these is open, the air conditioner is switched off.",
        },
        "user_title": "New virtual air conditioner",
        "user_desc": "Choose the devices that make up your air conditioner. Next, you will set up the infrared codes.",
        "codes_title": "Infrared codes",
        "codes_desc": "The thermostat needs a few infrared codes from your original remote (one per mode and power level, plus power off). How do you want to provide them?",
        "codes_learn": "Learn them now, step by step (guided)",
        "codes_existing": "Use codes already learned on the remote",
        "existing_title": "Choose the learned codes",
        "existing_desc": "Found **{found}** commands on `{remote}`. Pick a command for each function, or type one as `device/command`. Suggestions are pre-filled when the names look right: check them.",
        "slots": {
            "cool_normal": "Cool – normal",
            "cool_boost": "Cool – boost (optional)",
            "heat_normal": "Heat – normal",
            "heat_boost": "Heat – boost (optional)",
            "powerful": "Max power – Powerful/Turbo (optional)",
            "off": "Power off",
        },
        "learn_title": "Guided learning",
        "learn_desc": "The codes will be stored on `{remote}` under this device name. Keep the original remote at hand and stand close to the IR blaster.",
        "ir_device": "Device name on the remote",
        "prepare_title": "Learn an infrared code",
        "prepare_desc": "**Command {step} of {total}: {slot}**\n\n{instructions}\n\nWhen ready, choose **Start learning**: you will have 30 seconds to point the original remote at the IR blaster (5–10 cm) and press the button.",
        "learn_start": "Start learning",
        "learn_skip": "Skip this command",
        "learning_title": "Learning in progress",
        "learning": "**{slot}**\n\nPoint the original remote at the IR blaster and press the button now (30 seconds)...\n\n{instructions}",
        "failed_title": "No code received",
        "failed_desc": "Nothing was received for **{slot}**. Move the remote closer to the IR blaster, check that the remote has batteries and try again.",
        "retry": "Try again",
        "ok_title": "Code learned",
        "ok_desc": "**{slot}**\n\n{status}\n\nStored as `{device}/{command}`. You can send it now to check that the air conditioner reacts as expected.",
        "learn_test": "Test it on the air conditioner",
        "learn_next": "It works, continue",
        "relearn": "Learn it again",
        "tested_title": "Did it work?",
        "tested_desc": "The code for **{slot}** was sent. Did the air conditioner react as expected (beep, mode, temperature)?",
        "test_failed_title": "Sending failed",
        "test_failed_desc": "The command could not be sent: {error}",
        "learn_next_anyway": "Continue anyway",
        "send_again": "Send again",
        "errors": {
            "no_modes": "Select at least one mode.",
            "entity_not_found": "Entity not found.",
            "required": "This command is required.",
            "invalid_command": "Use the format device/command.",
            "unknown_command": "This command is not stored on the remote.",
        },
        "modes": {"cool": "Cool", "heat": "Heat"},
        "options_title": "Virtual air conditioner",
        "options_menu": {
            "settings": "Thermostat settings",
            "sensors": "Remote, sensors and modes",
            "codes": "Infrared codes (learn again / change)",
        },
        "settings_title": "Thermostat settings",
        "settings": {
            "min_temp": "Minimum target",
            "max_temp": "Maximum target",
            "target_temp_step": "Target step",
            "cold_tolerance": "Cold tolerance",
            "hot_tolerance": "Hot tolerance",
            "min_cycle_minutes": "Minimum on/off time",
            "boost_delta": "Boost when farther than",
            "feedback_timeout": "Wait for confirmation",
            "feedback_retries": "Resend attempts",
            "window_delay": "Window open delay",
            "away_cool": "Away – cool target",
            "away_heat": "Away – heat target",
            "sleep_cool": "Sleep – cool target",
            "sleep_heat": "Sleep – heat target",
            "follow_remote": "Follow the original remote",
            "powerful_interval": "Max power – resend every",
            "powerful_until_target": "Max power – stop at the target",
        },
        "settings_desc": {
            "cold_tolerance": "Cooling stops this much below the target; heating starts this much below it.",
            "hot_tolerance": "Cooling starts this much above the target; heating stops this much above it.",
            "min_cycle_minutes": "Protects the compressor from switching on and off too often.",
            "boost_delta": "With fan mode Auto, the boost code is used while the room is this far from the target.",
            "feedback_timeout": "How long the running sensor has to confirm a command before it is resent.",
            "follow_remote": "If the running sensor sees the unit switched off (or on) with the original remote, set the thermostat accordingly instead of fighting it.",
            "powerful_interval": "Many units leave their Powerful/Turbo mode after some minutes. While the Max power preset is on, the command is sent again this often (0 = only once). On units where the button toggles, use a value longer than the unit's own Powerful duration.",
            "powerful_until_target": "When the room reaches the target, Max power ends and normal regulation resumes. If off, Max power keeps the unit running until you change preset.",
        },
        "entity": {
            "climate_fan": {"auto": "Auto", "normal": "Normal", "boost": "Boost"},
            "climate_preset": {"boost": "Max power"},
            "problem": "Problem",
        },
        "services": {
            "resend_command": [
                "Resend IR command",
                "Sends again the infrared command matching the current state.",
            ],
            "set_actual_state": [
                "Set actual state",
                "Tells the thermostat what the unit is really doing, without sending anything. Useful after using the original remote when there is no running sensor.",
            ],
            "running": ["Running", "Whether the unit is running."],
            "mode": ["Mode", "Mode the unit is running in."],
        },
        "abort": {},
    },
    "it": {
        "sensors": {
            "name": "Nome",
            "remote": "Telecomando IR (es. Broadlink)",
            "temperature_sensor": "Sensore temperatura della stanza",
            "humidity_sensor": "Sensore umidità della stanza (facoltativo)",
            "feedback_sensor": "Sensore di funzionamento (facoltativo)",
            "window_sensors": "Sensori finestre / porte (facoltativi)",
            "hvac_modes": "Modalità supportate",
        },
        "sensors_desc": {
            "remote": "L'entità remote che invia (e apprende) i codici a infrarossi.",
            "feedback_sensor": "Un sensore che è ON mentre il condizionatore sta davvero funzionando, ad esempio un contatto sull'aletta. Serve a confermare ogni comando e a reinviarlo se non ha funzionato.",
            "window_sensors": "Finché uno di questi è aperto il condizionatore viene spento.",
        },
        "user_title": "Nuovo climatizzatore virtuale",
        "user_desc": "Scegli i dispositivi che compongono il tuo climatizzatore. Nel passo successivo configurerai i codici a infrarossi.",
        "codes_title": "Codici a infrarossi",
        "codes_desc": "Il termostato ha bisogno di alcuni codici IR del telecomando originale (uno per modalità e livello di potenza, più lo spegnimento). Come vuoi fornirli?",
        "codes_learn": "Apprendili adesso, passo passo (guidato)",
        "codes_existing": "Usa i codici già appresi sul telecomando",
        "existing_title": "Scegli i codici già appresi",
        "existing_desc": "Trovati **{found}** comandi su `{remote}`. Scegli un comando per ogni funzione, oppure scrivilo come `device/comando`. Dove i nomi lo suggeriscono i campi sono già compilati: controllali.",
        "slots": {
            "cool_normal": "Freddo – normale",
            "cool_boost": "Freddo – rapido (facoltativo)",
            "heat_normal": "Caldo – normale",
            "heat_boost": "Caldo – rapido (facoltativo)",
            "powerful": "Massima potenza – Powerful/Turbo (facoltativo)",
            "off": "Spegnimento",
        },
        "learn_title": "Apprendimento guidato",
        "learn_desc": "I codici verranno salvati su `{remote}` con questo nome di device. Tieni a portata di mano il telecomando originale e mettiti vicino al trasmettitore IR.",
        "ir_device": "Nome del device sul telecomando",
        "prepare_title": "Apprendi un codice IR",
        "prepare_desc": "**Comando {step} di {total}: {slot}**\n\n{instructions}\n\nQuando sei pronto scegli **Avvia apprendimento**: avrai 30 secondi per puntare il telecomando originale verso il trasmettitore IR (a 5-10 cm) e premere il tasto.",
        "learn_start": "Avvia apprendimento",
        "learn_skip": "Salta questo comando",
        "learning_title": "Apprendimento in corso",
        "learning": "**{slot}**\n\nPunta il telecomando originale verso il trasmettitore IR e premi il tasto adesso (30 secondi)...\n\n{instructions}",
        "failed_title": "Nessun codice ricevuto",
        "failed_desc": "Non è arrivato nessun codice per **{slot}**. Avvicina il telecomando al trasmettitore IR, controlla le pile e riprova.",
        "retry": "Riprova",
        "ok_title": "Codice appreso",
        "ok_desc": "**{slot}**\n\n{status}\n\nSalvato come `{device}/{command}`. Puoi inviarlo subito per controllare che il condizionatore risponda come previsto.",
        "learn_test": "Provalo sul condizionatore",
        "learn_next": "Funziona, avanti",
        "relearn": "Apprendilo di nuovo",
        "tested_title": "Ha funzionato?",
        "tested_desc": "Il codice **{slot}** è stato inviato. Il condizionatore ha risposto come previsto (bip, modalità, temperatura)?",
        "test_failed_title": "Invio non riuscito",
        "test_failed_desc": "Non è stato possibile inviare il comando: {error}",
        "learn_next_anyway": "Prosegui comunque",
        "send_again": "Invia di nuovo",
        "errors": {
            "no_modes": "Seleziona almeno una modalità.",
            "entity_not_found": "Entità non trovata.",
            "required": "Questo comando è obbligatorio.",
            "invalid_command": "Usa il formato device/comando.",
            "unknown_command": "Questo comando non è salvato sul telecomando.",
        },
        "modes": {"cool": "Freddo", "heat": "Caldo"},
        "options_title": "Climatizzatore virtuale",
        "options_menu": {
            "settings": "Impostazioni del termostato",
            "sensors": "Telecomando, sensori e modalità",
            "codes": "Codici IR (riapprendi / modifica)",
        },
        "settings_title": "Impostazioni del termostato",
        "settings": {
            "min_temp": "Temperatura minima impostabile",
            "max_temp": "Temperatura massima impostabile",
            "target_temp_step": "Passo della temperatura",
            "cold_tolerance": "Tolleranza fredda",
            "hot_tolerance": "Tolleranza calda",
            "min_cycle_minutes": "Tempo minimo acceso/spento",
            "boost_delta": "Rapido se la differenza supera",
            "feedback_timeout": "Attesa conferma",
            "feedback_retries": "Tentativi di reinvio",
            "window_delay": "Ritardo finestra aperta",
            "away_cool": "Fuori casa – freddo",
            "away_heat": "Fuori casa – caldo",
            "sleep_cool": "Notte – freddo",
            "sleep_heat": "Notte – caldo",
            "follow_remote": "Segui il telecomando originale",
            "powerful_interval": "Massima potenza – reinvia ogni",
            "powerful_until_target": "Massima potenza – fermati alla temperatura desiderata",
        },
        "settings_desc": {
            "cold_tolerance": "Il raffreddamento si ferma a questa distanza sotto la temperatura desiderata; il riscaldamento parte a questa distanza sotto.",
            "hot_tolerance": "Il raffreddamento parte a questa distanza sopra la temperatura desiderata; il riscaldamento si ferma a questa distanza sopra.",
            "min_cycle_minutes": "Evita che il compressore si accenda e si spenga troppo spesso.",
            "boost_delta": "Con ventola Auto, il codice rapido viene usato finché la stanza è più lontana di così dalla temperatura desiderata.",
            "feedback_timeout": "Quanto tempo ha il sensore di funzionamento per confermare un comando prima che venga reinviato.",
            "follow_remote": "Se il sensore di funzionamento vede il condizionatore spento (o acceso) con il telecomando originale, il termostato si adegua invece di contrastarlo.",
            "powerful_interval": "Molti condizionatori escono dalla modalità Powerful/Turbo dopo qualche minuto. Finché il profilo Massima potenza è attivo, il comando viene rimandato con questa frequenza (0 = una sola volta). Se sul tuo condizionatore il tasto accende e spegne, usa un tempo più lungo della durata del suo Powerful.",
            "powerful_until_target": "Quando la stanza arriva alla temperatura desiderata, la massima potenza finisce e il termostato riprende a regolare normalmente. Se disattivato, resta a palla finché non cambi profilo.",
        },
        "entity": {
            "climate_fan": {"auto": "Auto", "normal": "Normale", "boost": "Rapido"},
            "climate_preset": {"boost": "Massima potenza"},
            "problem": "Problema",
        },
        "services": {
            "resend_command": [
                "Reinvia comando IR",
                "Invia di nuovo il comando a infrarossi corrispondente allo stato attuale.",
            ],
            "set_actual_state": [
                "Imposta stato reale",
                "Comunica al termostato cosa sta facendo davvero il condizionatore, senza inviare nulla. Utile dopo aver usato il telecomando originale se non c'è un sensore di funzionamento.",
            ],
            "running": ["In funzione", "Se il condizionatore è in funzione."],
            "mode": ["Modalità", "Modalità in cui sta funzionando."],
        },
        "abort": {},
    },
}


def codes_steps(t: dict) -> dict:
    """Return the IR code steps, shared by config and options flows."""
    learn_menu_retry = {"learn_start": t["retry"], "learn_skip": t["learn_skip"]}
    after = {
        "learn_next": t["learn_next"],
        "learn_test": t["send_again"],
        "learn_start": t["relearn"],
    }
    return {
        "codes": {
            "title": t["codes_title"],
            "description": t["codes_desc"],
            "menu_options": {
                "codes_learn": t["codes_learn"],
                "codes_existing": t["codes_existing"],
            },
        },
        "codes_existing": {
            "title": t["existing_title"],
            "description": t["existing_desc"],
            "data": t["slots"],
        },
        "codes_learn": {
            "title": t["learn_title"],
            "description": t["learn_desc"],
            "data": {"ir_device": t["ir_device"]},
        },
        "learn_prepare": {
            "title": t["prepare_title"],
            "description": t["prepare_desc"],
            "menu_options": {
                "learn_start": t["learn_start"],
                "learn_skip": t["learn_skip"],
            },
        },
        "learn_start": {"title": t["learning_title"]},
        "learn_failed": {
            "title": t["failed_title"],
            "description": t["failed_desc"],
            "menu_options": learn_menu_retry,
        },
        "learn_ok": {
            "title": t["ok_title"],
            "description": t["ok_desc"],
            "menu_options": {
                "learn_test": t["learn_test"],
                "learn_next": t["learn_next"],
                "learn_start": t["relearn"],
            },
        },
        "learn_tested": {
            "title": t["tested_title"],
            "description": t["tested_desc"],
            "menu_options": after,
        },
        "learn_test_failed": {
            "title": t["test_failed_title"],
            "description": t["test_failed_desc"],
            "menu_options": {**after, "learn_next": t["learn_next_anyway"]},
        },
    }


def build(t: dict) -> dict:
    """Build one translation file."""
    sensors_no_name = {k: v for k, v in t["sensors"].items() if k != "name"}
    return {
        "config": {
            "step": {
                "user": {
                    "title": t["user_title"],
                    "description": t["user_desc"],
                    "data": t["sensors"],
                    "data_description": t["sensors_desc"],
                },
                **codes_steps(t),
            },
            "progress": {"learning": t["learning"]},
            "error": t["errors"],
            "abort": t["abort"],
        },
        "options": {
            "step": {
                "init": {
                    "title": t["options_title"],
                    "menu_options": t["options_menu"],
                },
                "settings": {
                    "title": t["settings_title"],
                    "data": t["settings"],
                    "data_description": t["settings_desc"],
                },
                "sensors": {
                    "title": t["options_menu"]["sensors"],
                    "data": sensors_no_name,
                    "data_description": t["sensors_desc"],
                },
                **codes_steps(t),
            },
            "progress": {"learning": t["learning"]},
            "error": t["errors"],
        },
        "selector": {"hvac_modes": {"options": t["modes"]}},
        "entity": {
            "climate": {
                "virtual_conditioner": {
                    "state_attributes": {
                        "fan_mode": {"state": t["entity"]["climate_fan"]},
                        "preset_mode": {"state": t["entity"]["climate_preset"]},
                    }
                }
            },
            "binary_sensor": {"problem": {"name": t["entity"]["problem"]}},
        },
        "services": {
            "resend_command": {
                "name": t["services"]["resend_command"][0],
                "description": t["services"]["resend_command"][1],
            },
            "set_actual_state": {
                "name": t["services"]["set_actual_state"][0],
                "description": t["services"]["set_actual_state"][1],
                "fields": {
                    "running": {
                        "name": t["services"]["running"][0],
                        "description": t["services"]["running"][1],
                    },
                    "mode": {
                        "name": t["services"]["mode"][0],
                        "description": t["services"]["mode"][1],
                    },
                },
            },
        },
    }


def main() -> None:
    """Write the files."""
    (ROOT / "translations").mkdir(exist_ok=True)
    for lang, t in T.items():
        content = json.dumps(build(t), ensure_ascii=False, indent=2) + "\n"
        (ROOT / "translations" / f"{lang}.json").write_text(content, encoding="utf-8")
        if lang == "en":
            (ROOT / "strings.json").write_text(content, encoding="utf-8")
    print("translations written")


if __name__ == "__main__":
    main()
