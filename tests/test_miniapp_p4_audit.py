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
