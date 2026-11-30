"use strict";
// Deliberately local: no AI, API keys, mail, uploads or persistent input history.
window.LocalUtilities = {
  mount(selected = "") {
    const items = [
      ["text", "util_text_title", "util_text_hint"],
      ["json", "util_json_title", "util_json_hint"],
      ["hash", "util_hash_title", "util_hash_hint"],
      ["password", "util_password_title", "util_password_hint"],
      ["base64", "util_base64_title", "util_base64_hint"],
      ["url", "util_url_title", "util_url_hint"],
      ["percent", "util_percent_title", "util_percent_hint"],
      ["uuid", "util_uuid_title", "util_uuid_hint"],
      ["timestamp", "util_timestamp_title", "util_timestamp_hint"],
      ["slug", "util_slug_title", "util_slug_hint"],
      ["color", "util_color_title", "util_color_hint"],
      ["jwt", "util_jwt_title", "util_jwt_hint"],
    ];
    const root = h("div", { class: "stack local-utilities" });
    add(root, h("p", { class: "note" }, icon("shield"), t("util_privacy_note")));
    if (!selected) {
      root.classList.add("utility-grid");
      for (const [key, title, hint] of items) {
        const ic = key === "hash" || key === "password" || key === "jwt" ? "shield"
          : key === "url" || key === "slug" ? "web"
          : key === "color" ? "camera"
          : key === "uuid" || key === "timestamp" ? "clock"
          : "tools";
        add(root, h("button", { class: "card utility-tile", onclick: () => go("tools", { tool: "local:" + key }) },
          icon(ic), h("b", {}, t(title)), h("small", { class: "muted" }, t(hint))));
      }
      return root;
    }
    for (const [key, title, hint] of items.filter((item) => item[0] === selected)) {
      const input = h("textarea", { class: "input", rows: 2, maxlength: 100000, placeholder: t(hint) });
      const result = h("pre", { class: "local-tool-result", tabindex: "0" });
      const run = h("button", { class: "btn primary small", onclick: async () => {
        run.disabled = true;
        try {
          const value = input.value;
          let output = "";
          if (key === "text") {
            output = t("util_text_result", {
              words: (value.trim().match(/\S+/gu) || []).length,
              chars: [...value].length,
            }) + "\n\n" + value.trim().replace(/[^\S\n]+/g, " ");
          }
          if (key === "json") output = JSON.stringify(JSON.parse(value), null, 2);
          if (key === "hash") {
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
            if (/^[A-Za-z0-9+/=\s]+$/.test(trimmed) && trimmed.length >= 4 && !trimmed.includes(" ")) {
              try {
                const binary = atob(trimmed.replace(/\s+/g, ""));
                const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
                output = new TextDecoder().decode(bytes);
              } catch (_e) {
                const bytes = new TextEncoder().encode(value);
                let binary = "";
                for (let offset = 0; offset < bytes.length; offset += 8192)
                  binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
                output = btoa(binary);
              }
            } else {
              const bytes = new TextEncoder().encode(value);
              let binary = "";
              for (let offset = 0; offset < bytes.length; offset += 8192)
                binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
              output = btoa(binary);
            }
          }
          if (key === "url") {
            const url = new URL(value.trim());
            if (!["https:", "http:"].includes(url.protocol) || url.username || url.password) throw new Error("URL");
            for (const name of [...url.searchParams.keys()]) {
              if (/^(utm_|fbclid$|gclid$|mc_cid$|mc_eid$)/i.test(name)) url.searchParams.delete(name);
            }
            output = url.href;
          }
          if (key === "percent") {
            const values = value.trim().split(/[\s;]+/).map((n) => Number(n.replace(",", ".")));
            if (values.length !== 2 || !values.every(Number.isFinite)) throw new Error("input");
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
            } else if (/^\d{10,13}$/.test(raw)) {
              const ms = raw.length <= 10 ? Number(raw) * 1000 : Number(raw);
              if (!Number.isFinite(ms)) throw new Error("input");
              output = new Date(ms).toISOString();
            } else {
              const ms = Date.parse(raw);
              if (!Number.isFinite(ms)) throw new Error("input");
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
            if (/^#?[0-9a-fA-F]{6}$/.test(raw)) {
              const hex = raw.replace("#", "");
              r = parseInt(hex.slice(0, 2), 16); g = parseInt(hex.slice(2, 4), 16); b = parseInt(hex.slice(4, 6), 16);
            } else {
              const m = raw.match(/(\d{1,3})\D+(\d{1,3})\D+(\d{1,3})/);
              if (!m) throw new Error("input");
              r = +m[1]; g = +m[2]; b = +m[3];
              if ([r, g, b].some((n) => n > 255)) throw new Error("input");
            }
            const hex = "#" + [r, g, b].map((n) => n.toString(16).padStart(2, "0")).join("");
            output = t("util_color_result", { hex, r, g, b });
          }
          if (key === "jwt") {
            const parts = value.trim().split(".");
            if (parts.length < 2) throw new Error("input");
            const decode = (part) => {
              const b64 = part.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((part.length + 3) % 4);
              const binary = atob(b64);
              const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
              return JSON.parse(new TextDecoder().decode(bytes));
            };
            const header = decode(parts[0]);
            const payload = decode(parts[1]);
            output = JSON.stringify({ header, payload, note: t("util_jwt_note") }, null, 2);
          }
          result.textContent = output;
        } catch (_err) {
          result.textContent = t("util_input_error");
        } finally {
          run.disabled = false;
        }
      } }, t("util_run"));
      const actions = h("div", { class: "row wrap" },
        h("button", { class: "btn ghost small", onclick: () => { if (result.textContent) copyText(result.textContent); } }, icon("copy"), t("copy")),
        h("button", { class: "btn ghost small", onclick: () => exportSheet(new Blob([result.textContent || ""], { type: "text/plain" }), key + ".txt") }, icon("share"), t("export")));
      add(root, h("section", { class: "card local-tool-card utility-workspace" }, h("h2", {}, t(title)),
        h("div", { class: "stack utility-body" }, h("p", { class: "muted small" }, t(hint)),
          ["password", "uuid"].includes(key) ? null : input, run, result, actions)));
    }
    return root;
  },
};
