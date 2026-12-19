/*
 * Virtual Conditioner card — bundled with the virtual_conditioner integration
 * and loaded automatically in every dashboard.
 *
 * It wraps Home Assistant's own thermostat card (the round dial, with modes,
 * power level and presets below it) and adds a status line with what only
 * this integration knows: flap feedback, power level, max power, window and
 * problems, with a Resend button.
 *
 * The compact view wraps Home Assistant's tile card instead (icon, name and
 * state, with optional controls); tapping it opens the full card, dial
 * included, in a dialog.
 *
 *   type: custom:virtual-conditioner-card
 *   entity: climate.living_room
 *   name: Living room       # optional
 *   show_modes: true        # optional
 *   show_power: true        # optional (only if boost codes exist)
 *   show_presets: true      # optional
 *
 *   compact: true           # optional, the compact view; it also takes
 *   icon: mdi:air-conditioner #   icon of the tile
 *   show_temperature: false #   target temperature buttons
 *   show_status: true       #   power level in the state line
 *   layout: default         #   controls below; horizontal (one long row);
 *                           #   vertical (icon above the name)
 */
const CARD_VERSION = "0.3.1";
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
    show_power: "Mostra i pulsanti della potenza",
    show_presets: "Mostra i profili",
    compact: "Vista compatta (senza quadrante)",
    icon: "Icona (facoltativa)",
    show_temperature: "Mostra i pulsanti della temperatura",
    show_status: "Potenza in uso nella riga di stato",
    layout: "Disposizione",
    layout_default: "Controlli sotto il nome",
    layout_horizontal: "Orizzontale lunga (tutto su una riga)",
    layout_vertical: "Verticale (icona sopra il nome)",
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
    show_power: "Show power buttons",
    show_presets: "Show presets",
    compact: "Compact view (no dial)",
    icon: "Icon (optional)",
    show_temperature: "Show temperature buttons",
    show_status: "Power in use in the state line",
    layout: "Layout",
    layout_default: "Controls below the name",
    layout_horizontal: "Long horizontal (all in one row)",
    layout_vertical: "Vertical (icon above the name)",
  },
};

const lang = (hass) => ((hass && hass.locale && hass.locale.language) || (hass && hass.language) || "en").slice(0, 2);
const tr = (hass, key, vars = {}) => {
  const s = (I18N[lang(hass)] || I18N.en)[key] ?? I18N.en[key] ?? key;
  return s.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? "");
};

const FAN_MODE = 8; // ClimateEntityFeature.FAN_MODE
const PRESET_MODE = 16; // ClimateEntityFeature.PRESET_MODE

// Defaults of the options, by view: keys equal to them are left out of the
// saved configuration.
const FULL_DEFAULTS = { show_modes: true, show_power: true, show_presets: true };
const COMPACT_DEFAULTS = {
  show_temperature: false,
  show_modes: true,
  show_power: false,
  show_presets: false,
  show_status: true,
  layout: "default",
};
const LAYOUTS = ["default", "horizontal", "vertical"];
const OPTION_KEYS = Object.keys(COMPACT_DEFAULTS);
const defaultsFor = (config) => (config && config.compact ? COMPACT_DEFAULTS : FULL_DEFAULTS);

