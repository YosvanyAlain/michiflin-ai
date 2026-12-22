# Changelog

## 6.2.14 (2026-12-03)

### Single active miniapp recovery
- /app now delivers the active replacement without requiring a recovery subcommand. The previous spelling remains accepted for compatibility.
- Once the replacement is sent, previous copies for that recipient and bot identity cannot issue requests or receive replies. Their messages and local storage are not deleted; failed sends leave the previous copy active.
- A neutral recovery caption explains that server-side data remains available, without claiming to restore deleted device-local data. A short double-tap guard always replies and replaces the former long recovery suppression.

### Cleared-chat miniapp recovery hotfix
- An explicit /app can resend an authorized miniapp when its message cannot be located, while preserving earlier bindings and local data.
- Repeated explicit requests always receive guidance instead of being silently suppressed; device-local deletion is not inferred from the server mailbox. The recovery command is included when the server still retains its own message.

### Retained backup capacity hotfix
- Encrypted state can roll over into private draft generations before a release reaches its asset limit, without deleting historical snapshots or publishing release notifications.
- Recovery searches the fenced generations and verifies the newest snapshot; unreadable generation catalogs and invalid newest clean snapshots fail closed instead of restoring stale state.

### Server-side device recovery hotfix
- Explicit `/app recuperar` or `/app recover` can deliver a fresh copy when the bot still retains the earlier message but a replacement device does not have it. Existing copies and local data remain untouched; consecutive recovery requests are deduplicated and all access checks remain in force.
- The 6.2.14 client package is unchanged; this fix does not retire existing miniapps.

- Reorganized bilingual help, verified destinations and updated Help Group and offline-tool descriptions.
- More consistent settings labels, accessible onboarding and role-aware interface controls.
- Expanded controlled interface regression coverage without destructive production actions.
- Administrative restart now uses the normal drain, flush and save path instead of a hard process exit.
- CI discovers current tests automatically across its existing matrix; stale test paths and static-check blockers are corrected.

## 6.2.1 (2026-12-05)

- **Unlimited daily downloads per user with shared host-saturation caps:** Removed the `1024 MB` daily per-user download quota in production (`USER_DAILY_MB=0` in `michiflin.yml` and `config.py`). Reinforced shared host limits across all concurrent users so simultaneous downloads/uploads cannot exhaust the host: `MAX_FILE_MB=1024`, `MAX_QUEUE_MB=4096`, `MAX_FILEKIT_MB=2048` (new global reservation-tracked File Kit cap in `michiflin/filekit.py`), and `MIN_FREE_DISK_MB=2048`.
- **Non-persistent downloaded media across handovers by default:** Defaulted `RETAIN_DOWNLOADED_MEDIA=0` and `STATE_BACKUP_INCLUDE_MEDIA=0` everywhere (not only in GitHub Actions), expanded `media_retention.py` to exclude extra audio/video suffixes plus `.part`/`.ytdl`/numbered split chunks (`.001`–`.999`) from `-blobs/` in `state_backup.py`, and run immediate stale-media cleanup on `queue.start()`.
- **Enhanced admin usage analytics (Daily / Weekly / Monthly):** Extended `michiflin/usage.py` retention from 7 to **35 UTC days** (backwards-compatible payload adding `windows.{day,week,month}`, 30-day `series`, `host_limits`, and per-user `windows`, `last_active`, `active_days_7`, `active_days_30`). Upgraded `usageSection()` in `webxdc/app.js` with **Today / 7d / 30d** switching, 4 KPI summary cards, a pure-SVG trend chart (Data / Downloads / AI / Requests), live host capacity & ephemeral-media card, user filter/sort controls, and expandable 3-period comparison per user.

## 6.2.0 (2026-12-04)

