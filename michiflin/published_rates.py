"""Bounded, anonymous reading of elTOQUE's published informal table.

Independent from the authenticated API: never called as a workaround for an
API authorization error or rate limit. No widget credentials or proxy retries.
Only six named informal currencies are accepted; raw API history is untouched.
"""
from __future__ import annotations

import copy
import re
import threading
import time
from datetime import datetime
from typing import Any

from . import config, net, state

URL = "https://eltoque.com/tasas-de-cambio-cuba/mercado-informal"
CODES = ("USD", "EUR", "CAD", "MXN", "ZELLE", "CLA")
_LOCK = threading.Lock()
_next_attempt = 0.0
MONTHS = {name: i + 1 for i, name in enumerate(("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"))}


def parse(markup: str, observed: float | None = None) -> dict[str, Any]:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(markup, "lxml")
    checked = time.time() if observed is None else observed
    for table in soup.find_all("table"):
        rates: dict[str, float] = {}
        invalid = False
        for row in table.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) < 2:
                continue
            code_match = re.match(r"^1\s*(USD|EUR|ECU|CAD|MXN|ZELLE|CLA)", cells[0].get_text(" ", strip=True))
            if not code_match:
                continue
            code = "EUR" if code_match[1] == "ECU" else code_match[1]
            value_match = re.fullmatch(r"\s*([0-9]+(?:[.,][0-9]+)?)\s*CUP(?:\s*[+−-]\s*[0-9]+(?:[.,][0-9]+)?)?\s*", cells[-1].get_text(" ", strip=True))
            if code in rates or not value_match:
                invalid = True
                break
            value = float(value_match[1].replace(",", "."))
            if not 0 < value < 1e9:
                invalid = True
                break
            rates[code] = value
        if invalid or set(rates) != set(CODES):
            continue
        # The provider's publication time, not the time of a redraw/refetch.
        following = " ".join(str(node).strip() for node in list(table.find_all_next(string=True))[:180])
        match = re.search(r"(\d{1,2}) de (\w+) de (\d{4}) a las (\d{1,2}):(\d{2})\s*([ap])\.?\s*m\.?", following, re.I)
        if not match:
            raise ValueError("publication_time_missing")
        day, month, year, hour, minute, period = match.groups()
        hour_number = int(hour)
        if not 1 <= hour_number <= 12:
            raise ValueError("publication_time_invalid")
        stamp = datetime(int(year), MONTHS[month.lower()], int(day), hour_number % 12 + (12 if period.lower() == "p" else 0), int(minute), tzinfo=config.LOCAL_ZONE).timestamp()
        if stamp > checked + 300 or stamp <= 0:
            raise ValueError("publication_time_invalid")
        return {"rates": rates, "at": stamp, "checked_at": checked,
                "source": "elTOQUE · tabla publicada", "url": URL, "market": "informal",
                "units": {code: "unit" for code in CODES}}
    raise ValueError("published_table_missing")


def saved() -> dict[str, Any] | None:
    with state.lock:
        row = state.data.get("eltoque_public_table")
        if not isinstance(row, dict) or not isinstance(row.get("rates"), dict) or set(row["rates"]) != set(CODES):
            return None
        result = copy.deepcopy(row)
    result["stale"] = bool(result.get("error")) or time.time() - float(result.get("at") or 0) > 2 * config.ELTOQUE_REFRESH_SECONDS
    return result


def refresh() -> dict[str, Any] | None:
    global _next_attempt
    if not _LOCK.acquire(blocking=False):
        return saved()
    try:
        if time.monotonic() < _next_attempt:
            return saved()
        state.check_work_allowed()
        _next_attempt = time.monotonic() + max(300, config.ELTOQUE_REFRESH_SECONDS)
        try:
            response = net.fetch(URL, anonymous=True, retry_blocked=False, follow_redirects=False,
                                 stream=True, timeout=(10, 25))
            try:
                if response.status_code != 200:
                    raise ValueError("http")
                markup = net.read_limited(response, 2_000_000).decode("utf-8")
            finally:
                response.close()
            item = parse(markup)
            state.check_work_allowed()
            with state.lock:
                old = copy.deepcopy(state.data.get("eltoque_public_table"))
                if isinstance(old, dict) and float(old.get("at") or 0) > item["at"]:
                    return saved()
                state.data["eltoque_public_table"] = item
                try:
                    state.save()
                except (OSError, ValueError, TypeError):
                    if old is None:
                        state.data.pop("eltoque_public_table", None)
                    else:
                        state.data["eltoque_public_table"] = old
                    raise
        except (ValueError, KeyError, UnicodeError, OSError, TypeError) as exc:
            with state.lock:
                previous = state.data.get("eltoque_public_table")
                if isinstance(previous, dict):
                    previous["error"] = "unavailable"
                    try:
                        state.save()
                    except (OSError, ValueError, TypeError):
                        pass
        return saved()
    finally:
        _LOCK.release()
