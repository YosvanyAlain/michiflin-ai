"""Help catalog: one source for chat help, miniapp help and local-model
knowledge.  A new command, bridge op or miniapp view without documented
help must fail here, as must drift in the generated client catalog."""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("CONFIG_DIR", tempfile.mkdtemp(prefix="michiflin-help-"))

from michiflin import __version__, commands, help_catalog as hc, local_ai, miniapp, names

ROOT = Path(__file__).resolve().parents[1]
WEBXDC = ROOT / "webxdc"


def _client_views() -> set[str]:
    views: set[str] = set()
    for path in WEBXDC.rglob("*.js"):
        if "vendor" in path.parts or path.name == "help-catalog.js":
            continue
        source = path.read_text(encoding="utf-8", errors="ignore")
        views |= set(re.findall(r"VIEWS\.(\w+)\s*=", source))
        views |= set(re.findall(r'installLazyView\("(\w+)"', source))
    return views


# ---------------------------------------------------------------- coverage
def test_every_command_op_and_view_is_documented_exactly_once():
    assert set(commands.COMMANDS) <= set(hc.documented("commands"))
    assert set(hc.documented("commands")) - set(commands.COMMANDS) == {"set"}
    assert set(names.COMMANDS) == set(hc.documented("commands"))
    assert set(miniapp.OPS) == set(hc.documented("ops"))
    assert _client_views() == set(hc.documented("views"))
    for kind in ("commands", "ops", "views"):
        assert hc.duplicates(kind) == [], kind


def test_roles_match_the_real_gates():
    by_command = hc.documented("commands")
    for key in commands.ADMIN_ONLY:
        assert hc.entry(by_command[key]).role in {"admin", "owner"}, key
    for key in set(commands.COMMANDS) - commands.ADMIN_ONLY:
        assert hc.entry(by_command[key]).role == "user", key
    # Live and administration are invisible to ordinary members everywhere.
    assert hc.entry("live").role == "admin"
    for locale in ("es", "en"):
        user_text = "\n".join(hc.chat_pages(locale, admin=False))
        assert "Live" not in user_text
        assert "/admin" not in user_text
        admin_text = "\n".join(hc.chat_pages(locale, admin=True))
        assert "Live" in admin_text and "/admin" in admin_text


def test_entries_are_bilingual_and_placeholders_resolve():
    section_ids = {section.id for section in hc.SECTIONS}
    for item in hc.ENTRIES:
        assert item.section in section_ids, item.id
        assert item.role in hc.ROLE_RANK, item.id
        for locale in ("es", "en"):
            assert hc.title(item, locale).strip(), (item.id, locale)
            rendered = hc.body(item, locale)
            assert len(rendered) > 40, (item.id, locale)
            assert "{cmd:" not in rendered and "{version}" not in rendered
        if item.route:
            assert item.route in _client_views(), item.id


def test_chat_pages_short_complete_and_single_language():
    spanish_only = {pair[0] for pair in names.COMMANDS.values() if pair[0] != pair[1]}
    english_only = {pair[1] for pair in names.COMMANDS.values() if pair[0] != pair[1]}
    for locale, foreign in (("en", spanish_only), ("es", english_only)):
        pages = hc.chat_pages(locale, admin=True)
        text = "\n".join(pages)
        for key in commands.COMMANDS:
            assert f"/{names.name(locale, key)}" in text, (locale, key)
        for page in pages:
            assert len(page.splitlines()) <= 18, page[:60]
        used = {match.split("_")[0] for match in re.findall(r"/([a-z][a-z0-9_]*)", text)}
        assert used & foreign == set(), locale
    # Index page numbers point at the real section pages.
    pages = hc.chat_pages("es", admin=False)
    for match in re.finditer(r"/ayuda_(\d+) \S+ (.+)", pages[0]):
        assert match.group(2) in pages[int(match.group(1)) - 1]


def test_generated_miniapp_catalog_is_in_sync_and_shipped():
    generated = (WEBXDC / "views" / "help-catalog.js").read_text(encoding="utf-8")
    assert generated == hc.js_source(), "run tools/build_help_catalog.py"
    assert "views/help-catalog.js" in miniapp.APP_FILES
    app = (WEBXDC / "app.js").read_text(encoding="utf-8")
    assert 'installLazyView("help", ["views/help-catalog.js", "views/help.js"]' in app
    help_js = (WEBXDC / "views" / "help.js").read_text(encoding="utf-8")
    assert "MICHIFLIN_HELP" in help_js and "HELP_TOPICS" not in help_js
    assert "cache.admin" in help_js  # role filter before rendering


def test_catalog_version_tracks_bot_and_content():
    version = hc.catalog_version()
    assert re.fullmatch(rf"{re.escape(__version__)}\+help\.[0-9a-f]{{8}}", version)
    assert version in hc.js_source()
    assert version in hc.unknown_answer("es")
    assert version in hc.knowledge_block("¿qué hace el modelo local de Michiflin?", "es")


# ------------------------------------------------------- retrieval / unknown
REAL_QUESTIONS = [
    ("¿cómo descargo un video en Michiflin?", "es", "video-audio"),
    ("¿qué hace el modelo local?", "es", "local-model"),
    ("¿cómo uno partes .001 en el kit de archivos?", "es", "filekit"),
    ("¿cuál es la cuota de imágenes?", "es", "image"),
    ("¿cómo entro si me bloquearon?", "es", "problem-access"),
    ("how do I join the help group?", "en", "community"),
    ("how do I translate text in Michiflin?", "en", "translate"),
    ("¿dónde busco libros en la biblioteca?", "es", "books"),
    ("¿cómo genero una imagen?", "es", "image"),
]