- **Dedicated Community card on Home:** Moved Community out of Apps into its own highlighted entry card on the Home screen with a crisp monochrome SVG chat icon (`chatDots`).
- **Mobile-first full-height Community UX:** Sticky pill composer always visible above the bottom tab bar with zero scrolling (`320px–430px`), collapsible in-room search bar, fixed centered 3-room strip (`Anuncios` / `General` / `Guías` · `Notices` / `General` / `Guides`) with zero horizontal clipping, and verbose footer/composer copy removed.
- **SVG-only UI icons & monogram avatars:** Replaced all emoji UI glyphs across Community and Feedback with theme-aligned Prism SVG icons and circular monogram avatars (retaining only standard chat message reactions).
- **True hard-delete:** Deleting a message or purging a user's messages completely removes them from room state (plus legacy `"deleted": true` tombstones), deletes temporary images, and emits `removed_ids` on delta sync so zero *"Message deleted"* stubs remain.
- **Read-only default rooms & sticky pins:** Both non-General rooms (`anuncios` and `ayuda`) default to `locked: True` via one-time migration (`rooms_ro_v2`); pinned admin messages without an explicit burn timer survive room TTL auto-expiration.
- **Admin Feedback inbox:** Administrators no longer see a self-submit ticket form; Feedback renders as a card inbox with live status (`Open` / `Closed` / `All`) and category (`Suggestion` / `Bug` / `AI` / `Other`) filter pills, counters, quick reply, close/reopen, and delete actions. Regular users keep the compact submit form + own ticket list.
- **Keyless BlockRun AI gateway:** Added `blockrun` (`https://blockrun.ai/v1`, `nvidia/nemotron-3.5-bolt`, `nvidia/nemotron-3.5-lightning`, `stepfun/step-5-preview`, `thinkingmachines/inkling-2-small`) under `FREE_GATEWAYS`.
- **Repository cleanup & bilingual docs:** Removed obsolete tracked PDFs, v5 manual assets/generator, 22 unreferenced media captures, 5 dated Nov-2026 audit notes, 8 orphan UI probe scripts, and 5 dead Python helper functions; updated ES/EN documentation (`README`, `AI_PROVIDERS`, `COMMUNITY`, `MIGRATION`, `CHANGELOG`, `.env.example`).

## 6.1.0 (2026-12-04)

- **Private Community & Feedback (`@op("community")`, `@op("feedback")`):** Alias-only, pull-only ephemeral rooms inside the WebXDC mini app (zero emails exposed, zero notifications unless opened), polls, reactions, replies, per-message burn timers (`15m`/`1h`/`24h`), EXIF-stripped temporary images (`≤ 64 KB`, purged after 4 h, excluded from backups), moderation roles (`Admin` / `Mod`), and private Feedback tickets (`#FB-NNN`).
- **Delta Chat 2.62+ multi-relay binding:** Verified OpenPGP fingerprint binding across multiple rotating relay addresses (`community.py`, `identity_guard.py`).
- **Private-only focus & group auto-leave:** Disabled public group tools (`GROUP_PUBLIC_TOOLS=0`) and silently leave public groups when added (`AUTO_LEAVE_GROUPS=1`).
- **Modular WebXDC architecture:** Split monolithic frontend files into `webxdc/i18n/{es,en,index}.js` (100 % ES/EN key parity), `components/{changelog,onboarding}.js`, `views/{help,community}.js`, and `styles/{wave7,community}.css`.

## 6.0.0 (2026-12-04)

- **Built-in offline Library & reader:** Searches 8 open catalogues (Open Library, Internet Archive, Project Gutenberg, OpenAlex, arXiv, Standard Ebooks, Google Books, Wikisource) with PDF default; opens saved PDF (PDF.js with zoom, Light/Sepia/Night tones, search), paginated EPUB, and TXT (typography, bookmarks, progress, local read-aloud) offline inside the mini app.
- **UI redesign & onboarding:** Premium Prism visual polish, orbital splash, first-run guided tour, searchable Help center, bilingual What's New changelog, 15 compact utilities (incl. Cuba/offline helpers), and legacy miniapp hard-blocking.
- **AI catalog refresh:** Retired GitHub Models (`ENABLE_RETIRED_GHMODELS=0`), added optional NVIDIA NIM (`NVIDIA_API_KEY`) and Cohere (`COHERE_API_KEY`), and validated local `Qwen 3.5 4B` GGUF in bounded CPU test runs.

