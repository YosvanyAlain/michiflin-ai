"use strict";
// Deliberately local: no AI, API keys, mail, uploads or persistent input history.
window.LocalUtilities = {
  mount(selected = "") {
    const es = () => (typeof lang === "function" ? lang() !== "en" : true);
    const msg = (s, e) => (es() ? s : e);
    // 12 offline utilities tailored for daily use (+3 bot tools = 15 total).
    const items = [
      ["qr", "util_qr_title", "util_qr_hint", "qr", "violet"],
      ["data", "util_data_title", "util_data_hint", "downloads", "sky"],
      ["split", "util_split_title", "util_split_hint", "swap", "emerald"],
      ["text", "util_text_title", "util_text_hint", "textdoc", "teal"],
      ["percent", "util_percent_title", "util_percent_hint", "percent", "amber"],
      ["password", "util_password_title", "util_password_hint", "key", "emerald"],
      ["url", "util_url_title", "util_url_hint", "link", "sky"],
      ["timestamp", "util_timestamp_title", "util_timestamp_hint", "timer", "blue"],
      ["json", "util_json_title", "util_json_hint", "braces", "indigo"],
      ["base64", "util_base64_title", "util_base64_hint", "encode", "violet"],
      ["hash", "util_hash_title", "util_hash_hint", "hash", "amber"],
      ["color", "util_color_title", "util_color_hint", "palette", "rose"],
    ];
    // Backwards-compatible routes if opened directly by link/bookmark.
    const legacy = [
      ["uuid", "util_uuid_title", "util_uuid_hint", "fingerprint", "teal"],
      ["slug", "util_slug_title", "util_slug_hint", "slug", "sky"],
      ["jwt", "util_jwt_title", "util_jwt_hint", "shield", "violet"],
    ];
    const encodeB64 = (text) => {
      const bytes = new TextEncoder().encode(text);
      let binary = "";
      for (let offset = 0; offset < bytes.length; offset += 8192) {
        binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
      }
      return btoa(binary);
    };
    const decodeB64 = (raw) => {
      const clean = raw.replace(/\s+/g, "");
      if (!clean || clean.length % 4 !== 0 || !/^[A-Za-z0-9+/]*={0,2}$/.test(clean)) return null;
      const binary = atob(clean);
      const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
      const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
      return { clean, text };
    };
    const fmtNum = (n, dec = 2) => {
      if (!Number.isFinite(n)) return "—";
      const rounded = Math.round(n * (10 ** dec)) / (10 ** dec);
      return Number.isInteger(rounded) ? rounded.toLocaleString(es() ? "es-ES" : "en-US")
        : rounded.toLocaleString(es() ? "es-ES" : "en-US", { minimumFractionDigits: 0, maximumFractionDigits: dec });
    };
    const fmtDuration = (sec) => {
      if (!Number.isFinite(sec) || sec <= 0) return "< 1 s";
      const s = Math.ceil(sec);
      const d = Math.floor(s / 86400), h0 = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
      const parts = [];
      if (d) parts.push(`${d} d`);
      if (h0) parts.push(`${h0} h`);
      if (m) parts.push(`${m} min`);
      if (!d && !h0 && (r || !parts.length)) parts.push(`${r} s`);
      return parts.join(" ");
    };
    const localDateFmt = (date) => {
      try {
        return new Intl.DateTimeFormat(es() ? "es" : "en", {
          dateStyle: "medium", timeStyle: "medium",
        }).format(date);
      } catch (_e) { return date.toLocaleString(); }
    };
    const relLum = (r, g, b) => {
      const f = (c) => { const v = c / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
      return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
    };
    const rgbToHsl = (r, g, b) => {
      const rn = r / 255, gn = g / 255, bn = b / 255;
      const max = Math.max(rn, gn, bn), min = Math.min(rn, gn, bn), d = max - min;
      let hh = 0, s = 0, l = (max + min) / 2;
      if (d !== 0) {
        s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
        hh = max === rn ? ((gn - bn) / d + (gn < bn ? 6 : 0)) : max === gn ? ((bn - rn) / d + 2) : ((rn - gn) / d + 4);
        hh *= 60;
      }
      return [Math.round(hh), Math.round(s * 100), Math.round(l * 100)];
    };
    const wifiEscape = (s) => String(s || "").replace(/([\\;,:"])/g, "\\$1");

    const root = h("div", { class: "stack local-utilities" });
    if (!selected) {
      add(root, h("p", { class: "note compact-note" }, icon("shield"), t("util_privacy_note")));
      const grid = h("div", { class: "utility-grid", "data-count": String(items.length) });
      for (const [key, title, hint, ic, tone] of items) {
        add(grid, h("button", { class: "card utility-tile", "data-tone": tone, onclick: () => go("tools", { tool: "local:" + key }) },
          icon(ic), h("b", {}, t(title)), h("small", { class: "muted" }, key === "json" ? msg("Valida, formatea o minifica", "Validate, format or minify") : t(hint))));
      }
      add(root, grid);
      return root;
    }

    const match = [...items, ...legacy].find((item) => item[0] === selected);
    if (!match) return root;
    const [key, title, hint] = match;

    const input = h("textarea", { class: "input", rows: 3, maxlength: 100000, placeholder: key === "json" ? '{"clave": "valor"}' : t(hint), "aria-label": t(hint) });
    const swatch = key === "color" ? h("div", { class: "color-swatch", hidden: true }) : null;
    const qrPreview = key === "qr" ? h("div", { class: "util-qr-box", hidden: true }) : null;
    const result = h("pre", { class: "local-tool-result", tabindex: "0", id: "util-result" });
    // Real visible labels (audit P3-20): a placeholder vanishes while
    // typing and is not a reliable accessible name.
    const labelled = (text, node) => h("label", { class: "util-field" },
      h("span", { class: "util-field-label" }, text), node);
    const extraControls = [];
    let lastSvg = "";

    // Tool-specific compact controls
    let b64Mode = "auto";
    if (key === "base64") {
      extraControls.push(segmented("auto", [
        ["auto", msg("Auto", "Auto")],
        ["encode", msg("Codificar", "Encode")],
        ["decode", msg("Decodificar", "Decode")],
      ], (v) => { b64Mode = v; }, msg("Modo Base64", "Base64 mode")));
    }

    let jsonMode = "pretty";
    if (key === "json") {
      extraControls.push(segmented("pretty", [
        ["pretty", msg("Formatear", "Format")],
        ["minify", msg("Minificar", "Minify")],
      ], (v) => { jsonMode = v; if (input.value.trim()) run.click(); }, msg("Modo JSON", "JSON mode")));
    }

    let hashAlgo = "SHA-256";
    let hashVerify = null;
    if (key === "hash") {
      extraControls.push(segmented("SHA-256", [
        ["SHA-256", "SHA-256"],
        ["SHA-512", "SHA-512"],
      ], (v) => { hashAlgo = v; if (input.value) run.click(); }, msg("Algoritmo", "Algorithm")));
      hashVerify = h("input", { class: "input", type: "text", autocomplete: "off", spellcheck: "false",
        placeholder: msg("Opcional: pega la huella esperada para comparar", "Optional: paste expected hash to compare") });
    }

    let pwLen = 20, pwSymbols = true;
    if (key === "password") {
      const symBtn = h("button", { class: "chip on", type: "button", onclick: () => {
        pwSymbols = !pwSymbols; symBtn.classList.toggle("on", pwSymbols); run.click();
      } }, msg("Símbolos (!@#$)", "Symbols (!@#$)"));
      const lenBar = segmented("20", [["12", "12"], ["16", "16"], ["20", "20"], ["32", "32"]], (v) => { pwLen = Number(v); run.click(); }, msg("Longitud", "Length"));
      extraControls.push(h("div", { class: "row wrap util-opts" }, lenBar, symBtn));
    }

    let textAction = "clean";
    if (key === "text") {
      const pills = [
        ["clean", msg("Limpiar", "Clean")],
        ["upper", msg("MAYÚS", "UPPER")],
        ["lower", msg("minús", "lower")],
        ["title", msg("Título", "Title")],
        ["ascii", msg("Sin tildes", "No accents")],
        ["dedupe", msg("Sin duplicados", "Dedupe lines")],
      ];
      const bar = h("div", { class: "row wrap util-pills" });
      for (const [id, label] of pills) {
        const b = h("button", { class: "chip" + (id === "clean" ? " on" : ""), type: "button", onclick: () => {
          textAction = id;
          bar.querySelectorAll(".chip").forEach((c) => c.classList.toggle("on", c === b));
          if (input.value) run.click();
        } }, label);
        add(bar, b);
      }
      extraControls.push(bar);
    }

    let qrMode = "text", qrSsid = null, qrPass = null, qrSec = "WPA", qrPhone = null;
    if (key === "qr") {
      qrSsid = h("input", { class: "input", type: "text", maxlength: "64", placeholder: msg("Nombre de la red Wi-Fi (SSID)", "Wi-Fi network name (SSID)") });
      qrPass = h("input", { class: "input", type: "text", maxlength: "128", placeholder: msg("Contraseña (vacío si es abierta)", "Password (empty if open)") });
      const secBar = segmented("WPA", [["WPA", "WPA/WPA2"], ["WEP", "WEP"], ["nopass", msg("Abierta", "Open")]], (v) => { qrSec = v; }, msg("Seguridad Wi-Fi", "Wi-Fi security"));
      const wifiWrap = h("div", { class: "stack", hidden: true },
        labelled(msg("Nombre de la red Wi-Fi (SSID)", "Wi-Fi network name (SSID)"), qrSsid),
        labelled(msg("Contraseña (vacío si es abierta)", "Password (empty if open)"), qrPass), secBar);
      qrPhone = h("input", { class: "input", type: "tel", maxlength: "32", placeholder: msg("Ej.: +5355551234", "E.g.: +5355551234") });
      const qrPhoneField = labelled(msg("Teléfono", "Phone"), qrPhone);
      qrPhoneField.hidden = true;
      extraControls.push(segmented("text", [
        ["text", msg("Texto / Enlace", "Text / Link")],
        ["wifi", "Wi-Fi"],
        ["tel", msg("Teléfono", "Phone")],
      ], (v) => {
        qrMode = v;
        input.hidden = v !== "text";
        wifiWrap.hidden = v !== "wifi";
        qrPhoneField.hidden = v !== "tel";
      }, msg("Tipo de QR", "QR type")), wifiWrap, qrPhoneField);
      input.placeholder = msg("https://... o cualquier texto breve", "https://... or any short text");
    }

    let dataSize = null, dataUnit = "MB", dataSpeed = null, dataSpeedUnit = "KB";
    if (key === "data") {
      dataSize = h("input", { class: "input", type: "number", min: "0.01", step: "any", value: "50", placeholder: msg("Tamaño", "Size") });
      const uSel = select("MB", [["KB", "KB"], ["MB", "MB"], ["GB", "GB"]], (v) => { dataUnit = v; run.click(); }, msg("Unidad de tamaño", "Size unit"));
      dataSpeed = h("input", { class: "input", type: "number", min: "1", step: "any", value: "250", placeholder: msg("Velocidad", "Speed") });
      const sSel = select("KB", [["KB", "KB/s"], ["MB", "MB/s"], ["Mbps", "Mbps"]], (v) => { dataSpeedUnit = v; run.click(); }, msg("Unidad de velocidad", "Speed unit"));
      const presets = h("div", { class: "row wrap util-pills" },
        ...[
          [msg("2G/3G lento · 60 KB/s", "Slow 3G · 60 KB/s"), "60", "KB"],
          ["3G · 250 KB/s", "250", "KB"],
          ["4G · 1.5 MB/s", "1.5", "MB"],
          ["Wi-Fi · 4 MB/s", "4", "MB"],
        ].map(([label, sp, su]) => h("button", { class: "chip", type: "button", onclick: () => {
          dataSpeed.value = sp; dataSpeedUnit = su; sSel.value = su; run.click();
        } }, label)));
      extraControls.push(
        h("div", { class: "util-pair" }, labelled(msg("Tamaño", "Size"), dataSize),
          labelled(msg("Unidad", "Unit"), uSel)),
        h("div", { class: "util-pair" }, labelled(msg("Velocidad", "Speed"), dataSpeed),
          labelled(msg("Unidad", "Unit"), sSel)),
        presets);
    }

    let splitMode = "rate", spAmount = null, spRate = null, spTotal = null, spPeople = null, spTip = null;
    if (key === "split") {
      spAmount = h("input", { class: "input", type: "number", step: "any", value: "100", placeholder: msg("Monto (ej. 100)", "Amount (e.g. 100)") });
      spRate = h("input", { class: "input", type: "number", step: "any", placeholder: msg("Tu tasa propia (ej. 350)", "Your custom rate (e.g. 350)") });
      const rateWrap = h("div", { class: "stack" },
        h("div", { class: "util-pair-eq" }, labelled(msg("Monto", "Amount"), spAmount),
          labelled(msg("Tu tasa propia", "Your custom rate"), spRate)),
        h("div", { class: "row wrap util-pills" }, ...["10", "20", "50", "100", "500", "1000"].map((v) =>
          h("button", { class: "chip", type: "button", onclick: () => { spAmount.value = v; if (spRate.value) run.click(); } }, v))));
      spTotal = h("input", { class: "input", type: "number", step: "any", placeholder: msg("Total a pagar", "Total bill") });
      spPeople = h("input", { class: "input", type: "number", min: "1", step: "1", value: "2", placeholder: msg("Personas", "People") });
      spTip = h("input", { class: "input", type: "number", min: "0", step: "any", value: "0", placeholder: msg("Propina %", "Tip %") });
      const billWrap = h("div", { class: "stack", hidden: true },
        labelled(msg("Total a pagar", "Total bill"), spTotal),
        h("div", { class: "util-pair-eq" }, labelled(msg("Personas", "People"), spPeople),
          labelled(msg("Propina %", "Tip %"), spTip)),
        h("div", { class: "row wrap util-pills" }, ...[0, 5, 10, 15].map((tp) =>
          h("button", { class: "chip", type: "button", onclick: () => { spTip.value = String(tp); if (spTotal.value) run.click(); } }, `${tp}%`))));
      extraControls.push(segmented("rate", [
        ["rate", msg("Cambio manual", "Custom rate")],
        ["bill", msg("Dividir cuenta", "Split bill")],
      ], (v) => { splitMode = v; rateWrap.hidden = v !== "rate"; billWrap.hidden = v !== "bill"; }, msg("Modo de cálculo", "Calculation mode")), rateWrap, billWrap);
    }

    const utilFields = () => [input, hashVerify, qrSsid, qrPass, qrPhone,
      dataSize, dataSpeed, spAmount, spRate, spTotal, spPeople, spTip]
      .filter((node) => node && node.isConnected && !node.hidden && !node.closest("[hidden]"));
    const clearFieldErrors = () => utilFields().forEach((node) => {
      node.removeAttribute("aria-invalid");
      node.removeAttribute("aria-describedby");
    });
    const run = h("button", { class: "btn primary small", onclick: async () => {
      run.disabled = true;
      result.classList.remove("is-error");
      result.removeAttribute("role");
      clearFieldErrors();
      if (swatch) swatch.hidden = true;
      if (qrPreview) { qrPreview.hidden = true; qrPreview.replaceChildren(); }
      lastSvg = "";
      try {
        const value = input.value;
        let output = "";
        if (key === "qr") {
          let payload = "";
          if (qrMode === "wifi") {
            const ssid = (qrSsid.value || "").trim();
            if (!ssid) throw new Error(msg("Escribe el nombre de la red Wi-Fi.", "Enter the Wi-Fi network name."));
            const pass = qrSec === "nopass" ? "" : (qrPass.value || "");
            payload = `WIFI:T:${qrSec};S:${wifiEscape(ssid)};P:${wifiEscape(pass)};;`;
          } else if (qrMode === "tel") {
            const tel = (qrPhone.value || "").replace(/\s+/g, "");
            if (!tel || !/^[+\d().-]{3,28}$/.test(tel)) throw new Error(msg("Escribe un número válido (ej. +5355551234).", "Enter a valid phone number (e.g. +5355551234)."));
            payload = "tel:" + tel;
          } else {
            payload = value.trim();
            if (!payload) throw new Error(msg("Escribe un texto o enlace para generar el QR.", "Enter text or a link to generate a QR code."));
          }
          if (new TextEncoder().encode(payload).length > 900) {
            throw new Error(msg("Texto demasiado largo para un QR cómodo (máx. ~900 bytes).", "Text too long for a reliable QR (max ~900 bytes)."));
          }
          if (typeof qrSvg !== "function") throw new Error(t("util_input_error"));
          lastSvg = qrSvg(payload, { level: "M", dark: "#111827", quiet: 4 });
          const doc = new DOMParser().parseFromString(lastSvg, "image/svg+xml");
          const svg = doc.documentElement;
          if (svg && svg.nodeName.toLowerCase() === "svg") {
            svg.setAttribute("role", "img");
            svg.setAttribute("aria-label", "QR");
            qrPreview.append(document.importNode(svg, true));
            qrPreview.hidden = false;
          }
          output = payload;
        }
        if (key === "data") {
          const sz = Number(String(dataSize.value || "").replace(",", "."));
          const sp = Number(String(dataSpeed.value || "").replace(",", "."));
          if (!Number.isFinite(sz) || sz <= 0 || !Number.isFinite(sp) || sp <= 0) {
            throw new Error(msg("Indica un tamaño y velocidad mayores que cero.", "Enter size and speed greater than zero."));
          }
          const bytes = sz * (dataUnit === "GB" ? 1024 ** 3 : dataUnit === "MB" ? 1024 ** 2 : 1024);
          const bps = dataSpeedUnit === "Mbps" ? (sp * 1_000_000) / 8 : dataSpeedUnit === "MB" ? sp * 1024 ** 2 : sp * 1024;
          const mb = bytes / (1024 ** 2);
          const mailMb = mb * 1.334;
          const p10 = Math.max(1, Math.ceil(mb / 10));
          const p20 = Math.max(1, Math.ceil(mb / 20));
          const p50 = Math.max(1, Math.ceil(mb / 50));
          output = [
            msg(`Archivo: ${fmtNum(mb)} MB (${fmtNum(bytes / 1024, 0)} KB)`, `File: ${fmtNum(mb)} MB (${fmtNum(bytes / 1024, 0)} KB)`),
            msg(`Tiempo estimado: ${fmtDuration(bytes / bps)}`, `Estimated time: ${fmtDuration(bytes / bps)}`),
            msg(`Por correo / Delta Chat (Base64 +33%): ~${fmtNum(mailMb)} MB · ${fmtDuration((bytes * 1.334) / bps)}`,
                `Over email / Delta Chat (Base64 +33%): ~${fmtNum(mailMb)} MB · ${fmtDuration((bytes * 1.334) / bps)}`),
            msg(`Partes si divides: ${p10}×10 MB · ${p20}×20 MB · ${p50}×50 MB`,
                `Split parts: ${p10}×10 MB · ${p20}×20 MB · ${p50}×50 MB`),
          ].join("\n");
        }
        if (key === "split") {
          if (splitMode === "rate") {
            const amt = Number(String(spAmount.value || "").replace(",", "."));
            const rt = Number(String(spRate.value || "").replace(",", "."));
            if (!Number.isFinite(amt) || !Number.isFinite(rt) || rt <= 0) {
              throw new Error(msg("Escribe monto y tu tasa propia (> 0).", "Enter amount and your custom rate (> 0)."));
            }
            output = [
              `${fmtNum(amt)} × ${fmtNum(rt, 4)} = ${fmtNum(amt * rt)}`,
              `${fmtNum(amt)} ÷ ${fmtNum(rt, 4)} = ${fmtNum(amt / rt, 4)}`,
              msg("Cálculo 100 % local con la tasa que escribiste.", "100% local math using the rate you entered."),
            ].join("\n");
          } else {
            const tot = Number(String(spTotal.value || "").replace(",", "."));
            const ppl = Math.floor(Number(spPeople.value || "0"));
            const tip = Number(String(spTip.value || "0").replace(",", "."));
            if (!Number.isFinite(tot) || tot <= 0 || !Number.isFinite(ppl) || ppl < 1 || !Number.isFinite(tip) || tip < 0) {
              throw new Error(msg("Indica total (> 0), personas (≥ 1) y propina (≥ 0).", "Enter total (> 0), people (≥ 1) and tip (≥ 0)."));
            }
            const tipAmt = tot * tip / 100, grand = tot + tipAmt;
            output = [
              msg(`Propina (${fmtNum(tip)}%): ${fmtNum(tipAmt)}`, `Tip (${fmtNum(tip)}%): ${fmtNum(tipAmt)}`),
              msg(`Total final: ${fmtNum(grand)}`, `Grand total: ${fmtNum(grand)}`),
              msg(`Por persona (${ppl}): ${fmtNum(grand / ppl)}`, `Per person (${ppl}): ${fmtNum(grand / ppl)}`),
            ].join("\n");
          }
        }
        if (key === "text") {
          const words = (value.trim().match(/\S+/gu) || []).length;
          const chars = [...value].length;
          const lines = value ? value.split(/\r?\n/).length : 0;
          const bytes = new TextEncoder().encode(value).length;
          const readMin = words ? Math.max(1, Math.ceil(words / 200)) : 0;
          let transformed = value.trim();
          if (textAction === "clean") transformed = transformed.replace(/[^\S\n]+/g, " ").replace(/\n{3,}/g, "\n\n");
          else if (textAction === "upper") transformed = value.toLocaleUpperCase();
          else if (textAction === "lower") transformed = value.toLocaleLowerCase();
          else if (textAction === "title") transformed = value.toLocaleLowerCase().replace(/(^|[\s\-/(¿¡"'])(\p{L})/gu, (m, p, c) => p + c.toLocaleUpperCase());
          else if (textAction === "ascii") transformed = value.normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
          else if (textAction === "dedupe") {
            const seen = new Set();
            transformed = value.split(/\r?\n/).filter((ln) => { const k = ln.trim(); if (seen.has(k)) return false; seen.add(k); return true; }).join("\n");
          }
          const stats = t("util_text_result", { words, chars }) +
            msg(` · ${lines} líneas · ${bytes} B` + (readMin ? ` · ~${readMin} min lectura` : ""),
                ` · ${lines} lines · ${bytes} B` + (readMin ? ` · ~${readMin} min read` : ""));
          output = stats + (transformed ? "\n\n" + transformed : "");
        }
        if (key === "json") {
          if (!value.trim()) throw new Error(msg("Pega un texto JSON para formatear.", "Paste JSON text to format."));
          let parsed;
          try { parsed = JSON.parse(value); }
          catch (_e) { throw new Error(msg("JSON inválido: revisa comillas, comas y llaves.", "Invalid JSON: check quotes, commas, and braces.")); }
          output = jsonMode === "minify" ? JSON.stringify(parsed) : JSON.stringify(parsed, null, 2);
        }
        if (key === "hash") {
          if (!crypto?.subtle?.digest) throw new Error(t("util_input_error"));
          const bytes = new TextEncoder().encode(value);
          const digest = await crypto.subtle.digest(hashAlgo, bytes);
          const hex = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
          const exp = (hashVerify?.value || "").trim().toLowerCase();
          if (exp) {
            const ok = exp === hex;
            output = `${hex}\n\n` + (ok ? msg("Coincide exactamente.", "Exact match.") : msg("No coincide con la huella pegada.", "Does not match expected hash."));
          } else {
            output = hex;
          }
        }
        if (key === "password") {
          const base = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
          const chars = pwSymbols ? base + "!@#$%*-_+=?" : base;
          const chosen = [];
          const bound = 256 - (256 % chars.length);
          while (chosen.length < pwLen) {
            for (const n of crypto.getRandomValues(new Uint8Array(32))) {
              if (n < bound && chosen.length < pwLen) chosen.push(chars[n % chars.length]);
            }
          }
          const bits = Math.round(pwLen * Math.log2(chars.length));
          output = `${chosen.join("")}\n\n${pwLen} ${msg("caracteres", "chars")} · ~${bits} bits ${msg("de entropía", "entropy")}`;
        }
        if (key === "base64") {
          const trimmed = value.trim();
          if (!trimmed) {
            output = "";
          } else if (b64Mode === "encode") {
            output = encodeB64(value);
          } else if (b64Mode === "decode") {
            let dec = null;
            try { dec = decodeB64(trimmed); } catch (_e) { dec = null; }
            if (!dec) throw new Error(msg("Base64 inválido o no es texto UTF-8.", "Invalid Base64 or non-UTF-8 text."));
            output = dec.text;
          } else {
            let decoded = null;
            if (trimmed.length >= 8 || trimmed.includes("=") || /[+/]/.test(trimmed)) {
              try {
                const candidate = decodeB64(trimmed);
                if (candidate && !/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/.test(candidate.text) && encodeB64(candidate.text) === candidate.clean) {
                  decoded = candidate.text;
                }
              } catch (_e) { decoded = null; }
            }
            output = decoded !== null ? decoded : encodeB64(value);
          }
        }
        if (key === "url") {
          const raw = value.trim();
          if (!raw) throw new Error(msg("Pega un enlace http:// o https://.", "Paste an http:// or https:// link."));
          let url;
          try { url = new URL(raw); } catch (_e) { throw new Error(msg("Enlace no válido. Debe empezar con https:// o http://.", "Invalid URL. Must start with https:// or http://.")); }
          if (!["https:", "http:"].includes(url.protocol)) throw new Error(msg("Solo se admiten enlaces http:// o https://.", "Only http:// or https:// links are allowed."));
          if (url.username || url.password) throw new Error(msg("Quita usuario y contraseña del enlace.", "Remove username and password from the URL."));
          let removed = 0;
          for (const name of [...url.searchParams.keys()]) {
            if (/^(utm_|fbclid$|gclid$|yclid$|msclkid$|dclid$|mc_cid$|mc_eid$|igshid$|si$|ref$|ref_src$|ref_url$|spm$|feature$|pp$|share_id$|_ga$|_gl$|tt_from$|sender_device$|is_from_webapp$)/i.test(name)) {
              url.searchParams.delete(name);
              removed++;
            }
          }
          output = url.href + (removed ? msg(`\n\n${removed} rastreador(es) eliminado(s).`, `\n\n${removed} tracker(s) removed.`) : msg("\n\nSin rastreadores detectados.", "\n\nNo trackers detected."));
        }
        if (key === "percent") {
          const values = value.trim().split(/[\s;]+/).map((n) => Number(n.replace(",", ".")));
          if (values.length === 3 && values.every(Number.isFinite) && values[0] !== 0) {
            const [a, b, c] = values;
            output = msg(`Regla de tres: si ${fmtNum(a)} → ${fmtNum(b)}, entonces ${fmtNum(c)} → ${fmtNum((b * c) / a, 4)}`,
                         `Rule of three: if ${fmtNum(a)} → ${fmtNum(b)}, then ${fmtNum(c)} → ${fmtNum((b * c) / a, 4)}`);
          } else if (values.length === 2 && values.every(Number.isFinite)) {
            const [amount, percent] = values, part = amount * percent / 100;
            output = t("util_percent_result", { percent, part, down: amount - part, up: amount + part });
          } else {
            throw new Error(msg("Escribe 2 números (250 15) para % o 3 (a b c) para regla de tres.", "Enter 2 numbers (250 15) for % or 3 (a b c) for rule of three."));
          }
        }
        if (key === "timestamp") {
          const raw = value.trim();
          const two = raw ? raw.split(/\s{2,}|\n+|\s+a\s+|\s+to\s+/i).filter(Boolean) : [];
          if (two.length === 2 && Number.isFinite(Date.parse(two[0])) && Number.isFinite(Date.parse(two[1]))) {
            const diffMs = Math.abs(Date.parse(two[1]) - Date.parse(two[0]));
            const days = diffMs / 86400000;
            output = msg(`Diferencia: ${fmtNum(days, 2)} días (${fmtNum(days / 7, 2)} semanas · ${fmtNum(diffMs / 3600000, 1)} h)`,
                         `Difference: ${fmtNum(days, 2)} days (${fmtNum(days / 7, 2)} weeks · ${fmtNum(diffMs / 3600000, 1)} h)`);
          } else {
            let ms;
            if (!raw) ms = Date.now();
            else if (/^-?\d{1,13}$/.test(raw)) {
              const num = Number(raw);
              ms = Math.abs(num) >= 1e11 ? num : num * 1000;
            } else {
              ms = Date.parse(raw);
              if (!Number.isFinite(ms)) throw new Error(msg("Usa epoch (1700000000), fecha ISO (2026-12-04) o 2 fechas en líneas distintas.", "Use epoch (1700000000), ISO date (2026-12-04), or 2 dates on separate lines."));
            }
            const d = new Date(ms);
            if (!Number.isFinite(d.getTime())) throw new Error(msg("Fecha fuera de rango.", "Timestamp out of range."));
            output = t("util_timestamp_now", { ms: String(ms), s: String(Math.trunc(ms / 1000)), iso: d.toISOString() }) +
              `\n${msg("Hora local", "Local time")}: ${localDateFmt(d)}`;
          }
        }
        if (key === "color") {
          const raw = value.trim();
          let r, g, b;
          if (/^#?[0-9a-fA-F]{3}$/.test(raw)) {
            const h3 = raw.replace("#", "");
            r = parseInt(h3[0] + h3[0], 16); g = parseInt(h3[1] + h3[1], 16); b = parseInt(h3[2] + h3[2], 16);
          } else if (/^#?[0-9a-fA-F]{6}$/.test(raw)) {
            const hex = raw.replace("#", "");
            r = parseInt(hex.slice(0, 2), 16); g = parseInt(hex.slice(2, 4), 16); b = parseInt(hex.slice(4, 6), 16);
          } else {
            const m = raw.match(/^(?:rgb\s*\(\s*)?(\d+)\s*[,;\s]\s*(\d+)\s*[,;\s]\s*(\d+)\s*\)?$/i);
            if (!m) throw new Error(msg("Usa #rrggbb, #rgb o tres valores 0–255 (ej. 15 130 114).", "Use #rrggbb, #rgb, or three 0–255 values (e.g. 15 130 114)."));
            r = +m[1]; g = +m[2]; b = +m[3];
            if ([r, g, b].some((n) => n < 0 || n > 255)) throw new Error(msg("Cada canal RGB debe estar entre 0 y 255.", "Each RGB channel must be between 0 and 255."));
          }
          const hex = "#" + [r, g, b].map((n) => n.toString(16).padStart(2, "0")).join("");
          const [hh, ss, ll] = rgbToHsl(r, g, b);
          const lum = relLum(r, g, b);
          const cw = (1.05) / (lum + 0.05), cb = (lum + 0.05) / 0.05;
          const badge = (c) => c >= 7 ? "AAA" : c >= 4.5 ? "AA" : msg("bajo", "low");
          if (swatch) { swatch.style.backgroundColor = hex; swatch.hidden = false; }
          output = t("util_color_result", { hex, r, g, b }) +
            ` · HSL(${hh}°, ${ss}%, ${ll}%)\n` +
            msg(`Contraste WCAG: blanco ${cw.toFixed(2)}:1 (${badge(cw)}) · negro ${cb.toFixed(2)}:1 (${badge(cb)})`,
                `WCAG contrast: white ${cw.toFixed(2)}:1 (${badge(cw)}) · black ${cb.toFixed(2)}:1 (${badge(cb)})`);
        }
        if (key === "uuid") {
          output = (crypto.randomUUID && crypto.randomUUID()) || "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
            const r = crypto.getRandomValues(new Uint8Array(1))[0] & 15;
            const v = c === "x" ? r : (r & 0x3) | 0x8;
            return v.toString(16);
          });
        }
        if (key === "slug") {
          output = value.normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
            .toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 120) || "item";
        }
        if (key === "jwt") {
          const parts = value.trim().split(".");
          if (parts.length < 2 || !parts[0] || !parts[1]) {
            throw new Error(msg("JWT inválido: debe tener al menos header.payload.", "Invalid JWT: must have at least header.payload."));
          }
          const decode = (part) => {
            const b64 = part.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((part.length + 3) % 4);
            const binary = atob(b64);
            const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
            return JSON.parse(new TextDecoder().decode(bytes));
          };
          try {
            output = JSON.stringify({ header: decode(parts[0]), payload: decode(parts[1]), note: t("util_jwt_note") }, null, 2);
          } catch (_e) {
            throw new Error(msg("No se pudo decodificar el JWT (Base64URL o JSON inválido).", "Could not decode JWT (invalid Base64URL or JSON)."));
          }
        }
        result.textContent = output;
      } catch (err) {
        result.classList.add("is-error");
        result.setAttribute("role", "alert");
        result.textContent = (err && err.message && err.message.length > 6) ? err.message : t("util_input_error");
        // Tie the message to the fields it complains about (audit P3-20);
        // a generic system failure is not the reader's input fault.
        if (err && err.message && err.message !== t("util_input_error")) {
          const fields = utilFields();
          fields.forEach((node) => {
            node.setAttribute("aria-invalid", "true");
            node.setAttribute("aria-describedby", "util-result");
          });
          if (fields[0]) fields[0].focus();
        }
      } finally {
        run.disabled = false;
      }
    } }, key === "password" ? msg("Generar otra", "Generate another") : key === "qr" ? msg("Generar QR", "Generate QR") : t("util_run"));

    const copyBtn = h("button", { class: "btn ghost small", onclick: () => {
      if (!result.textContent) return;
      const toCopy = key === "password" ? result.textContent.split("\n")[0] : key === "url" ? result.textContent.split("\n")[0] : result.textContent;
      copyText(toCopy);
    } }, icon("copy"), t("copy"));
    const exportBtn = h("button", { class: "btn ghost small", onclick: () => {
      if (key === "qr" && lastSvg) {
        exportSheet(new Blob([lastSvg], { type: "image/svg+xml;charset=utf-8" }), "michiflin-qr.svg");
      } else {
        exportSheet(new Blob([result.textContent || ""], { type: "text/plain" }), key + ".txt");
      }
    } }, icon("share"), key === "qr" ? msg("Exportar SVG", "Export SVG") : t("export"));

    const hideMainInput = ["password", "uuid", "data", "split"].includes(key);
    add(root, h("section", { class: "card local-tool-card utility-workspace" }, h("h2", {}, t(title)),
      h("div", { class: "stack utility-body" },
        h("p", { class: "muted small" }, key === "json" ? msg("Valida, formatea o minifica JSON", "Validate, format or minify JSON") : t(hint)),
        ...extraControls,
        hideMainInput ? null : input,
        hashVerify ? labelled(msg("Huella esperada (opcional)", "Expected hash (optional)"), hashVerify) : null,
        run,
        qrPreview,
        swatch,
        result,
        h("div", { class: "row wrap" }, copyBtn, exportBtn))));

    // Auto-compute helpful initial result for instant zero-friction utilities
    if (key === "password" || key === "data") setTimeout(() => { if (run.isConnected) run.click(); }, 0);
    return root;
  },
};
