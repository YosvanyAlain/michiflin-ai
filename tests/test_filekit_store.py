"""Shared browser fixture for host archive engine and crypto envelope tests."""
import contextlib
import functools
import http.server
import threading
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROOT = Path(__file__).resolve().parents[1] / "webxdc"


@contextlib.contextmanager
def page_fixture(engine="chromium"):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_args):
            pass
        def translate_path(self, path):
            if path.split('?')[0] == '/filekit-worker.js' or path.startswith('/vendor/7zip/'):
                return str(ROOT.parent / 'michiflin/host_archive' / path.lstrip('/'))
            return super().translate_path(path)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as pw:
            browser = getattr(pw, engine).launch()
            page = browser.new_page(bypass_csp=True)  # harness worker/evaluate vs production CSP
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            try:
                yield page
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
