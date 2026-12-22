"""Per-person usage for fair sharing: daily counters only, never what was asked or downloaded."""
from __future__ import annotations

import shutil
import time
from typing import Any

from . import access, admin, config, state
from .util import local_time, tr, utc_day

DAYS = 7                      # default weekly window (preserved for compatibility)
MONTH_DAYS = 30               # monthly summary & daily trend horizon
RETENTION_DAYS = 35           # retain 35 UTC calendar days per user for day/week/month stats
HEAVY_SHARE = 0.5             # more than half of all traffic among two or more active people
HEAVY_MIN_BYTES = 200 * 1024 * 1024
HEAVY_MIN_REQUESTS = 150
FIELDS = ("bytes", "jobs", "requests", "ai", "images", "code", "attempts")
# Daily AI allowances for people who are not administrators: kind -> (setting, counter).
ALLOWANCES = {"ask": ("ai_daily", "ai"), "image": ("image_daily", "images"), "code": ("code_daily", "code")}
# Provider-attempt budget: every real call to a shared provider (text, vision,
# transcription, image; failures and retries included) reserves one attempt
# before the call, so one visible quota unit can no longer amplify into dozens
# of provider calls and failures are not free or endlessly repeatable. The
# visible ask/image/code quotas keep their meaning (successful units); this is
# the backstop underneath them. Owner/administrators and a person's own
# personal-AI key are exempt, as are local/free routes that never call a
# provider. Setting ai_attempt_daily > 0 fixes the cap; 0 derives it from
# ai_daily (see attempt_limit_value).
ATTEMPT_FLOOR = 240        # a few full smart-agent runs (<=32 attempts each) plus images/transcription
ATTEMPT_PER_ASK = 4        # one smart-agent round tries at most 4 candidates
ATTEMPT_UNLIMITED_ASK = 1200  # ai_daily=0 (community): still a hard bound on failure loops


def _book() -> dict[str, dict[str, list[int]]]:
    with state.lock:
        book = state.data.get("people")
        if not isinstance(book, dict):
            book = state.data["people"] = {}
        return book


def _today_row(address: str) -> list[int]:
    """Today's counter row for one person, created/extended/pruned. Caller holds state.lock."""
    days = _book().setdefault(address, {})
    row = days.setdefault(utc_day(), [0] * len(FIELDS))
    row.extend([0] * (len(FIELDS) - len(row)))  # rows written before a field existed
    if not access.preserve_history():
        keep_n = max(DAYS, RETENTION_DAYS)
        for stale in sorted(days)[:-keep_n]:
            days.pop(stale, None)
    return row


def note(address: str, **counts: int) -> None:
    """Add to today's counters of one person (bytes delivered, jobs queued, app requests, AI requests)."""
    address = (address or "").strip().lower()
    if not address or not any(counts.values()):
        return
    with state.lock:
        row = _today_row(address)
        for index, name in enumerate(FIELDS):
            row[index] = int(row[index]) + int(counts.get(name, 0))
    state._save_soon()


def _day_keys(days: int, now: float | None = None) -> list[str]:
    base = time.time() if now is None else now
    return [time.strftime("%Y-%m-%d", time.gmtime(base - 86400 * back)) for back in range(days - 1, -1, -1)]


def totals(days: int = DAYS) -> dict[str, list[int]]:
    keep = set(_day_keys(max(1, int(days))))
    found: dict[str, list[int]] = {}
    with state.lock:
        for address, rows in _book().items():
            if not config.service_access_allowed(address):
                continue  # preserved historical usage is not an active person's share
            total = [0] * len(FIELDS)
            for day, row in rows.items():
                if day in keep:
                    for index, value in enumerate(row[:len(FIELDS)]):
                        total[index] += int(value)
            if any(total):
                found[address] = total
    return found


def sent_today(address: str) -> int:
    """Bytes delivered to this person in the last 24 hours."""
    address = (address or "").lower()
    now = time.time()
    with state.lock:
        return sum(int(item[1]) for item in state.data["sent"] if len(item) > 2 and item[2] == address and 0 <= now - item[0] < 86400)


def over_budget(address: str) -> bool:
    """A non-admin over the daily budget is served last, never refused."""
    budget = int(state.setting("user_daily_mb")) * 1024 * 1024
    return bool(budget) and not admin.is_admin(address or "") and sent_today(address) >= budget


