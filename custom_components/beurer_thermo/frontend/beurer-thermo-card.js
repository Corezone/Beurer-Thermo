/*
 * Beurer Thermo Card – Lovelace-Karte für das Beurer FT 95
 * Wird von der Integration beurer_thermo automatisch geladen.
 *
 *   type: custom:beurer-thermo-card
 *   entity: sensor.ft95_temperatur
 *   battery_entity: sensor.ft95_batterie   # optional
 *   name: Fieberthermometer                # optional
 *   hours_to_show: 168                      # optional, Verlauf (Standard 7 Tage)
 */

const CARD_VERSION = "0.4.0";

const T = {
  de: {
    title: "Fieberthermometer",
    normal: "Normal",
    elevated: "Erhöht",
    fever: "Fieber",
    low: "Niedrig",
    none: "Noch keine Messung",
    noneHint: "Bluetooth am Thermometer einschalten und messen.",
    measured: "gemessen",
    justNow: "gerade eben",
    minAgo: (n) => `vor ${n} Min.`,
    hAgo: (n) => `vor ${n} Std.`,
    dAgo: (n) => (n === 1 ? "gestern" : `vor ${n} Tagen`),
    at: "um",
    oclock: "Uhr",
    history: (h) => (h % 24 === 0 ? `Letzte ${h / 24} Tage` : `Letzte ${h} Std.`),
    measurements: "Messungen",
    min: "Min",
    max: "Max",
    noHistory: "Noch kein Verlauf",
    battery: "Batterie",
  },
  en: {
    title: "Thermometer",
    normal: "Normal",
    elevated: "Elevated",
    fever: "Fever",
    low: "Low",
    none: "No measurement yet",
    noneHint: "Turn on Bluetooth on the thermometer and take a reading.",
    measured: "measured",
    justNow: "just now",
    minAgo: (n) => `${n} min ago`,
    hAgo: (n) => `${n} h ago`,
    dAgo: (n) => (n === 1 ? "yesterday" : `${n} days ago`),
    at: "at",
    oclock: "",
    history: (h) => (h % 24 === 0 ? `Last ${h / 24} days` : `Last ${h} h`),
    measurements: "readings",
    min: "Min",
    max: "Max",
    noHistory: "No history yet",
    battery: "Battery",
  },
};

// Schwellen wie die LED-Ampel des FT 95 (grün < 37,5 / gelb / rot ≥ 38,0)
const LEVELS = [
  { key: "low", below: 35.5, color: "#3B6FB6", soft: "#E4ECF7" },
  { key: "normal", below: 37.5, color: "#0E6B63", soft: "#E3EFEC" },
  { key: "elevated", below: 38.0, color: "#A86A12", soft: "#F6ECDC" },
  { key: "fever", below: Infinity, color: "#B3261E", soft: "#F8E3E1" },
];
const SCALE_MIN = 35;
const SCALE_MAX = 41;

const ICON_THERMO =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M14 14.76V4.5a2 2 0 0 0-4 0v10.26a4 4 0 1 0 4 0Z"/><path d="M12 9v7"/></svg>';
const ICON_BATTERY =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="7" width="17" height="10" rx="2.5"/><path d="M22 11v2"/></svg>';

function levelFor(v) {
  return LEVELS.find((l) => v < l.below);
}