// Marks the tap actions of the compact view, so the card knows the event is its own.
const OPEN_ACTION = { action: "fire-dom-event", virtual_conditioner: "open" };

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
    const compact = !!config.compact;
    const view = compact ? config.layout || "default" : "full";
    if (this.shadowRoot && view !== this._view) {
      // Switching view: start again from an empty card.
      this.shadowRoot.innerHTML = "";
      this._skeleton = false;
      this._inner = undefined;
      this._innerKey = undefined;
      this._controlsKey = undefined;
    }
    this._view = view;
    this._config = { ...defaultsFor(config), ...config, compact };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _compactRows() {
    const c = this._config;
    if (c.layout === "horizontal") return 1;
    const stateObj = this._hass && this._hass.states[c.entity];
    return (c.layout === "vertical" ? 2 : 1) + this._compactFeatures(stateObj).length;
  }

  getCardSize() {
    if (!this._config || !this._config.compact) return 7;
    return this._compactRows();
  }

  getGridOptions() {
    if (!this._config || !this._config.compact) return { columns: 12, min_columns: 6 };
    // The long view takes the whole width; it grows if the controls wrap.
    if (this._config.layout === "horizontal") return { columns: "full", min_columns: 6, rows: "auto" };
    // The size of the tile card inside, once built; until then the same rule:
    // one row (two if vertical) plus one per control row.
    if (this._inner && this._innerType === "tile" && this._inner.getGridOptions) {
      return this._inner.getGridOptions();
    }
    const rows = this._compactRows();
    const minColumns = this._config.layout === "vertical" ? 3 : 6;
    return { columns: 6, min_columns: minColumns, rows, min_rows: rows };
  }

  // What the tile writes under the name: mode and room temperature, then the
  // power in use, or why the unit is not doing what it should.
  _stateContent(stateObj) {
    const a = stateObj.attributes;
    if (a.problem) return ["state", "problem"];
    if (a.window_open) return ["state", "window_open"];
    const content = ["state", "current_temperature"];
    if (this._config.show_status && a.running) {
      if (a.powerful) content.push("preset_mode");
      else if (a.power_level) content.push("power_level");
    }
    return content;
  }

  _compactFeatures(stateObj) {
    const c = this._config;
    const attrs = (stateObj && stateObj.attributes) || {};
    const features = [];
    if (c.show_temperature) features.push({ type: "target-temperature" });
    if (c.show_modes) {
      features.push({ type: "climate-hvac-modes", style: "icons", hvac_modes: attrs.hvac_modes || [] });
    }
    if (c.show_power && attrs.supported_features & FAN_MODE && attrs.fan_modes) {
      features.push({ type: "climate-fan-modes", style: "icons", fan_modes: attrs.fan_modes });
    }
    if (c.show_presets && attrs.supported_features & PRESET_MODE && attrs.preset_modes) {
      features.push({ type: "climate-preset-modes", style: "icons", preset_modes: attrs.preset_modes });
    }
    return features;
  }

  _innerConfig(stateObj) {
    const c = this._config;
    if (c.compact) {
      const tile = {
        type: "tile",
        entity: c.entity,
        vertical: c.layout === "vertical",
        // In the long view the controls sit beside the tile, not inside it.
        features: c.layout === "horizontal" ? [] : this._compactFeatures(stateObj),
        state_content: this._stateContent(stateObj),
        tap_action: OPEN_ACTION,
        icon_tap_action: OPEN_ACTION,
      };
      if (c.name) tile.name = c.name;
      if (c.icon) tile.icon = c.icon;
      return tile;
    }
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
    if (c.name !== undefined) inner.name = c.name;
    return inner;
  }

  // The long view: Home Assistant's own controls in a row beside the tile,
  // each as wide as its buttons ask, wrapping when there is no room.
  _renderControls(stateObj) {
    const box = this.shadowRoot.getElementById("controls");
    const long = this._config.compact && this._config.layout === "horizontal";
    const features = long ? this._compactFeatures(stateObj) : [];
    const key = JSON.stringify([this._config.entity, features]);
    if (this._controlsKey !== key) {
      this._controlsKey = key;
      const context = { entity_id: this._config.entity };
      let width = 0;
      box.replaceChildren(
        ...features.map((feature) => {
          const list = feature.hvac_modes || feature.fan_modes || feature.preset_modes;
          const buttons = list ? list.length : 3;
          width += buttons * 40;
          const el = document.createElement("hui-card-features");
          el.style.flex = `${buttons} 1 ${buttons * 40}px`;
          el.context = context;
          el.features = [feature];
          return el;
        })
      );
      box.style.flexBasis = `${width + 8 * features.length}px`;
    }
    const mode = stateObj.state;
    const color =
      mode === "off"
        ? "var(--state-climate-off-color, var(--state-inactive-color))"
        : `var(--state-climate-${mode}-color, var(--state-climate-active-color, var(--primary-color)))`;
    for (const el of box.children) {
      // On each element: the features set their own default colour on themselves.
      el.style.setProperty("--feature-color", color);
      el.hass = this._hass;
    }
  }

  async _buildInner(stateObj) {
    const config = this._innerConfig(stateObj);
    const key = JSON.stringify(config);
    if (this._innerKey === key) return;
    this._innerKey = key;
    if (this._inner && this._inner.setConfig && this._innerType === config.type) {
      // Same card, new options: no need to build it again.
      this._inner.setConfig(config);
      return;
    }
    this._innerType = config.type;
    const helpers = await window.loadCardHelpers();
    if (this._innerKey !== key) return; // superseded meanwhile
    const el = helpers.createCardElement(config);
    el.hass = this._hass;
    this._inner = el;
    this.shadowRoot.getElementById("dial").replaceChildren(el);
  }

  _render() {
    if (!this._config || !this._hass) return;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    if (!this._skeleton) {
      this._skeleton = true;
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
          /* The long view: tile and controls on one row, wrapping when narrow. */
          ha-card.long { flex-direction: row; flex-wrap: wrap; align-items: center; }
          ha-card.long #dial { flex: 1 1 230px; min-width: 0; }
          #controls { display: none; }
          ha-card.long #controls { display: flex; flex-wrap: wrap; gap: 8px; min-width: 0;
                                   flex-grow: 2; padding: 7px 10px; box-sizing: border-box; }
          #controls > * { min-width: 0; width: auto; }
        </style>
        <ha-card class="${this._view === "horizontal" ? "long" : ""}">
          <div id="dial"></div>
          <div id="controls"></div>
          <div id="alerts"></div>
          <div class="status" id="status"></div>
        </ha-card>`;
      // The compact tile asks to open the full card through a dom event.
      this.shadowRoot.addEventListener("ll-custom", (ev) => {
        if (ev.detail && ev.detail.virtual_conditioner === "open") {
          ev.stopPropagation();
          this._openDialog();
        }
      });
    }
    const stateObj = this._hass.states[this._config.entity];
    if (!stateObj) {
      this._inner = undefined;
      this._innerKey = undefined;
      // The entity id comes from the card config: never put it in innerHTML.
      const missing = document.createElement("div");
      missing.className = "missing";
      missing.textContent = `${tr(this._hass, "not_found")}: ${this._config.entity}`;
      this.shadowRoot.getElementById("dial").replaceChildren(missing);
      this.shadowRoot.getElementById("status").innerHTML = "";
      this.shadowRoot.getElementById("alerts").innerHTML = "";
      this.shadowRoot.getElementById("controls").innerHTML = "";
      this._controlsKey = undefined;
      return;
    }
    if (this._inner) this._inner.hass = this._hass;
    this._buildInner(stateObj);
    this._renderControls(stateObj);
    this._renderStatus(stateObj);
  }

  _renderStatus(stateObj) {
    const hass = this._hass;
    const a = stateObj.attributes;
    const t = (k, v) => tr(hass, k, v);
    if (this._config.compact) return; // the tile's state line says it all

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

  _openDialog() {
    const entity = this._config.entity;
    if (!window.customElements.get("ha-adaptive-dialog")) {
      // No dialog to borrow in this Home Assistant: its own more-info has the dial too.
      this.dispatchEvent(
        new CustomEvent("hass-more-info", { detail: { entityId: entity }, bubbles: true, composed: true })
      );
      return;
    }
    this.dispatchEvent(
      new CustomEvent("show-dialog", {
        detail: {
          dialogTag: "virtual-conditioner-dialog",
          dialogImport: () => Promise.resolve(),
          dialogParams: { entity, name: this._config.name },
        },
        bubbles: true,
        composed: true,
      })
    );
  }
}

/*
 * The detail of the compact view: the full card, dial included, in Home
 * Assistant's own adaptive dialog (a bottom sheet on phones).
 */
class VirtualConditionerDialog extends HTMLElement {
  set hass(hass) {
    this._hass = hass;
    if (this._card) this._card.hass = hass;
    if (this._dialog && this._params) this._dialog.headerTitle = this._title();
  }

  _title() {
    const p = this._params;
    const stateObj = this._hass && this._hass.states[p.entity];
    return p.name || (stateObj && stateObj.attributes.friendly_name) || p.entity;
  }

  showDialog(params) {
    this._params = params;
    if (!this._dialog) {
      this._dialog = document.createElement("ha-adaptive-dialog");
      this._dialog.addEventListener("closed", (ev) => {
        if (ev.target !== this._dialog) return; // closed events of what is inside
        // Closed from its own button or by a swipe: keep the property in step,
        // or the next open would change nothing.
        this._dialog.open = false;
        this._card = undefined;
        this._dialog.replaceChildren();
        this.dispatchEvent(
          new CustomEvent("dialog-closed", { detail: { dialog: this.localName }, bubbles: true, composed: true })
        );
      });
      this.appendChild(this._dialog);
    }
    // The dialog header already shows the name: hide the one of the card.
    const card = document.createElement("virtual-conditioner-card");
    card.setConfig({ entity: params.entity, name: "" });
    // No frame of its own inside the dialog.
    for (const [k, v] of Object.entries({
      "--ha-card-background": "transparent",
      "--ha-card-box-shadow": "none",
      "--ha-card-border-width": "0",
    })) {
      card.style.setProperty(k, v);
    }
    if (this._hass) card.hass = this._hass;
    this._card = card;
    this._dialog.headerTitle = this._title();
    this._dialog.replaceChildren(card);
    this._dialog.open = true;
  }

  closeDialog() {
    if (this._dialog) this._dialog.open = false;
    return true;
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
        let config = { ...this._config, ...ev.detail.value };
        if (!!config.compact !== !!this._config.compact) {
          // Each view has its own defaults: start again from them.
          for (const k of OPTION_KEYS) delete config[k];
        }
        if (!config.name) delete config.name;
        if (!config.compact) delete config.compact;
        if (config.layout && !LAYOUTS.includes(config.layout)) delete config.layout;
        if (!config.icon || !config.compact) delete config.icon;
        const defaults = defaultsFor(config);
        for (const k of OPTION_KEYS) {
          if (!(k in defaults) || config[k] === defaults[k]) delete config[k];
        }
        this._config = config;
        this._render();
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    const compact = !!this._config.compact;
    this._form.data = { ...defaultsFor(this._config), ...this._config, compact };
    const toggles = Object.keys(compact ? COMPACT_DEFAULTS : FULL_DEFAULTS)
      .filter((name) => name !== "layout")
      .map((name) => ({ name, selector: { boolean: {} } }));
    const layout = {
      name: "layout",
      selector: {
        select: {
          mode: "dropdown",
          options: LAYOUTS.map((value) => ({ value, label: tr(this._hass, `layout_${value}`) })),
        },
      },
    };
    this._form.schema = [
      { name: "entity", required: true, selector: { entity: { domain: "climate", integration: DOMAIN } } },
      { name: "name", selector: { text: {} } },
      { name: "compact", selector: { boolean: {} } },
      ...(compact ? [layout, { name: "icon", selector: { icon: {} }, context: { icon_entity: "entity" } }] : []),
      { type: "grid", name: "", schema: toggles },
    ];
  }
}

function register() {
  // Always look the registry up at call time: the frontend may have replaced it.
  const registry = window.customElements;
  if (registry.get("virtual-conditioner-card")) return;
  registry.define("virtual-conditioner-card", VirtualConditionerCard);
  registry.define("virtual-conditioner-card-editor", VirtualConditionerCardEditor);
  registry.define("virtual-conditioner-dialog", VirtualConditionerDialog);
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
