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
    ];
    const root = h("div", { class: "stack local-utilities" });
    add(root, h("p", { class: "note" }, icon("shield"), t("util_privacy_note")));
    if (!selected) {
      root.classList.add("utility-grid");
      for (const [key, title, hint] of items) {
        add(root, h("button", { class: "card utility-tile", onclick: () => go("tools", { tool: "local:" + key }) },
          icon(key === "hash" || key === "password" ? "shield" : key === "url" ? "web" : "tools"),
          h("b", {}, t(title)), h("small", { class: "muted" }, t(hint))));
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
            const bytes = new TextEncoder().encode(value);
            let binary = "";
            for (let offset = 0; offset < bytes.length; offset += 8192)
              binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
            output = btoa(binary);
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
          result.textContent = output;
        } catch (_err) {
          result.textContent = t("util_input_error");
        } finally {
          run.disabled = false;
        }
      } }, t("util_run"));
      add(root, h("section", { class: "card local-tool-card utility-workspace" }, h("h2", {}, t(title)),
        h("div", { class: "stack utility-body" }, h("p", { class: "muted small" }, t(hint)), key === "password" ? null : input, run, result,
          h("button", { class: "btn ghost small", onclick: () => exportSheet(new Blob([result.textContent], { type: "text/plain" }), key + ".txt") }, icon("share"), t("export")))));
    }
    return root;
  },
};
