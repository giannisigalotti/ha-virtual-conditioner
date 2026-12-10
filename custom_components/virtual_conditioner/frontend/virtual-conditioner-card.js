/*
 * Virtual Conditioner card — bundled with the virtual_conditioner integration
 * and loaded automatically in every dashboard.
 *
 * It wraps Home Assistant's own thermostat card (the round dial, with modes,
 * power level and presets below it) and adds a status line with what only
 * this integration knows: flap feedback, power level, max power, window and
 * problems, with a Resend button.
 *
 *   type: custom:virtual-conditioner-card
 *   entity: climate.living_room
 *   name: Living room       # optional
 *   show_modes: true        # optional
 *   show_power: true        # optional (only if boost codes exist)
 *   show_presets: true      # optional
 */
const CARD_VERSION = "0.2.0";
const DOMAIN = "virtual_conditioner";

const I18N = {
  it: {
    pending: "In conferma…",
    normal: "Normale",
    boost: "Rapido",
    powerful: "Massima potenza",
    powerful_next: "reinvio alle {time}",
    flap_open: "Aletta aperta",
    flap_closed: "Aletta chiusa",
    window_open: "Finestra aperta: condizionatore in pausa",
    problem_no_feedback: "Il condizionatore non conferma i comandi",
    problem_send_failed: "Invio del comando IR non riuscito",
    problem_missing_command: "Manca un codice IR: riconfigura i codici",
    problem_no_temperature: "Sensore di temperatura non disponibile",
    problem: "Il condizionatore non risponde",
    resend: "Reinvia",
    not_found: "Entità non trovata",
    entity: "Climatizzatore",
    name: "Nome (facoltativo)",
    show_modes: "Mostra le modalità",
    show_power: "Mostra la potenza",
    show_presets: "Mostra i profili",
  },
  en: {
    pending: "Confirming…",
    normal: "Normal",
    boost: "Boost",
    powerful: "Max power",
    powerful_next: "resend at {time}",
    flap_open: "Flap open",
    flap_closed: "Flap closed",
    window_open: "Window open: air conditioner paused",
    problem_no_feedback: "The unit does not confirm the commands",
    problem_send_failed: "Sending the IR command failed",
    problem_missing_command: "An IR code is missing: reconfigure the codes",
    problem_no_temperature: "Temperature sensor unavailable",
    problem: "The air conditioner does not respond",
    resend: "Resend",
    not_found: "Entity not found",
    entity: "Air conditioner",
    name: "Name (optional)",
    show_modes: "Show modes",
    show_power: "Show power level",
    show_presets: "Show presets",
  },
};

const lang = (hass) => ((hass && hass.locale && hass.locale.language) || (hass && hass.language) || "en").slice(0, 2);
const tr = (hass, key, vars = {}) => {
  const s = (I18N[lang(hass)] || I18N.en)[key] ?? I18N.en[key] ?? key;
  return s.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? "");
};

const FAN_MODE = 8; // ClimateEntityFeature.FAN_MODE
const PRESET_MODE = 16; // ClimateEntityFeature.PRESET_MODE

class VirtualConditionerCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("virtual-conditioner-card-editor");
  }

  static getStubConfig(hass) {
    const entity = Object.keys(hass.entities || {}).find(
      (id) => id.startsWith("climate.") && hass.entities[id].platform === DOMAIN
    );
    return { entity: entity || "" };
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error("entity is required");
    this._config = { show_modes: true, show_power: true, show_presets: true, ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 7;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  _innerConfig(stateObj) {
    const c = this._config;
    const attrs = stateObj.attributes;
    const features = [];
    if (c.show_modes) {
      features.push({ type: "climate-hvac-modes", hvac_modes: attrs.hvac_modes || [] });
    }
    if (c.show_power && attrs.supported_features & FAN_MODE && attrs.fan_modes) {
      features.push({ type: "climate-fan-modes", style: "icons", fan_modes: attrs.fan_modes });
    }
    if (c.show_presets && attrs.supported_features & PRESET_MODE && attrs.preset_modes) {
      features.push({ type: "climate-preset-modes", style: "icons", preset_modes: attrs.preset_modes });
    }
    const inner = { type: "thermostat", entity: c.entity, features };
    if (c.name) inner.name = c.name;
    return inner;
  }

  async _buildInner(stateObj) {
    const config = this._innerConfig(stateObj);
    const key = JSON.stringify(config);
    if (this._innerKey === key) return;
    this._innerKey = key;
    const helpers = await window.loadCardHelpers();
    if (this._innerKey !== key) return; // superseded meanwhile
    const el = helpers.createCardElement(config);
    el.hass = this._hass;
    this._inner = el;
    this.shadowRoot.getElementById("dial").replaceChildren(el);
  }

  _render() {
    if (!this._config || !this._hass) return;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.innerHTML = `
        <style>
          ha-card { overflow: hidden; height: 100%; display: flex; flex-direction: column; }
          #dial { flex: 1; }
          /* The native card sits inside ours: drop its own frame. */
          #dial > * {
            --ha-card-background: transparent;
            --ha-card-box-shadow: none;
            --ha-card-border-width: 0;
            --ha-card-border-radius: 0;
          }
          .status { display: flex; flex-wrap: wrap; gap: 6px; justify-content: center;
                    padding: 0 12px 12px; }
          .status:empty { display: none; }
          .chip { display: inline-flex; align-items: center; gap: 4px; font-size: 12px;
                  padding: 3px 10px; border-radius: 999px; line-height: 18px;
                  color: var(--secondary-text-color);
                  background: rgba(var(--rgb-primary-text-color, 0,0,0), 0.06); }
          .chip ha-icon { --mdc-icon-size: 16px; }
          .chip.cool { color: var(--state-climate-cool-color, #2196f3); }
          .chip.heat { color: var(--state-climate-heat-color, #ff8100); }
          .chip.powerful { color: var(--error-color, #db4437); }
          .alert { display: flex; align-items: center; gap: 8px; margin: 0 12px 12px;
                   padding: 8px 12px; border-radius: 12px; font-size: 13px;
                   color: var(--primary-text-color); }
          .alert.warn { background: rgba(var(--rgb-warning-color, 255,166,0), 0.15); }
          .alert.error { background: rgba(var(--rgb-error-color, 219,68,55), 0.15); }
          .alert span { flex: 1; }
          .alert button { border: 0; border-radius: 999px; padding: 4px 12px; cursor: pointer;
                          font: inherit; font-weight: 500; color: var(--text-primary-color, #fff);
                          background: var(--primary-color); }
          .missing { padding: 16px; color: var(--error-color); }
        </style>
        <ha-card>
          <div id="dial"></div>
          <div id="alerts"></div>
          <div class="status" id="status"></div>
        </ha-card>`;
    }
    const stateObj = this._hass.states[this._config.entity];
    if (!stateObj) {
      this._inner = undefined;
      this._innerKey = undefined;
      this.shadowRoot.getElementById("dial").innerHTML =
        `<div class="missing">${tr(this._hass, "not_found")}: ${this._config.entity}</div>`;
      this.shadowRoot.getElementById("status").innerHTML = "";
      this.shadowRoot.getElementById("alerts").innerHTML = "";
      return;
    }
    if (this._inner) this._inner.hass = this._hass;
    this._buildInner(stateObj);
    this._renderStatus(stateObj);
  }

  _renderStatus(stateObj) {
    const hass = this._hass;
    const a = stateObj.attributes;
    const t = (k, v) => tr(hass, k, v);
    const tone = a.running_mode === "heat" ? "heat" : "cool";
    const chips = [];

    if (a.has_feedback_sensor && a.feedback) {
      const open = a.feedback === "on";
      chips.push(
        `<span class="chip ${open ? tone : ""}">` +
          `<ha-icon icon="${open ? "mdi:air-conditioner" : "mdi:power-sleep"}"></ha-icon>` +
          `${t(open ? "flap_open" : "flap_closed")}</span>`
      );
    }
    if (a.feedback_pending) {
      chips.push(`<span class="chip"><ha-icon icon="mdi:timer-sand"></ha-icon>${t("pending")}</span>`);
    }
    if (a.powerful && a.running) {
      let text = t("powerful");
      if (a.powerful_sent_at && a.powerful_interval) {
        const next = new Date(new Date(a.powerful_sent_at).getTime() + a.powerful_interval * 60000);
        const time = next.toLocaleTimeString(lang(hass), { hour: "2-digit", minute: "2-digit" });
        text += ` · ${t("powerful_next", { time })}`;
      }
      chips.push(`<span class="chip powerful"><ha-icon icon="mdi:rocket-launch"></ha-icon>${text}</span>`);
    } else if (a.running && a.power_level) {
      const boost = a.power_level === "boost";
      chips.push(
        `<span class="chip ${tone}">` +
          `<ha-icon icon="${boost ? "mdi:fan-speed-3" : "mdi:fan-speed-1"}"></ha-icon>` +
          `${t(boost ? "boost" : "normal")}</span>`
      );
    }
    this.shadowRoot.getElementById("status").innerHTML = chips.join("");

    const alerts = [];
    if (a.window_open) {
      alerts.push(
        `<div class="alert warn"><ha-icon icon="mdi:window-open-variant"></ha-icon><span>${t("window_open")}</span></div>`
      );
    }
    if (a.problem) {
      const key = `problem_${a.problem}`;
      const msg = I18N.en[key] ? t(key) : t("problem");
      alerts.push(
        `<div class="alert error"><ha-icon icon="mdi:alert-circle"></ha-icon><span>${msg}</span>` +
          `<button id="resend">${t("resend")}</button></div>`
      );
    }
    const box = this.shadowRoot.getElementById("alerts");
    box.innerHTML = alerts.join("");
    const btn = box.querySelector("#resend");
    if (btn) {
      btn.addEventListener("click", () =>
        hass.callService(DOMAIN, "resend_command", { entity_id: this._config.entity })
      );
    }
  }
}

class VirtualConditionerCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => tr(this._hass, s.name);
      this._form.addEventListener("value-changed", (ev) => {
        const config = { ...this._config, ...ev.detail.value };
        if (!config.name) delete config.name;
        for (const k of ["show_modes", "show_power", "show_presets"]) {
          if (config[k] === true) delete config[k];
        }
        this._config = config;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = { show_modes: true, show_power: true, show_presets: true, ...this._config };
    this._form.schema = [
      { name: "entity", required: true, selector: { entity: { domain: "climate", integration: DOMAIN } } },
      { name: "name", selector: { text: {} } },
      {
        type: "grid",
        name: "",
        schema: [
          { name: "show_modes", selector: { boolean: {} } },
          { name: "show_power", selector: { boolean: {} } },
          { name: "show_presets", selector: { boolean: {} } },
        ],
      },
    ];
  }
}

function register() {
  // Always look the registry up at call time: the frontend may have replaced it.
  const registry = window.customElements;
  if (registry.get("virtual-conditioner-card")) return;
  registry.define("virtual-conditioner-card", VirtualConditionerCard);
  registry.define("virtual-conditioner-card-editor", VirtualConditionerCardEditor);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === "virtual-conditioner-card")) {
    window.customCards.push({
      type: "virtual-conditioner-card",
      name: "Virtual Conditioner",
      description: "Thermostat for IR air conditioners (virtual_conditioner integration)",
      preview: true,
      documentationURL: "https://github.com/giannisigalotti/ha-virtual-conditioner",
    });
  }
  console.info(`%c VIRTUAL-CONDITIONER-CARD %c ${CARD_VERSION} `, "color:#fff;background:#2196f3", "color:#2196f3");
}

// The integration loads this file as an "extra module", which can run before
// the Home Assistant app has installed its scoped custom-element registry.
// Elements defined before that end up in a registry the dashboards do not
// look at, so wait until the app itself is defined.
(function waitForApp(attempt = 0) {
  if (window.customElements.get("home-assistant") || attempt > 600) {
    register();
  } else {
    setTimeout(() => waitForApp(attempt + 1), 50);
  }
})();
