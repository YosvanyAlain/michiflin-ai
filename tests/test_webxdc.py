"""Static checks for the mini app: translations are complete and every key the code uses exists."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "webxdc"
sys.path.insert(0, str(ROOT))
os.environ.setdefault("CONFIG_DIR", "/tmp/michiflin-test/config")
os.environ.setdefault("JOB_DIR", "/tmp/michiflin-test/jobs")
os.environ.setdefault("PREVIEW_DIR", "/tmp/michiflin-test/tmp")


I18N_FILES = ("i18n/es.js", "i18n/en.js", "i18n/index.js")


def _app_js_files() -> list[Path]:
    files = sorted(APP.glob("*.js"))
    for sub in ("i18n", "components", "views", "vendor/noble"):
        d = APP / sub
        if d.is_dir():
            files.extend(sorted(d.glob("*.js")))
    return files


def _client_code() -> str:
    """Every shipped client script except the dictionaries themselves.

    The vendor bundle is excluded here (its minified helpers contain
    t("...") lookalikes); it only contributes thrown error codes below.
    """
    files = [p for p in _app_js_files() if "i18n" not in p.parts and "vendor" not in p.parts]
    return "\n".join(p.read_text() for p in files) + "\n" + (APP / "index.html").read_text()


def dictionaries() -> dict:
    parts = [(APP / rel).read_text() for rel in I18N_FILES]
    script = "\n".join(parts) + "\nprocess.stdout.write(JSON.stringify(I18N));"
    # Pass the growing dictionary over stdin; a single argv string can exceed
    # the OS per-argument limit even when total argv is otherwise small.
    return json.loads(subprocess.run(["node", "-"], input=script, capture_output=True, text=True, check=True).stdout)


@unittest.skipUnless(shutil.which("node"), "node is required")
class Scripts(unittest.TestCase):
    def test_no_global_function_is_defined_twice(self):
        """Scripts share one global scope, so a second definition silently replaces the first."""
        seen: dict[str, str] = {}
        for path in _app_js_files():
            rel = str(path.relative_to(APP))
            for name in re.findall(r"^(?:async )?function (\w+)\(", path.read_text(), re.M):
                self.assertNotIn(name, seen, f"{name} in {rel} and {seen.get(name)}")
                seen[name] = rel

    def test_bridge_resends_acks_and_recovers_chunks(self):
        result = subprocess.run(["node", str(ROOT / "tests" / "bridge.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertIn("bridge ok", result.stdout)

    def test_all_app_scripts_parse(self):
        for path in _app_js_files():
            result = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, f"{path.relative_to(APP)}: {result.stderr[-2000:]}")

    def test_coder_history_diff_and_undo(self):
        result = subprocess.run(["node", str(ROOT / "tests" / "coder_history.js")], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertIn("coder history ok", result.stdout)

    def test_community_paint_is_incremental(self):
        result = subprocess.run(["node", str(ROOT / "tests" / "community_paint.js")], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertIn("community paint ok", result.stdout)

    def test_live_browser_startup_timeout_and_cleanup(self):
        result = subprocess.run(["node", str(ROOT / "tests" / "live_web.js")], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertIn("live web startup ok", result.stdout)


class Translations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.i18n = dictionaries()
        cls.code = _client_code()

    def _dynamic_keys(self) -> set:
        """Keys built at runtime, derived from their real source lists.

        act_<command> and kit_err_<code> sit behind has() guards with a
        fallback label, so not every command/code needs a key; they are
        still legitimate uses for the orphan check. The rest are rendered
        unconditionally and must exist (test_dynamic_keys_exist).
        """
        from michiflin import ai, commands, miniapp, queue

        app = (APP / "app.js").read_text()
        core = (APP / "core.js").read_text()
        coder = (APP / "coder.js").read_text()
        vendor = (APP / "vendor/noble/filekit-crypto.js").read_text()
        tabs = re.findall(r'\{ id: "(\w+)", icon:', app)
        engines = json.loads(re.search(r"const ENGINES = (\[[^\]]+\])", app).group(1))
        styles = re.findall(r'"(\w+)"', re.search(
            r"VISUAL_STYLES = Object\.freeze\(\[(.*?)\]\)", core, re.S).group(1))
        # Help topics come from the generated catalog (help_catalog.py),
        # not from i18n keys; coverage lives in tests/test_help_catalog.py.
        kinds = set(re.findall(r'"(added|changed|removed)"', coder))
        quota = set(re.findall(r'quotaChip\("(\w+)"\)', app))
        # FileKit error codes thrown locally (server errors arrive already
        # localized); message() maps them through kit_err_<code>.
        throws = set(re.findall(r"""throw (?:new )?Error\(["']([A-Za-z][A-Za-z0-9_]*)["']\)""",
                                self.code + vendor))
        # Bot-state banner: app.js renders t("bot_status_" + linkState().code).
        link = re.search(r"linkState\(maintenance.*?\n  \},", core, re.S).group(0)
        bot_codes = set(re.findall(r'"(online|connecting|offline|maintenance)"', link))
        required = {f"tab_{name}" for name in tabs}
        required |= {f"engine_{name}" for name in engines}
        required |= {f"style_{name}" for name in styles}
        required |= {f"status_{name}" for name in queue.STATUS_LABELS}
        required |= {f"op_{name}" for name in miniapp.OPS}
        required |= {f"role_{name}" for name in ai.ROLES}
        required |= {f"coder_{name}" for name in kinds}
        required |= {f"quota_{part}_{name}" for name in quota for part in ("left", "none")}
        required |= {f"bot_status_{name}" for name in bot_codes}
        guarded = {f"act_{name}" for name in commands.COMMANDS}
        guarded |= {f"kit_err_{name}" for name in throws} | {"kit_err_QuotaExceededError"}
        return required, guarded

    def test_same_keys(self):
        self.assertEqual(set(self.i18n["es"]) ^ set(self.i18n["en"]), set())

    def test_no_duplicate_translation_keys(self):
        for language in ("es", "en"):
            section = (APP / "i18n" / f"{language}.js").read_text()
            keys = re.findall(r"^\s{2,4}([a-zA-Z_][a-zA-Z_0-9]*):", section, re.M)
            self.assertEqual(len(keys), len(set(keys)), language)

    def test_no_empty_values(self):
        for language, table in self.i18n.items():
            self.assertEqual([key for key, value in table.items() if not value.strip()], [], language)

    def test_placeholders_match(self):
        for key, text in self.i18n["es"].items():
            self.assertEqual(set(re.findall(r"\{(\w+)\}", text)), set(re.findall(r"\{(\w+)\}", self.i18n["en"][key])), key)

    def test_literal_keys_exist(self):
        # Both quote styles, in every client file (books, utilities,
        # notifications, boot loaders included).
        used = set(re.findall(r"""\bt\(["']([a-z0-9_]+)["']\s*[,)]""", self.code))
        used |= {key for key in re.findall(
            r"""["']((?:tile|topic|util|sugg|greet|intro)_[a-z0-9_]+)["']""", self.code)}
        self.assertEqual(sorted(used - set(self.i18n["en"])), [])

    def test_dynamic_keys_exist(self):
        required, _guarded = self._dynamic_keys()
        self.assertEqual(sorted(required - set(self.i18n["en"])), [])

    def test_no_orphan_keys(self):
        """Every dictionary key is reachable: quoted literally somewhere in
        the client or produced by a dynamic family above. Dead keys are
        parsed on every startup in both languages, so prune them instead
        of letting the dictionaries grow by accretion (audit P3-13)."""
        required, guarded = self._dynamic_keys()
        quoted = set(re.findall(r"""["']([a-z][a-z0-9_]*)["']""", self.code))
        used = (quoted & set(self.i18n["en"])) | required | guarded
        self.assertEqual(sorted(set(self.i18n["en"]) - used), [])

    def test_no_emoji_in_app(self):
        pictographic = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]")
        for path in APP.glob("*.*"):
            if path.suffix in {".js", ".css", ".html", ".toml"}:
                self.assertIsNone(pictographic.search(path.read_text()), path.name)


class Package(unittest.TestCase):
    def test_build_contains_every_file(self):
        import zipfile

        from michiflin import miniapp

        target = miniapp.build()
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(sorted(archive.namelist()), sorted(miniapp.package_names()))
            self.assertIsNone(archive.testzip())
        # Realistic package budget: ~384 KB after the phase C pruning,
        # with headroom for growth but nowhere near the old 4.6 MB
        # placeholder that would have hidden a 10x regression.
        self.assertLess(target.stat().st_size, 440_000)
