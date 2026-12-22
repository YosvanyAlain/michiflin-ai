"""Grupo 4 (mini-app): accesibilidad, CSP/borrado local, rendimiento, compat.

Static checks only: no browser is available in this VM, so nothing here
claims browser-green. Contrast is verified by calculation from the CSS
values themselves; layout/focus behaviour still needs the browser suites.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "webxdc"


def read(rel):
    return (APP / rel).read_text()


def _lum(hex_color):
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _ratio(fg, bg):
    hi, lo = sorted((_lum(fg), _lum(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _blend(fg, alpha, bg):
    f = [int(fg.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(bg.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(round(alpha * x + (1 - alpha) * y) for x, y in zip(f, b))


# --- Commit 1: accessibility + filekit quota chip ---------------------------

def test_navigation_moves_focus_to_title():
    html = read("index.html")
    assert '<h1 id="title" tabindex="-1"></h1>' in html
    app = read("app.js")
    for nav in ("function goTab(tab) {\n  pendingTitleFocus = true;",
                "function go(view, params = {}) {\n  pendingTitleFocus = true;",
                "function swap(view, params = {}) {\n  pendingTitleFocus = true;",
                "function back() {\n  pendingTitleFocus = true;"):
        assert nav in app, nav
    assert '$("#title").focus({ preventScroll: true })' in app
    # Chat redraw restores focus to the same control of the same message.
    assert "activeBubble" in app and "data-message-id" in app


def test_accessible_names_for_controls():
    app = read("app.js")
    # field() mirrors placeholder into aria-label; select() takes a label.
    assert '"aria-label": props.placeholder' in app
    assert "function select(value, options, onchange, label" in app
    for key in ("translate_source", "translate_target"):
        assert f't("{key}")' in app
    assert 't("nav_primary")' in app
    assert '"aria-controls": bodyId' in app  # foldSection
    assert 'role: "progressbar"' in app and '"aria-valuenow"' in app  # bar()
    # Segmented: roving tabindex + arrow keys, role=tab kept for browser tests.
    assert 'role: "tablist"' in app and '"ArrowRight"' in app and "tabIndex" in app
    for rel, key in (("coder.js", "coder_model"), ("notifications.js", "notification_filter")):
        assert f't("{key}")' in read(rel), rel
    for lang in ("es", "en"):
        table = read(f"i18n/{lang}.js")
        for key in ("nav_primary", "translate_source", "translate_target",
                    "notification_filter", "kit_quota_storage", "kit_quota_used",
                    "kit_quota_entries", "kit_quota_ops"):
            assert re.search(rf"^\s+{key}:", table, re.M), (lang, key)


def test_contrast_text_on_tints_and_weather():
    # --accent-strong on --accent-soft over the surface, both themes: AA.
    assert _ratio("#0a6a60", _blend("#0e8577", 0.10, "#ffffff")) >= 4.5
    assert _ratio("#5fd0c0", _blend("#2bb5a3", 0.16, "#111e1d")) >= 4.5
    css = read("app.css")
    for selector in (".btn.tonal", ".chip.action", ".chip.tonal", ".mode-btn.on"):
        rule = re.search(re.escape(selector) + r" \{[^}]*\}", css).group(0)
        assert "color: var(--accent-strong)" in rule, selector
    # Every weather-banner gradient stop keeps white text at AA.
    for scene in ("clear", "partly", "cloudy", "fog", "snow"):
        block = re.search(
            rf'\.weather-banner\[data-weather-scene="{scene}"\][^{{]*\{{([^}}]*)\}}', css)
        assert block, scene
        stops = re.findall(r"#[0-9a-f]{6}", block.group(1))
        assert stops and all(_ratio("#ffffff", stop) >= 4.5 for stop in stops), (scene, stops)
    # Changelog badges, light and dark.
    assert _ratio("#1d4ed8", _blend("#3b82f6", 0.15, "#ffffff")) >= 4.5
    assert _ratio("#92400e", _blend("#f59e0b", 0.16, "#ffffff")) >= 4.5
    assert _ratio("#93c5fd", _blend("#3b82f6", 0.15, "#111e1d")) >= 4.5
    assert _ratio("#fbbf24", _blend("#f59e0b", 0.16, "#111e1d")) >= 4.5


def test_touch_targets_at_least_24px():
    css = read("app.css")
    assert ".btn.tiny { min-height: 36px;" in css
    assert ".chip { min-height: 36px;" in css
    assert ".switch::before { content: \"\"; position: absolute; inset: -8px 0; }" in css
    wave7 = read("styles/wave7.css")
    assert "width: 24px; height: 24px" in wave7  # tour-dot hit area
    assert ".tour-dot.active::after { width: 22px;" in wave7  # drawn dot unchanged


def test_filekit_quota_chip_is_additive_and_validated():
    kit = read("filekit.js")
    assert "view.quota" in kit and "kit-quota" in kit
    for key in ("kit_quota_storage", "kit_quota_used", "kit_quota_entries", "kit_quota_ops"):
        assert f't("{key}"' in kit, key
    # Malformed numbers render as 0, never NaN; missing quota renders nothing.
    assert "Number.isFinite(Number(value))" in kit
    assert 'if (!quota || "object" != typeof quota) return fill(quotaBox);' in kit


# --- Commit 2: document CSP + complete local wipe ---------------------------

def test_document_csp_covers_own_resources_only():
    html = read("index.html")
    meta = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html)
    assert meta, "meta CSP missing"
    # CSP must precede every script/style it governs.
    assert meta.start() < html.index("<style>") and meta.start() < html.index("<script")
    directives = {}
    for part in meta.group(1).split(";"):
        tokens = part.split()
        if tokens:
            directives[tokens[0]] = tokens[1:]
    assert directives["default-src"] == ["'none'"]
    # Inline boot/recovery scripts and styles exist, so unsafe-inline stays
    # until they move to files; no eval, no external origin anywhere.
    assert "<script>\n(function()" in html and "<style>" in html
    assert directives["script-src"] == ["'self'", "'unsafe-inline'"]
    assert directives["style-src"] == ["'self'", "'unsafe-inline'"]
    assert "'unsafe-eval'" not in meta.group(1)
    assert "http:" not in meta.group(1) and "https:" not in meta.group(1)
    assert "*" not in meta.group(1)
    # Own resources: package scripts/styles/avatar are 'self'; reader and
    # preview media are data:/blob:; Coder preview is a srcdoc frame.
    for src in re.findall(r'<script src="([^"]+)"', html):
        assert not re.match(r"[a-z]+:", src), src
    for href in re.findall(r'<link rel="stylesheet" href="([^"]+)"', html):
        assert not re.match(r"[a-z]+:", href), href
    assert set(directives["img-src"]) == {"'self'", "data:", "blob:"}
    assert set(directives["media-src"]) == {"data:", "blob:"}
    assert "'self'" in directives["frame-src"]  # coder srcdoc preview
    assert directives["connect-src"] == ["'self'"]  # host bridge variants
    assert directives["object-src"] == ["'none'"]
    assert directives["base-uri"] == ["'none'"]
    assert directives["form-action"] == ["'none'"]
    # The client really has no eval/fetch/WebSocket/worker to break.
    code = "\n".join(read(rel) for rel in (
        "app.js", "core.js", "coder.js", "live.js", "filekit.js", "utilities.js",
        "books.js", "notifications.js", "views/community.js", "views/help.js"))
    for forbidden in ("eval(", "new Function", "fetch(", "XMLHttpRequest",
                      "WebSocket", "EventSource", "sendBeacon", "new Worker"):
        assert forbidden not in code, forbidden


def test_complete_local_wipe_keeps_only_prefs_and_bridge():
    app = read("app.js")
    keep = re.search(r'const keep = new Set\(\[([^\]]+)\]\)', app).group(1)
    assert set(re.findall(r'"(mf\.[^"]+)"', keep)) == {
        "mf.prefs", "mf.pending", "mf.serial", "mf.botSession",
        "mf.intents", "mf.floors"}
    assert 'key.startsWith("mf.") && !keep.has(key)' in app
    assert "sessionStorage.clear()" in app
    assert 'wipe(t("wipe_all"), () => wipeAllLocal(), t("wipe_all_q"))' in app
    # In-memory copies are dropped too, and state is re-fetched from the bot
    # (the wipe itself sends/deletes nothing server-side).
    body = re.search(r"function wipeAllLocal\(\) \{(.*?)\n\}", app, re.S).group(1)
    assert "memo.clear()" in body and "hello(true)" in body
    assert "bridge.call" not in body
    for lang in ("es", "en"):
        table = read(f"i18n/{lang}.js")
        for key in ("wipe_all", "wipe_all_q"):
            assert re.search(rf"^\s+{key}:", table, re.M), (lang, key)
