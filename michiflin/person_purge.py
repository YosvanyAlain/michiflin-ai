"""Complete removal of one person (or of every non-owner) from state data.

State loading deliberately preserves unknown top-level fields, because they
may belong to a newer or older runtime. A purge that only knows today's
field names therefore leaves traces behind: invitee grants, per-chat
preferences, budgets and whatever an unknown field recorded about the
person. This module scrubs by attribution instead of by field name:

* a dict entry keyed by the person's address (or ``address:...``, as the
  per-chat preference records are) is dropped, at any depth;
* a record whose ``addr``/``owner``/``address``/``email``/``user`` field, or
  whose ``aliases`` list, names the person is dropped;
* a list item that is, or directly contains, the person's address is
  dropped (delivery history rows are ``[timestamp, ..., address]``);
* a string value mentioning the address is dropped with its entry, so no
  textual trace remains.

Relay aliases are resolved first: purging any alias purges the primary
grant and every other alias recorded for it. Other people, the owner and
unattributed/shared records are preserved exactly. The functions are pure:
the input is deep-copied, never mutated.
"""
from __future__ import annotations

import copy
import re
from typing import Any

EMAIL = re.compile(r"^[^ \s@]{1,128}@[^ \s@]{1,255}$")
_EMAIL_IN_TEXT = re.compile(r"[^\s@\"'<>()\[\]{},;:]+@[^\s@\"'<>()\[\]{},;:]+")
_ATTRIBUTION_FIELDS = ("addr", "owner", "address", "email", "user", "sender")


def _addr(value: Any) -> str:
    return str(value or "").strip().casefold()


def _emails_in(text: str) -> set[str]:
    return {_addr(match).rstrip(".") for match in _EMAIL_IN_TEXT.findall(text)}


def collect_targets(data: dict[str, Any], address: str) -> set[str]:
    """The address plus its primary grant key and every recorded alias."""
    target = _addr(address)
    targets = {target}
    invitees = data.get("invitees")
    if isinstance(invitees, dict):
        for primary, entry in invitees.items():
            if not isinstance(entry, dict):
                continue
            aliases = {_addr(alias) for alias in entry.get("aliases") or []
                       if isinstance(alias, str)}
            if _addr(primary) == target or target in aliases:
                targets.add(_addr(primary))
                targets.update(aliases)
    return {item for item in targets if item}


class _Scrubber:
    """Drop everything attributed to ``targets``; with ``targets=None``
    drop everything attributed to any non-owner email instead."""

    def __init__(self, owner: str, targets: set[str] | None) -> None:
        self.owner = _addr(owner)
        self.targets = targets
        self.removed = 0

    def _is_target(self, address: str) -> bool:
        if not address or address == self.owner:
            return False
        if self.targets is not None:
            return address in self.targets
        return bool(EMAIL.fullmatch(address))

    def _key_is_target(self, key: Any) -> bool:
        text = _addr(key)
        if self._is_target(text):
            return True
        # Per-chat records are keyed "address:chat_id"; unknown fields may
        # embed the address in a composite key. The owner never matches.
        if self.targets is not None:
            return any(target in text for target in self.targets)
        return any(self._is_target(email) for email in _emails_in(text))

    def _string_is_target(self, value: str) -> bool:
        if self.targets is not None:
            lowered = value.casefold()
            return any(target in lowered for target in self.targets)
        return any(self._is_target(email) for email in _emails_in(value))

    def _record_is_target(self, value: dict[str, Any]) -> bool:
        for field in _ATTRIBUTION_FIELDS:
            if self._is_target(_addr(value.get(field))):
                return True
        aliases = value.get("aliases")
        return isinstance(aliases, list) and any(
            self._is_target(_addr(alias)) for alias in aliases)

    def scrub(self, value: Any) -> Any:
        if isinstance(value, dict):
            result = {}
            for key, item in value.items():
                if self._key_is_target(key) or (
                        isinstance(item, dict) and self._record_is_target(item)) or (
                        isinstance(item, str) and self._string_is_target(item)):
                    self.removed += 1
                    continue
                result[key] = self.scrub(item)
            return result
        if isinstance(value, (list, tuple)):
            result = []
            for item in value:
                if isinstance(item, str) and self._string_is_target(item):
                    self.removed += 1
                    continue
                if isinstance(item, dict) and self._record_is_target(item):
                    self.removed += 1
                    continue
                if isinstance(item, (list, tuple)) and any(
                        isinstance(part, str) and self._string_is_target(part)
                        for part in item):
                    self.removed += 1
                    continue
                result.append(self.scrub(item))
            return result
        return value


def purge_person(data: dict[str, Any], address: str,
                 owner: str = "") -> tuple[dict[str, Any], dict[str, int]]:
    """State with every trace of ``address`` removed; input unchanged.

    Refuses to purge the owner. Counts are reported per top-level field.
    """
    target = _addr(address)
    if not EMAIL.fullmatch(target):
        raise ValueError("invalid address to purge")
    if owner and target == _addr(owner):
        raise ValueError("refusing to purge the owner")
    targets = collect_targets(data, target)
    if owner and _addr(owner) in targets:
        raise ValueError("refusing to purge the owner")
    clean = copy.deepcopy(data)
    counts: dict[str, int] = {}
    for field in list(clean):
        scrubber = _Scrubber(owner, targets)
        clean[field] = scrubber.scrub(clean[field])
        if scrubber.removed:
            counts[field] = scrubber.removed
    return clean, counts


def purge_non_owners(data: dict[str, Any],
                     owner: str) -> tuple[dict[str, Any], dict[str, int]]:
    """State with every non-owner trace removed, unknown fields included.

    Unattributed and shared records (no email attribution) are preserved;
    anything attributed to an email other than the owner's is dropped.
    """
    if not EMAIL.fullmatch(_addr(owner)):
        raise ValueError("invalid owner")
    clean = copy.deepcopy(data)
    counts: dict[str, int] = {}
    for field in list(clean):
        scrubber = _Scrubber(owner, None)
        clean[field] = scrubber.scrub(clean[field])
        if scrubber.removed:
            counts[field] = scrubber.removed
    return clean, counts
