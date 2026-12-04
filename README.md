# Michiflin AI

**Your internet over e-mail.** Michiflin AI is a private [Delta Chat](https://delta.chat) bot that searches, reads web pages, offers optional AI-provider answers, creates images and downloads files, then delivers everything as small chat messages. It is built for mailboxes with tight quotas and slow, expensive connections.

<p align="center">
  <img src="docs/media/en/home.png" width="200" alt="Home screen of the mini app">
  <img src="docs/media/en/agent.png" width="200" alt="Agent answering a question">
  <img src="docs/media/en/web-reader.png" width="200" alt="Web page in the reader">
  <img src="docs/media/en/downloads.png" width="200" alt="Download sent in parts">
</p>

<p align="center">
  <a href="docs/GUIDE.md"><b>User guide</b></a> ·
  <a href="docs/COMMUNITY.md"><b>Community</b></a> ·
  <a href="docs/AI_PROVIDERS.md"><b>AI providers</b></a> ·
  <a href="docs/MIGRATION.md"><b>Hosting &amp; migration</b></a> ·
  <a href="CHANGELOG.md"><b>Changelog (v6.2.0)</b></a> ·
  <a href="README.es.md"><b>Español</b></a>
</p>

## Highlights (`v6.2.0`)

- **Private mini app & direct-chat focus.** The bot focuses strictly on encrypted 1:1 chats and its WebXDC mini app: it stops answering in public groups (`GROUP_PUBLIC_TOOLS=0`) and silently leaves if added (`AUTO_LEAVE_GROUPS=1`). Multi-relay Delta Chat 2.62+ accounts rotating across multiple addresses stay seamlessly bound via verified OpenPGP fingerprint. Legacy mini apps are hard-blocked once a newer release is delivered.
- **Private Community & Feedback (alias-only, zero emails).** Accessible straight from the dedicated **Community** card on **Home**, featuring monochrome SVG icons, monogram avatars, and a sticky mobile composer:
  - Fixed centered room bar: **`Notices`** (`#anuncios`, read-only default), **`General`** (open chat), and **`Guides`** (`#ayuda`, read-only default).
  - Pull-only architecture: zero notifications unless you open it. True **hard-delete** (zero *"Message deleted"* stubs), per-message burn timers (`15m` / `1h` / `24h`), polls, reactions, replies, temporary ≤ 64 KB EXIF-stripped images (purged after 4 h, excluded from backups), and `Admin` / `Mod` controls.
  - **Feedback tickets (`#FB-NNN`):** regular users submit categorized private tickets; administrators see a dedicated category- and status-filtered card inbox without a self-submit form. See [Community & Feedback guide](docs/COMMUNITY.md).
- **Built-in offline Library & reader.** Searches 8 open catalogues (Open Library, Internet Archive, Project Gutenberg, OpenAlex, arXiv, Standard Ebooks, Google Books and Wikisource) with **PDF prioritized by default** (plus EPUB/TXT). Saved books open offline directly inside the mini app: PDF.js reader with zoom, Light/Sepia/Night tones and search; safe paginated EPUB; TXT with typography, bookmarks, progress tracking and local read-aloud.
- **First-run tour, What's new & modular WebXDC.** Includes a guided first-run tour, a searchable Help center, and a bilingual version changelog. Frontend source is organized cleanly under `webxdc/` (`core.js`, `app.js`, `i18n/{es,en,index}.js`, `components/`, `views/`, `styles/`).
- **An agent that needs no AI.** In the no-model-quota agent, write normally or paste a link; the agent searches, reads the sources and builds the answer from them, with cited sentences, plus calculator, weather, rates, translation and summaries. Optional local GGUF (`Qwen 3.5 4B`) runs in bounded CPU test sessions.
- **One agent, two modes.** The same agent offers a no-model-quota mode and an optional AI/API mode. The latter can select an exact model or automatic routing, plan up to four steps with public tools, and handle supported attachments. AI/provider quotas may apply; it does not log in, send messages or execute code on its own.
- **Free hosted AI (12+ providers).** Routes across free tiers (Gemini, Groq, Mistral, Z.AI, OpenRouter, Cloudflare, BazaarLink, OrcaRouter, optional SambaNova, NVIDIA NIM & Cohere, plus keyless **OVHcloud**, **Kilo**, and **BlockRun** gateways and token-backed **LLM7**) with per-model quotas and automatic fallback. GitHub Models (`ghmodels`) is retired (`ENABLE_RETIRED_GHMODELS=0`). See [provider notes](docs/AI_PROVIDERS.md). Each model shows why it is paused: limit reached, key rejected or no longer free. Pick the exact image model or let it choose.
- **A coding agent.** Describe a program or a web page; free coding models write the files, automatically check Python syntax, JavaScript and C/C++ syntax when the sandbox is available, compile Java when `javac` is installed, and run permitted checks in an isolated sandbox without network or secrets, and fix errors. Review the file-level diff and undo the last project change in the app. Preview web pages inside the app and export Delta Chat mini apps as ready-to-open `.xdc` files named after the project (or the source as a ZIP). Plain questions get an answer instead of a build.
- **Light web browsing.** Pages arrive as compact text with tappable links; PDF and screenshots are available on request. Standard web search uses the official keyless You.com MCP service, with a local margin of 90 attempts per day; the provider can impose other limits. Advanced search uses a separately configured API that may incur charges, without automatic fallback to standard. News, video and Wikipedia use their own sources.
- **Downloads for email-based data plans.** Videos, audio and files are split into parts: 10 MB by default for `@nauta.cu`, 20 MB for other addresses, with an automatic smaller-part retry if the provider explicitly rejects the size before any part is delivered. Media links use yt-dlp's extractors for many sites beyond YouTube, plus direct file links; support varies by source, and DRM/private content is not promised. Media parts are playable segments; other files are numbered parts with a checksum. Provider-specific profiles can set stricter verified limits. Downloaded `.xdc` files arrive as mini apps that open in the chat.
- **Shared fairly, by private invitation.** An operator can enable automatic admission after a completed, directly verified SecureJoin; no individual approval is then needed. Guests are ordinary users, not administrators. Downloads take turns by person and by job, with capacity and disk safeguards. Old access and usage records do not themselves grant access.
- **File kit and parts joining.** Organize copies, select by folder and preview bulk renames with undo. The integrated joiner handles raw parts and compatible media segments, verifying only when fingerprints are available. The temporary server can stream raw joins and list and selectively extract compatible RAR files. [Limits and privacy](docs/FILE_KIT.md).
- **Useful without AI.** Translation (up to 4,500 characters, external provider limits apply), unit conversion, local time, Open-Meteo weather and forecast, headlines, informal exchange rates and a calculator. elTOQUE rates and history use its authorized API. Converted values and illustrative scenarios are clearly labelled as Michiflin calculations; permission for derivatives has not been confirmed. The operator can disable them, and no scraping fallback is used.
- **Privacy and access.** Owner-only is the safe default; invitation admission is an explicit operator choice. A private invitation is a bearer capability, so anyone who receives it may share it further. The owner and configured backup administrator retain the sensitive controls. Notes and workspaces are separated by person; metadata, queued links and temporary files can be retained. AI providers receive requests under their own terms. Do not include passwords or private keys.
- **Administration.** A live panel shows CPU, memory, disk, network, response times, the queue and the host session, runs a bounded stress test, and displays the owner's usage without deleting historical records belonging to others. Recent warnings and errors have bounded, expandable, best-effort-redacted details.

## The mini app

<p align="center">
  <img src="docs/media/en/clip-tour.gif" width="260" alt="Mini app tour">
  <img src="docs/media/en/clip-web.gif" width="260" alt="Searching and reading a page">
</p>
<p align="center"><sub>Earlier-interface tour · synthetic data (<a href="docs/media/en/clip-tour.mp4">MP4</a>) · Search and read (<a href="docs/media/en/clip-web.mp4">MP4</a>)</sub></p>

The bot sends a WebXDC app bound to the authorized chat. The interface exchanges updates through Delta Chat; operations that need the server wait for the bot and can be unavailable offline. The tour uses an earlier renderer with a synthetic offline bridge and held frames; its greeting predates the countdown shown by this candidate. It demonstrates navigation, not live email speed, provider availability or a physical-device test. [Reproduce the captures](docs/media/README.md).

| Tab | What it does |
|---|---|
| **Home** | Restart countdown banner, search box, dedicated **Community** card, shortcuts and Help |
| **AI** | Unified agent with no-quota or AI/API modes, image studio and provider/category model cards |
| **Web** | Results from the selected engine, reader view, history, PDF, screenshot and download actions |
| **Apps** | YouTube, library, translator, rates, weather, news, utilities, status and authorized administration |
| **Downloads** | Queue, saved links and the integrated file kit: local copies, temporary server workspace, bulk operations, archives and parts joining |
| **Settings** | Language, appearance, visual style and accent; Nauta strict, kill switch and bot settings |

The web reader is a simplified, paginated view; small anonymous thumbnails are opt-in under Settings → Search and weather → Images in pages. Full visual Live browsing needs a supported realtime client. The candidate package reflows pagination on narrow screens; the previously installed app is unchanged. [Reader settings, privacy and limits](docs/navegacion-web.md).

Live's mobile workspace keeps navigation and typing together; Zoom magnifies the picture, with additional options in collapsible sections. **Save session** requires confirmation; the temporary mode neither loads nor saves sessions. Some sites may reject the controlled browser; this interface no longer offers to open the address on the device. See [Live privacy, consent and limitations](docs/WEB_ACCESS.md).

The app follows the device language (Spanish or English) and light/dark preference unless changed. Settings offers 13 styles: Michiflin, Material You-inspired, Ocean, Pearl, Onyx, Emerald, Sapphire, Amethyst, Ruby, Copper, Arctic, Mocha and Aurora. Each supports light, dark or system mode and independent accents. Material You is an inspiration, not automatic system-color extraction. The first Home banner shows the estimated countdown to the bot's restart; without a recent response it reports unknown and can be tapped to refresh. Decorations respect reduced motion and weather scenes use the existing saved Open-Meteo observation without new weather requests. Type and select a city for weather; device location is not accessed, and automatic refresh requires an explicit opt-in.

Only the bell shows an unread count; it moves silently while unread notices remain, except when reduced motion is requested. Open the bell to find, hide or delete notices without deleting their results or messages. Starting a request alone does not create an unread reply, and queue progress remains separate. A local wait ending without a reply is recorded in the notification center without a reply badge; a response arriving after that limit may not appear, so check charges and downloads before retrying. Tapping a section can open its newest unread result; **View unread replies** or the bell give access to the others without clearing them, even if they share a chat, gallery or queue. A result outside the viewport, inside a closed section, covered by a sheet or still fading in remains unread until shown. In chat, a new reply does not pull someone away from older messages they are reading. General notices are marked seen when their rows appear in the notification center. Up to six shared search, utility, page, transcript, music collection, translation or weather results are kept for 12 hours (at most 180 kB each) if local storage allows it. If storage fails or a response is too large, the result or error may remain only in memory during that opening. Missing or expired results are reported without repeating the request. The latest translation and weather, plus bounded image-error and download-status details, are also kept locally. An older Coder notice opens its summary if available; the files belong to the current project. Image errors include the submitted prompt and can be dismissed in the view or cleared with images or history in Settings. These indicators are not operating-system notifications; storage can fail and each mini-app instance is independent.

If minimal request tracking cannot be saved, the app warns and does not send the request. If only the resend copies do not fit, tracking is kept but some requests cannot be resent from the app. If saving a completed response fails, duplicates are suppressed during that opening, but the state is not guaranteed after closing and reopening; check charges and downloads before retrying.

**Settings → Sync** shows the latest times observed during this opening, without sending extra data. These are estimates from the original send until the app processes a reply or error; they can include time with the app closed, retries, e-mail and the bot's wait, and the device clock can affect them. They do not identify the cause of a delay by themselves. Quiet rates and weather updates yield to an active sync or user-visible task and try to respect the client's advertised interval (10 seconds if unspecified) since the last send observed in this opening. This rule does not delay user requests; real times still depend on transport and services.

## Chat usage

The bot initially delivers only the private miniapp, with no welcome text. If you write directly, it explains the two interfaces without executing that first request. Choose `/commands` (Spanish: `/comandos`) to enable chat and see the available commands, or `/app` for the miniapp. The choice is remembered per authorized private chat. `/mode` (Spanish: `/modo`) lets you switch later; no blocked message is replayed. Attachments are not analyzed or deleted before you choose.

The miniapp follows system language unless explicitly changed. Chat replies use your own saved language or detected message/command language, not the owner's preference. Existing signed file-kit imports and authenticated emergency/status controls retain their own checks. Setting a shared `CHAT_MODE` default is not a recipient's explicit chat choice.

The command interface covers the existing registered tools, not every miniapp feature: the library, Live and local editors require the miniapp. See the [command guide](docs/GUIDE.md#classic-chat-mode) and [interface behavior](docs/silent-onboarding.md). Each app message has separate local storage; preserve important local data before replacing an instance.
### Settings

The owner can change bot settings in the mini app or with `/settings NAME VALUE` in classic chat mode (Spanish name in parentheses). Per-person settings apply to authorized guests; invitation admission does not grant administrative settings.

| Group | Setting | Values |
|---|---|---|
| Downloads | `video` (`video`) | 144–1080 · low · medium · high (default 360) |
| | `audio` (`audio`) | 32–160 kbps · low · medium · high |
| | `format` (`formato`) | m4a · mp3 · opus |
| | `part` (`parte`) | 1–20 MB per part |
| | `packing` (`empaque`) | parts · 7z · zip |
| Delivery | `auto` (`auto`) | yes · no |
| | `batch` (`lote`) | 0 = all · N parts then pause |
| | `delay` (`pausa`) | seconds between parts |
| | `window` (`ventana`) | e.g. 2200-0600 · no |
| | `cap` (`tope`) | MB received per 24 h · 0 = no cap |
| Web | `page` (`pagina`) | 30–900 KB per reader page |
| | `images` (`imagenes`) | no · low |
| | `links` (`enlaces`) | chat · web |
| | `capture` (`captura`) | mobile · desktop |
| | `sharpness` (`nitidez`) | normal · high · max |
| General | `language` (`idioma`) | auto · es · en |
| | `notices` (`avisos`) | minimal · normal |
| | `progress` (`progreso`) | yes · no |
| | `reactions` (`reacciones`) | yes · no · all |
| | `imagesize` (`imagen`) | 512 · 768 · 1024 |
| | `chat` (`chat`) | app · full |
| Server / legacy limits | `jobs` (`trabajos`) | 1–20 downloads at once per person (default 3; administrators are exempt) |
| | `quota` (`cuota`) | MB per person a day · 0 = none; over it, a person is served last |
| | `airequests` (`consultas`) | AI requests per person a day (default 60) · 0 = no limit |
| | `imagesday` (`dibujos`) | images per person a day (default 15) · 0 = no limit |
| | `projects` (`proyectos`) | Coder projects per person a day (default 4) · 0 = no limit |
| | `reserve` (`reserva`) | % of the day's free AI kept for administrators (default 25) · 0 = none |
| | `retention` (`retencion`) | hours to keep finished jobs |

Per-person limits and provider restrictions apply to authorized guests; they do not grant access by themselves. Invitation-mode defaults favor concurrency and shared-capacity protections over small fixed daily allowances, unless the operator has explicitly configured other limits.

## Configuration

Use `.env.example` as a template for environment variables and export them into the bot process; it does not automatically load `.env`. `OWNER_ADDRESS` is required in owner-only, maintenance or invitation mode.

- **Access:** the workflow's safe default is `OWNER_ONLY=1` and `INVITE_AUTO_ACCESS=0`. To opt into community access, an operator sets `OWNER_ONLY=0` and `INVITE_AUTO_ACCESS=1` and shares the bot's SecureJoin invitation privately. A completed, directly verified join admits that key as an ordinary user without individual approval. Old allow-lists do not become grants. The owner and explicitly configured `OWNER_BACKUP_ADDRESS` are administrators. An emergency closure is checkpointed; `MAINTENANCE_MODE=1` takes precedence, while the separate operational-maintenance notice pauses work and is shown to authorized people when they interact, without a broadcast. A failed backup must be resolved before relying on a closure surviving restart. Historical jobs are not purged or silently revived. See [access control](docs/ACCESS_CONTROL.md).
- **Optional email-key recovery:** when expressly enabled, an already permitted address may replace its key without proving the previous one. This is vulnerable to sender impersonation: encryption alone does not establish ownership of the address. In invitation mode this recovery is limited to administrators; ordinary guests must complete a new verified SecureJoin for a changed key. A successful change checkpoints the binding; old chat-bound jobs and instance-local data are not automatically moved. The backup administrator is optional and has administrative privileges.
- **Stable identity:** set `BOT_EPOCH` to a stable, private-to-the-deployment opaque identifier. Instances with a different recorded epoch are rejected. Legacy bindings and jobs without an epoch remain compatible until `BOT_EPOCH_STRICT=1`, which preserves but does not activate old-epoch jobs; use strict mode only as part of a verified new-identity cutover after the owner has recovered needed data. Rotating an epoch alone does not create a new address, key or secure invitation. If unset in Actions, this deployment uses a fixed fallback derived from its prior root commit, so ordinary code updates do not change the epoch.
- **Fresh identity guard:** `BOT_VERIFIED_CONTACTS_ONLY=1` adds a fail-closed check for directly verified key-contacts in encrypted one-to-one chats. For the owner it also checks `OWNER_PGP_FINGERPRINT` against the public key exported by Delta Chat; incoming messages must be encrypted and signed. Obtain and verify the owner's **public primary fingerprint** independently; never store a private key or seed in this setting. GnuPG is required. Missing or mismatched verification blocks access. A separate, exact-revision cutover procedure can install an already verified account only after a full encrypted recovery copy is restored and checked. It isolates old bindings and uses a private seal to prevent silent downgrade; old jobs remain stored but cannot run against prior chat IDs. Neither the guard nor the cutover can erase remote copies or migrate a WebXDC instance's local storage.
- **Translation and rates:** Translation tries the existing Google endpoint, an optional trusted `LIBRETRANSLATE_URL` HTTPS `/translate` endpoint (`LIBRETRANSLATE_API_KEY` when needed), and the independent Apertium beta service. Set `APERTIUM_ENABLED=0` to disable the last fallback or `APERTIUM_URL` to an operator-approved HTTPS APy base URL. The beta is approximate, `*` can mark unknown words, language pairs and availability vary, and uncertain detection requires selecting the source. Respect provider limits; all services receive submitted text, which may be logged, so do not send secrets. No configured AI model quota is used and unlimited translation is not guaranteed. `ELTOQUE_API_TOKEN` enables the official API, subject to its terms and account-specific quota. A shared monitor refreshes approximately every `ELTOQUE_REFRESH_SECONDS` (default 300; 120–3600), saves actual observations, and alerts the verified owner when possible. Saved or incomplete data are labelled, and no website scraping or fabricated points are used. Original codes are preserved: `ECU` is displayed as EUR based on comparison with the provider's site (the alias is not defined in the API contract); BTC and USDT (TRC20) are CUP per USD represented in crypto, not per whole coin, and TRX is per unit. Use `USD_BTC` or `USD_USDT_TRC20` for represented-USD conversions. The API may return fewer currencies than the website. Conversions and illustrative scenarios are enabled by operator request and labelled as Michiflin calculations, not elTOQUE quotes or forecasts. Permission for these derivatives is unconfirmed; review the provider's terms or set `ELTOQUE_DERIVED_CALCULATIONS=0`. The banner refreshes shared data while visible, not continuously in the background.
- **Read receipts and preserved history:** newly authorized messages, including `/app`, are marked read using Delta Chat's real mechanism after the durable checkpoint; a receipt depends on the clients and network and does not mean a task completed. Rejected messages and old messages seeded when the cursor is first initialized are not intentionally acknowledged. The [owner-history recovery guide](docs/RECOVER_OWNER_HISTORY.md) describes the separately encrypted archive; it does not recreate an account or its keys.
- **Safety defaults:** `NAUTA_STRICT` and `KILL_SWITCH` default to `0` when no saved value exists; a saved per-person value takes precedence. Strict Nauta caps parts at 10 MB or the smaller verified mailbox limit. The kill switch blocks new work and cooperatively interrupts active downloads and requests; see its limits below.
- **Owner notice:** `OWNER_NOTICE` (optional) is shown once in the owner's app after the next start; a new text is shown again.
- **AI providers:** one key per provider, all optional: `GEMINI_API_KEY`, `GROQ_API_KEY`, `MISTRAL_API_KEY`, `OPENROUTER_API_KEY`, `ZAI_API_KEY`, `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_AI_TOKEN`, `GITHUB_MODELS_TOKEN`, `POLLINATIONS_API_KEY`, `BAZAARLINK_API_KEY`, `ORCAROUTER_API_KEY`, `SAMBANOVA_API_KEY`. The bundled catalog selects models labeled free, but provider terms and charges can change; verify your account. LLM7 and Kilo work without a key; their optional free tokens `LLM7_API_KEY` and `KILO_API_KEY` raise the limits, and `FREE_GATEWAYS=0` turns both off.
- **Hosted free-model routing (default):** no model, GPU or inference service is required on the owner's computer. The bot uses configured provider APIs and free-only aggregators; prompts and code are sent to whichever external provider handles a request, so do not include passwords or private keys. Free-tier availability and limits vary. See [provider and privacy notes](docs/AI_PROVIDERS.md).
- **Images:** Cloudflare models, a Hugging Face Space (`HF_TOKEN`, `HF_IMAGE_SPACE`), AI Horde volunteer GPUs (keyless and slower; `AI_HORDE_API_KEY` adds priority, `AI_HORDE=0` disables) and Pollinations (`POLLINATIONS_PUBLIC=0` disables the keyless endpoint). Automatic mode tries them in order; any of them can be chosen by hand.
- **Coder:** project commands run as an unprivileged user in a temporary filesystem jail with separate network and PID namespaces, private `/tmp`, read-only system runtimes, and CPU, memory and time limits. Only the current project is mounted writable from the host. This needs passwordless `sudo`, namespaces, `mount`, `chroot`, `setpriv` and `prlimit`. It can independently consult a small number of public search results or user-provided public URLs through a separate read-only tool, without private sessions; web content is untrusted. Shell commands cannot download dependencies. If the isolation probe fails, or with `CODE_RUN=0`, it only writes files. OS isolation reduces risk but is not a guarantee against all vulnerabilities.
- **Search:** the standard engine is keyless. `YDC_API_KEY` (optional, `YDC_DAILY` limit) enables the advanced engine.
- **Other services:** `ELTOQUE_API_TOKEN` is required for elTOQUE rates and should be stored as a secret, never inside the mini app. `MICHIFLIN_GITHUB_TOKEN` enables `/github`.
- **Private web browser:** a supported realtime WebXDC client can operate an isolated browser in an authorized, individual encrypted chat. Users can explicitly save a per-person, per-site encrypted browser state using the stable `WEB_SESSION_KEY`. Compatibility with real social logins and private YouTube/TikTok downloads has not been verified; provider restrictions apply. See [web access scope and limitations](docs/WEB_ACCESS.md).
- **Network and optional APIs:** Live and private-media sessions use `WEB_PROXY`, or `MEDIA_PROXY` when `WEB_PROXY` is empty, through their public-address-validating gateway. A configured proxy that fails never silently falls back to direct access; the UI reports the route without its address. See [Web access](docs/WEB_ACCESS.md) for the WARP trace check and limits. `YTDLP_COOKIES` is an administrator-only facility, not a per-contact session. Previously stored API credentials and browser sessions are not removed by interface changes.
- **Extra providers:** `EXTRA_PROVIDERS` adds OpenAI-compatible endpoints only when their exact HTTPS hostname is listed in `AI_EXTRA_ALLOWED_HOSTS` (for the example below, `api.example.com`). Redirects are disabled for these custom endpoints; do not list a host unless you trust it with the configured API key. See [provider security and quota notes](docs/AI_PROVIDERS.md).

  ```json
  [{"key": "example", "name": "Example", "base_url": "https://api.example.com/v1",
    "api_key_env": "EXAMPLE_API_KEY", "models": [{"id": "model-name", "roles": ["chat"], "daily": 200}]}]
  ```

- **Chat mode:** `CHAT_MODE` is an installation default, not a recipient's consent. Private chats explicitly choose `/commands` or `/app`; `/mode` switches later. App settings can also change that chat's choice.
- **Defaults and limits:** every setting above has an environment default (`DEFAULT_VIDEO_HEIGHT`, `CHUNK_MB`, `READER_PAGE_KB`, `NOTIFY_MODE`…), and `MAX_FILE_MB`, `MAX_QUEUE_MB` and `MIN_FREE_DISK_MB` protect the disk.

The account state (Delta Chat keys, settings, notes and queue metadata) lives in `CONFIG_DIR`. `state_backup.py save|restore` keeps an encrypted copy in a private repository (`STATE_BACKUP_REPO`, `STATE_BACKUP_PASSPHRASE`); larger attachment copies and the default `/tmp/michiflin-queue` partials are excluded. A new Actions runner can therefore lose downloaded bytes and recent progress, and state snapshots are attempted every 30 minutes but can be older if a save fails. This is not a complete archive. Restore only while the bot is stopped and after preserving the current state: restoration runs only when `CONFIG_DIR` is absent and does not automatically overwrite it. Never publish the passphrase or backup token.

## Running

Requirements: Python 3.11+, ffmpeg, 7-Zip (`p7zip-full`) and Chromium for Playwright. Installing deno is recommended for yt-dlp.

```bash
pip install -r requirements.txt
python -m playwright install --with-deps chromium
python bot.py --config-dir ./state init DCACCOUNT:nine.testrun.org
python bot.py --config-dir ./state serve
```

Each session lasts `SESSION_DURATION_SECONDS` (the GitHub Actions deployment uses 19,200 seconds to leave shutdown and backup headroom before its job timeout). The status view shows uptime and the time left until the planned restart, and pending jobs can resume in the next session, but uncertain deliveries pause for review. GitHub Actions is only a temporary host here; its policy and account-suspension risk are not removed by these code changes.

### Emergency pause

The owner can enable **Maintenance and notice** in Administration, set Spanish and English messages, then turn it off when work may resume. Authorized users see the notice when they interact, without a broadcast; cooperative work pauses without changing grants or personal holds. In-flight requests, charges and mail handoffs may still finish. Opening an old app does not automatically send another one. This deployment enables `REVOKE_LEGACY_MINIAPPS=1` and `MINIAPP_CURRENT_ONLY=1`: once the bot updates, earlier packages, including forwarded copies, cannot operate it. A best-effort notice may appear when an older app sends a new update. Request `/app` explicitly in the authorized, encrypted private chat and open the new attachment. Old messages and local data are not deleted; storage is per instance and automatic project migration is not promised. Because the current build is checked exactly, future changes to packaged assets also require a deliberate new app request.

Use **Settings → Kill switch** or `/kill_switch yes|no` (also available in app-only chat mode). While on, new work is refused; active downloads and packaging stop at cooperative checkpoints and return to the queue. Turning it off lets queued jobs continue; interrupted AI/agent requests must be retried. A request already sent to a remote provider cannot be recalled, and a network read may take until its timeout to stop. A part already entering the Delta Chat handoff may still be delivered. Delivery intent is recorded before handoff; uncertain outcomes pause instead of being blindly resent. A stale backup or an interruption during transport still cannot guarantee exactly-once delivery: check the chat before retrying. Pending outbox mail is not automatically purged. Inspecting or purging historical state requires the owner's separate permission.

**My APIs and models** lets each authorized person register and explicitly choose their own provider. Compatible clients encrypt the key before sending it; the server encrypts the per-user vault with the stable `WEB_SESSION_KEY`. The chosen endpoint receives the key and prompts and may charge; model metadata does not prove that every capability works. Losing or rotating the master key makes the old vault unreadable without the original key and backup.

### Reliable delivery

- **Inbox recovery, not exactly-once processing.** Live core events are backed by the core's bot cursor (`get_next_msgs` / `markseen_msgs`) and a small inbox in the saved state, checked every 20 seconds. A missed event or interrupted request can be recovered or retried, but a stale backup, network failure or crash can still lose recent state or repeat effects. Review uncertain deliveries before retrying; third-party charges cannot be reversed by the bot.
- **Per-chat order without blocking.** Each chat has its own queue, so a slow request never holds the threads that serve app updates or other chats.
- **Graceful stop.** On `SIGTERM` or `SIGINT` the bot stops taking new work, lets running requests finish (up to 75 s), waits for outgoing mail to leave and saves the state before closing the core. Unstarted requests stay unread for the next session.
- **Self-update.** The bot checks the deployed branch every five minutes; when a new commit appears and nothing is running, it hands over to a fresh session (the job writes `RESTART_MARKER` and starts the next run).
- **History is kept, old access is not.** Historical miniapp messages and saved history can remain while their server access is revoked. A new app is bound to its recipient and authorized private chat; forwarding the attachment does not transfer access.

## If the app opens blank

Close that view and type `/app` in the same authorized private chat, then open the **new attachment**. Reopening an old attachment does not update its JavaScript. Do not delete the chat, clear app data or reinstall as a first step: each instance can contain local-only work.

The current renderer isolates view failures, validates cached queue data, tolerates unavailable speech features and shows local startup recovery instead of relying on an invisible animation. If the problem persists, report Android, Delta Chat and Android System WebView versions plus the visible error code—never an invitation or key. Browser/viewport tests are not a physical-phone guarantee. [Scope and tests](docs/ANDROID_STARTUP.md).

## Development

```bash
python -m pytest -q tests/
python tests/test_webxdc.py
```

`bot.py` is the entry point and `michiflin/` holds the package:

| Module | Role |
|---|---|
| `agent`, `answer` | Intent routing and the agent's extractive answers |
| `ai` | Providers, models and quotas |
| `web`, `reader`, `browser` | Pages, reader view, PDF and screenshots |
| `media`, `files`, `queue` | Downloads, parts and delivery |
| `commands`, `names` | Chat commands and their names in both languages |
| `miniapp` | WebXDC bridge; the app itself lives in `webxdc/` |
| `admin` | Access control and alerts |
| `usage`, `perf` | Fair-share accounting, server metrics and the stress test |
| `extras`, `tools` | Translator, converter, weather, rates and search |

## Privacy

Account state and encrypted backups can contain contact and message metadata, notes, queued links, settings, job metadata and small attachment copies. Download parts can remain in temporary job storage for retries until cleanup or disk pressure. In private mode old local message history, temporary files and non-owner jobs are retained rather than automatically purged, so disk use can grow. Usage totals are kept per address. AI conversations on the device and prompts sent to providers follow their own retention rules. Treat the state, backups and logs as sensitive.

## Temporary hosting and backups

The current GitHub Actions deployment is temporary. GitHub says hosted Actions should be related to producing, testing, deploying, or publishing the repository software; using it as a permanent server risks restrictions or account suspension. The workflow fails closed if established encrypted state is missing. New backups are independently verified private release assets, not accumulating Git commits. The new session disables snapshot rotation; an already-running earlier session retains its own rotation policy until it stops. Excluded attachment bytes and temporary files mean this is not a complete archive. Storage can fill, stopping new backups. See [backup maintenance and recovery](docs/BACKUP_MAINTENANCE.md).

## Documentation & source bundle

No generated PDF binaries are tracked inside this Git repository to keep history lean. All living documentation is maintained in Markdown across English and Spanish:

- [User guide](docs/GUIDE.md) · [Community & Feedback](docs/COMMUNITY.md) ([ES](docs/COMMUNITY.es.md))
- [AI providers & quotas](docs/AI_PROVIDERS.md) ([ES](docs/AI_PROVIDERS.es.md))
- [Hosting & migration guide](docs/MIGRATION.md) ([ES](docs/MIGRATION.es.md))
- [Backup maintenance & recovery](docs/BACKUP_MAINTENANCE.md) · [Access control](docs/ACCESS_CONTROL.md) · [File kit](docs/FILE_KIT.md)
- [Changelog](CHANGELOG.md)

The optional source-delivery ZIP (`send_owner_documents`) omits `docs/media`, PDFs, and the two regenerable XZ archives to stay below the attachment limit while retaining complete original gzip sources. After checking `SHA256SUMS.txt`, run `python tools/restore_compact_sources.py` before building the mini app. It publishes only files matching committed hashes and never overwrites a different file.

## Collaborations, suggestions and hosting support

Michiflin is an independent project. Thoughtful suggestions, testing reports, accessibility improvements, documentation, code review and help finding appropriate hosting are welcome. Please use the repository's [Issues](https://github.com/YosvanyAlain/michiflin-ai/issues) for non-sensitive proposals: describe the goal, platform, steps and expected result, and mark synthetic examples as such. Do **not** post invitations, account addresses, tokens, passwords, user files, private keys or state backups. For a security issue, use GitHub's private vulnerability reporting if enabled, or an already established private channel; do not disclose exploit details publicly before coordination.

A hosting offer should explain the operating system, resource and traffic limits, availability, expected costs, backup and privacy practices, isolation and who administers it. A change of host requires an independently verified backup and a planned single-instance handover; no credentials should be handed over before a trust and security review. Offers and contributions require the owner's explicit agreement and remain subject to [LICENSE](LICENSE).

No official payment link, account or cryptocurrency address is published here. If you would like to support the project financially, discuss a verified method with the owner first; do not send money to an unverified address.

## License

All rights reserved. The code is published for reading and learning only; running it for others or redistributing it requires permission. See [LICENSE](LICENSE).
