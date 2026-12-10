/*
 * Virtual Conditioner card — bundled with the virtual_conditioner integration
 * and loaded automatically in every dashboard.
 *
 *   type: custom:virtual-conditioner-card
 *   entity: climate.soggiorno
 *   name: Soggiorno        # optional
 */
const CARD_VERSION = "0.1.0";
const DOMAIN = "virtual_conditioner";

const I18N = {
  it: {
    room: "Stanza",
    off: "Spento",
    cool: "Freddo",
    heat: "Caldo",
    heat_cool: "Auto",
    cooling: "Raffredda",
    heating: "Riscalda",
    idle: "In attesa",
    fan: "Ventila",
    pending: "In conferma…",
    power: "Potenza",
    auto: "Auto",
    normal: "Normale",
    boost: "Rapido",
    preset: "Profilo",
    none: "Casa",
    away: "Fuori",
    sleep: "Notte",
    target: "Desiderata",
    heat_from: "Scalda sotto",
    cool_above: "Raffredda sopra",
    flap_open: "Aletta aperta",
    flap_closed: "Aletta chiusa",
    window_open: "Finestra aperta: condizionatore in pausa",
    problem: "Il condizionatore non risponde",
    problem_no_feedback: "Il condizionatore non conferma i comandi",
    problem_send_failed: "Invio del comando IR non riuscito",
    problem_missing_command: "Manca un codice IR: riconfigura i codici",
    problem_no_temperature: "Sensore di temperatura non disponibile",
    resend: "Reinvia",
    unavailable: "Non disponibile",
    not_found: "Entità non trovata",
    entity: "Climatizzatore",
    name: "Nome (facoltativo)",
  },
  en: {
    room: "Room",
    off: "Off",
    cool: "Cool",
    heat: "Heat",
    heat_cool: "Auto",
    cooling: "Cooling",
    heating: "Heating",
    idle: "Idle",
    fan: "Fan",
    pending: "Confirming…",
    power: "Power",
    auto: "Auto",
    normal: "Normal",
    boost: "Boost",
    preset: "Preset",
    none: "Home",
    away: "Away",
    sleep: "Sleep",
    target: "Target",
    heat_from: "Heat below",
    cool_above: "Cool above",
    flap_open: "Flap open",
    flap_closed: "Flap closed",
    window_open: "Window open: air conditioner paused",
    problem: "The air conditioner does not respond",
    problem_no_feedback: "The unit does not confirm commands",
    problem_send_failed: "Sending the IR command failed",
    problem_missing_command: "An IR code is missing: reconfigure the codes",
    problem_no_temperature: "Temperature sensor unavailable",
    resend: "Resend",
    unavailable: "Unavailable",
    not_found: "Entity not found",
    entity: "Air conditioner",
    name: "Name (optional)",
  },
};

const MODE_ICONS = {
  off: "mdi:power",
  cool: "mdi:snowflake",
  heat: "mdi:fire",
  heat_cool: "mdi:sun-snowflake-variant",
};

function lang(hass) {
  const l = (hass && (hass.locale?.language || hass.language)) || "en";
  return l.startsWith("it") ? "it" : "en";
}