## 5.5.0

- Integrate the existing parts joiner directly inside the file kit, retaining raw and compatible media joining, ordering, gap checks and available verification. Add streaming remote `.001` joins with optional encrypted SHA-256 verification; media remuxing remains on-device.
- Add folder-scoped select-all, long-name scrolling and previewed, atomic bulk renaming with extension-aware modes and undo/redo.
- Add selective server-side RAR inspection and extraction in a restricted, networkless native worker. Archive bytes and selected output are streamed, passwords and member selections are sealed, and unsafe paths or links are rejected. Include the separately licensed official UnRAR 7.30 beta 2 source; compatibility, isolation and resources are not guaranteed.
- Cover encrypted RAR4/RAR5, solid and multivolume samples, untrusted paths, unavailable isolation, low resources, real encrypted bridge and synthetic Chromium/WebKit UI. A separate local 600 MiB streaming check does not prove all large archives or physical devices work.
- The server workspace and RAR scratch files remain temporary, not a backup. The bot identity, previous miniapps, jobs and original phone files are not replaced or migrated by this update.
- Allow one explicitly configured backup administrator. The default verified-contact policy remains unchanged; an independently opted-in email-key recovery mode accepts a new encrypted key for a currently permitted address, retires the prior key and checkpoints the change. This mode is vulnerable to sender impersonation, which encryption alone cannot prevent. Older chat-bound jobs and local WebXDC storage are preserved but are not automatically moved to the replacement chat.

## 5.4.0

- Add an ES/EN file kit under Downloads, with a scrollable tree, offline copies, a temporary authenticated server workspace, folder organization, text editing, preview, undo/redo and explicit history cleanup. The existing parts joiner is nested under the kit and can open selected local copies.
- Add ZIP/7z creation and extraction, optional passwords and volumes, and RAR extraction using separately licensed 7-Zip 26.05 WebAssembly. Local operations have an adjustable memory budget. Remote extraction requires a short-lived, networkless Linux sandbox and fails closed if isolation is unavailable. Supported variants and practical sizes depend on the client and memory.
- Keep originals untouched. Server imports use one-use, session- and sender-bound attachment drafts and verify the chosen file's size and SHA-256. Finished downloads are copied only when integrity can be verified; playable media segments and archive volumes are checked against their individual hashes. File-kit exports use the existing queue and mailbox ceilings, without remuxing the file.
- Protect archive passwords, remote text edits and previews with ephemeral encrypted envelopes. File names and operation metadata remain in the encrypted chat updates. Local storage is per miniapp instance and can be reclaimed; the server workspace is temporary and is not part of the state backup.
- Add synthetic adversarial, process-locking, Chromium, WebKit, bridge and isolated-worker checks to CI. Browser-engine tests are not a substitute for testing WebXDC on physical Android and iOS devices.
- Restore a no-AI-quota translation path when the unofficial Google endpoint is unavailable or rate-limited: use the configured LibreTranslate service, then independently operated Apertium beta where the language pair is available. Apertium is rule-based, approximate and may mark unknown words with `*`; uncertain language detection requires an explicit source. Respect provider `Retry-After`, show which service was used, prevent duplicate clicks, and never return a partially translated text. All services receive submitted text and can impose limits.

## 5.3.1

- Coordinate automatic welcome, chat fallback and upgrade deliveries so overlapping paths do not create duplicate app instances. A failed message lookup is not proof that existing data disappeared; `/app` still explicitly requests a new copy. Previously sent apps are never deleted.
- Remember the language observed in an authorized app request for later notices. The app's own automatic or manually selected language remains local to that instance. Delivery after a crash or stale backup cannot be guaranteed exactly once.
- Add synthetic concurrency, transient-lookup, identity-isolation and language regressions to CI. This server-only fix does not change the WebXDC package hash.

## 5.3.0

