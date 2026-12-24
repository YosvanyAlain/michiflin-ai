"""Bot-state banner evidence + pre-cutover miniapp update warning.

Server behaviour is unit-tested with synthetic bindings; the client rules
are pinned statically (the browser suites cover rendered behaviour).
"""
import re
import time
from pathlib import Path
from unittest.mock import Mock

from michiflin import access, admin, chat, config, miniapp, state

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "webxdc"
CUTOFF = int(time.time()) + 3 * 86400


def read(rel):
    return (APP / rel).read_text()


def arm(monkeypatch, target="international-v20", cutoff=CUTOFF, release="international-v20"):
    monkeypatch.setattr(config, "MINIAPP_UPDATE_TARGET_RELEASE", target)
    monkeypatch.setattr(config, "MINIAPP_UPDATE_CUTOFF", cutoff)
    monkeypatch.setattr(config, "MINIAPP_RELEASE", release)
    monkeypatch.setattr(miniapp, "app_build", lambda: "newbuild01")


def eligible(monkeypatch):
    monkeypatch.setattr(access, "bound_allowed", lambda entry: True)
    monkeypatch.setattr(admin, "is_allowed", lambda address: True)
    monkeypatch.setattr(miniapp, "_verified_binding", lambda entry: True)
    monkeypatch.setattr(state, "save", Mock())
    monkeypatch.setattr(state, "_save_soon", Mock())


# --- update_notice_view ---------------------------------------------------

def test_update_notice_view_requires_target_and_cutoff(monkeypatch):
    arm(monkeypatch, target="", cutoff=CUTOFF)
    assert miniapp.update_notice_view() is None
    arm(monkeypatch, target="international-v20", cutoff=0)
    assert miniapp.update_notice_view() is None
    arm(monkeypatch, target="bad target!", cutoff=CUTOFF)
    assert miniapp.update_notice_view() is None


def test_update_notice_view_shape_and_current_instance(monkeypatch):
    arm(monkeypatch)
    old = miniapp.update_notice_view({"build": "oldbuild01"})
    assert old == {"id": "international-v20", "target_release": "international-v20",
                   "cutoff": CUTOFF, "action": "/app", "available": True,
                   "current_instance": False, "phase": "before"}
    assert miniapp.update_notice_view({"build": "newbuild01"})["current_instance"] is True
    arm(monkeypatch, release="international-v19")
    assert miniapp.update_notice_view()["available"] is False
    arm(monkeypatch, cutoff=int(time.time()) - 60)
    assert miniapp.update_notice_view()["phase"] == "after"


def test_update_notice_text_has_date_and_app_action():
    view = {"cutoff": CUTOFF, "available": True}
    for locale in ("es", "en"):
        text = miniapp._update_notice_text(locale, view)
        assert "/app" in text and config.TIMEZONE_NAME in text
    future = miniapp._update_notice_text("es", {"cutoff": CUTOFF, "available": False})
    assert "a partir de esa fecha" in future


# --- announce / broadcast degradation -------------------------------------

def test_old_instance_hello_warns_once_in_app_and_once_in_chat(monkeypatch):
    arm(monkeypatch)
    eligible(monkeypatch)
    entry = {"build": "oldbuild01", "chat": 42, "addr": "user@example.invalid",
             "epoch": config.BOT_EPOCH, "locale": "es"}
    monkeypatch.setitem(state.data, "apps", {"11": entry})
    monkeypatch.setitem(state.data, "miniapp_update_notices", {})
    monkeypatch.setattr(miniapp, "_status_allowed", Mock(return_value=True))
    send_status = Mock(return_value=True)
    monkeypatch.setattr(miniapp, "_send_status", send_status)
    chat_text = Mock(return_value=7)
    monkeypatch.setattr(chat, "text", chat_text)
    miniapp.announce_update_cutover(11)
    miniapp.announce_update_cutover(11)
    # Generic notice push (old clients) + exactly one chat message.
    send_status.assert_called_once()
    payload = send_status.call_args.args[1]
    assert payload["kind"] == "notice" and "/app" in payload["data"]["es"]
    chat_text.assert_called_once()
    assert chat_text.call_args.args[0] == 42 and "/app" in chat_text.call_args.args[1]


