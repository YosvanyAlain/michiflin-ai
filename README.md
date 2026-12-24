# Michiflin AI

**Your internet over e-mail.** A private [Delta Chat](https://delta.chat) bot for mailboxes with tight quotas and slow, expensive connections. It searches and reads the web, answers with or without AI, creates images and code, and downloads files — delivered as small chat messages and a WebXDC mini app.

<p align="center">
  <img src="docs/media/en/home.png" width="190" alt="Mini app home">
  <img src="docs/media/en/agent.png" width="190" alt="Agent answering">
  <img src="docs/media/en/web-reader.png" width="190" alt="Web reader">
  <img src="docs/media/en/downloads.png" width="190" alt="Downloads in parts">
</p>

<p align="center">
  <a href="docs/README.md"><b>Documentation</b></a> ·
  <a href="docs/GUIDE.md"><b>User guide</b></a> ·
  <a href="docs/comandos.md"><b>Commands (ES)</b></a> ·
  <a href="CHANGELOG.md"><b>Changelog</b></a> ·
  <a href="README.es.md"><b>Español</b></a>
</p>

> **Private by design.** Access is by private SecureJoin invitation only; there is no public invitation or bot address in this repository. The bot serves encrypted 1:1 chats and its mini app — not public groups.

## What it does

| Area | Highlights |
|---|---|
| **Web** | Search, lightweight reader with tappable links, PDF and screenshots on request, news and Wikipedia |
| **Agent & AI** | No-quota agent that searches and cites sources; optional AI/API mode across free providers with fallback; bounded local GGUF model |
| **Media** | Image generation, YouTube search, transcripts, music |
| **Downloads** | Video, audio and files split into mailbox-sized parts (10 MB for `@nauta.cu`, 20 MB otherwise), fair queue, resume, checksums |
| **Library & File Kit** | Book catalogues (PDF/EPUB/TXT), temporary server workspace, archive extraction, joining numbered parts |
| **Coder** | Describes, writes, checks and fixes programs in an isolated sandbox; exports `.xdc` mini apps |
| **Community** | Private Help Group with replies, reactions and search; separate private Feedback tickets |
| **Utilities** | Translator, elTOQUE rates, weather, news, converter, calculator, notes — several work offline in the mini app |
| **Admin** | Live panel (CPU, memory, disk, queue, session), access control, maintenance mode, kill switch |

## The mini app

A WebXDC app bound to the authorized chat, in Spanish and English, with light/dark themes and the Prism design system. Tabs: **Home · AI · Web · Apps · Downloads · Settings**. It includes a guided tour, a searchable Help center fed by the same catalog as the chat help, and a real connection-status banner.

Classic chat mode is also available: `/app` for the mini app, `/commands` for chat commands, `/mode` to switch. Full list: [docs/comandos.md](docs/comandos.md).

## How it works

```text
Delta Chat (encrypted 1:1) ──► bot (Python) ──► web / AI providers / downloads
        ▲                          │
        └──── mini app (WebXDC) ───┘   state: encrypted snapshots, private repo
```

- **Bot:** Python package in [`michiflin/`](michiflin/), entry point [`bot.py`](bot.py). Help, commands and mini-app views share one catalog ([`michiflin/help_catalog.py`](michiflin/help_catalog.py)), so chat help, in-app help and the local model never drift apart.
- **Mini app:** modular WebXDC source in [`webxdc/`](webxdc/) (`core.js`, `app.js`, `views/`, `styles/`, `i18n/`).
- **Hosting:** temporary sessions on GitHub Actions (see [hosting notes](docs/despliegue.md)); state is kept in encrypted snapshots outside this public repo. This is a personal deployment, not a public service.
- **Egress safety:** user-driven requests go through a public-URL guard (SSRF/private-network blocking, redirect vetting, port policy) in [`michiflin/net.py`](michiflin/net.py) and [`michiflin/egress.py`](michiflin/egress.py).

## Repository layout

| Path | Contents |
|---|---|
| `michiflin/` | Bot package: commands, agent, downloads, community, File Kit, Live, admin |
| `webxdc/` | Mini app source (HTML/CSS/JS, no build step for reading) |
| `docs/` | Documentation — start at [docs/README.md](docs/README.md) |
| `tests/` | Test suites (logic, browser, mobile, notifications, File Kit) |
| `tools/` | Maintenance and capture utilities |
| `.github/workflows/` | Bot session and validation workflows |

## Development

<details>
<summary>Run the checks locally</summary>

```bash
python -m pip install -r requirements.txt   # pinned; see requirements.lock
python -m pytest tests/ -x -q               # full suite; some suites need Playwright
```

Production installs are reproducible: dependencies are pinned exactly in `requirements.txt` / `requirements.lock`. The validation workflow runs the same suites before any deployment. Never commit secrets, invitations, account addresses or state backups — see [SECURITY.md](SECURITY.md).

</details>

<details>
<summary>Configuration in one glance</summary>

Safe defaults are closed: `OWNER_ONLY=1`, `INVITE_AUTO_ACCESS=0`. The current personal deployment explicitly enables invitation admission (`OWNER_ONLY=0`, `INVITE_AUTO_ACCESS=1`) with a required owner address. AI keys are optional; providers receive the queries sent to them. Details: [docs/despliegue.md](docs/despliegue.md) and [docs/seguridad.md](docs/seguridad.md).

</details>

## Privacy & security

- Only admitted, verified members in encrypted 1:1 chats; administration is restricted to configured administrators.
- Requests reach the bot and the providers you choose; local mini-app data, server state and group posts have different scopes — deleting a chat does not delete every copy.
- Downloads are size-capped, split for small mailboxes, and never promise private or DRM-protected content.
- Report security issues privately, never in a public issue with exploit details: [SECURITY.md](SECURITY.md).

## Documentation

Start at the [documentation index](docs/README.md). Most-read: [user guide](docs/GUIDE.md) · [commands](docs/comandos.md) · [mini app](docs/miniapp.md) · [downloads](docs/descargas.md) · [architecture](docs/arquitectura.md) · [deployment](docs/despliegue.md) · [security](docs/seguridad.md).

## Contributing & hosting support

Proposals, accessibility reports, documentation fixes and hosting ideas are welcome via [Issues](https://github.com/YosvanyAlain/michiflin-ai/issues) — without invitations, addresses, tokens or user files. A hosting offer should state OS, resources, traffic, availability, cost, backups, privacy and isolation; any move needs a verified backup and a planned single-instance handover. There is no official payment account or crypto address; agree a verified method with the author first.

## License

All rights reserved. The code is published for reading and learning; running it for other people or redistributing it requires permission. See [LICENSE](LICENSE).
