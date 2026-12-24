# Michiflin AI · User guide

This guide walks through the mini app and the chat features. For setup and configuration see the [README](../README.md).

- [Getting started](#getting-started)
- [Home](#home)
- [AI](#ai)
- [Web](#web)
- [Apps](#apps)
- [Downloads](#downloads)
- [File kit and joining parts](#file-kit-and-joining-parts)
- [Settings](#settings)
- [Status and administration](#status-and-administration)
- [Classic chat mode](#classic-chat-mode)
- [Saving data](#saving-data)
- [Privacy](#privacy)
- [Help and local-model knowledge](#help-and-local-model-knowledge)

> Screenshots and clips are rebuilt from the current renderer with a visibly labelled synthetic bridge. Clips use held frames, not real mail timings. [Capture method and limitations](media/README.md).

## Getting started

1. Open the bot's private invitation in Delta Chat and complete the encrypted SecureJoin if the operator has enabled automatic invitation access. Old allow-list entries do not grant access. Do not publish or forward the invitation without the owner's permission.
2. The bot sends one private miniapp attachment **without a welcome caption**. Download it if needed and open it; a brief theme-aware mark precedes the interface, in the system language unless explicitly changed. The five-step guide is optional under **Home → How it works → Open quick guide**; no welcome card or guide appears automatically.
3. Use the app, or explicitly choose chat: `/commands` enables chat and paged help, `/app` selects the miniapp and requests a copy, and `/mode` switches later (Spanish: `/comandos`, `/modo`). The choice is remembered per authorized private chat. A first ordinary direct message only explains these choices; it is not executed or replayed. Attachments are not analyzed or deleted before selection.
4. Server operations travel through Delta Chat and may be unavailable offline. No email delivery time is guaranteed. The library, Live and local editors require the miniapp; not every app function has a command equivalent.

You can close the app, although delivery and server availability are not guaranteed. The bell is the only visible unread counter; it moves silently while unread notices remain, unless reduced motion is requested. Open it to view, hide or delete notices without deleting results or messages. Activity and download progress are separate; starting a request alone does not create an unread reply. If the local wait ends without a reply, it is recorded in the notification center without a reply badge. A reply arriving after that limit may not appear; check charges and downloads before retrying. A section can open its newest unread result; use **View unread replies** or the bell to choose another without clearing unseen results, including replies in the same chat or image-request view. A result outside the viewport, inside a closed section, covered by a sheet or still fading in remains unread until shown. In chat, new replies do not pull someone away from older messages they are reading. General notices are marked seen only when their rows appear on screen in the notification center. Up to six shared search, utility, page, transcript, music collection, translation or weather results are stored locally for 12 hours, up to 180 kB per response, if storage permits. When storage fails or a result is too large, it or its error may only remain in memory during that opening. Missing or expired results show a warning without silently repeating the request. Image failures (including the submitted prompt) and bounded download-status details are also kept locally where storage permits. An older Coder notice opens its summary if available; the files belong to the current project. Dismiss an image error in its view or clear image notices or history in Settings. These are local indicators, not system notifications, and each mini-app message has separate storage.

If minimal request tracking cannot be saved, the app warns and does not send the request. If only the resend copies do not fit, tracking is kept but some requests cannot be resent from the app. If saving a completed response fails, duplicates are suppressed during that opening, but the state is not guaranteed after closing and reopening; check charges and downloads before retrying.

Under **Settings → Sync**, estimates for the latest sync and reply are kept only in memory during the current opening; no extra request is sent. They measure from the original send until the app processes a reply or error, which can include retries, time with the app closed, transport and the bot's wait. The device clock can affect them, and they cannot isolate the cause of a delay. Quiet rates and weather refreshes yield to a sync or user-visible task and try to respect the client's advertised interval since the last send observed in this opening (10 seconds if unspecified); deliberate user requests are not delayed by this rule.

Explicit chat selection enables the existing command/agent dispatcher, subject to all original access, provider-consent and quota checks. It does not donate personal APIs or grant administration. Group chats remain restricted to their separate public-tools policy, without AI.

## Home

<p align="center">
  <img src="media/en/home.png" width="230" alt="Home">
  <img src="media/en/home-dark.png" width="230" alt="Home in dark theme">
</p>

- **Search box:** type a search or paste a link. Open the search options to choose Web, News or Wikipedia and the **standard** or **advanced** engine; YouTube has its own tool under Apps.
- **Status chips:** time until the next server restart, items in the queue and the last update.
- **Shortcuts:** the most used apps, one tap away.

Appearance follows the device (light or dark) unless changed in Settings. Choose one of 13 visual styles: Michiflin, Material You-inspired, Ocean, Pearl, Onyx, Emerald, Sapphire, Amethyst, Ruby, Copper, Arctic, Mocha or Aurora. Light, dark and system modes and independent accents work with every style. Material You does not automatically read the device's colors. Animated decorations respect reduced-motion settings, and the weather scene uses the saved observation without an extra query.

## AI

<p align="center">
  <img src="media/en/ai.png" width="230" alt="AI spaces and models">
  <img src="media/en/agent.png" width="230" alt="Agent chat">
</p>

The AI tab has one unified agent, Coder, images and expandable model cards:

- **Agent — No model quota:** searches and reads sources without calling an AI model. It handles math, conversions, time, weather, rates, translation and summaries, and can use limited conversational context.
- **Agent — With AI / API:** chooses an exact model or automatic routing and may use up to four bounded public-tool steps. It consumes provider quota or balance. With an attachment it sends the supported media and recent context directly to the chosen model. It does not log in, send messages or execute code. Previous automatic-chat history is available separately and is not deleted.
- **Coder:** builds small programs and web pages (see below).
- **AI images:** a small studio to create images. Choose **Automatic** or one exact model; each chip shows today's uses. Cloudflare models share one free daily budget; when it is spent, all of them pause until it renews (00:00 UTC) and the studio says so.
- **Models:** each model has its own chat, showing remaining uses and the daily reset time. Only successful answers count as uses. A paused model says why: limit reached (with the wait), key rejected (the provider key must be renewed) or no longer free; models that cannot work are dimmed. The bot checks each provider once a day and sends a notice when a model stops working, stops being free or comes back.
- **Attachments:** the clip in a model chat attaches one file. Photos are shrunk automatically and go to models that can see (Gemini, Ministral). PDFs are read natively by Gemini and as text by the others. Documents (TXT, Markdown, CSV, JSON, DOCX, XLSX, PPTX, ODT, EPUB, code) work with every model. Audio works with Gemini. Files other than photos must be under 85 KB, because each request travels as a small e-mail.

Conversations are stored only on your device. Answers can be copied with one tap. Pin a provider to make Automatic use it first.

### Coder

Describe what you want, for example "a nice calculator web page", "a counter mini app for Delta Chat" or "a Python script that counts words", and tap **Build**. A plain question ("do you know how to make a mini app?") gets an answer, not a project. Hosted coding models write files and can attempt tests and fixes in up to nine rounds. A request can take several minutes; generated code and results always need review.

- **Sandbox:** when the isolation tools are available and `CODE_RUN` is enabled, commands run in a sandbox without internet or credentials, with time and memory limits. Otherwise the bot writes files without running them. Isolation is not a guarantee that generated code is correct.
- **Result:** the project lists every file with syntax colours. **Try the page** opens web pages inside the app (mini apps run with a simulated `webxdc` bridge), **Export as a mini app** packages web projects as an `.xdc` file named after the project, with a manifest and an icon, that opens directly in Delta Chat, the download button saves the source as a ZIP, and the log shows each step and test.
- **Changes:** write in the box under the project to ask for changes; the current files travel with the request.
- **Limits:** without internet it cannot install packages, so it uses Python, Node and their built-in modules. Choose one exact model in the selector, or leave **Automatic**.

### Images

<p align="center">
  <img src="media/en/images.png" width="230" alt="Image studio">
</p>

Describe the image, choose a model if needed and tap **Generate**. The host sends the generated photo directly to the DeltaChat chat. The miniapp shows only progress, errors and a delivery receipt: it has no generated-photo gallery or photo storage. Save, export or forward the attachment from DeltaChat. In the miniapp chat, writing "draw…" uses the same direct delivery.

## Web

<p align="center">
  <img src="media/en/clip-web.gif" width="260" alt="Searching and reading a page">
</p>
<p align="center"><sub><a href="media/en/clip-web.mp4">MP4 version</a></sub></p>

<p align="center">
  <img src="media/en/web-results.png" width="230" alt="Search results">
  <img src="media/en/web-reader.png" width="230" alt="Reader view">
</p>

- Results show the title, site and a short description. Tap one to open it in the **reader**.
- The reader shows the page as clean, paginated text. Links open in the app, and **Sections** jumps to a heading.
- From any page you can request a **PDF**, a **Screenshot** or a **Download**, or copy the link.
- Recently visited pages are listed in the Web tab.

The default engine and the reader page size can be changed in Settings.

## Apps

<p align="center">
  <img src="media/en/apps.png" width="230" alt="Apps">
  <img src="media/en/youtube.png" width="230" alt="YouTube">
  <img src="media/en/translator.png" width="230" alt="Translator">
</p>

Each app asks the bot only for what it needs, to save data. Weather uses [Open-Meteo](https://open-meteo.com/); exchange rates and history use the [elTOQUE API](https://tasas.eltoque.com/docs/) under its [terms](https://eltoque.com/api-tasas-de-eltoque-terminos-y-condiciones-de-uso). The translation service receives the submitted text. External services may impose limits or be unavailable.

The translator sends the text to an external provider: the existing Google endpoint, configured LibreTranslate, or Apertium beta as an independent fallback. Do not submit secrets. Apertium is approximate, marks unknown words with `*`, and supports only its available language pairs; if automatic detection is uncertain, choose the source language. The app displays the provider, respects rate limits and does not consume the configured AI model quota. None of the services is guaranteed available or unlimited.

The rates app never uses the public website to work around API errors. A shared monitor refreshes approximately every five minutes while the bot runs (120–3600 seconds), saves received observations and can notify the verified owner about errors. The home banner opens the same rates view and shows real age; failures show saved values with a stale warning. Histories use real queried windows and mark gaps. The API's timezone is undocumented and it can return fewer currencies than the website.

Original provider codes are retained. `ECU` is presented as EUR based on the provider's published euro value, although the alias is not defined in the API contract. BTC and USDT (TRC20) are CUP per USD represented in the cryptocurrency, not per whole coin; TRX is per unit. For represented-USD conversions use `USD_BTC` or `USD_USDT_TRC20`. The converter and illustrative scenario are enabled by operator request and explicitly identified as Michiflin calculations, not elTOQUE quotes or forecasts; permission for derivatives is not confirmed. Review the provider's terms or set `ELTOQUE_DERIVED_CALCULATIONS=0`. Official links can be copied where external navigation is blocked.

For a newly authorized chat message, the bot uses Delta Chat's read-receipt mechanism after the durable checkpoint; the sender's settings and delivery determine whether a receipt appears, and it does not indicate task completion. Rejected messages and old messages seeded when the cursor is first initialized are not intentionally acknowledged. See the [owner-history recovery guide](RECOVER_OWNER_HISTORY.md) for the separate encrypted, key-free archive.

| App | What it does |
|---|---|
| **YouTube** | Search videos, then download video or audio in the chosen quality, or read the transcript |
| **Translator** | Without AI model quota; automatic detection, external services and limits |
| **elTOQUE** | Reference rates and real 7/14/30-day history require an authorized token; conversions and scenarios are labelled Michiflin calculations, with provider permission for derivatives unconfirmed |
| **Weather** | Open-Meteo current conditions, five-day forecast and location selection |
| **News** | Headlines by topic or by search |
| **Utilities** | Unit converter, local time and calculator |
| **File kit** | In Downloads: organizes copies, archives and the existing joiner (see below) |
| **Status** | Server, services and quotas; the short status summarizes the real current state |
| **Notes** | Personal notes; existing notes are not deleted by a navigation change |
| **Administration** | Owner controls and recent diagnostics |

<p align="center">
  <img src="media/en/rates.png" width="230" alt="Exchange rates">
  <img src="media/en/weather.png" width="230" alt="Weather">
  <img src="media/en/news.png" width="230" alt="News">
  <img src="media/en/tools.png" width="230" alt="Utilities">
</p>

## Downloads

<p align="center">
  <img src="media/en/clip-download.gif" width="260" alt="Synthetic download queue states">
  <img src="media/en/downloads.png" width="230" alt="Downloads tab">
</p>
<p align="center"><sub><a href="media/en/clip-download.mp4">MP4 version</a> (synthetic held frames)</sub></p>

In Downloads choose **Download**, **File kit** or **Saved links**. Paste a link and choose **File**, **Video** or **Audio**, or use a saved link's reader, screenshot, copy and download buttons. Views depend on the site and do not sign in to your account. Bot downloads arrive as chat messages; the file kit also works with local copies in this app.

- **Long videos and audio** arrive as segments named like `Movie (1-5).mp4`. Each one plays on its own.
- **Other files** arrive as `.001`, `.002`… parts. The last part carries the SHA-256 fingerprint of the whole file. With the `packing` setting they can be 7z or zip volumes instead.
- **Mini apps** (`.xdc` files) arrive ready to open in the chat, keeping their name.
- The queue shows progress for every job; the bell reports unread completed or failed results. You can **pause**, **resume**, **cancel**, **retry**, or **resend** a single missing part.
- **Shared queue:** authorized invitees can submit their own jobs. Preparation and delivery take turns by person and job; capacity, free-disk and provider limits still apply. Jobs tied to an earlier grant remain stored but are not silently sent under a new one.
- Delivery can be throttled: parts per batch, delay between parts, a night window (for example `2200-0600`) and a daily cap in MB.
- Finished jobs are kept for a while (`retention`) so missing parts can be resent.

Reactions on your message show the state: ⏳ while working, then ✅ or ❌.

## File kit and joining parts

Open **Downloads → File kit** for local offline copies or the authorized user's temporary server workspace. The tree supports folder select-all, previewed bulk rename, copy, move, delete, long-name scrolling and undo/redo. The joiner is integrated; raw numbered parts can also be streamed together on the server. ZIP/7z and compatible RAR variants can be opened; the server RAR reader can list and extract selected files in a restricted sandbox. Original phone files are not changed. Resources, variants and temporary storage have real limits; see the [detailed bilingual guide](FILE_KIT.md).

The existing **Join parts** tool is inside the kit and can load selected local copies or files you choose from the device. The screenshots below show an earlier navigation layout.

<p align="center">
  <img src="media/en/clip-join.gif" width="260" alt="Joining parts">
  <img src="media/en/join.png" width="230" alt="Join parts">
</p>
<p align="center"><sub><a href="media/en/clip-join.mp4">MP4 version</a></sub></p>

On supported Android and iOS clients, **Join parts** can join `.001` parts inside the mini app:

1. Tap **Choose parts** and select them all from the chat or from Files. Save parts to **Files**, not Photos: Photos renames them and may re-encode videos.
2. The app puts them in order by itself, using the bot's fingerprint of each part, the number stored inside video and audio segments, or the file name. Each row says how its place was found, and media rows show a thumbnail and the duration. Missing parts are listed. You can still move parts by hand.
3. Tap **Join**. When the corresponding fingerprints are available and the client can calculate them, the app compares the result and reports mismatches. Without the necessary fingerprints it cannot verify the original, and the app says so.
4. **Export** the file to the gallery, Files or another chat.

Media segments play on their own, but joining gives one file: MP4, M4A and MP3 segments are joined without re-encoding (WebM and MKV are not supported). On desktop and Android any archive tool or `cat` works too.

## Settings

<p align="center">
  <img src="media/en/settings.png" width="230" alt="Settings">
</p>

- **Appearance:** language (automatic, Spanish or English), theme (system, light or dark) and default search engine.
- **Bot settings:** downloads, delivery, web and general options, including **Chat use** (app only, or app and commands). The owner controls the deployed bot. Legacy per-person settings can remain stored without granting access. See the [settings table](../README.md#settings).
- **Privacy and controls:** delete AI chats, images, or history and notices. This cannot be undone. Existing saved browser sessions and API tokens are not removed by changes to the interface; see [web access and limitations](WEB_ACCESS.md#previously-stored-sessions-and-api-tokens).
- **Other settings:** library preferences, connection diagnostics, support and information have their own centralized entries.

## Status and administration

<p align="center">
  <img src="media/en/admin.png" width="230" alt="Administration">
</p>

**Status** shows uptime, time until the planned restart, free disk, the queue, the state of each service (search, browser, media) and AI quotas. The server restarts by itself every few hours; downloads may continue afterward, while uncertain deliveries pause for review.

**Administration** is available to the owner and any explicitly configured backup administrator. It shows recent contact attempts, bounded session warnings and errors, performance and server controls. In invitation mode, completed verified joins are admitted automatically as ordinary users; the administrator can close or reopen access and revoke or block a grant. Closing does not delete historical data. In individual mode, opening and approving each address remain separate options. Unknown senders do not gain access from historical records. Diagnostics are redacted on a best-effort basis and must be reviewed before sharing; clearing the session buffer does not erase server logs. See [access control](ACCESS_CONTROL.md).

An optional email-key recovery policy can accept a replacement key for an already permitted address, but it is susceptible to sender impersonation. In invitation mode this weaker recovery is limited to administrators; ordinary guests need a new verified invitation. Previously bound chats, queued targets and app-local data are preserved rather than automatically migrated; see [access control](ACCESS_CONTROL.md).

It also includes:

- **Maintenance and notice:** inactive by default; an explicit saved change starts or ends the pause. A duration may be set from 1 minute up to one year, or 0 for manual end. Authorized users see the notice when they interact; there is no broadcast. Eligible queued work can resume; already-started requests may still finish.
- **Performance:** CPU use and load, memory (total and the bot's own), disk (free space and the downloads folder), network rate, response times of quick and heavy requests, threads and the queue.
- **Usage:** the private view shows the owner's usage; historical amounts remain stored without granting access. Pausing the queue or resetting usage are explicit owner actions; neither is performed as a historical-data purge automatically.
- **Server:** hosting, system image, processor, session number, start time, time until the planned restart, and whether a newer version is waiting.
- **Stress test:** about 15 seconds of CPU, memory, disk, download speed and messaging-core checks, bounded so it never fills the disk.

### Emergency pause


## Classic chat mode

Choose `/commands` explicitly to enable ordinary messages and the commands below, or set **Chat use → App and commands** in the miniapp. `/app` switches back; `/mode` shows the choices. Shared environment defaults do not opt a new recipient in. Help is localized and paged; tapping a command fills the input box.

- **Choice, help and app:** `/commands` (`/comandos`), `/mode` (`/modo`), `/help` (`/ayuda`), `/app`
- **Web:** `/web`, `/pdf`, `/screenshot` (`/captura`), `/search` (`/buscar`), `/videos`, `/summary` (`/resumen`)
- **Downloads:** `/video`, `/audio`, `/download` (`/bajar`), `/transcript` (`/subtitulos`), `/queue` (`/cola`), `/pause` (`/pausar`), `/resume` (`/seguir`), `/cancel` (`/cancelar`), `/retry` (`/reintentar`), `/resend` (`/reenviar`), `/schedule` (`/programar`)
- **AI:** `/ai` (`/ia`), `/img`, `/model` (`/modelo`), `/reset` (`/olvidar`)
- **Utilities:** `/translate` (`/traducir`), `/convert` (`/convertir`), `/time` (`/hora`), `/weather` (`/clima`), `/rate` (`/tasa`), `/news` (`/noticias`), `/calc`
- **Account:** `/settings` (`/ajustes`), `/health` (`/salud`), `/status` (`/estado`), `/github`, `/purge` (`/limpiar`), `/admin`

## Saving data

- Use the Agent before the models.
- Lower the video or audio quality in Settings.
- Reduce the reader page size and keep reader images off.
- Schedule a night delivery window and set a daily cap.
- Keep notices on `minimal`.

## Privacy

The safe default is owner-only; the operator can instead enable automatic access through a private verified invitation. Anyone who receives that invitation may share it further. AI conversations may remain in the miniapp; generated photos are delivered as DeltaChat chat attachments, and providers receive the generation requests. Account state and encrypted backups can contain metadata, notes, queued links and small attachment copies; temporary job parts can remain for retries. Treat invitations, backups and logs as sensitive.

<p align="center">
  <img src="media/en/desktop-home.png" width="640" alt="Mini app on desktop">
</p>

The desktop capture depicts the earlier Home greeting, before this candidate's countdown change; it uses synthetic data.

### Home refresh and download outcomes

The default Michiflin palette uses its original teal. Startup displays a brief theme-aware mark, with reduced-motion support, then opens Home without an automatic welcome card. A local view failure offers recovery without silently repeating work; optional speech availability does not gate navigation. The first Home banner shows an estimated countdown to the bot's restart; it reports unknown when there is no recent observation and can be tapped to refresh. The rates banner adds CAD, MXN and TRX only when the source actually provides them, plus a bounded USD chart built solely from observations already received on this device. No observations or prices are invented. The weather banner uses the saved forecast for up to four future days in the provider's timezone, without a separate weather request. Weather starts without a chosen city or automatic refresh: type and select a city first. The device's location is not accessed.

The library saves available EPUB, PDF or TXT originals in the current instance. Open **My library** and choose **Export original** to open a book in another app; this version does not provide an internal book reader. The new-book badge is acknowledged when that tab is opened. The host's share/save chooser does not confirm that a file was actually saved: check it at the destination. Each app instance has separate storage. See the [library and data-preservation guide](lector-biblioteca-actualizacion.md).

The bell can report **ready to send**, **done**, **failed** and **cancelled** download outcomes, not just background activity. A sync reconciles missed transitions, timestamps prevent older pushes from rolling back newer results, and persisted event codes suppress duplicates. Quiet recovery runs only while unfinished work exists and yields to deliberate actions. Email transport can still delay a result; an unread indicator cannot precede receipt of that result.

Compatibility metadata in `michiflin/compat/` supports isolated regression tests and other installation policies; it does not override this deployment's `REVOKE_LEGACY_MINIAPPS=1` and `MINIAPP_CURRENT_ONLY=1`. Here, earlier packages and forwarded copies cannot communicate with the bot. An updated miniapp is a separate WebXDC instance: keep earlier messages/local data for recovery, but request `/app` and open the new attachment to use the server. Automatic local-data migration is not promised.


### Lightweight download retention

The owner deployment disables downloaded-media retention. Audio/video copies are excluded from new account snapshots; identity databases, keys, app instances, settings, notes and documents are retained. Completed download work directories and confirmed delivered audio/video blobs are released locally, never from the recipient's device. Pending sends retain their bytes until completion. A restored older queue is held for explicit review rather than automatically replayed.

## Help and local-model knowledge

Chat help (`/help`, Spanish `/ayuda`), the miniapp Help center and the local
model's knowledge of Michiflin all come from one catalog,
`michiflin/help_catalog.py`. Every chat command, bridge operation and miniapp
view is documented there exactly once, in Spanish and English, with a role
(member, administrator or owner): administration topics such as the Live
browser never render for ordinary members. The miniapp ships a generated
copy (`webxdc/views/help-catalog.js`); regenerate it with
`python tools/build_help_catalog.py` after editing the catalog — the test
suite fails on drift or on an undocumented command, operation or view.

The catalog carries a version (`<bot version>+help.<digest>`, shown in the
miniapp Help center). For questions about Michiflin itself, the local model
receives only the best-matching catalog entries (bounded injection), must
copy command names exactly, and answers "I don't know" with the exact help
command for undocumented features instead of inventing them; an answer that
invents a command is replaced by the documented entry. General questions
receive no catalog injection.
