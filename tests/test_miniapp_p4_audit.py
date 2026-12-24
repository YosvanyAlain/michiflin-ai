"""Audit P3-20 (phase D): UX polish and remaining accessibility details.

Static checks only, like the P1/P2/P3 audit suites: the browser suites
cover rendered behaviour. Each test pins a property the polish
established so it cannot quietly regress.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "webxdc"
CSS_FILES = ("app.css", "styles/wave7.css", "styles/prism.css", "styles/community.css")


def read(rel):
    return (APP / rel).read_text()


def test_carousel_has_persistent_pause():
    """WCAG 2.2.2: the home carousel auto-rotates every 8.5s, so it needs
    a pause mechanism; the choice persists and hover also holds a slide."""
    app = read("app.js")
    assert 'class: "home-banner-pause"' in app
    assert '"aria-pressed"' in app
    assert 'store.get("home.carouselPaused"' in app
    assert 'store.set("home.carouselPaused", paused)' in app
    # Rotation is gated on the pause state, not just reduced-motion/focus.
    assert "!paused && !hovering && !reduced" in app
    for key in ("home_banner_pause", "home_banner_resume"):
        assert f't(paused ? "home_banner_resume" : "home_banner_pause")' in app
        assert key in read("i18n/es.js") and key in read("i18n/en.js")


def test_bell_swing_is_finite():
    """The unread bell used to swing forever; three swings announce, then
    it rests. Reduced-motion still disables it entirely."""
    css = read("app.css")
    bell = re.search(r"\.notification-toggle\.has-unread > \.ic \{([^}]*)\}", css).group(1)
    assert "infinite" not in bell
    assert re.search(r"animation: bell-unread [\d.]+s ease-in-out \d+;", bell)
    assert re.search(
        r"@media\(prefers-reduced-motion:reduce\)\{"
        r"\.notification-toggle\.has-unread > \.ic\{animation:none\}\}", css)


def _css_block(css, selector):
    return re.search(re.escape(selector) + r" \{([^}]*)\}", css).group(1)


def _css_var(block, name):
    return re.search(re.escape(name) + r":\s*([^;]+);", block).group(1).strip()


def test_style_and_accent_swatches_match_css():
    """The appearance picker shows colour previews; the swatch table must
    not drift from the palettes app.css actually applies."""
    css, core = read("app.css"), read("core.js")
    styles = re.findall(r'"(\w+)"', re.search(
        r"VISUAL_STYLES = Object\.freeze\(\[(.*?)\]\)", core, re.S).group(1))
    assert len(styles) == 13
    table = {name: colours for name, *colours in re.findall(
        r'(\w+): \["(#[0-9a-f]+)", "(#[0-9a-f]+)", "(#[0-9a-f]+)", "(#[0-9a-f]+)"\]',
        re.search(r"STYLE_SWATCHES = Object\.freeze\(\{(.*?)\}\);", core, re.S).group(1))}
    assert sorted(table) == sorted(styles)
    dark_bg = {"michiflin": "#0a1413", "material": "#15121b", "ocean": "#081a26"}
    for style in styles:
        block = _css_block(css, ":root" if style == "michiflin"
                           else f':root[data-style="{style}"]')
        bg, surface, accent, dark = table[style]
        assert (bg, surface, accent) == (
            _css_var(block, "--bg"), _css_var(block, "--surface"),
            _css_var(block, "--accent")), style
        expected_dark = dark_bg.get(style) or _css_var(block, "--look-dark-bg")
        assert dark == expected_dark, style
    accents = dict(re.findall(
        r'(\w+): "(#[0-9a-f]+)"',
        re.search(r"ACCENT_SWATCHES = Object\.freeze\(\{(.*?)\}\);", core, re.S).group(1)))
    assert sorted(accents) == ["blue", "rose", "teal", "violet"]
    for accent, colour in accents.items():
        block = _css_block(css, f':root[data-accent="{accent}"]')
        assert colour == _css_var(block, "--accent"), accent


def test_appearance_picker_is_visual_radiogroup():
    app = read("app.js")
    assert 'swatchGroup(prefs.style' in app and '"look-grid"' in app
    assert 'swatchGroup(prefs.accent' in app and '"accent-row"' in app
    assert 'role: "radiogroup"' in app and 'role: "radio"' in app
    assert '"aria-checked"' in app
    # The blind selects are gone.
    assert "select(prefs.style" not in app and "select(prefs.accent" not in app


def _luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
              for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def test_books_have_generated_deterministic_covers():
    """Catalogue and library used a generic icon (library had no cover box
    at all). Covers are now generated locally from a title+authors hash:
    same book, same cover, no network, legible ink on every cloth."""
    books = read("books.js")
    assert len(re.findall(r"(?<!function )coverArt\(book,", books)) == 2  # results + library
    assert 'icon("book")' not in books
    assert "0x811c9dc5" in books and "0x01000193" in books  # FNV-1a seed
    cover = re.search(r"function coverArt\(.*?\n  \}\n", books, re.S).group(0)
    assert "http" not in cover and '"img"' not in cover and "fetch" not in cover
    assert '"aria-hidden": "true"' in cover  # title/author sit beside it
    cloths = re.findall(r'\["(#[0-9a-f]+)", "(#[0-9a-f]+)", "(#[0-9a-f]+)"\]',
                        re.search(r"COVER_CLOTHS = \[(.*?)\];", books, re.S).group(1))
    assert len(cloths) >= 8
    for deep, light, ink in cloths:
        for ground in (deep, light):
            ratio = ((max(_luminance(ink), _luminance(ground)) + 0.05)
                     / (min(_luminance(ink), _luminance(ground)) + 0.05))
            assert ratio >= 4.5, (ground, ink, ratio)
    css = read("app.css")
    for pattern in range(4):
        assert f'.book-cover-art[data-pattern="{pattern}"]' in css


def test_segmented_is_radiogroup_not_tablist():
    """Segmented controls own no tabpanel; announcing tablist/tab promised
    a pattern that was not there. Radiogroup/radio is the honest shape,
    in the shared control and in Live's repaint helpers."""
    for rel in ("app.js", "live.js", "utilities.js", "views/community.js"):
        code = read(rel)
        assert 'role: "tablist"' not in code and 'role: "tab"' not in code, rel
        if rel != "views/community.js":
            assert "aria-selected" not in code, rel
    # The mention autocomplete is a real listbox: aria-selected on its
    # options (created once, moved by arrow keys) is the honest pattern.
    community = read("views/community.js")
    assert 'role:"listbox"' in community and "role:'option'" in community
    assert community.count("aria-selected") == 2
    app = read("app.js")
    segmented = re.search(r"function segmented\(.*?\n\}\n", app, re.S).group(0)
    assert 'role: "radiogroup"' in segmented
    assert 'role: "radio"' in segmented and '"aria-checked"' in segmented
    assert "tabIndex = selected ? 0 : -1" in segmented  # roving tabindex
    assert read("live.js").count('setAttribute("aria-checked"') == 2


