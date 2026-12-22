"""Install-time steps must never inherit bot/backup secrets from the job env.

The session job carries every provider key in its environment so the bot
steps can use them, but package installers (pip, apt, Playwright, WARP)
execute third-party code. Those steps explicitly blank every secret-derived
variable; this test keeps the blanking list complete when secrets are added.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_VALUE = re.compile(r"secrets\.|secrets\[|github\.token")


def _job_env_secret_vars(text: str) -> set[str]:
    """Variables in a job-level env block whose value comes from a secret."""
    found: set[str] = set()
    in_job_env = False
    for line in text.splitlines():
        if line == "    env:":
            in_job_env = True
            continue
        if in_job_env:
            if line == "    steps:":
                in_job_env = False
                continue
            match = re.match(r"      ([A-Z][A-Z0-9_]*): (.*)$", line)
            if match and SECRET_VALUE.search(match.group(2)):
                found.add(match.group(1))
    return found


def _steps(text: str) -> list[str]:
    chunks = re.split(r"(?m)^      - ", text)
    return chunks[1:]


def _blanked_vars(step: str) -> set[str]:
    return set(re.findall(r'(?m)^          ([A-Z][A-Z0-9_]*): ""$', step))


INSTALL_MARKERS = (
    "actions/checkout@",
    "actions/setup-python@",
    "actions/setup-node@",
    "denoland/setup-deno@",
    "actions/cache@",
    "name: Install dependencies",
    "name: Build the isolated selective RAR reader",
    "name: Install browser",
    "name: Configure bounded one-shot local AI development test",
    "name: Prepare isolated local AI test",
    "name: Media egress",
    "name: Install offline verification dependencies",
    "name: Dependencies",
)


def _jobs(text: str) -> dict[str, str]:
    parts = re.split(r"(?m)^  ([a-z][a-z0-9-]*):$", text)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def test_install_steps_blank_every_job_secret():
    for workflow in ("michiflin.yml", "tests.yml"):
        text = (ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8")
        for job, body in _jobs(text).items():
            secrets = _job_env_secret_vars(body)
            if not secrets:
                continue
            if workflow == "michiflin.yml":
                assert len(secrets) >= 40, "expected the full provider secret set"
            for step in _steps(body):
                header = step.splitlines()[0] if step.splitlines() else ""
                if any(marker in header for marker in INSTALL_MARKERS):
                    missing = secrets - _blanked_vars(step)
                    assert not missing, f"{workflow}:{job} step {header!r} leaks {sorted(missing)}"


def test_dependencies_are_pinned_and_installed_with_hashes():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    for line in requirements.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            assert "==" in line and ">=" not in line, f"unpinned dependency: {line}"
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    assert lock.count("--hash=sha256:") >= 50
    for workflow in ("michiflin.yml", "tests.yml"):
        text = (ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8")
        assert "--pre" not in text, f"{workflow} installs prereleases"
        assert "pip install -U" not in text
        assert "--require-hashes -r requirements.lock" in text
