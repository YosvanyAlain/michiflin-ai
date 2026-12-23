"""Fase A (P1) de la auditoría de la miniapp 2026-12-23: regresiones.

Static checks only (no browser in this VM): contrast is calculated with the
WCAG formula from the CSS values themselves, modelling tints/glazes/pills
as alpha blends over the surface underneath. Thresholds: 4.5:1 for text,
3:1 for meaningful icons.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "webxdc"


def read(rel):
    return (APP / rel).read_text()


CSS = read("app.css")


# --- WCAG helpers -----------------------------------------------------------

def _rgb(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _lum(rgb):
    def f(v):
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ratio(fg, bg):
    hi, lo = sorted((_lum(fg), _lum(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _blend(fg, alpha, bg):
    return tuple(round(alpha * x + (1 - alpha) * y) for x, y in zip(fg, bg))


WHITE = (255, 255, 255)


def _rgba(value):
    """'#rrggbb' or 'rgba(r, g, b, a)' -> (rgb, alpha)."""
    value = value.strip()
    if value.startswith("#"):
        return _rgb(value), 1.0
    m = re.fullmatch(r"rgba\(\s*(\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\s*\)", value)
    assert m, value
    return tuple(int(m.group(i)) for i in (1, 2, 3)), float(m.group(4))


def _vars(block):
    return {name: value.strip()
            for name, value in re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", block)}


def _block(selector):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    assert m, selector
    return m.group(1)


LIGHT = _vars(_block(":root"))
DARK = _vars(_block(':root[data-theme="dark"]'))
SYSTEM_DARK = _vars(_block(':root[data-theme="system"]'))


def _rule_bodies(selector, css=CSS):
    return re.findall(re.escape(selector) + r"\s*\{([^}]*)\}", css)


def _last_rule(selector, css=CSS, needle=None):
    # Later layers restyle layout without colour; the colour-bearing rule
    # is the one that decides contrast.
    bodies = _rule_bodies(selector, css)
    if needle:
        bodies = [body for body in bodies if needle in body]
    assert bodies, selector
    return bodies[-1]


# --- 1. CSS variables: none used-but-undefined (anti-recaída) ---------------

# Justified exceptions: used only with an explicit fallback, so the missing
# definition is the intended "no shadow" value, not a silent no-paint.
VAR_EXCEPTIONS = {"--shadow-sm"}


def test_every_css_variable_used_is_defined():
    used, defined = set(), set()
    for path in sorted(APP.rglob("*")):
        if path.suffix not in {".css", ".js", ".html"} or "vendor" in path.parts:
            continue
        text = path.read_text()
        used |= set(re.findall(r"var\(\s*(--[a-zA-Z0-9-]+)", text))
        defined |= set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", text))
        defined |= set(re.findall(r"""setProperty\(\s*["'](--[a-zA-Z0-9-]+)""", text))
    assert used - defined <= VAR_EXCEPTIONS, sorted(used - defined)
    # Every excepted use must carry its fallback.
    for name in VAR_EXCEPTIONS:
        for path in sorted(APP.rglob("*.css")):
            for use in re.findall(r"var\(\s*" + re.escape(name) + r"([^)]*)\)",
                                  path.read_text()):
                assert use.strip().startswith(","), (name, path)


def test_border_and_card_aliases_cover_themes():
    for variables in (LIGHT, DARK, SYSTEM_DARK):
        assert variables["--border"] == "var(--line)"
        assert variables["--card"] == "var(--surface)"
    # Styles override --line/--surface on the same root, so the alias
    # follows them without a per-style copy.
    assert "--line:" in _block(':root[data-style="material"]')
    assert "--surface:" in _block(':root[data-style="pearl"]')


# --- 2. Small text on semantic/accent tints ---------------------------------

def test_semantic_strong_text_on_tints():
    for variables, surface in ((LIGHT, "#ffffff"), (DARK, "#111e1d")):
        for tone in ("danger", "info"):
            strong = _rgb(variables[f"--{tone}-strong"])
            tint_rgb, tint_alpha = _rgba(variables[f"--{tone}-soft"])
            on_tint = _blend(tint_rgb, tint_alpha, _rgb(surface))
            assert _ratio(strong, on_tint) >= 4.5, (tone, surface)
            assert _ratio(strong, _rgb(variables["--bg"])) >= 4.5, (tone, "bg")
    for selector in (".chip.bad", ".note.bad", ".s-failed", ".danger-text",
                     ".failure", ".list-row.bad", ".bubble.error",
                     ".stat.bad b", ".share .badge.bad", ".log-level.bad"):
        assert "color: var(--danger-strong)" in _last_rule(selector, needle="color:"), selector
    assert "color: var(--info-strong)" in _last_rule(".note.info", needle="color:")
    community = read("styles/community.css")
    assert "color: var(--danger-strong" in _last_rule(
        '.fb-cat-tag[data-cat="bug"]', community)
    assert "color: var(--accent-strong)" in _last_rule(
        '.fb-cat-tag[data-cat="idea"]', community)


