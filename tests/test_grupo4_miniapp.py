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
    # Segmented: roving tabindex + arrow keys; radiogroup/radio since
    # audit P3-20 (it owns no tabpanel, so tablist/tab was a false promise).
    assert 'role: "radiogroup"' in app and 'role: "radio"' in app
    assert '"ArrowRight"' in app and "tabIndex" in app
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
    # .btn.tonal/.chip.tonal/.mode-btn were dead CSS, pruned in phase C;
    # .chip.action is the live carrier of this contrast rule.
    for selector in (".chip.action", ".activity"):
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
    assert ".icon-btn.tiny { width: 36px; height: 36px;" in css
    # Interactive chips meet the 44px platform guideline (phase C);
    # static status chips keep the compact 36px base.
    assert ".chip { min-height: 36px;" in css
    assert "button.chip, a.chip { min-height: 44px; }" in css
    assert ".top .icon-btn { width: 44px; height: 44px; }" in css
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
    # Boot/recovery/language loaders are external files (audit P2-10), so
    # script-src needs no unsafe-inline; the boot <style> and style
    # attributes still do. No eval, no external origin anywhere.
    assert "<script>" not in html and "<style>" in html
    assert directives["script-src"] == ["'self'"]
    assert directives["style-src"] == ["'self'", "'unsafe-inline'"]
    assert "'unsafe-eval'" not in meta.group(1)
    # The Playwright harness evaluates strings and spawns the archive
    # worker. WebKit ignores bypass_csp, so the harness serves its own
    # copy of the document with the CSP meta stripped instead of
    # weakening the production policy above.
    from tests.browser_harness import strip_document_csp
    stripped = strip_document_csp(html)
    assert "Content-Security-Policy" not in stripped
    assert "Content-Security-Policy" in html  # production untouched
    for harness in ("test_webxdc_browser.py", "test_android_startup.py"):
        assert "relax_served_copy(root)" in (ROOT / "tests" / harness).read_text()
    assert "strip_document_csp" in (ROOT / "tests" / "test_filekit_store.py").read_text()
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
        "books.js", "notifications.js", "views/community.js", "views/help-catalog.js", "views/help.js"))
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


# --- Commit 3: lazy parse, one language, splash, dead CSS -------------------

LAZY_SCRIPTS = ("qr.js", "filekit-path.js", "vendor/noble/filekit-crypto.js",
                "filekit.js", "utilities.js", "components/changelog.js",
                "components/onboarding.js", "views/help-catalog.js", "views/help.js")


def test_initial_parse_defers_unused_modules():
    html = read("index.html")
    loaded = re.findall(r'<script[^>]*src="([^"]+)"', html)
    # Boot loaders (classic, in document order) plus the deferred shell.
    assert loaded == ["boot-theme.js", "boot-recovery.js", "boot-paint.js",
                      "boot-lang.js", "webxdc.js", "i18n/index.js", "core.js",
                      "app.js", "notifications.js"], loaded
    assert html.count("<script defer src=") == 5
    for src in LAZY_SCRIPTS:
        assert f'<script defer src="{src}"' not in html
        assert (APP / src).exists(), src  # still shipped for on-demand load
    app = read("app.js")
    # Every lazy module has a first-use loader.
    for needle in ('installLazyView("help", ["views/help-catalog.js", "views/help.js"]',
                   'installLazyView("changelog", ["components/changelog.js"]',
                   'ensureScript("components/onboarding.js")',
                   'ensureScript("utilities.js")', 'ensureScript("qr.js")',
                   '"vendor/noble/filekit-crypto.js", "filekit.js"'):
        assert needle in app, needle
    # Returning users parse neither onboarding nor changelog at startup.
    assert "if (!tourPending && !changelogPending) return;" in app
    # Version constants moved to always-loaded core.
    assert 'var APP_VERSION = "6.2.16";' in read("core.js")
    assert "var APP_VERSION" not in read("components/changelog.js")
    # Initial parse budget: shell + one dictionary + the stylesheets the
    # document actually loads. community.css is deferred with its view
    # (phase C), so it must not be in the document or the budget.
    styles = re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)
    assert styles == ["app.css", "styles/wave7.css", "styles/prism.css"], styles
    assert 'installLazyView("community", ["views/community.js"], "home", "community_title", "", ["styles/community.css"])' in app
    assert 'installLazyView("feedback", ["views/community.js"], "settings", "feedback_title", "", ["styles/community.css"])' in app
    assert "function ensureStyle(href)" in read("core.js")
    shell = sum((APP / src).stat().st_size for src in loaded if (APP / src).exists())
    one_language = max((APP / f"i18n/{lang}.js").stat().st_size for lang in ("es", "en"))
    startup_css = sum((APP / href).stat().st_size for href in styles)
    # 2026-12-24: +11 KB Prism redesign layer (styles/prism.css) and the
    # help/notification batch grew the shell; budget raised accordingly.
    assert shell + one_language + startup_css < 740_000, shell + one_language + startup_css