function fmt(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  return Number(value).toFixed(digits);
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

class VirtualConditionerCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._pending = {};
    this._timer = null;
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
  }

  static getConfigElement() {
    return document.createElement("virtual-conditioner-card-editor");
  }

  static getStubConfig(hass) {
    const entities = hass?.entities || {};
    const entity =
      Object.keys(entities).find((id) => id.startsWith("climate.") && entities[id].platform === DOMAIN) ||
      Object.keys(hass?.states || {}).find((id) => id.startsWith("climate.")) ||
      "";
    return { entity };
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error("entity is required");
    this._config = config;
    this._lastState = undefined;
    if (this._hass) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const state = hass.states[this._config?.entity];
    if (state !== this._lastState || lang(hass) !== this._lang) {
      this._lastState = state;
      this._lang = lang(hass);
      // Drop local overrides once Home Assistant reports the new values.
      if (state && !this._timer) this._pending = {};
      this._render();
    }
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, rows: "auto", min_columns: 6 };
  }

  _t(key) {
    return (I18N[this._lang] || I18N.en)[key] ?? key;
  }

  _attr(name) {
    if (name in this._pending) return this._pending[name];
    return this._lastState?.attributes?.[name];
  }

  _render() {
    if (!this._config || !this._hass) return;
    const t = (k) => this._t(k);
    const st = this._lastState;
    const title = esc(this._config.name || st?.attributes?.friendly_name || this._config.entity);

    if (!st) {
      this.shadowRoot.innerHTML = `${STYLE}<ha-card><div class="msg">${t("not_found")}: ${esc(this._config.entity)}</div></ha-card>`;
      return;
    }
    if (st.state === "unavailable") {
      this.shadowRoot.innerHTML = `${STYLE}<ha-card><div class="head"><div class="title">${title}</div></div><div class="msg">${t("unavailable")}</div></ha-card>`;
      return;
    }

    const a = st.attributes;
    const mode = this._pending.hvac_mode ?? st.state;
    const action = a.hvac_action || "off";
    const step = Number(a.target_temp_step) || 0.5;
    const digits = step < 0.5 ? 1 : step < 1 ? 1 : 0;
    const accent = mode === "heat" ? "heat" : mode === "cool" ? "cool" : mode === "heat_cool" ? "auto" : "off";
    const activeAccent = action === "heating" ? "heat" : action === "cooling" ? "cool" : accent;

    let status = t(action);
    if (a.feedback_pending) status = t("pending");
    if ((action === "cooling" || action === "heating") && a.power_level === "boost") status += ` · ${t("boost")}`;

    const humidity =
      a.current_humidity !== undefined && a.current_humidity !== null
        ? `<span class="hum"><ha-icon icon="mdi:water-percent"></ha-icon>${fmt(a.current_humidity, 0)}%</span>`
        : "";

    let targets = "";
    if (mode === "heat_cool") {
      targets = `
        <div class="range">
          ${this._targetRow("target_temp_low", t("heat_from"), this._attr("target_temp_low"), digits, "heat")}
          ${this._targetRow("target_temp_high", t("cool_above"), this._attr("target_temp_high"), digits, "cool")}
        </div>`;
    } else {
      const target = this._attr("temperature");
      targets = `
        <div class="single ${mode === "off" ? "dim" : ""}">
          <button class="round" data-action="dec" data-key="temperature" aria-label="-"><ha-icon icon="mdi:minus"></ha-icon></button>
          <div class="big">
            <div class="label">${t("target")}</div>
            <div class="value">${fmt(target, digits)}<span class="unit">°C</span></div>
          </div>
          <button class="round" data-action="inc" data-key="temperature" aria-label="+"><ha-icon icon="mdi:plus"></ha-icon></button>
        </div>`;
    }

    const modes = (a.hvac_modes || []).map(
      (m) => `<button class="seg ${m === mode ? "on " + (m === "heat_cool" ? "auto" : m) : ""}" data-action="mode" data-value="${m}">
          <ha-icon icon="${MODE_ICONS[m] || "mdi:thermostat"}"></ha-icon><span>${t(m)}</span></button>`
    ).join("");

    const fanModes = a.fan_modes || [];
    const fan = fanModes.length
      ? `<div class="row"><div class="rowlabel">${t("power")}</div><div class="segs small">${fanModes
          .map((f) => `<button class="seg ${f === (this._pending.fan_mode ?? a.fan_mode) ? "on " + activeAccent : ""}" data-action="fan" data-value="${f}">${t(f)}</button>`)
          .join("")}</div></div>`
      : "";

    const presets = (a.preset_modes || [])
      .map((p) => `<button class="seg ${p === (this._pending.preset_mode ?? a.preset_mode) ? "on " + activeAccent : ""}" data-action="preset" data-value="${p}">${t(p)}</button>`)
      .join("");

    const chips = [];
    if (a.has_feedback_sensor) {
      const open = a.feedback === "on";
      chips.push(`<span class="chip ${open ? "active " + activeAccent : ""}"><ha-icon icon="${open ? "mdi:air-conditioner" : "mdi:hvac-off"}"></ha-icon>${t(open ? "flap_open" : "flap_closed")}</span>`);
    }
    let alert = "";
    if (a.window_open) {
      alert += `<div class="alert warn"><ha-icon icon="mdi:window-open-variant"></ha-icon><span>${t("window_open")}</span></div>`;
    }
    if (a.problem) {
      alert += `<div class="alert err"><ha-icon icon="mdi:alert-circle"></ha-icon><span>${esc((I18N[this._lang] || I18N.en)["problem_" + a.problem] || t("problem"))}</span>
        <button class="link" data-action="resend">${t("resend")}</button></div>`;
    }

    this.shadowRoot.innerHTML = `${STYLE}
      <ha-card class="${activeAccent}">
        <div class="head">
          <div class="title">${title}</div>
          <div class="status ${action === "cooling" || action === "heating" ? "live " + activeAccent : ""}">
            <ha-icon icon="${action === "cooling" ? "mdi:snowflake" : action === "heating" ? "mdi:fire" : "mdi:thermostat"}"></ha-icon>${esc(status)}
          </div>
        </div>
        <div class="room">
          <span class="roomlabel">${t("room")}</span>
          <span class="roomtemp">${fmt(a.current_temperature)}°C</span>
          ${humidity}
          ${chips.join("")}
        </div>
        ${targets}
        <div class="segs modes">${modes}</div>
        ${fan}
        <div class="row"><div class="rowlabel">${t("preset")}</div><div class="segs small">${presets}</div></div>
        ${alert}
      </ha-card>`;
  }

  _targetRow(key, label, value, digits, accent) {
    return `
      <div class="rangerow ${accent}">
        <div class="rlabel"><ha-icon icon="${accent === "heat" ? "mdi:fire" : "mdi:snowflake"}"></ha-icon>${esc(label)}</div>
        <button class="round sm" data-action="dec" data-key="${key}" aria-label="-"><ha-icon icon="mdi:minus"></ha-icon></button>
        <div class="rvalue">${fmt(value, digits)}<span class="unit">°C</span></div>
        <button class="round sm" data-action="inc" data-key="${key}" aria-label="+"><ha-icon icon="mdi:plus"></ha-icon></button>
      </div>`;
  }

  _call(service, data) {
    return this._hass.callService("climate", service, { entity_id: this._config.entity, ...data });
  }

  _onClick(ev) {
    const btn = ev.composedPath().find((el) => el instanceof HTMLElement && el.dataset && el.dataset.action);
    if (!btn || !this._lastState) return;
    const { action, value, key } = btn.dataset;
    const a = this._lastState.attributes;
    // A pending temperature belongs to the current mode: send it first.
    if (action !== "inc" && action !== "dec") this._flushTemperature();
    switch (action) {
      case "mode":
        this._pending.hvac_mode = value;
        this._render();
        this._call("set_hvac_mode", { hvac_mode: value });
        break;
      case "fan":
        this._pending.fan_mode = value;
        this._render();
        this._call("set_fan_mode", { fan_mode: value });
        break;
      case "preset":
        this._pending.preset_mode = value;
        this._render();
        this._call("set_preset_mode", { preset_mode: value });
        break;
      case "resend":
        this._hass.callService(DOMAIN, "resend_command", { entity_id: this._config.entity });
        break;
      case "inc":
      case "dec": {
        const step = Number(a.target_temp_step) || 0.5;
        const cur = Number(this._attr(key) ?? (key === "temperature" ? 21 : a[key]));
        let next = Math.round((cur + (action === "inc" ? step : -step)) / step) * step;
        next = Math.min(Number(a.max_temp ?? 35), Math.max(Number(a.min_temp ?? 5), next));
        next = Number(next.toFixed(1));
        if (key === "target_temp_low" && next > Number(this._attr("target_temp_high")) - step) return;
        if (key === "target_temp_high" && next < Number(this._attr("target_temp_low")) + step) return;
        this._pending[key] = next;
        this._render();
        this._scheduleTemperature();
        break;
      }
    }
  }

  _scheduleTemperature() {
    clearTimeout(this._timer);
    // Wait for the user to stop tapping: every IR command makes the unit beep.
    this._timer = setTimeout(() => this._flushTemperature(), 1200);
  }

  _flushTemperature() {
    if (!this._timer) return;
    clearTimeout(this._timer);
    this._timer = null;
    {
      const data = {};
      if ("temperature" in this._pending) data.temperature = this._pending.temperature;
      if ("target_temp_low" in this._pending || "target_temp_high" in this._pending) {
        data.target_temp_low = this._attr("target_temp_low");
        data.target_temp_high = this._attr("target_temp_high");
      }
      if (Object.keys(data).length) this._call("set_temperature", data);
    }
  }
}