def test_accent_strong_text_on_tint_and_bg():
    for variables in (LIGHT, DARK):
        strong = _rgb(variables["--accent-strong"])
        soft_rgb, soft_alpha = _rgba(variables["--accent-soft"])
        on_tint = _blend(soft_rgb, soft_alpha, _rgb(variables["--surface"]))
        assert _ratio(strong, on_tint) >= 4.5
        assert _ratio(strong, _rgb(variables["--bg"])) >= 4.5
    for selector in (".activity", ".link", ".num",
                     ".s-downloading, .s-sending, .s-packing"):
        assert "color: var(--accent-strong)" in _last_rule(selector, needle="color: var(--accent"), selector


# --- 3. Pastel icons in the light theme -------------------------------------

def _icon_ratio(icon_rgb, tint_rgb, tint_alpha, surface):
    return _ratio(icon_rgb, _blend(tint_rgb, tint_alpha, surface))


def test_utility_and_settings_icons_light_and_dark():
    # Utility tones: colour from the per-theme palette, pastel tint behind.
    tones = re.findall(
        r'\.utility-tile\[data-tone="(\w+)"\] > \.ic:first-child '
        r'\{ color: var\(--icon-(\w+)\); background: rgba\((\d+), (\d+), (\d+), ([\d.]+)\)',
        CSS)
    assert {name for name, *_ in tones} == {
        "indigo", "amber", "emerald", "violet", "sky", "blue", "rose", "teal"}
    for name, icon, r, g, b, alpha in tones:
        tint = (int(r), int(g), int(b))
        light = _icon_ratio(_rgb(LIGHT[f"--icon-{icon}"]), tint,
                            float(alpha), WHITE)
        dark = _icon_ratio(_rgb(DARK[f"--icon-{icon}"]), tint,
                           float(alpha), _rgb("#111e1d"))
        assert light >= 3.0, (name, light)
        assert dark >= 3.0, (name, dark)
    # Settings tiles nth-child 2..9, same palette.
    settings = re.findall(
        r'\.settings-tile:nth-child\((\d)\) > \.ic:first-child '
        r'\{ color: var\(--icon-(\w+)\); background: rgba\((\d+), (\d+), (\d+), ([\d.]+)\)',
        CSS)
    assert [nth for nth, *_ in settings] == [str(n) for n in range(2, 10)]
    for nth, icon, r, g, b, alpha in settings:
        tint = (int(r), int(g), int(b))
        assert _icon_ratio(_rgb(LIGHT[f"--icon-{icon}"]), tint,
                           float(alpha), WHITE) >= 3.0, nth
        assert _icon_ratio(_rgb(DARK[f"--icon-{icon}"]), tint,
                           float(alpha), _rgb("#111e1d")) >= 3.0, nth


def test_home_tile_icons_light():
    tints = dict(re.findall(r"\.tile-(\w+) \{ --tint: (#[0-9a-f]{6}); \}", CSS))
    # 10 live tiles carry a --tint; tile-join/links/status were dead CSS
    # for tiles that no longer exist, pruned in phase C.
    assert len(tints) >= 10
    overrides = dict(re.findall(
        r"\.tile-(\w+) \.tile-icon \{ color: var\(--icon-(\w+)\); \}", CSS))
    for name, tint in tints.items():
        icon = (_rgb(LIGHT[f"--icon-{overrides[name]}"]) if name in overrides
                else _rgb(tint))
        ratio = _icon_ratio(icon, _rgb(tint), 0.15, WHITE)
        assert ratio >= 3.0, (name, ratio)
    # Live tile paints its own colours instead of --tint.
    live = _rule_bodies(".tile-live .tile-icon")[0]  # light rule; dark follows
    colour = re.search(r"color: (#[0-9a-f]{6})", live).group(1)
    assert _icon_ratio(_rgb(colour), _rgb(colour), 0.16, WHITE) >= 3.0


# --- 4. Results chip + utilities error ---------------------------------------

def test_results_chip_active_uses_accent_fill():
    assert "background: var(--accent-fill)" in _last_rule(".results-switch .chip.on", needle="background:")
    # White label on every accent-fill the styles/accents can select.
    fills = set(re.findall(r"--accent-fill:\s*(#[0-9a-f]{6})", CSS))
    assert fills
    for fill in fills:
        assert _ratio(WHITE, _rgb(fill)) >= 4.5, fill