def job_owner(job: dict[str, Any]) -> str:
    return str(job.get("addr") or f"chat:{job.get('chat')}").strip().lower()


def priority(job: dict[str, Any], busy: dict[str, int] | None = None) -> tuple:
    """Order for the next turn: in-budget first, people with fewer running jobs, less delivered today, then oldest."""
    owner = job_owner(job)
    return (over_budget(owner), (busy or {}).get(owner, 0), sent_today(owner), int(job["id"]))


def _host_limits() -> dict[str, Any]:
    """Current host-saturation guards & ephemeral media retention status."""
    from . import filekit, queue

    try:
        q_used = int(queue.queue_bytes())
    except Exception:
        q_used = 0
    try:
        fk_used = int(filekit.total_bytes())
    except Exception:
        fk_used = 0
    try:
        probe = config.JOB_ROOT if config.JOB_ROOT.exists() else config.CONFIG_DIR
        du = shutil.disk_usage(probe if probe.exists() else "/")
        disk_free, disk_total = int(du.free), int(du.total)
    except Exception:
        disk_free, disk_total = 0, 0
    mib = config.MIB
    return {
        "max_file_mb": int(config.MAX_FILE_BYTES // mib),
        "max_queue_mb": int(config.MAX_QUEUE_BYTES // mib),
        "max_filekit_mb": int(getattr(config, "MAX_FILEKIT_BYTES", 0) // mib),
        "min_free_disk_mb": int(config.MIN_FREE_DISK_BYTES // mib),
        "queue_used_bytes": q_used,
        "filekit_used_bytes": fk_used,
        "disk_free_bytes": disk_free,
        "disk_total_bytes": disk_total,
        "retain_media": bool(config.RETAIN_DOWNLOADED_MEDIA),
        "user_daily_mb": int(state.setting("user_daily_mb")),
        "user_jobs": int(state.setting("user_jobs")),
        "preparers": int(getattr(queue, "PREPARERS", 2)),
    }


def _window_summary(days_count: int, bucket: dict[str, list[int]]) -> dict[str, Any]:
    sums = [0] * len(FIELDS)
    active = 0
    for row in bucket.values():
        if any(row):
            active += 1
        for i in range(len(FIELDS)):
            sums[i] += int(row[i])
    all_bytes, all_jobs, all_reqs, all_ai, all_img, all_code, all_attempts = sums
    heavy_min_b = HEAVY_MIN_BYTES if days_count >= 7 else HEAVY_MIN_BYTES // 2
    heavy_min_r = HEAVY_MIN_REQUESTS if days_count >= 7 else HEAVY_MIN_REQUESTS // 3
    heavy_count = 0
    if active >= 2:
        for row in bucket.values():
            sb = row[0] / all_bytes if all_bytes else 0.0
            sr = row[2] / all_reqs if all_reqs else 0.0
            if (sb > HEAVY_SHARE and row[0] >= heavy_min_b) or (sr > HEAVY_SHARE and row[2] >= heavy_min_r):
                heavy_count += 1
    return {
        "days": days_count,
        "bytes": all_bytes,
        "jobs": all_jobs,
        "requests": all_reqs,
        "ai": all_ai,
        "images": all_img,
        "code": all_code,
        "attempts": all_attempts,
        "active": active,
        "avg_bytes_day": int(all_bytes // max(1, days_count)),
        "avg_bytes_user": int(all_bytes // active) if active else 0,
        "avg_requests_day": round(all_reqs / max(1, days_count), 1),
        "heavy_count": heavy_count,
    }


def _person_window(row: list[int], summary: dict[str, Any]) -> dict[str, Any]:
    all_bytes = summary["bytes"]
    all_reqs = summary["requests"]
    days_count = summary["days"]
    active = summary["active"]
    sb = row[0] / all_bytes if all_bytes else 0.0
    sr = row[2] / all_reqs if all_reqs else 0.0
    heavy_min_b = HEAVY_MIN_BYTES if days_count >= 7 else HEAVY_MIN_BYTES // 2
    heavy_min_r = HEAVY_MIN_REQUESTS if days_count >= 7 else HEAVY_MIN_REQUESTS // 3
    heavy = active >= 2 and ((sb > HEAVY_SHARE and row[0] >= heavy_min_b)
                             or (sr > HEAVY_SHARE and row[2] >= heavy_min_r))
    return {
        "bytes": int(row[0]),
        "jobs": int(row[1]),
        "requests": int(row[2]),
        "ai": int(row[3]),
        "images": int(row[4]),
        "code": int(row[5]),
        "attempts": int(row[6]),
        "share": round(sb, 3),
        "share_requests": round(sr, 3),
        "heavy": heavy,
    }


def report(extra_addresses: list[str] | None = None) -> dict[str, Any]:
    """Daily (1d), weekly (7d) and monthly (30d) shares & trends (amounts only, never contents).

    Preserves all legacy keys (`days`, `bytes`, `requests`, `active`, and flat
    per-person fields) for full compatibility with existing tests and older UIs.
    """
    now = time.time()
    keys_30 = _day_keys(MONTH_DAYS, now)
    set_30 = set(keys_30)
    set_7 = set(keys_30[-DAYS:])
    today_key = keys_30[-1]

    day: dict[str, list[int]] = {}
    week: dict[str, list[int]] = {}
    month: dict[str, list[int]] = {}
    last_active: dict[str, str] = {}
    active_days_7: dict[str, int] = {}
    active_days_30: dict[str, int] = {}
    series_map: dict[str, list[int]] = {k: [0] * (len(FIELDS) + 1) for k in keys_30}  # +1 for active users count

    known: set[str] = set()
    for item in extra_addresses or []:
        address = (item or "").strip().lower()
        if address and "@" in address:
            known.add(address)

    with state.lock:
        for raw_addr, rows in _book().items():
            address = (raw_addr or "").strip().lower()
            if not address or not config.service_access_allowed(address):
                continue
            if "@" in address:
                known.add(address)
            d_tot = [0] * len(FIELDS)
            w_tot = [0] * len(FIELDS)
            m_tot = [0] * len(FIELDS)
            d7_cnt = 0
            d30_cnt = 0
            latest = ""
            for dkey, row in rows.items():
                vals = [int(v) for v in row[:len(FIELDS)]]
                if len(vals) < len(FIELDS):
                    vals.extend([0] * (len(FIELDS) - len(vals)))
                if not any(vals):
                    continue
                if dkey > latest:
                    latest = dkey
                if dkey == today_key:
                    for i in range(len(FIELDS)):
                        d_tot[i] += vals[i]
                if dkey in set_7:
                    d7_cnt += 1
                    for i in range(len(FIELDS)):
                        w_tot[i] += vals[i]
                if dkey in set_30:
                    d30_cnt += 1
                    srow = series_map[dkey]
                    for i in range(len(FIELDS)):
                        m_tot[i] += vals[i]
                        srow[i] += vals[i]
                    srow[len(FIELDS)] += 1
            if any(d_tot):
                day[address] = d_tot
            if any(w_tot):
                week[address] = w_tot
            if any(m_tot):
                month[address] = m_tot
            if latest:
                last_active[address] = latest
            active_days_7[address] = d7_cnt
            active_days_30[address] = d30_cnt

    known |= set(month) | set(week) | set(day)
    win_day = _window_summary(1, day)
    win_week = _window_summary(DAYS, week)
    win_month = _window_summary(MONTH_DAYS, month)

    all_bytes = win_week["bytes"]
    all_requests = win_week["requests"]
    active = sum(1 for row in week.values() if row[0] or row[2])
    people = []
    zero = [0] * len(FIELDS)

    def sort_key(address: str) -> tuple:
        row_w = week.get(address, zero)
        row_m = month.get(address, zero)
        return (-int(row_w[0]), -int(row_w[2]), -int(row_m[0]), address)

    for address in sorted(known, key=sort_key):
        if not config.service_access_allowed(address):
            continue
        row_d = day.get(address, zero)
        row_w = week.get(address, zero)
        row_m = month.get(address, zero)
        pw_day = _person_window(row_d, win_day)
        pw_week = _person_window(row_w, win_week)
        pw_month = _person_window(row_m, win_month)
        share_bytes = row_w[0] / all_bytes if all_bytes else 0.0
        share_requests = row_w[2] / all_requests if all_requests else 0.0
        heavy = active >= 2 and ((share_bytes > HEAVY_SHARE and row_w[0] >= HEAVY_MIN_BYTES)
                                 or (share_requests > HEAVY_SHARE and row_w[2] >= HEAVY_MIN_REQUESTS))
        people.append({
            "address": address,
            "bytes": int(row_w[0]),
            "jobs": int(row_d[1]),
            "requests": int(row_d[2]),
            "ai": int(row_d[3]),
            "images": int(row_d[4]),
            "code": int(row_d[5]),
            "attempts": int(row_d[6]),
            "share": round(share_bytes, 3),
            "share_requests": round(share_requests, 3),
            "heavy": heavy,
            "today": int(row_d[0]),
            "period_bytes": int(row_w[0]),
            "period_jobs": int(row_w[1]),
            "period_requests": int(row_w[2]),
            "period_ai": int(row_w[3]),
            "period_attempts": int(row_w[6]),
            "month_bytes": int(row_m[0]),
            "month_jobs": int(row_m[1]),
            "month_requests": int(row_m[2]),
            "month_ai": int(row_m[3]),
            "month_attempts": int(row_m[6]),
            "windows": {"day": pw_day, "week": pw_week, "month": pw_month},
            "last_active": last_active.get(address, ""),
            "active_days_7": int(active_days_7.get(address, 0)),
            "active_days_30": int(active_days_30.get(address, 0)),
            "over": over_budget(address),
            "admin": admin.is_admin(address),
        })

    series = [
        {
            "day": dkey,
            "bytes": int(series_map[dkey][0]),
            "jobs": int(series_map[dkey][1]),
            "requests": int(series_map[dkey][2]),
            "ai": int(series_map[dkey][3]),
            "images": int(series_map[dkey][4]),
            "code": int(series_map[dkey][5]),
            "attempts": int(series_map[dkey][6]),
            "active": int(series_map[dkey][6]),
        }
        for dkey in keys_30
    ]

    return {
        "days": DAYS,
        "retention_days": RETENTION_DAYS,
        "bytes": all_bytes,
        "requests": all_requests,
        "active": active,
        "total_people": len(people),
        "people": people,
        "windows": {"day": win_day, "week": win_week, "month": win_month},
        "series": series,
        "host_limits": _host_limits(),
        "budget_mb": int(state.setting("user_daily_mb")),
        "max_jobs": int(state.setting("user_jobs")),
        "paused": bool(state.flag("queue_paused")),
        "limited": sorted(state.flag("limited") or []),
        "ai": _ai_rules(),
    }


def _ai_rules() -> dict[str, int]:
    from . import ai

    return {"ask": int(state.setting("ai_daily")), "image": int(state.setting("image_daily")), "code": int(state.setting("code_daily")),
            "attempt": attempt_limit_value(),
            "reserve": int(state.setting("ai_reserve")), "left": round(ai.capacity_left() * 100)}


def used_today(address: str, kind: str) -> int:
    index = FIELDS.index(ALLOWANCES[kind][1])
    with state.lock:
        row = _book().get((address or "").lower(), {}).get(utc_day()) or []
    return int(row[index]) if index < len(row) else 0


def limit_for(address: str, kind: str) -> int:
    """Daily allowance of one kind; 0 means unlimited (always for administrators)."""
    if not address or admin.is_admin(address):
        return 0
    return int(state.setting(ALLOWANCES[kind][0]))


def next_reset() -> float:
    return (int(time.time()) // 86400 + 1) * 86400.0


def allowed(address: str, kind: str) -> bool:
    limit = limit_for(address, kind)
    return not limit or used_today(address, kind) < limit


def spend(address: str, kind: str) -> None:
    note(address, **{ALLOWANCES[kind][1]: 1})


def attempt_limit_value() -> int:
    """Effective daily provider-attempt cap for a non-administrator.

    An explicit ai_attempt_daily setting wins. Otherwise it derives from the
    ask allowance so raising ai_daily raises the backstop with it, with a
    floor that still allows several full smart-agent runs; unlimited asks
    (community default) still get a finite bound on failure loops. To
    effectively disable it an administrator sets a very large value.
    """
    configured = int(state.setting("ai_attempt_daily") or 0)
    if configured > 0:
        return configured
    asks = int(state.setting("ai_daily") or 0)
    return max(ATTEMPT_FLOOR, ATTEMPT_PER_ASK * asks) if asks else ATTEMPT_UNLIMITED_ASK


def attempt_limit(address: str) -> int:
    """Daily provider-attempt cap; 0 means exempt (owner/administrators, no person)."""
    if not address or admin.is_admin(address):
        return 0
    return attempt_limit_value()


def attempts_used_today(address: str) -> int:
    index = FIELDS.index("attempts")
    with state.lock:
        row = _book().get((address or "").strip().lower(), {}).get(utc_day()) or []
    return int(row[index]) if index < len(row) else 0


def attempts_allowed(address: str) -> bool:
    limit = attempt_limit(address)
    return not limit or attempts_used_today(address) < limit


def reserve_attempt(address: str) -> bool:
    """Reserve one provider attempt before the real call; False = budget exhausted, do not call.

    Atomic check-and-increment under state.lock, so concurrent requests of the
    same person cannot race past the cap. Owner/administrators and requests
    with no person behind them (system/health) are exempt and not counted.
    A reserved attempt is spent even if the provider then fails: that is the
    point. refund_attempt is only for when no provider call was made at all.
    """
    address = (address or "").strip().lower()
    if not address or admin.is_admin(address):
        return True
    with state.lock:
        row = _today_row(address)
        index = FIELDS.index("attempts")
        if int(row[index]) >= attempt_limit_value():
            return False
        row[index] = int(row[index]) + 1
    state._save_soon()
    return True


def refund_attempt(address: str) -> None:
    """Give back a reservation when no provider call happened (e.g. a local
    budget guard refused first). Never for a provider failure after a real
    attempt: refunding those would reopen the free-failure loop."""
    address = (address or "").strip().lower()
    if not address or admin.is_admin(address):
        return
    with state.lock:
        row = _book().get(address, {}).get(utc_day())
        if row:
            row.extend([0] * (len(FIELDS) - len(row)))
            index = FIELDS.index("attempts")
            row[index] = max(0, int(row[index]) - 1)
    state._save_soon()


def reserve_low() -> bool:
    """True when the shared AI capacity left today is below the administrators' reserve."""
    from . import ai

    reserve = int(state.setting("ai_reserve"))
    return bool(reserve) and ai.capacity_left() * 100 < reserve


def limit_text(kind: str, locale: str) -> str:
    address = state.request_sender()
    at = local_time(next_reset(), "%H:%M")
    if kind == "attempt":
        limit = attempt_limit(address) or attempt_limit_value()
        return tr(locale, f"Llegaste a tus {limit} intentos de IA de hoy (cada llamada a un proveedor cuenta, también si falla). "
                          f"Se renuevan a las {at}; las rutas locales siguen disponibles.",
                  f"You reached your {limit} AI attempts for today (every provider call counts, including failed ones). "
                  f"They renew at {at}; local routes remain available.")
    limit = limit_for(address, kind)
    words = {"ask": ("consultas de IA", "AI requests"), "image": ("imágenes", "images"), "code": ("proyectos del Programador", "Coder projects")}[kind]
    return tr(locale, f"Llegaste a tus {limit} {words[0]} de hoy. Se renuevan a las {at}.",
              f"You reached your {limit} {words[1]} for today. They renew at {at}.")


def reserve_text(locale: str) -> str:
    at = local_time(next_reset(), "%H:%M")
    return tr(locale, f"Queda poca IA por hoy y se reserva para la administración; usa un modelo rápido o vuelve después de las {at}.",
              f"Little AI is left today and it is reserved for administration; use a fast model or come back after {at}.")


def quota_view(address: str) -> dict[str, Any] | None:
    """What a person has left today, for the app; None for administrators."""
    if not address or admin.is_admin(address):
        return None
    view: dict[str, Any] = {"reset": next_reset(), "low": reserve_low()}
    for kind in ALLOWANCES:
        view[kind] = {"used": used_today(address, kind), "limit": limit_for(address, kind)}
    view["attempt"] = {"used": attempts_used_today(address), "limit": attempt_limit(address)}
    return view


def clear() -> None:
    with state.lock:
        if access.preserve_history():
            state.data["people"].pop(config.OWNER_ADDRESS, None)
        else:
            state.data["people"] = {}
    state.save()