def test_single_language_loading_and_fallback():
    html = read("index.html")
    assert 'node.src = "i18n/" + lang + ".js";' in read("boot-lang.js")
    assert '<script defer src="i18n/es.js">' not in html
    assert '<script defer src="i18n/en.js">' not in html
    core = read("core.js")
    assert "function ensureLanguage(code)" in core
    assert 'ensureScript("i18n/" + wanted + ".js")' in core
    # t() falls back to the other loaded dictionary instead of the raw key.
    assert "I18N[other][key]" in core
    app = read("app.js")
    # Boot waits for the dictionary; language switch loads before rendering.
    assert "ensureLanguage(lang()).then(startBoot).catch(startBoot);" in app
    assert "ensureLanguage(lang()).then(apply).catch(apply);" in app
    for lang in ("es", "en"):
        assert re.search(r"^\s+changelog_title:", read(f"i18n/{lang}.js"), re.M)


def test_splash_has_no_forced_wait_and_dead_css_removed():
    app = read("app.js")
    assert "720" not in app.split("function finishStartup()")[1].split("function boot()")[0]
    assert 'boot.classList.add("is-leaving")' in app
    css = read("app.css")
    assert css.count("@keyframes slide") == 1
    assert "translate3d(-110%, 0, 0)" in css  # the definition that used to win
    assert css.count(".row.wrap { flex-wrap: wrap; }") == 1
    assert css.count(".stat.warn b { color: var(--warn); }") == 1


# --- Commit 4: compat/ inventory guards (no deletion) ------------------------

def test_compat_inventory_covers_every_snapshot():
    import hashlib
    import json

    compat = ROOT / "michiflin" / "compat"
    inventory = (ROOT / "docs" / "COMPAT_INVENTORY.md").read_text()
    app_compat = (ROOT / "michiflin" / "app_compat.py").read_text()
    dirs = sorted(p.name for p in compat.iterdir() if p.is_dir())
    assert dirs, "compat snapshots missing"
    for name in dirs:
        # Documented and referenced: no orphan snapshot, none undocumented.
        assert f"`{name}/`" in inventory, name
        assert f'"{name}"' in app_compat, name
        manifest = json.loads((compat / name / "manifest.json").read_text())
        retained = [str(p.relative_to(compat / name))
                    for p in (compat / name).rglob("*") if p.is_file()]
        # Nothing retained beyond the manifest (nothing safely deletable).
        assert set(retained) - {"manifest.json"} <= set(manifest), name
    # Registered snapshots keep only their manifest in-tree.
    for name in ("e8a104c", "ec7e67e", "pre-refresh"):
        assert [p.name for p in (compat / name).iterdir()] == ["manifest.json"]
    # Registries match the hashes pinned in app_compat.py.
    for filename, pinned in (
            ("known-builds.json",
             "282a177ae427159bb09e739bfe609ef9614a8d53b0d694c1ff30121cedcd7104"),
            ("ui-release-builds.json",
             "7d9cb4058b5288ba22afb68ed4ae0d8e94dda4f8584023e7a628b64ce7875f04")):
        raw = (compat / filename).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == pinned, filename
        assert pinned in app_compat, filename
        assert filename in inventory


def test_boot_language_race_cannot_render_raw_keys():
    html = read("index.html")
    core = read("core.js")
    # The dynamically inserted dictionary script marks itself loaded and is
    # tracked as lazy, so ensureScript waits for execution instead of
    # treating the mere tag as proof and rendering raw i18n keys.
    assert 'node.dataset.lazySrc = node.src' in read("boot-lang.js")
    assert 'node.dataset.loaded = "1"' in read("boot-lang.js")
    assert "existing.dataset.loaded" in core
    assert "typeof I18N_ES" in core and "typeof I18N_EN" in core


def test_inline_notice_is_provisional_until_paint_even_during_view_fade():
    app = read("app.js")
    # Coder/chat/download replies can land while the view is still fading
    # in (viewReady false). They must still enter pending-paint so no badge
    # shows before the reply paints, and leaving publishes them unread.
    # The same holds while the boot mark is fading out (app unlocked, reply
    # on screen); a real cover (sheet/intro/hidden) still badges at once.
    assert "item.observeInPlace = !!(item.unread && inline && samePlace(target) && (resultsVisible() || coveredOnlyByLeavingBoot()));" in app
    assert 'boot.classList.contains("is-leaving")' in app
    assert "item.observeInPlace = !!(item.unread && inline && samePlace(target));" not in app
    assert "item.observeInPlace = !!(item.unread && inline && viewVisible);" not in app
