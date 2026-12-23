"""Audit P3-20 (phase D): UX polish and remaining accessibility details.

Static checks only, like the P1/P2/P3 audit suites: the browser suites
cover rendered behaviour. Each test pins a property the polish
established so it cannot quietly regress.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "webxdc"
CSS_FILES = ("app.css", "styles/wave7.css", "styles/community.css")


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
