# Virtual Conditioner

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![Validate](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/validate.yml/badge.svg)](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/validate.yml)
[![Tests](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/tests.yml/badge.svg)](https://github.com/giannisigalotti/ha-virtual-conditioner/actions/workflows/tests.yml)

*[English](README.md)*

Integrazione per Home Assistant che trasforma un **condizionatore senza un controllo smart suo** in un vero termostato smart. Usa i codici a infrarossi del suo telecomando, per esempio con un Broadlink. È un'unica integrazione, configurata tutta da interfaccia. Comprende una procedura guidata per apprendere i codici IR e una card grafica già pronta.

## Perché

La maggior parte dei condizionatori di casa non ha Wi-Fi, app o API: l'unico modo per comandarli è il loro telecomando a infrarossi. Il loro termostato poi si basa su un sensore *dentro l'unità*, in alto sulla parete e nel flusso d'aria. Quel sensore misura l'aria attorno al condizionatore, non la temperatura dove stai tu. Così la stanza è spesso troppo fredda o troppo calda anche quando il condizionatore crede di essere alla temperatura giusta.

Virtual Conditioner segue un'altra strada. **Il termostato gira in Home Assistant, non nel firmware del condizionatore:**

- **Qualunque termometro, dove vuoi nella stanza**: vicino al divano, sulla scrivania, lontano dal condizionatore. La temperatura regolata è quella che senti davvero.
- **Al condizionatore arrivano solo pochi codici IR** (freddo, caldo, rapido, spegnimento), registrati una volta dal suo telecomando originale. Niente modifiche all'hardware, niente cloud, niente elettronica aggiuntiva dentro l'unità.
- **Conferma facoltativa** da un economico sensore di contatto sull'aletta, o da una presa con misura dei consumi. Dice al termostato se il condizionatore ha obbedito davvero, e chiude il cerchio che con i soli infrarossi resterebbe aperto.

Il risultato si comporta come un condizionatore smart nativo: un'entità `climate`, preset, automazioni, assistenti vocali e dashboard, tutto con l'hardware che hai già.

## Cosa fa

- **Una sola entità `climate`** con modalità Spento / Freddo / Caldo / Auto (caldo+freddo con intervallo).
- **Due livelli di potenza** per modalità (*normale* e *rapido*): con la ventola su *Auto* usa il codice rapido quando la stanza è lontana dalla temperatura desiderata, e passa al normale quando si avvicina.
- **Conferma dal sensore di funzionamento** (facoltativo), ad esempio un contatto sull'aletta: dopo ogni comando aspetta la conferma e, se non arriva, **reinvia il codice**. Se il condizionatore continua a non rispondere segnala un **problema** (`binary_sensor.<nome>_problema`).
- **Segue il telecomando originale**: se il condizionatore viene spento (o acceso) a mano, il termostato si adegua invece di contrastarlo.
- **Finestre e porte**: se una finestra resta aperta per più di N secondi il condizionatore va in pausa e riparte quando si richiude.
- **Protezione del compressore**: tempo minimo acceso/spento configurabile.
- **Massima potenza**: profilo per i condizionatori con il tasto *Powerful / Turbo / Jet*. Quella modalità di solito si stacca da sola dopo qualche minuto, quindi il comando viene **reinviato periodicamente** (di default ogni 30 minuti). Di default la massima potenza finisce quando la stanza arriva alla temperatura desiderata.
- **Preset** Casa / Fuori / Notte e temperature desiderate ricordate separatamente per caldo e freddo.
- **Card grafica** `custom:virtual-conditioner-card`: è il quadrante del termostato di Home Assistant, con in più una riga di stato per aletta, potenza, massima potenza, finestre aperte e problemi. Una vista compatta, costruita sulla card tile di Home Assistant, sta negli spazi piccoli e apre la card completa in una finestra. Si registra automaticamente in tutte le dashboard e ha un editor visuale. Non serve aggiungere risorse a mano.

## Requisiti

- Home Assistant 2025.2 o successivo (testato su 2026.10).
- Un'entità `remote` che supporti `remote.send_command`. Per l'apprendimento guidato deve supportare anche `remote.learn_command`: Broadlink va benissimo.
- Un sensore di temperatura della stanza. Facoltativi: sensore di umidità, sensore di funzionamento (aletta), sensori finestra.

## Installazione

Il modo più rapido, con qualsiasi versione, è questo pulsante: apre il
repository nel tuo Home Assistant e propone di aggiungerlo.

[![Apri il repository nel Marketplace del tuo Home Assistant.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=giannisigalotti&repository=ha-virtual-conditioner&category=integration)

### Marketplace (Home Assistant 2026.11 o successivo)

Dalla 2026.11 HACS è integrato in Home Assistant con il nome di **Marketplace**.

1. *Impostazioni → Marketplace*. Alla prima apertura leggi e accetta l'avviso.
2. *Aggiungi dal collegamento*, *Collegamento GitHub*
   `https://github.com/giannisigalotti/ha-virtual-conditioner`, poi *Aggiungi*. Se te lo chiede,
   come *Tipo* scegli *Integrazione*. Per aggiungere un repository serve un
   collegamento a GitHub: il Marketplace lo chiede la prima volta.
3. Apri **Virtual Conditioner**, scegli *Installa* e **riavvia Home Assistant**.

### HACS (Home Assistant 2026.10 e precedenti)

1. HACS → menu ⋮ → **Repository personalizzati** → aggiungi l'URL di questo repository, categoria **Integrazione**.
2. Cerca **Virtual Conditioner**, installalo e **riavvia Home Assistant**.

### Manuale

Copia la cartella `custom_components/virtual_conditioner` dentro `config/custom_components/` e riavvia Home Assistant.

## Configurazione

**Impostazioni → Dispositivi e servizi → Aggiungi integrazione → Virtual Conditioner.**

1. **Dispositivi**: nome, telecomando IR, sensore di temperatura, eventuali sensori di umidità, di funzionamento e delle finestre, e le modalità supportate.
2. **Codici IR**, in due modi:
   - **Apprendimento guidato**: per ogni comando ti spiega come preparare il telecomando originale, mette il Broadlink in ascolto (30 secondi) e ti permette di **provare subito il codice sul condizionatore** prima di passare al successivo: il telecomando non dice se un codice è arrivato, quindi è la prova a confermarlo. I comandi "rapido" sono facoltativi e si possono saltare.
   - **Codici già appresi**: scrivi il nome di ogni comando già salvato sul telecomando come `device/comando` (es. `CondizionatoreSu/Normale`, `CondizionatoreSuCaldo/Rapido`, `CondizionatoreSu/Spegni`). I comandi già usati da altre voci sullo stesso telecomando compaiono in un elenco. Per trovare i nomi salvati apri il file dei codici del telecomando (Broadlink: `.storage/broadlink_remote_*_codes`): le chiavi di primo livello sono i device, quelle al loro interno i comandi. Un nome sbagliato emerge quando provi il comando.

I comandi necessari sono:

| Funzione | Quando viene usato |
|---|---|
| Freddo – normale | raffreddamento vicino alla temperatura desiderata |
| Freddo – rapido *(facoltativo)* | stanza molto più calda del desiderato |
| Caldo – normale | riscaldamento vicino alla temperatura desiderata |
| Caldo – rapido *(facoltativo)* | stanza molto più fredda del desiderato |
| Massima potenza – Powerful/Turbo *(facoltativo)* | profilo **Massima potenza**; inviato dopo il codice della modalità |
| Spegnimento | spegnere il condizionatore |

> **Perché pochi codici bastano:** i telecomandi dei condizionatori inviano ogni volta lo *stato completo* (modalità, temperatura, ventola). Un codice "Freddo 24°C ventola auto" riporta sempre il condizionatore esattamente in quello stato.

Dopo l'installazione, **Configura** sull'integrazione permette di cambiare le impostazioni del termostato, i sensori e le modalità, e di riapprendere o cambiare i codici IR.

### Impostazioni del termostato

| Opzione | Default | Significato |
|---|---|---|
| Soglia sotto / sopra la temperatura desiderata | 0,3 °C | quando il condizionatore si ferma e riparte attorno alla temperatura desiderata. Esempio: 24 °C in freddo → si ferma a 23,7 °C, riparte a 24,3 °C |
| Tempo minimo acceso/spento | 5 min | protegge il compressore |
| Passa a Rapido oltre | 1,5 °C | con potenza Auto, usa il codice rapido quando la stanza è più lontana di così dalla temperatura desiderata |
| Torna a Normale entro | 1,0 °C | con potenza Auto, torna al codice normale quando la stanza si avvicina più di così |
| Tempo per il movimento dell'aletta | 90 s | dopo ogni comando, quanto aspettare che l'aletta si apra o si chiuda prima di reinviare il codice. Le alette lente possono metterci parecchi secondi: meglio abbondare |
| Tentativi di reinvio | 2 | reinvii prima di segnalare un problema |
| Accetta i cambi manuali dopo | 60 s | un cambio dell'aletta non richiesto (telecomando originale, sbrinamento…) conta solo se dura almeno così |
| Ritardo finestra aperta | 30 s | evita pause per aperture brevi |
| Fuori casa / Notte | 28/16 °C, 26/18 °C | temperature dei preset (freddo/caldo) |
| Segui il telecomando originale | sì | si adegua agli spegnimenti/accensioni manuali |
| Massima potenza – reinvia ogni | 30 min | ogni quanto rimandare il comando Powerful (0 = una volta). Se sul tuo condizionatore il tasto accende e spegne, usa un tempo più lungo della durata del suo Powerful |
| Massima potenza – fermati alla temperatura desiderata | sì | la massima potenza finisce quando la stanza arriva alla temperatura desiderata |

## La card

Viene caricata automaticamente: aggiungi una scheda e cerca **Virtual Conditioner**, oppure in YAML:

```yaml
type: custom:virtual-conditioner-card
entity: climate.soggiorno
name: Soggiorno       # facoltativo
show_modes: true      # facoltativo
show_power: true      # facoltativo
show_presets: true    # facoltativo
```

La card è costruita attorno al quadrante del termostato di Home Assistant, quindi ha l'aspetto e il comportamento dei controlli nativi. Sotto il quadrante mostra le modalità, la potenza (Auto / Normale / Rapido) e i profili, compreso il razzo della massima potenza. Una riga di stato aggiunge poi:
- lo stato dell'aletta;
- il livello di potenza in uso;
- per la massima potenza, l'ora del prossimo reinvio;
- gli avvisi per una finestra aperta o un condizionatore che non risponde, con il pulsante **Reinvia**.

### Vista compatta

Attiva **Vista compatta (senza quadrante)** nell'editor, oppure `compact: true` in YAML, per una card piccola costruita sulla card tile di Home Assistant: icona, nome e una riga di stato come *Freddo · 26 °C · Rapido*. Toccandola si apre la card completa, quadrante compreso, nella finestra di Home Assistant (dal basso sul telefono).

```yaml
type: custom:virtual-conditioner-card
entity: climate.soggiorno
compact: true
icon: mdi:air-conditioner   # facoltativo
show_temperature: false     # facoltativo: pulsanti della temperatura
show_modes: true            # facoltativo: pulsanti delle modalità
show_power: false           # facoltativo: pulsanti della potenza
show_presets: false         # facoltativo: pulsanti dei profili
show_status: true           # facoltativo: potenza in uso nella riga di stato
layout: default             # facoltativo: default, horizontal o vertical
```

Con `layout: default` i controlli stanno sotto il nome; `vertical` mette anche l'icona sopra il nome. `horizontal` è la vista lunga: occupa tutta la larghezza e allinea nome e controlli su una sola riga, andando a capo dove non c'è spazio, come sul telefono.

La riga di stato dice anche quando il condizionatore è in pausa per una finestra aperta o ha un problema; la finestra di dettaglio mostra poi l'avviso e il pulsante **Reinvia**.

L'entità funziona anche con la card termostato standard e con la finestra di dettaglio.

La card viene registrata quando l'integrazione si carica: dopo l'installazione da HACS riavvia, aggiungi l'integrazione e ricarica la pagina.

## Servizi

| Servizio | Uso |
|---|---|
| `virtual_conditioner.resend_command` | reinvia il codice corrispondente allo stato attuale |
| `virtual_conditioner.set_actual_state` | comunica al termostato cosa sta facendo davvero il condizionatore, senza inviare nulla (utile senza sensore di funzionamento, dopo aver usato il telecomando originale) |

Attributi utili per le automazioni: `running`, `running_mode`, `power_level`, `feedback`, `window_open`, `problem`, `last_command`, `decision`.

## Migrare da un termostato fatto in YAML

Se oggi il condizionatore è gestito con `generic_thermostat` o `dual_smart_thermostat`, più switch template e uno script che invia i codici IR:

1. Installa l'integrazione e aggiungi un climatizzatore scegliendo **Usa i codici già appresi**: scrivi i nomi dei comandi già salvati sul Broadlink come `device/comando` (es. `Condizionatore/Normale`, `…/Rapido`, `…/Spegni`): i codici restano sul Broadlink e non vanno appresi di nuovo.
2. Se hai un sensore che dice se il condizionatore è acceso (contatto sull'aletta, presa con misura di consumo…), sceglilo come **sensore di funzionamento**.
3. Prova il nuovo termostato dalla card. Finché esistono entrambi, **non accendere i due termostati insieme** sullo stesso condizionatore.
4. Rimuovi il vecchio termostato, gli switch template, lo script e le automazioni collegate, poi riavvia.
5. Per mantenere lo stesso ID (es. `climate.condizionatore`), dopo aver rimosso il vecchio rinomina l'ID dell'entità nuova da *Impostazioni → Entità*; altrimenti aggiorna automazioni e dashboard.

## Sviluppo

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/python -m pytest
```

Istanza di sviluppo locale, con un finto Broadlink che apprende i codici e simula l'aletta:

```bash
.venv/bin/hass -c dev/config
```

Poi apri http://localhost:8124. I testi dell'interfaccia si generano con `python3 scripts/build_translations.py`.

## Altre integrazioni
Le altre integrazioni per Home Assistant dello stesso autore sono elencate nel [profilo GitHub](https://github.com/giannisigalotti).
