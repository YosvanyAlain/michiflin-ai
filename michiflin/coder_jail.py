"""Short-lived filesystem jail for untrusted Programador commands.

The worker receives only the current project, public read-only runtimes and a
private temporary filesystem. Network and PID namespaces are separate. Fail
closed if any mount, privilege drop or chroot operation is unavailable.

Aggregate limits sit on top of the per-process rlimits: when the host
delegates the cgroup v2 memory/cpu/pids controllers (typical on GitHub
Actions and systemd hosts), the whole command tree runs in a short-lived
cgroup with memory, CPU and task caps, so many children cannot multiply the
per-process limits. When delegation is unavailable the jail degrades to
rlimits alone in "auto" mode (logged once and visible via limits_status())
or refuses to run in "require" mode. /work normally runs on a quota tmpfs
(bytes and inodes) copied in before and back after the command, so a runaway
command cannot fill the host disk; CODER_WORK_MB=0 restores the legacy bind
mount without a byte quota.
"""
from __future__ import annotations

import logging
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from . import config

log = logging.getLogger("michiflin")

RUNNER = r'''#!/bin/sh
set -eu
umask 022
ROOT="$1"
WORK="$2"
TOOLPATH="$3"
CMD="$4"
CGNAME="$5"
CGMODE="$6"
MEMBYTES="$7"
CPUMAX="$8"
PIDS="$9"
WORK_MB="${10}"
WORK_INODES="${11}"
CGROOT="${12}"
shift 12
CG="$CGROOT/$CGNAME"
CGROUP_STATE=off
leave_cgroup() {
  if [ "$CGROUP_STATE" = on ]; then
    echo $$ 2>/dev/null > "$CGROOT/cgroup.procs" || true
    rmdir "$CG" 2>/dev/null || true
    CGROUP_STATE=off
  fi
}
if [ "$CGMODE" != off ]; then
  # Limits are written before joining, so a host without controller
  # delegation fails here instead of running with a half-configured cgroup.
  if mkdir "$CG" 2>/dev/null \
     && echo "$MEMBYTES" 2>/dev/null > "$CG/memory.max" \
     && echo "$CPUMAX" 2>/dev/null > "$CG/cpu.max" \
     && echo "$PIDS" 2>/dev/null > "$CG/pids.max" \
     && echo $$ 2>/dev/null > "$CG/cgroup.procs"; then
    CGROUP_STATE=on
    echo 0 2>/dev/null > "$CG/memory.swap.max" || true
    echo 1 2>/dev/null > "$CG/memory.oom.group" || true
  else
    rmdir "$CG" 2>/dev/null || true
    CGROUP_STATE=unavailable
    if [ "$CGMODE" = require ]; then
      mkdir -p "$ROOT"
      printf 'cgroup=unavailable work=none\n' 2>/dev/null > "$ROOT/.michiflin-limits" || true
      echo "[sandbox unavailable: cgroup v2 limits required but not delegated]" >&2
      exit 125
    fi
  fi
fi
mkdir -p "$ROOT/usr" "$ROOT/opt" "$ROOT/etc" "$ROOT/dev" "$ROOT/proc" "$ROOT/tmp" "$ROOT/work"
mount --bind /usr "$ROOT/usr"
mount -o remount,bind,ro "$ROOT/usr"
for path in bin sbin lib lib64; do
  if [ -L "/$path" ]; then
    ln -s "$(readlink "/$path")" "$ROOT/$path"
  elif [ -d "/$path" ]; then
    mkdir -p "$ROOT/$path"
    mount --bind "/$path" "$ROOT/$path"
    mount -o remount,bind,ro "$ROOT/$path"
  fi
done
# Only the individual installed runtime trees needed by Python/Node/etc., not
# the entire /opt tree or any bot state. Roots were validated by the parent.
for runtime in "$@"; do
  mkdir -p "$ROOT$runtime"
  mount --bind "$runtime" "$ROOT$runtime"
  mount -o remount,bind,ro "$ROOT$runtime"
done
for path in alternatives ssl/certs 'java-[0-9]*-openjdk'; do
  for source in /etc/$path; do
    if [ -d "$source" ]; then
      relative=${source#/etc/}
      mkdir -p "$ROOT/etc/$relative"
      mount --bind "$source" "$ROOT/etc/$relative"
      mount -o remount,bind,ro "$ROOT/etc/$relative"
    fi
  done
done
if [ -f /etc/ld.so.cache ]; then
  touch "$ROOT/etc/ld.so.cache"
  mount --bind /etc/ld.so.cache "$ROOT/etc/ld.so.cache"
  mount -o remount,bind,ro "$ROOT/etc/ld.so.cache"
fi
printf 'sandbox:x:65534:65534:sandbox:/work:/bin/sh\n' > "$ROOT/etc/passwd"
printf 'sandbox:x:65534:\n' > "$ROOT/etc/group"
mount -t tmpfs -o size=16m,mode=755,nosuid,nodev tmpfs "$ROOT/dev"
for dev in null zero random urandom; do
  touch "$ROOT/dev/$dev"
  mount --bind "/dev/$dev" "$ROOT/dev/$dev"
done
mkdir -m 1777 "$ROOT/dev/shm"
mount -t proc -o nosuid,nodev,noexec proc "$ROOT/proc"
mount -t tmpfs -o size=256m,mode=1777,nosuid,nodev tmpfs "$ROOT/tmp"
WORK_STATE=bind
if [ "$WORK_MB" -gt 0 ]; then
  mount -t tmpfs -o "size=${WORK_MB}m,nr_inodes=$WORK_INODES,mode=1777,nosuid,nodev" tmpfs "$ROOT/work"
  WORK_STATE=tmpfs
  if ! cp -a "$WORK/." "$ROOT/work/" 2>/dev/null; then
    printf 'cgroup=%s work=quota-exceeded\n' "$CGROUP_STATE" 2>/dev/null > "$ROOT/.michiflin-limits" || true
    echo "[sandbox: project exceeds the ${WORK_MB} MB work quota; command not run]" >&2
    leave_cgroup
    exit 126
  fi
  chown -RP 65534:65534 "$ROOT/work"
else
  mount --bind "$WORK" "$ROOT/work"
  mount -o remount,bind,nosuid,nodev "$ROOT/work"
fi
printf 'cgroup=%s work=%s\n' "$CGROUP_STATE" "$WORK_STATE" 2>/dev/null > "$ROOT/.michiflin-limits" || true
set +e
chroot "$ROOT" /usr/bin/setpriv --reuid=65534 --regid=65534 --clear-groups --no-new-privs \
  /usr/bin/env -i "PATH=$TOOLPATH" HOME=/tmp LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 \
  'JAVA_TOOL_OPTIONS=-Xms16m -Xmx256m -Xss512k -XX:MaxMetaspaceSize=256m -XX:CompressedClassSpaceSize=128m -XX:ReservedCodeCacheSize=64m -XX:ActiveProcessorCount=2 -XX:+UseSerialGC' \
  /usr/bin/prlimit --cpu=20 --as=2147483648 --fsize=20971520 --nproc=128 --nofile=1024 --core=0 --memlock=0 --msgqueue=0 --sigpending=64 -- \
  /bin/bash -c "cd /work; umask 000; $CMD"
CODE=$?
set -e
if [ "$CGROUP_STATE" = on ]; then
  # Background children must not keep writing /work during copy-back or
  # outlive the run; the PID namespace teardown is the backstop.
  for pid in $(cat "$CG/cgroup.procs" 2>/dev/null); do
    if [ "$pid" != $$ ]; then kill -9 "$pid" 2>/dev/null || true; fi
  done
fi
if [ "$WORK_STATE" = tmpfs ]; then
  # Never copy device nodes, fifos or sockets back to the host project, and
  # strip setuid/setgid bits the command may have set on its own files.
  find "$ROOT/work" \( -type b -o -type c -o -type p -o -type s \) -delete 2>/dev/null || true
  find "$ROOT/work" -type f -perm /6000 -exec chmod a-s {} + 2>/dev/null || true
  STAGE=$(mktemp -d "$(dirname "$WORK")/.michiflin-copy-XXXXXXXX")
  if cp -a "$ROOT/work/." "$STAGE/" 2>/dev/null; then
    OWNER=$(stat -c '%u:%g' "$WORK")
    find "$WORK" -mindepth 1 -delete
    find "$STAGE" -mindepth 1 -maxdepth 1 -exec mv -t "$WORK" -- {} +
    rmdir "$STAGE" 2>/dev/null || rm -rf "$STAGE"
    chown -RP "$OWNER" "$WORK" 2>/dev/null || true
  else
    # The original project is untouched; only this run's changes are lost.
    rm -rf "$STAGE"
    echo "[sandbox: could not copy the project back; original kept]" >&2
    if [ "$CODE" -eq 0 ]; then CODE=126; fi
  fi
fi
leave_cgroup
exit "$CODE"
'''