def test_current_instance_gets_no_chat_warning(monkeypatch):
    arm(monkeypatch)
    eligible(monkeypatch)
    entry = {"build": "newbuild01", "chat": 42, "addr": "user@example.invalid",
             "epoch": config.BOT_EPOCH}
    monkeypatch.setitem(state.data, "apps", {"12": entry})
    monkeypatch.setitem(state.data, "miniapp_update_notices", {})
    chat_text = Mock(return_value=7)
    monkeypatch.setattr(chat, "text", chat_text)
    miniapp.announce_update_cutover(12)
    chat_text.assert_not_called()


def test_broadcast_splits_current_banner_from_old_chat_fallback(monkeypatch):
    arm(monkeypatch)
    eligible(monkeypatch)
    monkeypatch.setattr(config, "MAINTENANCE_MODE", False)
    monkeypatch.setattr(state, "maintenance_active", lambda: False)
    monkeypatch.setattr(chat, "ready", lambda: True)
    apps = {
        "11": {"build": "oldbuild01", "chat": 42, "addr": "old@example.invalid",
               "epoch": config.BOT_EPOCH, "locale": "es"},
        "12": {"build": "newbuild01", "chat": 43, "addr": "new@example.invalid",
               "epoch": config.BOT_EPOCH, "locale": "en"},
        # Same user as 11 but a second old copy: still one chat message.
        "13": {"build": "older00001", "chat": 42, "addr": "old@example.invalid",
               "epoch": config.BOT_EPOCH, "locale": "es"},
    }
    monkeypatch.setitem(state.data, "apps", apps)
    monkeypatch.setitem(state.data, "miniapp_update_notices", {})
    monkeypatch.setattr(miniapp, "_status_allowed", Mock(return_value=True))
    send_status = Mock(return_value=True)
    monkeypatch.setattr(miniapp, "_send_status", send_status)
    chat_text = Mock(return_value=7)
    monkeypatch.setattr(chat, "text", chat_text)
    assert miniapp.deliver_update_notice_broadcast(wait=0)
    # A restart during the window sends nothing again.
    assert not miniapp.deliver_update_notice_broadcast(wait=0)
    chat_text.assert_called_once()
    assert chat_text.call_args.args[0] == 42
    kinds = sorted(call.args[1]["kind"] for call in send_status.call_args_list)
    assert kinds == ["notice", "update_notice"]
    structured = next(c.args[1] for c in send_status.call_args_list
                      if c.args[1]["kind"] == "update_notice")
    assert structured["data"]["current_instance"] is True
    assert structured["data"]["cutoff"] == CUTOFF


def test_broadcast_silent_without_config_or_after_cutoff(monkeypatch):
    eligible(monkeypatch)
    monkeypatch.setattr(chat, "ready", lambda: True)
    chat_text = Mock(return_value=7)
    monkeypatch.setattr(chat, "text", chat_text)
    arm(monkeypatch, target="", cutoff=CUTOFF)
    assert not miniapp.deliver_update_notice_broadcast(wait=0)
    arm(monkeypatch, cutoff=int(time.time()) - 60)
    assert not miniapp.deliver_update_notice_broadcast(wait=0)
    chat_text.assert_not_called()


def test_optional_update_push_yields_to_dated_cutover(monkeypatch):
    arm(monkeypatch)
    send_status = Mock(return_value=True)
    monkeypatch.setattr(miniapp, "_send_status", send_status)
    miniapp.announce_optional_update(11)
    send_status.assert_not_called()


def test_status_updates_carry_server_stamp(monkeypatch):
    monkeypatch.setitem(state.data, "apps", {"11": {"chat": 42}})
    sent = Mock(return_value=True)
    monkeypatch.setattr(chat, "send_update", sent)
    monkeypatch.setattr(miniapp, "_status_allowed", lambda instance_id: True)
    before = int(time.time())
    assert miniapp._send_status(11, {"t": "push", "kind": "notice", "data": {}})
    payload = sent.call_args.args[1]
    assert before <= payload["at"] <= int(time.time())


# --- client rules (static) -------------------------------------------------

def test_link_state_never_fakes_online_from_replay_or_cache():
    core = read("core.js")
    # Replays and queued mail keep their original age; only answers to a
    # request sent in this opening prove life without a server stamp.
    assert "if (!replay) this.noteContact(payload);" in core
    assert "at * 1000" in core
    assert "Number(meta.sent) >= this.bootedAt" in core
    assert 'if (answer.ok) this.lastRecvAt = Date.now();' not in core
    for code in ("online", "connecting", "offline", "maintenance"):
        assert f'"{code}"' in core
    # No 15-minute "ok" window survives.
    assert "15 * 60 * 1000" not in core.split("linkState")[1].split("changed()")[0]


