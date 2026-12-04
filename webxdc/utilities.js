"use strict";
// Deliberately local: no AI, API keys, mail, uploads or persistent input history.
window.LocalUtilities = {
  mount(selected = "") {
    const es = () => (typeof lang === "function" ? lang() !== "en" : true);
    const msg = (s, e) => (es() ? s : e);
    const items = [
      ["text", "util_text_title", "util_text_hint", "textdoc", "teal"],
      ["json", "util_json_title", "util_json_hint", "braces", "indigo"],
      ["hash", "util_hash_title", "util_hash_hint", "hash", "amber"],
      ["password", "util_password_title", "util_password_hint", "key", "emerald"],
      ["base64", "util_base64_title", "util_base64_hint", "encode", "violet"],
      ["url", "util_url_title", "util_url_hint", "link", "sky"],
      ["percent", "util_percent_title", "util_percent_hint", "percent", "amber"],
      ["uuid", "util_uuid_title", "util_uuid_hint", "fingerprint", "teal"],
      ["timestamp", "util_timestamp_title", "util_timestamp_hint", "timer", "blue"],
      ["slug", "util_slug_title", "util_slug_hint", "slug", "sky"],
      ["color", "util_color_title", "util_color_hint", "palette", "rose"],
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
    const root = h("div", { class: "stack local-utilities" });
    if (!selected) {
      add(root, h("p", { class: "note compact-note" }, icon("shield"), t("util_privacy_note")));
      const grid = h("div", { class: "utility-grid", "data-count": String(items.length) });
      for (const [key, title, hint, ic, tone] of items) {
        add(grid, h("button", { class: "card utility-tile", "data-tone": tone, onclick: () => go("tools", { tool: "local:" + key }) },
          icon(ic), h("b", {}, t(title)), h("small", { class: "muted" }, key === "json" ? msg("Valida e indenta JSON", "Validate & format JSON") : t(hint))));
      }
      add(root, grid);
      return root;
    }
    for (const [key, title, hint] of items.filter((item) => item[0] === selected)) {
      const input = h("textarea", { class: "input", rows: 3, maxlength: 100000, placeholder: key === "json" ? '{"clave": "valor"}' : t(hint) });
      const swatch = key === "color" ? h("div", { class: "color-swatch", hidden: true }) : null;
      const result = h("pre", { class: "local-tool-result", tabindex: "0" });
      let b64Mode = "auto";
      const b64Bar = key === "base64" ? segmented("auto", [
        ["auto", msg("Auto", "Auto")],
        ["encode", msg("Codificar", "Encode")],
        ["decode", msg("Decodificar", "Decode")],
      ], (v) => { b64Mode = v; }) : null;
      const run = h("button", { class: "btn primary small", onclick: async () => {
        run.disabled = true;
        result.classList.remove("is-error");
        if (swatch) swatch.hidden = true;
        try {
          const value = input.value;
          let output = "";
          if (key === "text") {
            output = t("util_text_result", {
              words: (value.trim().match(/\S+/gu) || []).length,
              chars: [...value].length,
            }) + (value.trim() ? "\n\n" + value.trim().replace(/[^\S\n]+/g, " ") : "");
          }
          if (key === "json") {
            if (!value.trim()) throw new Error(msg("Pega un texto JSON para formatear.", "Paste JSON text to format."));
            try { output = JSON.stringify(JSON.parse(value), null, 2); }
            catch (_e) { throw new Error(msg("JSON inválido: revisa comillas, comas y llaves.", "Invalid JSON: check quotes, commas, and braces.")); }
          }
          if (key === "hash") {
            if (!crypto?.subtle?.digest) throw new Error(t("util_input_error"));
            const bytes = new TextEncoder().encode(value);
            const digest = await crypto.subtle.digest("SHA-256", bytes);
            output = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
          }
          if (key === "password") {
            const chars = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!@#$%*-_";
            const chosen = [];
            const bound = 256 - (256 % chars.length);
            while (chosen.length < 24) {
              for (const n of crypto.getRandomValues(new Uint8Array(32))) {
                if (n < bound && chosen.length < 24) chosen.push(chars[n % chars.length]);
              }
            }
            output = chosen.join("");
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
            for (const name of [...url.searchParams.keys()]) {
              if (/^(utm_|fbclid$|gclid$|mc_cid$|mc_eid$|igshid$|si$)/i.test(name)) url.searchParams.delete(name);
            }
            output = url.href;
          }
          if (key === "percent") {
            const values = value.trim().split(/[\s;]+/).map((n) => Number(n.replace(",", ".")));
            if (values.length !== 2 || !values.every(Number.isFinite)) {
              throw new Error(msg("Escribe dos números separados por espacio. Ej.: 250 15", "Enter two numbers separated by a space. E.g.: 250 15"));
            }
            const [amount, percent] = values, part = amount * percent / 100;
            output = t("util_percent_result", { percent, part, down: amount - part, up: amount + part });
          }
          if (key === "uuid") {
            output = (crypto.randomUUID && crypto.randomUUID()) || "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
              const r = crypto.getRandomValues(new Uint8Array(1))[0] & 15;
              const v = c === "x" ? r : (r & 0x3) | 0x8;
              return v.toString(16);
            });
          }
          if (key === "timestamp") {
            const raw = value.trim();
            if (!raw) {
              const now = Date.now();
              output = t("util_timestamp_now", { ms: String(now), s: String(Math.floor(now / 1000)), iso: new Date(now).toISOString() });
            } else if (/^-?\d{1,13}$/.test(raw)) {
              const num = Number(raw);
              const ms = Math.abs(num) >= 1e11 ? num : num * 1000;
              const d = new Date(ms);
              if (!Number.isFinite(d.getTime())) throw new Error(msg("Fecha fuera de rango.", "Timestamp out of range."));
              output = t("util_timestamp_now", { ms: String(ms), s: String(Math.trunc(ms / 1000)), iso: d.toISOString() });
            } else {
              const ms = Date.parse(raw);
              if (!Number.isFinite(ms)) throw new Error(msg("Usa epoch (ej. 1700000000) o fecha ISO (2026-12-04).", "Use epoch (e.g. 1700000000) or ISO date (2026-12-04)."));
              output = t("util_timestamp_now", { ms: String(ms), s: String(Math.floor(ms / 1000)), iso: new Date(ms).toISOString() });
            }
          }
          if (key === "slug") {
            output = value.normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
              .toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 120) || "item";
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
            if (swatch) { swatch.style.backgroundColor = hex; swatch.hidden = false; }
            output = t("util_color_result", { hex, r, g, b });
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
              const header = decode(parts[0]);
              const payload = decode(parts[1]);
              output = JSON.stringify({ header, payload, note: t("util_jwt_note") }, null, 2);
            } catch (_e) {
              throw new Error(msg("No se pudo decodificar el JWT (Base64URL o JSON inválido).", "Could not decode JWT (invalid Base64URL or JSON)."));
            }
          }
          result.textContent = output;
        } catch (err) {
          result.classList.add("is-error");
          result.textContent = (err && err.message && err.message.length > 6) ? err.message : t("util_input_error");
        } finally {
          run.disabled = false;
        }
      } }, t("util_run"));
      const actions = h("div", { class: "row wrap" },
        h("button", { class: "btn ghost small", onclick: () => { if (result.textContent) copyText(result.textContent); } }, icon("copy"), t("copy")),
        h("button", { class: "btn ghost small", onclick: () => exportSheet(new Blob([result.textContent || ""], { type: "text/plain" }), key + ".txt") }, icon("share"), t("export")));
      add(root, h("section", { class: "card local-tool-card utility-workspace" }, h("h2", {}, t(title)),
        h("div", { class: "stack utility-body" }, h("p", { class: "muted small" }, key === "json" ? msg("Valida e indenta JSON", "Validate & format JSON") : t(hint)),
          b64Bar, ["password", "uuid"].includes(key) ? null : input, run, swatch, result, actions)));
    }
    return root;
  },
};
