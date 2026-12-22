"""Fase 3b: Programador sandbox hardening (synthetic, no jail execution)."""
import subprocess
from pathlib import Path

from michiflin import coder, coder_jail


def test_jail_namespaces_limits_and_stdin():
    source = Path(coder_jail.__file__).read_text(encoding="utf-8")
    for token in ('"--ipc"', '"--uts"', '"--propagation", "private"',
                  "stdin=subprocess.DEVNULL", "--nofile=1024", "--core=0",
                  "remount,bind,nosuid,nodev"):
        assert token in source


def test_read_files_bounded_enumeration(tmp_path):
    for index in range(2100):
        (tmp_path / f"f{index:04d}.txt").write_text("x", encoding="utf-8")
    issues: list[str] = []
    found = coder.read_files(tmp_path, issues)
    assert len(found) <= coder.MAX_FILES
    assert any("too many files" in issue for issue in issues)


def test_remove_never_masks_result_on_timeout(tmp_path, monkeypatch):
    folder = coder.ROOT / "fase3b-remove-test"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "a.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(coder, "isolation", lambda: True)

    def boom(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="rm", timeout=30)

    monkeypatch.setattr(coder.subprocess, "run", boom)
    coder._remove(folder)  # must not raise
    assert not folder.exists()


def test_remove_refuses_outside_root(tmp_path, monkeypatch):
    outside = tmp_path / "keep.txt"
    outside.write_text("x", encoding="utf-8")
    calls = []
    monkeypatch.setattr(coder, "isolation", lambda: True)
    monkeypatch.setattr(coder.subprocess, "run", lambda *a, **k: calls.append(a))
    coder._remove(tmp_path)
    assert calls == []  # no sudo rm outside the project root
