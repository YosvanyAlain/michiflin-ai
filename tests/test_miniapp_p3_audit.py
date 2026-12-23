"""Audit P3 (phase C): cleanup that prevents relapses.

Static checks only, like the P1/P2 audit suites: the browser suites
cover rendered behaviour. Each test pins a property the cleanup
established so dead code cannot quietly grow back.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "webxdc"
CSS_FILES = ("app.css", "styles/wave7.css", "styles/community.css")


def read(rel):
    return (APP / rel).read_text()


def _client_code():
    files = [p for p in APP.rglob("*")
             if p.suffix in (".js", ".html")
             and "vendor" not in p.parts and "i18n" not in p.parts]
    return "\n".join(p.read_text() for p in files)


def _dynamic_classes():
    """Class names built at runtime, derived from their source lists."""
    app = read("app.js")
    classes = {"tile-" + name for name in re.findall(r'\["(\w+)", "tile_', app)}
    from michiflin import queue
    classes |= {"s-" + name for name in queue.STATUS_LABELS} | {"s-paused"}
    for fn, prefix in (("weatherScene", "scene-"), ("weatherIntensity", "intensity-")):
        body = re.search(rf"function {fn}\(.*?^}}", app, re.S | re.M).group(0)
        classes |= {prefix + value for value in re.findall(r'return "(\w+)"', body)}
    # roleBadge() only ever renders these two roles.
    assert "['admin','moderator']" in read("views/community.js")
    classes |= {"hg-role-admin", "hg-role-moderator"}
    return classes


def test_no_dead_css_classes():
    """Every class in a selector is reachable from client code: named
    literally or produced by a dynamic family. The old comm-* system
    and friends survived for waves because nothing checked this."""
    mentioned = set(re.findall(r"[A-Za-z][A-Za-z0-9_-]*", _client_code()))
    dynamic = _dynamic_classes()
    for rel in CSS_FILES:
        css = re.sub(r"/\*.*?\*/", "", read(rel), flags=re.S)
        classes = set(re.findall(r"\.([A-Za-z][A-Za-z0-9_-]*)", css))
        dead = sorted(c for c in classes if c not in mentioned and c not in dynamic)
        assert dead == [], (rel, dead)


def test_community_paint_is_incremental():
    """No total-snapshot stringify fingerprint and no per-message scans
    in the community view; node reuse is proven by
    tests/community_paint.js (identity across polls)."""
    community = read("views/community.js")
    assert "JSON.stringify([snap.seq" not in community
    assert "snap.messages.find" not in community
    assert "messageNodes" in community and "sameShape" in community
    assert "nameColorCache" in community  # no getComputedStyle per author


def test_no_unused_keyframes():
    css = "\n".join(read(rel) for rel in CSS_FILES)
    defined = set(re.findall(r"@keyframes\s+([a-zA-Z0-9_-]+)", css))
    used = set()
    for value in re.findall(r"animation(?:-name)?\s*:\s*([^;}]+)", css):
        used |= set(re.findall(r"[a-zA-Z][a-zA-Z0-9_-]*", value))
    assert sorted(defined - used) == []
