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
    for sub in ("i18n", "components", "views"):
        d = APP / sub
        if d.is_dir():
            files.extend(sorted(d.glob("*.js")))
    return files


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

    def test_live_browser_startup_timeout_and_cleanup(self):
        result = subprocess.run(["node", str(ROOT / "tests" / "live_web.js")], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        self.assertIn("live web startup ok", result.stdout)


class Translations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.i18n = dictionaries()
        cls.code = "\n".join((APP / name).read_text() for name in (
            "app.js", "core.js", "coder.js", "live.js", "filekit.js",
            "components/changelog.js", "components/onboarding.js",
            "views/help.js", "views/community.js",
        ))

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
        used = set(re.findall(r'\bt\("([a-z0-9_]+)"\s*[,)]', self.code))
        used |= {key for key in re.findall(r'"((?:tile|topic|util|sugg|greet|intro)_[a-z0-9_]+)"', self.code)}
        self.assertEqual(sorted(used - set(self.i18n["en"])), [])

    def test_dynamic_keys_exist(self):
        from michiflin import ai, miniapp, queue

        tabs = re.findall(r'\{ id: "(\w+)", icon:', self.code)
        engines = json.loads(re.search(r"const ENGINES = (\[[^\]]+\])", self.code).group(1))
        helps = re.findall(r'\["(\w+)", "\w+"\]', re.search(r"(?:const HELP|var HELP_TOPICS) = (\[.*?\]);", self.code).group(1))
        expected = {f"tab_{name}" for name in tabs} | {f"engine_{name}" for name in engines}
        expected |= {f"help_{name}_{part}" for name in helps for part in "tb"}
        expected |= {f"status_{name}" for name in queue.STATUS_LABELS} | {f"op_{name}" for name in miniapp.OPS}
        expected |= {f"role_{name}" for name in ai.ROLES}
        self.assertEqual(sorted(expected - set(self.i18n["en"])), [])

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
        # The corresponding sources remain included. The explicitly documented
        # 4.6 MB budget covers the newly bundled offline EPUB/PDF engines.
        self.assertLess(target.stat().st_size, 4_600_000)