const STYLE = `<style>
  :host { --vc-cool: var(--state-climate-cool-color, #2196f3); --vc-heat: var(--state-climate-heat-color, #ff8100);
          --vc-auto: var(--state-climate-heat_cool-color, #8a5cd8); --vc-off: var(--state-inactive-color, #8a8a8a); }
  ha-card { padding: 16px; display: flex; flex-direction: column; gap: 14px; overflow: hidden; }
  .msg { padding: 8px; color: var(--secondary-text-color); }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .title { font-size: 1.15rem; font-weight: 600; color: var(--primary-text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .status { display: inline-flex; align-items: center; gap: 4px; font-size: .85rem; padding: 4px 10px; border-radius: 999px;
            background: var(--secondary-background-color); color: var(--secondary-text-color); white-space: nowrap; }
  .status ha-icon { --mdc-icon-size: 16px; }
  .status.live.cool { background: color-mix(in srgb, var(--vc-cool) 18%, transparent); color: var(--vc-cool); }
  .status.live.heat { background: color-mix(in srgb, var(--vc-heat) 18%, transparent); color: var(--vc-heat); }
  .room { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; color: var(--secondary-text-color); font-size: .9rem; }
  .roomtemp { font-size: 1.05rem; color: var(--primary-text-color); font-weight: 500; }
  .hum { display: inline-flex; align-items: center; } .hum ha-icon { --mdc-icon-size: 18px; }
  .chip { display: inline-flex; align-items: center; gap: 4px; font-size: .8rem; padding: 2px 8px; border-radius: 999px;
          border: 1px solid var(--divider-color); } .chip ha-icon { --mdc-icon-size: 16px; }
  .chip.active.cool { color: var(--vc-cool); border-color: var(--vc-cool); }
  .chip.active.heat { color: var(--vc-heat); border-color: var(--vc-heat); }
  .single { display: flex; align-items: center; justify-content: center; gap: 28px; padding: 6px 0; }
  .single.dim .value { color: var(--secondary-text-color); }
  .big { text-align: center; min-width: 140px; }
  .big .label { font-size: .8rem; text-transform: uppercase; letter-spacing: .06em; color: var(--secondary-text-color); }
  .big .value { font-size: 3.4rem; font-weight: 300; line-height: 1.05; color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
  ha-card.cool .big .value { color: var(--vc-cool); } ha-card.heat .big .value { color: var(--vc-heat); }
  .unit { font-size: .45em; margin-left: 2px; vertical-align: top; color: var(--secondary-text-color); }
  .round { width: 48px; height: 48px; border-radius: 50%; border: 1px solid var(--divider-color); background: var(--card-background-color);
           color: var(--primary-text-color); cursor: pointer; display: inline-flex; align-items: center; justify-content: center; }
  .round:hover { background: var(--secondary-background-color); } .round.sm { width: 36px; height: 36px; }
  .range { display: flex; flex-direction: column; gap: 8px; }
  .rangerow { display: grid; grid-template-columns: 1fr auto 90px auto; align-items: center; gap: 10px; }
  .rlabel { display: inline-flex; align-items: center; gap: 6px; color: var(--secondary-text-color); font-size: .9rem; }
  .rangerow.heat .rlabel ha-icon, .rangerow.heat .rvalue { color: var(--vc-heat); }
  .rangerow.cool .rlabel ha-icon, .rangerow.cool .rvalue { color: var(--vc-cool); }
  .rvalue { text-align: center; font-size: 1.6rem; font-weight: 400; font-variant-numeric: tabular-nums; }
  .segs { display: flex; gap: 6px; background: var(--secondary-background-color); padding: 4px; border-radius: 14px; }
  .seg { flex: 1; border: 0; background: transparent; color: var(--primary-text-color); padding: 8px 6px; border-radius: 10px; cursor: pointer;
         display: inline-flex; flex-direction: column; align-items: center; gap: 2px; font: inherit; font-size: .8rem; }
  .segs.small .seg { flex-direction: row; justify-content: center; padding: 6px; }
  .seg:hover { background: color-mix(in srgb, var(--primary-text-color) 6%, transparent); }
  .seg.on { background: var(--card-background-color); box-shadow: 0 1px 3px rgba(0,0,0,.18); font-weight: 600; }
  .seg.on.cool { color: var(--vc-cool); } .seg.on.heat { color: var(--vc-heat); } .seg.on.auto { color: var(--vc-auto); } .seg.on.off { color: var(--primary-text-color); }
  .row { display: grid; grid-template-columns: 70px 1fr; align-items: center; gap: 8px; }
  .rowlabel { font-size: .8rem; color: var(--secondary-text-color); }
  .alert { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 10px; font-size: .9rem; }
  .alert span { flex: 1; }
  .alert.warn { background: color-mix(in srgb, var(--warning-color, #ffa600) 15%, transparent); color: var(--warning-color, #b57400); }
  .alert.err { background: color-mix(in srgb, var(--error-color, #db4437) 13%, transparent); color: var(--error-color, #db4437); }
  .link { border: 0; background: transparent; color: inherit; font: inherit; font-weight: 600; text-decoration: underline; cursor: pointer; }
</style>`;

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
    const t = (k) => (I18N[lang(this._hass)] || I18N.en)[k];
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => t(s.name);
      this._form.addEventListener("value-changed", (ev) => {
        this._config = { ...this._config, ...ev.detail.value };
        if (!this._config.name) delete this._config.name;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = this._config;
    this._form.schema = [
      { name: "entity", required: true, selector: { entity: { domain: "climate", integration: DOMAIN } } },
      { name: "name", selector: { text: {} } },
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