class BeurerThermoCard extends HTMLElement {
  static getStubConfig(hass) {
    const ent = Object.keys(hass.states).find(
      (id) => id.startsWith("sensor.") && hass.states[id].attributes.measurement_type !== undefined
    );
    return { entity: ent || "sensor.ft95_temperatur" };
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { domain: "sensor", device_class: "temperature" } } },
        { name: "battery_entity", selector: { entity: { domain: "sensor", device_class: "battery" } } },
        { name: "name", selector: { text: {} } },
        { name: "hours_to_show", selector: { number: { min: 24, max: 720, step: 24, mode: "box" } } },
      ],
    };
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error("entity fehlt (z. B. sensor.ft95_temperatur)");
    this._config = { hours_to_show: 168, ...config };
    this._histKey = null;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
    this._maybeFetchHistory();
  }

  getCardSize() {
    return 5;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  connectedCallback() {
    // relative Zeit aktuell halten
    this._timer = setInterval(() => this._render(), 60000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  get _t() {
    const lang = (this._hass?.locale?.language || this._hass?.language || "de").slice(0, 2);
    return T[lang] || T.en;
  }

  _fmt(v, digits = 1) {
    const lang = this._hass?.locale?.language || "de";
    return new Intl.NumberFormat(lang, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v);
  }

  _relative(date) {
    const t = this._t;
    const mins = Math.round((Date.now() - date.getTime()) / 60000);
    if (mins < 1) return t.justNow;
    if (mins < 60) return t.minAgo(mins);
    const h = Math.round(mins / 60);
    if (h < 24) return t.hAgo(h);
    return t.dAgo(Math.round(h / 24));
  }

  _clock(date) {
    const lang = this._hass?.locale?.language || "de";
    const sameDay = new Date().toDateString() === date.toDateString();
    const opts = sameDay
      ? { hour: "2-digit", minute: "2-digit" }
      : { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" };
    return new Intl.DateTimeFormat(lang, opts).format(date);
  }

  async _maybeFetchHistory() {
    const st = this._hass?.states[this._config.entity];
    if (!st) return;
    const key = `${st.last_changed}|${this._config.hours_to_show}`;
    if (key === this._histKey || this._fetching) return;
    this._fetching = true;
    try {
      const start = new Date(Date.now() - this._config.hours_to_show * 3600 * 1000);
      const res = await this._hass.callWS({
        type: "history/history_during_period",
        start_time: start.toISOString(),
        entity_ids: [this._config.entity],
        minimal_response: true,
        no_attributes: true,
        significant_changes_only: false,
      });
      const rows = res[this._config.entity] || [];
      this._history = rows
        .map((r) => ({ v: parseFloat(r.s), t: (r.lu || r.lc || 0) * 1000 }))
        .filter((p) => Number.isFinite(p.v) && p.t > 0);
      this._histKey = key;
    } catch (e) {
      this._history = [];
      this._histKey = key;
    } finally {
      this._fetching = false;
      this._render();
    }
  }

  _sparkline(points) {
    const W = 300;
    const H = 64;
    const pad = 6;
    const now = Date.now();
    const from = now - this._config.hours_to_show * 3600 * 1000;
    const vals = points.map((p) => p.v);
    const lo = Math.min(36, ...vals) - 0.3;
    const hi = Math.max(38.5, ...vals) + 0.3;
    const x = (t) => pad + ((t - from) / (now - from)) * (W - 2 * pad);
    const y = (v) => H - pad - ((v - lo) / (hi - lo)) * (H - 2 * pad);
    const feverY = y(38);
    const line = points.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join(" ");
    const dots = points
      .map((p) => {
        const c = levelFor(p.v).color;
        return `<circle cx="${x(p.t).toFixed(1)}" cy="${y(p.v).toFixed(1)}" r="3.2" fill="#fff" stroke="${c}" stroke-width="2"/>`;
      })
      .join("");
    return `<svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
        <line x1="${pad}" x2="${W - pad}" y1="${feverY}" y2="${feverY}" stroke="#B3261E" stroke-opacity=".35" stroke-dasharray="3 4" vector-effect="non-scaling-stroke"/>
        ${points.length > 1 ? `<path d="${line}" fill="none" stroke="#0E6B63" stroke-opacity=".45" stroke-width="1.5" vector-effect="non-scaling-stroke"/>` : ""}
        ${dots}
      </svg>`;
  }

  _render() {
    if (!this.shadowRoot || !this._config) return;
    const hass = this._hass;
    const t = this._t;
    const st = hass?.states[this._config.entity];
    const name = this._config.name || t.title;
    const value = st ? parseFloat(st.state) : NaN;
    const has = Number.isFinite(value);
    const lvl = has ? levelFor(value) : LEVELS[1];

    let battery = "";
    if (this._config.battery_entity && hass?.states[this._config.battery_entity]) {
      const b = parseFloat(hass.states[this._config.battery_entity].state);
      if (Number.isFinite(b)) {
        battery = `<div class="chip ${b <= 20 ? "warn" : ""}" title="${t.battery}">${ICON_BATTERY}<span>${Math.round(b)} %</span></div>`;
      }
    }

    let main;
    if (has) {
      const measured = st.attributes.measured_at ? new Date(st.attributes.measured_at) : new Date(st.last_changed);
      const pos = Math.min(100, Math.max(0, ((value - SCALE_MIN) / (SCALE_MAX - SCALE_MIN)) * 100));
      const seg = (a, b) => ((Math.min(b, SCALE_MAX) - a) / (SCALE_MAX - SCALE_MIN)) * 100;
      main = `
        <div class="reading">
          <div class="value"><span class="num">${this._fmt(value)}</span><span class="unit">°C</span></div>
          <div class="pill" style="color:${lvl.color};background:${lvl.soft}">
            <span class="dot" style="background:${lvl.color}"></span>${t[lvl.key]}
          </div>
        </div>
        <div class="when">${t.measured} ${this._relative(measured)} · ${this._clock(measured)}${t.oclock ? " " + t.oclock : ""}</div>
        <div class="scale" role="img" aria-label="${this._fmt(value)} °C">
          <div class="track">
            <span style="width:${seg(SCALE_MIN, 35.5)}%;background:#CFDCEF"></span>
            <span style="width:${seg(35.5, 37.5)}%;background:#BFD9D4"></span>
            <span style="width:${seg(37.5, 38)}%;background:#EBD3AE"></span>
            <span style="width:${seg(38, SCALE_MAX)}%;background:#EDC2BE"></span>
          </div>
          <div class="marker" style="left:${pos}%;border-color:${lvl.color}"></div>
          <div class="ticks"><span>35</span><span>37,5</span><span>38</span><span>41</span></div>
        </div>`;
    } else {
      main = `<div class="empty"><div class="empty-title">${t.none}</div><div class="empty-hint">${t.noneHint}</div></div>`;
    }

    const hist = (this._history || []).filter((p) => p.t >= Date.now() - this._config.hours_to_show * 3600 * 1000);
    let histHtml;
    if (hist.length) {
      const vals = hist.map((p) => p.v);
      histHtml = `
        <div class="hist">
          <div class="hist-head">
            <span>${t.history(this._config.hours_to_show)}</span>
            <span class="muted">${hist.length} ${t.measurements}</span>
          </div>
          ${this._sparkline(hist)}
          <div class="stats">
            <div><span class="muted">${t.min}</span><b>${this._fmt(Math.min(...vals))} °</b></div>
            <div><span class="muted">${t.max}</span><b>${this._fmt(Math.max(...vals))} °</b></div>
          </div>
        </div>`;
    } else {
      histHtml = has ? `<div class="hist"><div class="hist-head"><span>${t.history(this._config.hours_to_show)}</span><span class="muted">${t.noHistory}</span></div></div>` : "";
    }

    this.shadowRoot.innerHTML = `
      <style>
        @import url("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@500;600&display=swap");
        :host { display:block; }
        ha-card {
          display:block; box-sizing:border-box;
          background:#FFFFFF; color:#16191C; border:1px solid #DADDD8; border-radius:24px;
          box-shadow:none; padding:20px 22px 22px; cursor:pointer;
          font-family:Inter, system-ui, -apple-system, "Segoe UI", sans-serif;
        }
        .head { display:flex; align-items:center; gap:12px; }
        .icon { width:44px; height:44px; border-radius:14px; display:grid; place-items:center; background:#E3EFEC; color:#0E6B63; flex:none; }
        .icon svg { width:24px; height:24px; }
        .name { font-family:"Space Grotesk", Inter, sans-serif; font-weight:600; font-size:17px; letter-spacing:-.01em; flex:1; min-width:0; }
        .chip { display:inline-flex; align-items:center; gap:6px; font-size:13px; font-weight:500; color:#575E64; border:1px solid #DADDD8; border-radius:999px; padding:5px 10px; background:#F4F5F2; }
        .chip svg { width:16px; height:16px; }
        .chip.warn { color:#A86A12; border-color:#EBD3AE; background:#F6ECDC; }
        .reading { display:flex; align-items:center; justify-content:space-between; gap:12px; margin-top:18px; flex-wrap:wrap; }
        .value { display:flex; align-items:flex-start; font-family:"Space Grotesk", Inter, sans-serif; line-height:1; }
        .num { font-size:60px; font-weight:600; letter-spacing:-.03em; }
        .unit { font-size:22px; font-weight:500; color:#575E64; margin:8px 0 0 4px; }
        .pill { display:inline-flex; align-items:center; gap:8px; font-weight:600; font-size:14px; padding:8px 14px; border-radius:999px; }
        .dot { width:8px; height:8px; border-radius:50%; }
        .when { color:#575E64; font-size:14px; margin-top:8px; }
        .scale { position:relative; margin-top:18px; padding-bottom:20px; }
        .track { display:flex; height:10px; border-radius:999px; overflow:hidden; gap:2px; }
        .track span { display:block; height:100%; }
        .marker { position:absolute; top:-5px; width:14px; height:14px; margin-left:-10px; border-radius:50%; background:#fff; border:3px solid; box-shadow:0 1px 3px rgba(22,25,28,.18); transition:left .4s ease; }
        .ticks { position:absolute; left:0; right:0; top:16px; font-size:11px; color:#575E64; }
        .ticks span { position:absolute; transform:translateX(-50%); }
        .ticks span:nth-child(1){ left:0; transform:none; }
        .ticks span:nth-child(2){ left:41.67%; }
        .ticks span:nth-child(3){ left:50%; }
        .ticks span:nth-child(4){ right:0; left:auto; transform:none; }
        .hist { margin-top:16px; padding-top:14px; border-top:1px solid #DADDD8; }
        .hist-head { display:flex; justify-content:space-between; font-size:13px; font-weight:500; }
        .muted { color:#575E64; font-weight:400; }
        .spark { display:block; width:100%; height:64px; margin-top:8px; }
        .stats { display:flex; gap:20px; margin-top:6px; font-size:13px; }
        .stats div { display:flex; gap:6px; align-items:baseline; }
        .stats b { font-family:"Space Grotesk", Inter, sans-serif; font-weight:600; font-size:15px; }
        .empty { margin-top:18px; padding:18px; border-radius:16px; background:#F4F5F2; border:1px dashed #DADDD8; }
        .empty-title { font-family:"Space Grotesk", Inter, sans-serif; font-weight:600; font-size:18px; }
        .empty-hint { color:#575E64; font-size:14px; margin-top:4px; }
      </style>
      <ha-card>
        <div class="head">
          <div class="icon">${ICON_THERMO}</div>
          <div class="name">${name}</div>
          ${battery}
        </div>
        ${main}
        ${histHtml}
      </ha-card>`;

    this.shadowRoot.querySelector("ha-card").onclick = () => {
      const ev = new Event("hass-more-info", { bubbles: true, composed: true });
      ev.detail = { entityId: this._config.entity };
      this.dispatchEvent(ev);
    };
  }
}

if (!customElements.get("beurer-thermo-card")) {
  customElements.define("beurer-thermo-card", BeurerThermoCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "beurer-thermo-card",
    name: "Beurer Fieberthermometer",
    description: "Letzte Messung, Fieber-Ampel und Verlauf des Beurer FT 95",
    preview: true,
  });
  console.info(`%c BEURER-THERMO-CARD %c ${CARD_VERSION} `, "background:#0E6B63;color:#fff;border-radius:4px 0 0 4px;padding:2px 6px", "background:#E3EFEC;color:#0E6B63;border-radius:0 4px 4px 0;padding:2px 6px");
}