def test_local_tool_error_legible_in_system_light_too():
    # The strong step is theme-aware, so system+light needs no media query
    # (the old #fca5a5 + [data-theme=light] override missed exactly that).
    assert "color: var(--danger-strong)" in _last_rule(".local-tool-result.is-error", needle="color:")
    assert "#fca5a5" not in CSS
    assert _ratio(_rgb(LIGHT["--danger-strong"]), WHITE) >= 4.5
    assert _ratio(_rgb(DARK["--danger-strong"]), _rgb("#111e1d")) >= 4.5


# --- 5. Home banners: rates (normal/stale) and countdown "soon" ------------

def _gradient_stops(bodies):
    stops = []
    for body in bodies:
        for gradient in re.findall(r"linear-gradient\([^)]*\)", body):
            stops += re.findall(r"#[0-9a-f]{6}", gradient)
    return stops


def _banner_text_ratios(base):
    """Smallest texts of the rates banner over one background stop."""
    pill = _blend(WHITE, 0.10, base)  # rate-pill background
    code = _rgb(re.search(r"color: (#[0-9a-f]{6})",
                          _last_rule(".rate-banner .rate-banner-values .rate-code", needle="color: #")).group(1))
    foot_body = _last_rule(".rate-banner-foot", needle="color: rgba")
    foot_rgb, foot_alpha = _rgba(
        re.search(r"color: (rgba\([^)]*\))", foot_body).group(1))
    unit_body = _last_rule(".rate-banner .rate-banner-values .rate-unit", needle="opacity:")
    unit_opacity = float(re.search(r"opacity: ([\d.]+)", unit_body).group(1))
    return {
        "white": _ratio(WHITE, base),
        "foot": _ratio(_blend(foot_rgb, foot_alpha, base), base),
        "code": _ratio(code, pill),
        "unit": _ratio(_blend(_rgb("#f2fffd"), unit_opacity, pill), pill),
        "num": _ratio(WHITE, pill),
        "empty": _ratio(_rgb("#f2fffd"), pill),
    }


def test_rates_banner_text_aa_normal_and_stale():
    # Every layer of the normal/stale ramps (not just the winning one), the
    # material/ocean style ramps, and every premium look's banner stops.
    bases = [stop for stop in _gradient_stops(_rule_bodies(".rate-banner"))]
    bases += _gradient_stops(_rule_bodies(".rate-banner.is-stale"))
    for style in ("material", "ocean"):
        bodies = re.findall(
            r':root\[data-style="' + style + r'"\] :is\(\.hero, '
            r'\.rate-banner:not\(\.is-stale\)[^{]*\{([^}]*)\}', CSS)
        bases += _gradient_stops(bodies)
    bases += re.findall(r"--look-banner-[abc]:\s*(#[0-9a-f]{6})", CSS)
    assert len(bases) >= 40
    for stop in bases:
        for label, ratio in _banner_text_ratios(_rgb(stop)).items():
            assert ratio >= 4.5, (stop, label, ratio)
    # Corner glazes stay faint enough not to wash the foot out: model the
    # foot over the lightest normal stop plus the emerald glaze.
    final = [b for b in _rule_bodies(".rate-banner") if "radial-gradient" in b][-1]
    glazes = [float(a) for a in re.findall(
        r"radial-gradient\(circle at [^,]+, rgba\(\d+, \d+, \d+, ([\d.]+)\)", final)]
    assert glazes and max(glazes) <= 0.12, glazes
    glazed = _blend(_rgb("#10b981"), max(glazes), _rgb("#106058"))
    foot_rgb, foot_alpha = _rgba(re.search(
        r"color: (rgba\([^)]*\))", _last_rule(".rate-banner-foot", needle="color: rgba")).group(1))
    assert _ratio(_blend(foot_rgb, foot_alpha, glazed), glazed) >= 4.5


def test_countdown_soon_text_aa():
    stops = _gradient_stops(_rule_bodies('.home-countdown[data-urgency="soon"]'))
    assert stops
    updated_rgb, updated_alpha = _rgba(re.search(
        r"color: (rgba\([^)]*\))", _last_rule(".home-countdown-updated", needle="color: rgba")).group(1))
    queue_alpha = float(re.search(
        r"background: rgba\(255, 255, 255, ([\d.]+)\)",
        _last_rule(".home-countdown .home-countdown-queue", needle="background: rgba(255")).group(1))
    label_rgb, label_alpha = _rgba(re.search(
        r"color: (rgba\([^)]*\))", _last_rule(".home-countdown-label", needle="color: rgba")).group(1))
    refresh_rgb, refresh_alpha = _rgba(re.search(
        r"color: (rgba\([^)]*\))", _last_rule(".home-countdown-refresh", needle="color: rgba")).group(1))
    for stop in stops:
        base = _rgb(stop)
        # Label/value/refresh sit on the action card (black .18 over base).
        action = _blend((0, 0, 0), 0.18, base)
        assert _ratio(_rgb("#f3fffc"), base) >= 4.5, stop
        assert _ratio(_blend(updated_rgb, updated_alpha, base), base) >= 4.5, stop
        assert _ratio(_rgb("#f3fffc"), _blend(WHITE, queue_alpha, base)) >= 4.5, stop
        assert _ratio(_blend(label_rgb, label_alpha, action), action) >= 4.5, stop
        assert _ratio(_blend(refresh_rgb, refresh_alpha, action), action) >= 4.5, stop


