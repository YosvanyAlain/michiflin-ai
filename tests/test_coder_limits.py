"""Aggregate sandbox limits: cgroup v2 (or observable degradation) + /work quota.

Synthetic projects only. Real-jail tests skip where sudo/namespaces are
unavailable, mirroring test_coder_jail.py.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from michiflin import coder, coder_jail, config


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    project.chmod(0o777)
    return project


def _require_jail() -> None:
    if not coder.isolation():
        pytest.skip("requires sudo, mount namespaces, chroot and toolchains")


def test_limits_status_reports_configuration():
    status = coder_jail.limits_status()
    assert status["cgroup_mode"] in {"auto", "require", "off"}
    assert status["memory_mb"] >= 256
    assert status["work_mb"] >= 0
    assert status["last_cgroup"] in {"unknown", "on", "off", "unavailable"}


def test_invalid_cgroup_mode_refuses_to_start():
    env = {**os.environ, "CODER_CGROUP_MODE": "bogus"}
    result = subprocess.run([sys.executable, "-c", "import michiflin.config"],
                            capture_output=True, text=True, env=env, timeout=30,
                            cwd=Path(__file__).resolve().parents[1])
    assert result.returncode != 0
    assert "CODER_CGROUP_MODE" in result.stderr


def test_work_tmpfs_mirrors_changes_and_filters_dangerous_types(tmp_path):
    _require_jail()
    project = _project(tmp_path)
    (project / "a.txt").write_text("hola", encoding="utf-8")
    (project / "a.txt").chmod(0o644)
    code, _output = coder._run(
        project,
        "echo nuevo > b.txt; rm a.txt; mkdir sub; echo x > sub/c.txt; "
        "ln -s b.txt link; mkfifo fifo; chmod u+s b.txt")
    assert code == 0
    assert not (project / "a.txt").exists()          # deletion mirrored
    assert (project / "sub" / "c.txt").read_text().strip() == "x"
    assert os.readlink(project / "link") == "b.txt"  # symlink preserved
    assert not (project / "fifo").exists()           # fifo never copied back
    assert not (project / "b.txt").stat().st_mode & 0o6000  # setuid stripped
    assert coder_jail.limits_status()["last_work"] == "tmpfs"


def test_work_quota_bounds_aggregate_bytes(tmp_path, monkeypatch):
    _require_jail()
    monkeypatch.setattr(config, "CODER_WORK_MB", 16)
    project = _project(tmp_path)
    code, output = coder._run(project, "python3 -c \"\n"
                              "for i in range(40):\n"
                              "    try: open(f'f{i}', 'wb').write(b'x' * 1000000)\n"
                              "    except OSError as e: print('quota', e.errno); break\n"
                              "\"")
    assert code == 0, output
    assert "quota 28" in output  # ENOSPC from the tmpfs quota, not the host disk
    total = sum(item.stat().st_size for item in project.iterdir() if item.is_file())
    assert total <= 17 * 1024 * 1024


def test_work_quota_bounds_inodes(tmp_path, monkeypatch):
    _require_jail()
    monkeypatch.setattr(config, "CODER_WORK_INODES", 200)
    project = _project(tmp_path)
    code, _output = coder._run(project, "for i in $(seq 1 500); do touch f$i 2>/dev/null || break; done; ls | wc -l")
    assert code == 0
    assert len(list(project.iterdir())) <= 210


def test_project_over_quota_is_not_run_and_kept_intact(tmp_path, monkeypatch):
    _require_jail()
    monkeypatch.setattr(config, "CODER_WORK_MB", 16)
    project = _project(tmp_path)
    (project / "big.bin").write_bytes(b"x" * 20_000_000)
    code, output = coder._run(project, "echo ran > ran.txt")
    assert code == 126
    assert "work quota" in output
    assert not (project / "ran.txt").exists()
    assert (project / "big.bin").stat().st_size == 20_000_000


def test_legacy_bind_mount_still_available(tmp_path, monkeypatch):
    _require_jail()
    monkeypatch.setattr(config, "CODER_WORK_MB", 0)
    project = _project(tmp_path)
    code, _output = coder._run(project, "echo bind > result.txt")
    assert code == 0
    assert (project / "result.txt").read_text().strip() == "bind"
    assert coder_jail.limits_status()["last_work"] == "bind"


def test_cgroup_limits_written_when_delegated(tmp_path, monkeypatch):
    """A fake cgroup root proves the runner writes and joins the limits.

    Kernel enforcement needs real controller delegation (GitHub Actions /
    systemd), which this host may not provide; the unavailable path is
    covered by the require/auto tests below.
    """
    _require_jail()
    root = tmp_path / "cg"
    root.mkdir()
    (root / "cgroup.procs").write_text("", encoding="utf-8")
    monkeypatch.setattr(config, "CODER_CGROUP_ROOT", str(root))
    project = _project(tmp_path)
    code, _output = coder._run(project, "echo ok")
    assert code == 0
    assert coder_jail.limits_status()["last_cgroup"] == "on"
    children = [item for item in root.iterdir() if item.is_dir()]
    assert len(children) == 1
    written = {item.name: item.read_text().strip() for item in children[0].iterdir()}
    assert written["memory.max"] == str(config.CODER_MEMORY_MB * 1024 * 1024)
    assert written["cpu.max"] == f"{config.CODER_CPU_PERCENT * 1000} 100000"
    assert written["pids.max"] == "192"
    assert written["memory.swap.max"] == "0"


def test_require_mode_fails_closed_without_delegation(tmp_path, monkeypatch):
    _require_jail()
    project = _project(tmp_path)
    code, _output = coder._run(project, "echo probe")
    assert code == 0
    if coder_jail.limits_status()["last_cgroup"] == "on":
        pytest.skip("host delegates cgroup controllers; require mode succeeds here")
    monkeypatch.setattr(config, "CODER_CGROUP_MODE", "require")
    code, output = coder._run(project, "echo ran > ran.txt")
    assert code == 125
    assert "cgroup" in output
    assert not (project / "ran.txt").exists()  # command never ran


def test_auto_mode_degradation_is_observable(tmp_path):
    _require_jail()
    project = _project(tmp_path)
    code, _output = coder._run(project, "echo probe")
    assert code == 0
    # Either the aggregate cgroup was applied or the degradation is recorded
    # for the owner instead of being silent.
    assert coder_jail.limits_status()["last_cgroup"] in {"on", "unavailable"}