_last_status: dict[str, str] = {}
_warned_degraded = False


def limits_status() -> dict[str, object]:
    """Configured aggregate limits plus what the last run actually got."""
    return {
        "cgroup_mode": config.CODER_CGROUP_MODE,
        "memory_mb": config.CODER_MEMORY_MB,
        "cpu_percent": config.CODER_CPU_PERCENT,
        "work_mb": config.CODER_WORK_MB,
        "work_inodes": config.CODER_WORK_INODES,
        "last_cgroup": _last_status.get("cgroup", "unknown"),
        "last_work": _last_status.get("work", "unknown"),
    }


def _note_status(jail: Path) -> None:
    global _warned_degraded
    try:
        text = (jail / ".michiflin-limits").read_text(encoding="utf-8", errors="replace")[:200]
    except OSError:
        return
    for pair in text.split():
        key, separator, value = pair.partition("=")
        if separator and key in {"cgroup", "work"}:
            _last_status[key] = value
    if _last_status.get("cgroup") == "unavailable" and config.CODER_CGROUP_MODE == "auto" and not _warned_degraded:
        _warned_degraded = True
        log.warning("coder sandbox: cgroup v2 controllers not delegated; aggregate memory/CPU "
                    "limits unavailable, per-process rlimits only (set CODER_CGROUP_MODE=require to fail closed)")


