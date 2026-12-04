# Hosting & migration guide (`v6.2.0`)

GitHub Actions is a **temporary** runtime (~6-hour sessions with encrypted handover). For permanent, low-latency 24/7 hosting, migrate to a dedicated Linux host, container platform, or home server. **Never run two live instances against the same Delta Chat account simultaneously.**

> **Espa&ntilde;ol:** consulta [MIGRATION.es.md](MIGRATION.es.md).

## Option comparison

| Host | Typical monthly cost | RAM / Disk | Best for | Persistence |
|---|---|---|---|---|
| **GitHub Actions** *(current)* | $0 (temporary) | 7 GB / 14 GB SSD | Short-term dev/staging | Encrypted private release asset |
| **Linux VPS** (Hetzner, Oracle Free, DigitalOcean, Contabo) | $0–$6 | 1–4 GB / 20–40 GB | **Recommended** 24/7 production | Native disk + daily encrypted backup |
| **Docker Compose** (any VPS) | $0–$6 | 1–4 GB / 20+ GB | Clean upgrades & isolation | Mounted volume (`./state`) |
| **Fly.io / Railway / Render** | $5–$10 | 1–2 GB / 10 GB | Managed deploys | Persistent volume |
| **Raspberry Pi / mini-PC** | Electricity | 2–8 GB / 32+ GB | Self-hosting at home | SD/SSD + offsite encrypted backup |

## Single-instance migration procedure

1. **Stop the current host cleanly:** Cancel or wait for the active GitHub Actions session to finish its final backup, and **disable** the cron schedule (`michiflin.yml`) so it cannot restart alongside the new server.
2. **Prepare the new Linux host (Ubuntu/Debian 22.04+):**
   ```bash
   sudo apt update && sudo apt install -y python3.12 python3.12-venv git ffmpeg build-essential gnupg util-linux
   git clone https://github.com/YosvanyAlain/michiflin-ai.git /opt/michiflin
   cd /opt/michiflin
   python3.12 -m venv .venv && source .venv/bin/activate
   pip install --upgrade pip && pip install -r requirements.txt
   python tools/build_unrar_native.py --output /opt/michiflin/libunrar.so
   ```
3. **Configure `.env` (`chmod 600 .env`):** Copy `.env.example` and populate `OWNER_ADDRESS`, `BOT_EPOCH`, `BOT_EPOCH_STRICT`, `OWNER_PGP_FINGERPRINT`, `STATE_BACKUP_*`, and your AI provider keys.
4. **Restore encrypted state (preserves OpenPGP identity, verified contacts, Community & settings):**
   ```bash
   export CONFIG_DIR=/opt/michiflin/.michiflin-state
   python state_backup.py restore
   ```
   Verify `accounts/` and `state.json` exist and permissions are `chmod 700`.
5. **Run as a `systemd` service** (`/etc/systemd/system/michiflin.service`):
   ```ini
   [Unit]
   Description=Michiflin AI Delta Chat Bot
   After=network-online.target
   Wants=network-online.target

   [Service]
   Type=simple
   User=michiflin
   WorkingDirectory=/opt/michiflin
   EnvironmentFile=/opt/michiflin/.env
   Environment=CONFIG_DIR=/opt/michiflin/.michiflin-state
   ExecStart=/opt/michiflin/.venv/bin/python /opt/michiflin/bot.py
   Restart=always
   RestartSec=10
   NoNewPrivileges=true

   [Install]
   WantedBy=multi-user.target
   ```
   Enable & start: `sudo systemctl daemon-reload && sudo systemctl enable --now michiflin && journalctl -u michiflin -f`.
6. **Verify end-to-end:** Send `/app` in the verified owner chat, open **Home → Status** and **Community**, confirm version `6.2.0` and encryption padlock.
7. **Schedule automated offsite backups** (cron / systemd timer running `python state_backup.py save` daily).
