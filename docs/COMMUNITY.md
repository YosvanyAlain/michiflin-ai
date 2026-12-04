# Private Community & Feedback (`v6.2.0`)

Michiflin AI includes an optional, alias-only **Community** space and private **Feedback** ticket system directly inside the WebXDC mini app (**Home → Community**).

> **Espa&ntilde;ol:** consulta [COMMUNITY.es.md](COMMUNITY.es.md).

## Privacy guarantees

- **Zero emails or keys exposed:** Only a user-chosen alias (`3–20` chars) and circular monogram avatar + color are serialized to clients. Real addresses map to opaque internal IDs.
- **Pull-only (zero unsolicited notifications):** The view (`webxdc/views/community.js`) is lazy-loaded. Users who never open Community receive **zero** Delta Chat updates or notifications.
- **True hard-delete:** Deleting a message or purging a user completely removes the record from storage (plus its temporary image) and broadcasts `removed_ids` on delta sync — no *"Message deleted"* stubs remain.
- **Ephemeral messages & temporary media:** Room messages auto-expire (`ttl_hours`). Users can also set per-message burn timers (`15m`, `1h`, `24h`). Pinned admin notices without an explicit burn timer stay visible. Images are EXIF-stripped and compressed client-side to `≤ 62 KB` (server cap `64 KB`), purged after **4 hours**, and **excluded from encrypted backups**.

## Rooms

Fixed centered 3-room strip on mobile:

| ID | EN label | ES label | Default mode | Default TTL |
|---|---|---|---|---|
| `anuncios` | **Notices** | **Anuncios** | Read-only (`admin_only`, `locked`) | 168 h (7 d) |
| `general` | **General** | **General** | Open chat | 72 h (3 d) |
| `ayuda` | **Guides** | **Guías** | Read-only (`locked`, toggleable by staff) | 168 h (7 d) |

## Moderation (`Admin` / `Mod`)

- **Room controls:** TTL (`24 h` / `72 h` / `7 d`), slow mode (`0` / `10` / `30` / `60 s`), read-only lock, link blocking, and admin-only `clear_room` / `reset_all`.
- **User controls:** mute (`1 h` / `24 h`), shadow-mute, purge last 15 messages (hard-delete), ban/unban (including OpenPGP fingerprint ban), promote/demote moderators (admin only), report queue, and audit log.

## Feedback tickets (`#FB-NNN`)

- **Regular members:** Submit private categorized tickets (*Suggestion*, *Bug*, *AI*, *Other*) and view/reply to their own tickets.
- **Administrators:** See a dedicated **Feedback Inbox** (no self-submit form) organized as color-accented cards with status filters (*Open / Closed / All*) and category filters with live counters, quick reply, close/reopen, and delete.