def runtime_roots() -> list[str]:
    """Bind individual /opt toolchains only; never all of /opt or the user's home."""
    executables = [sys.executable, *(shutil.which(name) or "" for name in ("node", "gcc", "g++", "javac", "java"))]
    candidates: set[Path] = set()
    for value in executables:
        if not value:
            continue
        try:
            binary = Path(value).resolve(strict=True)
        except OSError:
            continue
        if not str(binary).startswith("/opt/"):
            continue
        # Standard installed runtimes place executables in <root>/bin.
        if binary.parent.name != "bin":
            continue
        root = binary.parent.parent
        if root in {Path("/opt"), Path("/opt/hostedtoolcache")} or not root.is_dir():
            continue
        candidates.add(root)
    # Do not attempt a nested mount inside a runtime already made read-only.
    roots: list[Path] = []
    for path in sorted(candidates, key=lambda item: len(item.parts)):
        if not any(parent == path or parent in path.parents for parent in roots):
            roots.append(path)
    return [str(path) for path in roots]


def run(work: Path, command: str, *, timeout: int, tool_path: str) -> tuple[int, str]:
    """Run in an isolated jail or return an error; never fall back to the host."""
    try:
        work = Path(work).resolve(strict=True)
        if not work.is_dir():
            return 1, "[sandbox unavailable]"
        jail = Path(tempfile.mkdtemp(prefix="michi-coder-jail-"))
        jail.chmod(0o755)
    except (OSError, ValueError):
        return 1, "[sandbox unavailable]"
    # The jail directory name is unique per run and safe as a cgroup name.
    cgroup_name = jail.name if re.fullmatch(r"[A-Za-z0-9_.-]+", jail.name) else ""
    try:
        args = ["sudo", "-n", "timeout", "-k", "3", str(timeout),
                "unshare", "--net", "--mount", "--pid", "--ipc", "--uts", "--propagation", "private", "--fork", "--kill-child", "--",
                "/bin/sh", "-c", RUNNER, "coder-jail", str(jail), str(work), tool_path, command,
                cgroup_name, config.CODER_CGROUP_MODE if cgroup_name else "off",
                str(config.CODER_MEMORY_MB * 1024 * 1024),
                f"{config.CODER_CPU_PERCENT * 1000} 100000", "192",
                str(config.CODER_WORK_MB), str(config.CODER_WORK_INODES), config.CODER_CGROUP_ROOT,
                *runtime_roots()]
        # No bot credentials or runtime environment are inherited by the
        # privileged setup process; the command receives a second clean env.
        env = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"}
        try:
            # A command can print without bound. Capture to an unlinked private
            # file instead of allocating its whole output in the bot's memory;
            # the jail's file-size limit applies to this inherited descriptor.
            with tempfile.TemporaryFile() as captured:
                result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=captured, stderr=subprocess.STDOUT, timeout=timeout + 10, env=env)
                size = captured.tell()
                captured.seek(0)
                if size > 32_000:
                    first = captured.read(16_000)
                    captured.seek(-16_000, 2)
                    raw = first + b"\n[...]\n" + captured.read(16_000)
                else:
                    raw = captured.read()
                _note_status(jail)
                return result.returncode, raw.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            _note_status(jail)
            return 124, ""
        except (OSError, subprocess.SubprocessError):
            return 1, "[sandbox unavailable]"
    finally:
        # The namespace has ended, so mounts have disappeared. The jail contains
        # no project or bot files, only empty mountpoints and system metadata.
        # A timed-out run may also leave its (now empty) cgroup behind.
        cleanup = ["sudo", "-n", "rm", "-rf", "--", str(jail)]
        try:
            subprocess.run(cleanup, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
            if cgroup_name:
                subprocess.run(["sudo", "-n", "rmdir", "--", f"{config.CODER_CGROUP_ROOT}/{cgroup_name}"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        except (OSError, subprocess.SubprocessError):
            pass
        shutil.rmtree(jail, ignore_errors=True)