def test_real_questions_find_the_documented_entry():
    for question, locale, expected in REAL_QUESTIONS:
        ranked = hc.search(question, locale)
        assert ranked and ranked[0][1].id == expected, (question, ranked[:2])
        block, is_help = hc.knowledge_for(question, locale)
        assert is_help and block, question
        assert len(block) <= 1800  # bounded injection, never the whole catalog
        assert hc.catalog_version() in block


def test_undocumented_features_say_dont_know_with_exact_help():
    for question, locale, phrase, help_cmd in (
        ("¿Michiflin puede reservar vuelos?", "es", "No lo sé", "/ayuda"),
        ("Can Michiflin book flights?", "en", "I don't know", "/help"),
        ("¿Michiflin tiene videollamadas?", "es", "No lo sé", "/ayuda"),
    ):
        block, is_help = hc.knowledge_for(question, locale)
        assert is_help and block == "", question
        answer = hc.unknown_answer(locale)
        assert phrase in answer and help_cmd in answer
    # Admin-only features are undocumented for members, documented for admins.
    block, is_help = hc.knowledge_for("how do I open the Live browser?", "en", role="user")
    assert is_help and block == ""
    block, is_help = hc.knowledge_for("how do I open the Live browser?", "en", role="admin")
    assert is_help and "Live" in block


def test_general_questions_get_no_catalog_injection():
    block, is_help = hc.knowledge_for("¿Cuál es la capital de Francia?", "es")
    assert not is_help and block == ""
    block, is_help = hc.knowledge_for("What is photosynthesis?", "en")
    assert not is_help and block == ""


# ------------------------------------------------------------ local model
def _fake_model(content: str, captured: dict):
    def fake_http(path, payload, timeout):
        captured["path"] = path
        captured["payload"] = payload
        return {"choices": [{"message": {"content": content}, "finish_reason": "stop"}]}
    return fake_http


def test_local_model_receives_bounded_versioned_knowledge():
    captured: dict = {}
    with mock.patch.object(local_ai, "configured", return_value=True), \
            mock.patch.object(local_ai, "ready", return_value=True), \
            mock.patch.object(local_ai, "_http", _fake_model("Usa /video con la URL.", captured)):
        result = local_ai.complete("¿cómo descargo un video en Michiflin?", "es",
                                   sender="member@example.org")
    assert result.status == "ok" and result.method == "model"
    system = captured["payload"]["messages"][0]["content"]
    assert hc.catalog_version() in system
    assert "/video" in system and "Descargar video o audio" in system
    assert len(system) < 4000  # excerpt only, not the full catalog
    assert "Grupo de Ayuda" not in system  # unrelated sections stay out


def test_local_model_invented_command_falls_back_to_documented_entry():
    captured: dict = {}
    with mock.patch.object(local_ai, "configured", return_value=True), \
            mock.patch.object(local_ai, "ready", return_value=True), \
            mock.patch.object(local_ai, "_http",
                              _fake_model("Usa /descargar_todo_ahora y listo.", captured)):
        result = local_ai.complete("¿cómo descargo un video en Michiflin?", "es",
                                   sender="member@example.org")
    assert result.status == "ok" and result.method == "help"
    assert "/descargar_todo_ahora" not in result.text
    assert "/video" in result.text


def test_local_model_unknown_feature_never_calls_the_model():
    with mock.patch.object(local_ai, "configured", return_value=True), \
            mock.patch.object(local_ai, "_http", side_effect=AssertionError("model called")):
        result = local_ai.complete("¿Michiflin puede reservar vuelos?", "es",
                                   sender="member@example.org")
    assert result.status == "ok" and result.method == "help"
    assert "No lo sé" in result.text and "/ayuda" in result.text
    assert local_ai.display(result, "es") == result.text  # no fake model footer


def test_help_answers_work_without_the_model_and_general_ones_do_not():
    with mock.patch.object(local_ai, "configured", return_value=False):
        documented = local_ai.complete("¿cómo descargo un video en Michiflin?", "es")
        general = local_ai.complete("Hola", "es")
    assert documented.status == "ok" and "/video" in documented.text
    assert general.status == "disabled"


def test_general_question_system_prompt_has_no_catalog():
    captured: dict = {}
    with mock.patch.object(local_ai, "configured", return_value=True), \
            mock.patch.object(local_ai, "ready", return_value=True), \
            mock.patch.object(local_ai, "_http", _fake_model("París.", captured)):
        result = local_ai.complete("¿Cuál es la capital de Francia?", "es",
                                   sender="member@example.org")
    assert result.status == "ok"
    assert hc.catalog_version() not in captured["payload"]["messages"][0]["content"]


def test_agent_routes_michiflin_questions_to_catalog_not_web():
    from michiflin import agent, ai, chat, tools
    for message, expected in (
        ("¿cómo descargo un video en Michiflin?", "/video"),
        ("¿Michiflin puede reservar vuelos?", "No lo sé"),
        ("¿qué hace el modelo local?", "solo local"),
    ):
        with mock.patch.object(chat, "sender", return_value="member@example.org"), \
                mock.patch.object(ai, "complete", side_effect=AssertionError("provider used")), \
                mock.patch.object(tools, "search", side_effect=AssertionError("web search used")):
            chat.start_capture()
            try:
                agent.handle(777, message, "es")
            finally:
                captured = "\n".join(chat.stop_capture())
        assert expected in captured, (message, captured)