def test_home_banner_status_texts_and_icons_both_languages():
    app = read("app.js")
    assert 't("bot_status_" + code)' in app
    for key in ("bot_status_online", "bot_status_connecting", "bot_status_offline",
                "bot_status_maintenance", "bot_status_last_contact",
                "update_notice_title", "update_notice_old", "update_notice_old_future",
                "update_notice_old_after", "update_notice_current",
                "update_notice_current_after"):
        if not key.startswith("bot_status_") or key == "bot_status_last_contact":
            assert key in app, key
        assert key in read("i18n/es.js"), key
        assert key in read("i18n/en.js"), key
    assert "Bot al día" not in read("i18n/es.js")
    assert "updateNoticeBanner()" in app
    assert 'bridge.pushes.update_notice' in app
    assert "update_notice: data.update_notice || null" in app
    # Dismissal is per target+cutoff and expires at the cutoff for old copies.
    assert "updateNotice.dismissed" in app


def _lum(rgb):
    def channel(value):
        value = value / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ratio(fg, bg):
    a, b = _lum(fg), _lum(bg)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def _rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def test_bot_status_pill_text_aa_over_banner_gradients():
    css = read("app.css")
    scrim = float(re.search(
        r"\.home-bot-status \{[^}]*background: rgba\(0, 0, 0, ([\d.]+)\)", css).group(1))
    bases = set(re.findall(r"--look-banner-[abc]:\s*(#[0-9a-f]{6})", css))
    for urgency in ("normal", "soon", "critical", "unknown"):
        body = re.search(
            rf'\.home-countdown\[data-urgency="{urgency}"\] \{{([^}}]*)\}}', css).group(1)
        bases |= set(re.findall(r"#[0-9a-f]{6}", body))
    assert len(bases) >= 20
    for code in ("online", "connecting", "offline", "maintenance"):
        fg = _rgb(re.search(
            rf'\.home-bot-status\[data-bot-status="{code}"\] \{{ color: (#[0-9a-f]{{6}}); \}}',
            css).group(1))
        for base in bases:
            effective = tuple(round(v * (1 - scrim)) for v in _rgb(base))
            assert _ratio(fg, effective) >= 4.5, (code, base)


def test_dead_color_editor_classes_stay_gone():
    css = read("styles/community.css")
    assert ".hg-color-select" not in css
    assert ".hg-color-custom" not in css


def test_update_notice_is_compact_and_never_uses_the_bell():
    app = read("app.js")
    banner = app.split("function updateNoticeBanner()")[1].split("VIEWS.home")[0]
    # Single row: icon + short text + optional action + dismiss. No title
    # line, no paragraph, no bell icon.
    assert 'h("b"' not in banner and 'h("p"' not in banner
    assert '"bell"' not in banner
    assert "update-notice-text" in banner
    # The push handler only refreshes the banner; it must not create a
    # bell notice, and the bell counter must not count the update notice.
    handler = app.split("bridge.pushes.update_notice")[1].split("\n")[0]
    assert "notice(" not in handler
    counts = app.split("function notificationCounts()")[1].split("function countLabel")[0]
    assert "update_notice" not in counts
    for lang in ("es", "en"):
        for key in ("update_notice_old", "update_notice_old_future",
                    "update_notice_old_after", "update_notice_current",
                    "update_notice_current_after"):
            line = next(l for l in read(f"i18n/{lang}.js").splitlines() if key in l)
            assert len(line) < 120, (lang, key, line)


def test_community_has_no_descriptive_filler_texts():
    community = read("views/community.js")
    for filler in ("La ayuda empieza con una conversación",
                   "Un lugar para ayudarnos",
                   "Comparte tus dudas",
                   "Podrás cambiar tu alias",
                   "Tu alias, estado y color se conservan",
                   "Al entrar tomamos tu nombre de Delta Chat",
                   "Paleta cuidada para leerse bien",
                   "actividad en la conversación reciente",
                   "Mostrando la conversación guardada",
                   "Un voto por miembro",
                   "comm_fb_inbox_sub", "comm_fb_new_sub"):
        assert filler not in community, filler
    for lang in ("es", "en"):
        assert "comm_fb_inbox_sub" not in read(f"i18n/{lang}.js")
        assert "comm_fb_new_sub" not in read(f"i18n/{lang}.js")