def test_coder_actions_have_visible_text():
    """Five bare header icons became labelled pills: short visible word,
    full label as accessible name, destructive action marked."""
    coder = read("coder.js")
    assert "coder-actions" in coder and "coder-action" in coder
    assert "iconButton(" not in coder
    for key in ("coder_diff_short", "coder_undo_short",
                "coder_zip_short", "coder_new_short"):
        assert f't("{key}")' in coder
        assert key in read("i18n/es.js") and key in read("i18n/en.js")
    assert '"aria-label": full' in coder
    assert '"danger"' in coder


def test_community_image_is_keyboard_reachable():
    """The photo itself was a click-only <img>; it is now a real button
    with an enlarge label, so keyboard/switch users reach the lightbox."""
    community = read("views/community.js")
    assert "hg-image-open" in community
    assert "Ampliar foto" in community and "Enlarge photo" in community
    assert "image.addEventListener('click'" not in community
    assert ".hg-image-open:focus-visible" in read("styles/community.css")


def test_utility_inputs_have_real_labels_and_error_wiring():
    """~10 utility inputs were placeholder-only. Each now sits in a
    visible <label>, unit selects and segmented groups are named, and a
    validation error marks fields aria-invalid + aria-describedby
    pointing at the alert result."""
    util = read("utilities.js")
    assert util.count("labelled(msg(") >= 11
    for field in ("qrSsid", "qrPass", "qrPhone", "dataSize", "dataSpeed",
                  "spAmount", "spRate", "spTotal", "spPeople", "spTip", "hashVerify"):
        assert f", {field})" in util, field  # wrapped by labelled(...)
    assert 'id: "util-result"' in util
    assert 'setAttribute("aria-invalid", "true")' in util
    assert 'setAttribute("aria-describedby", "util-result")' in util
    assert 'setAttribute("role", "alert")' in util
    assert "clearFieldErrors" in util
    # Segmented groups in utilities carry names now.
    assert util.count('msg("Modo') >= 2 and "Tipo de QR" in util
    css = read("app.css")
    assert ".util-field-label" in css
    assert '.input[aria-invalid="true"]' in css


def test_no_backdrop_filter_on_opaque_surfaces():
    """Blur over the opaque --surface (header, tab bar, scroll cue) cost
    GPU time and changed nothing. Only translucent overlays keep it."""
    css = re.sub(r"/\*.*?\*/", "", read("app.css"), flags=re.S)
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if "backdrop-filter" in body:
            assert "rgba(" in body, (selector.strip(), body)
    for gone in (".top", ".tabs", ".scroll-discovery"):
        blocks = [body for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
                  if selector.strip() == gone]
        assert blocks and all("backdrop-filter" not in b for b in blocks), gone


def test_prefers_contrast_and_forced_colors_support():
    css = read("app.css")
    contrast = re.search(r"@media \(prefers-contrast: more\) \{(.*?)\n\}\n", css, re.S).group(1)
    assert "--muted:" in contrast and "--line-strong:" in contrast
    assert "outline-width: 3px" in contrast
    forced = re.search(r"@media \(forced-colors: active\) \{(.*?)\n\}\n", css, re.S).group(1)
    for token in ("Canvas", "CanvasText", "ButtonFace", "ButtonText",
                  "Highlight", "HighlightText", "LinkText"):
        assert token in forced, token
    # Colour samples/covers are content and keep their colours.
    assert "forced-color-adjust: none" in forced
    community = read("styles/community.css")
    assert "prefers-contrast:more" in community
    assert "forced-colors:active" in community


def test_live_compaction_keyed_on_short_viewport():
    """At 320x360 the compose/key rows fell below the visible view when the
    JS .live-compact fit lagged the resize (WebKit, CI 2026-12-23); the
    compaction must also apply from the viewport height alone."""
    css = read("app.css")
    block = css.split("compaction keyed on the viewport itself", 1)[1]
    block = block.split("@media (max-height: 560px) {", 1)[1].split("\n}", 1)[0]
    assert ".live-session .live-screen-box { min-height: 44px; }" in block
    assert ".live-session { gap: 3px; padding: 3px; }" in block