- Preserve all elTOQUE codes while presenting ECU as EUR, the confirmed USDT TRC20 and BTC USD-denominated rates, and TRX per unit. Unify the compact home banner and rates view. Enable clearly labelled local conversions and scenarios at the operator’s request; permission for derivative uses is unconfirmed and they can be disabled. Original provider data remain unchanged.
- Mark eligible new authorized messages read using Delta Chat’s real MDN mechanism after a durable checkpoint; rejected messages and old messages seeded at cursor initialization remain silent. Receipt delivery depends on both clients and the network and does not prove task completion.
- Add guarded profile carryover and an independently recoverable, encrypted owner-history export which excludes account databases and old identity keys. Preserve distinct owner records and available attachments across reviewed old snapshots. The export does not restore the old account or WebXDC local storage; absent files remain absent.
- Update Spanish/English help and recovery documentation.

## 5.2.0

- Hardened the authorized elTOQUE API integration: preserve provider codes, display confirmed cryptocurrency denominations without guessing suffixed fields, stop on rate limits, persist received observations and windows, and show only real partial history. A shared monitor and home banner show honest freshness; verified-owner anomaly notices are coalesced. Derived calculations are off by default until provider approval. Website scraping is no longer a fallback; a valid application token is required for current rates and history. The optional 30-day view is on demand. Enable derived calculations only with explicit provider approval.
- Added a guarded, one-time cutover for a separately created and owner-verified identity. It retains and independently restores a full encrypted legacy snapshot before replacement, quarantines old bindings, verifies the new snapshot, and seals against silent fallback to the old account. The fresh identity pins the verified owner key and uses a new strict epoch. Old queued jobs remain stored but do not resume against prior chat IDs.
- Added a single-confirmation temporary named-guest flow, without reactivating historic grants.
- Rechecked epoch, access and verified contact at each WebXDC fragment and outgoing handoff in strict mode, and fixed long chat replies that previously stopped after their first part. Revocation cannot recall a message already submitted to the mail core.
- Added API, mobile, disk-restart, offline project recovery, queue-target and identity-binding isolation regressions; tests against synthetic accounts are not proof of a production migration.

## 5.1.0

- Unified the agent into **No model quota** and **With AI / API** modes. Automatic routing is in the latter; the previous automatic conversation remains accessible without being erased. The free mode recognizes capability questions and selected follow-ups. The AI mode supports an explicit model and compatible attachments, with bounded public tools when no attachment is sent.
- Fixed narrow-phone agent navigation and kept the mode switch visible while scrolling. Text models are grouped by provider and category; image models by provider and recognizable family in expandable cards; web search modes have distinct icons; long help is contextual.
- Improved no-AI-quota translation with source detection, UTF-8-safe segments and explicit size/failure handling. The primary external service and an optional configured LibreTranslate endpoint have independent availability and limits; untrusted public translation-memory matches are not used.
- Added Open-Meteo current conditions, location selection and a five-day forecast, plus responsive weather icons and reduced-motion support.
- Added elTOQUE history and charting through its authorized application API. Only received daily data are plotted; gaps are flagged. A simple three-day linear scenario is separately labelled as an estimate, **not** an elTOQUE forecast or financial advice. Without `ELTOQUE_API_TOKEN`, history cannot be fetched through the official API.
- Settings read the saved/default Kill switch and Nauta Strict states without modifying them. The maintenance notice starts disabled; the owner may explicitly set a duration up to one year or use manual end. Existing permissions and individual pauses are not changed.
- Added an information and collaboration section without inventing payment details. Updated the owner's PDF and examples.
- Added a one-time, guarded relay migration procedure: it checks encrypted recovery, existing history and attachment blobs, retains the old transport, verifies the primary OpenPGP fingerprint and encrypted messaging in both directions with a synthetic contact, and refuses repeated registration after interruption. A successful synthetic rehearsal is not proof that a production account has migrated; inspect the production verification step. Older WebXDC instances are retained, and their local storage is not automatically migrated.

External providers may change or fail. Maintenance is cooperative, and already-submitted provider requests or deliveries may finish.