# --- 6. FileKit client wait vs server limit; lazy script timeout -----------

def test_filekit_client_wait_covers_server_limit():
    miniapp = (ROOT / "michiflin" / "miniapp.py").read_text()
    server_s = int(re.search(r'OP_LIMITS = \{[^}]*"filekit": (\d+)', miniapp).group(1))
    core = read("core.js")
    client_ms = int(re.search(
        r"OP_WAIT_MS = \{ filekit: (\d+) \* 60 \* 1000 \}", core).group(1)) * 60 * 1000
    # Server limit plus a delivery margin, acked or not.
    assert client_ms >= (server_s + 120) * 1000
    assert "ackWaitMs(meta)" in core and "answerWaitMs(meta)" in core
    # Client-side abandonment keeps the stored intention (same nonce on a
    # manual retry); only a real answer frees it.
    assert 'meta.op === "filekit"' in core
    assert "keepStored" in core


def test_ensure_script_has_timeout():
    core = read("core.js")
    timeout = int(re.search(r"SCRIPT_LOAD_TIMEOUT_MS = (\d+)", core).group(1))
    assert 5_000 <= timeout <= 60_000
    body = core.split("function ensureScript(src) {", 1)[1].split("\n}\n", 1)[0]
    assert "setTimeout" in body and "reject(new Error(src))" in body


# --- 7. "Delete all local data" also deletes the IndexedDB book library ----

def test_wipe_all_local_deletes_book_library():
    app = read("app.js")
    books = read("books.js")
    db_name = re.search(r'const DB_NAME = "([^"]+)"', books).group(1)
    # The wipe list must name the real database (books.js may not be loaded).
    assert f'BOOK_LIBRARY_DBS = ["{db_name}"]' in app
    assert "indexedDB.deleteDatabase(name)" in app
    body = re.search(r"async function wipeAllLocal\(\) \{(.*?)\n\}", app, re.S).group(1)
    assert "await deleteBookLibrary()" in body
    assert "return booksDeleted" in body
    assert 'toast(t("wipe_books_failed"), "bad")' in body
    # The button must not toast success when the wipe reports failure.
    assert "if (await work() !== false) toast(t(\"done\"), \"ok\")" in app
    for lang, word in (("es", "biblioteca"), ("en", "library")):
        table = read(f"i18n/{lang}.js")
        assert re.search(r"^\s+wipe_books_failed:", table, re.M), lang
        question = re.search(r'wipe_all_q: "([^"]+)"', table).group(1)
        assert word in question, lang


def test_delete_book_library_handles_success_error_blocked_and_missing():
    import json
    import shutil
    import subprocess

    if not shutil.which("node"):
        return
    app = read("app.js")
    snippet = app.split("const BOOK_LIBRARY_DBS", 1)[1].split(
        "\n// Complete local wipe", 1)[0]
    snippet = "const BOOK_LIBRARY_DBS" + snippet
    script = """
const vm = require("vm");
const snippet = %s;
async function run(indexedDB) {
  const ctx = { indexedDB, Promise, setTimeout: (cb) => { cb(); return 0; } };
  vm.createContext(ctx);
  vm.runInContext(snippet, ctx);
  return vm.runInContext("deleteBookLibrary()", ctx);
}
const request = (fire) => () => { const req = {}; queueMicrotask(() => fire(req)); return req; };
(async () => {
  const out = {};
  out.success = await run({ deleteDatabase: request((r) => r.onsuccess()) });
  out.error = await run({ deleteDatabase: request((r) => r.onerror()) });
  out.blocked = await run({ deleteDatabase: request((r) => r.onblocked()) });
  out.missing = await run(undefined);
  out.throws = await run({ deleteDatabase: () => { throw new Error("no"); } });
  process.stdout.write(JSON.stringify(out));
})();
""" % json.dumps(snippet)
    result = subprocess.run(["node", "-"], input=script,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "success": True, "error": False, "blocked": False,
        "missing": True, "throws": False}
