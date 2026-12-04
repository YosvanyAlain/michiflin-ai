# Guía de hosting y migración (`v6.2.0`)

GitHub Actions es un entorno **temporal** (sesiones de ~6 horas con relevo cifrado). Para operar 24/7 de forma permanente y con menor latencia, migra el bot a un servidor Linux, contenedor Docker o servidor propio. **Nunca ejecutes dos instancias simultáneas con la misma cuenta de Delta Chat.**

> **English:** see [MIGRATION.md](MIGRATION.md).

## Comparativa de opciones

| Proveedor | Costo mensual aprox. | RAM / Disco | Ideal para | Persistencia |
|---|---|---|---|---|
| **GitHub Actions** *(actual)* | $0 (temporal) | 7 GB / 14 GB SSD | Pruebas temporales | Release privado cifrado |
| **VPS Linux** (Hetzner, Oracle Free, DigitalOcean, Contabo) | $0–$6 USD | 1–4 GB / 20–40 GB | **Recomendado** 24/7 | Disco nativo + backup cifrado diario |
| **Docker Compose** (cualquier VPS) | $0–$6 USD | 1–4 GB / 20+ GB | Actualizaciones limpias | Volumen persistente (`./state`) |
| **Fly.io / Railway / Render** | $5–$10 USD | 1–2 GB / 10 GB | Despliegue gestionado | Volumen persistente |
| **Raspberry Pi / mini-PC** | Electricidad | 2–8 GB / 32+ GB | Autoalojamiento en casa | SD/SSD + backup externo cifrado |

## Procedimiento seguro de migración (instancia única)

1. **Detén el servidor anterior limpiamente:** Espera el último respaldo cifrado o cancela la sesión activa en GitHub Actions y **desactiva el cron** de `michiflin.yml` para evitar doble instancia.
2. **Prepara el nuevo servidor Linux (Ubuntu/Debian 22.04+):**
   ```bash
   sudo apt update && sudo apt install -y python3.12 python3.12-venv git ffmpeg build-essential gnupg util-linux
   git clone https://github.com/YosvanyAlain/michiflin-ai.git /opt/michiflin
   cd /opt/michiflin
   python3.12 -m venv .venv && source .venv/bin/activate
   pip install --upgrade pip && pip install -r requirements.txt
   python tools/build_unrar_native.py --output /opt/michiflin/libunrar.so
   ```
3. **Configura `.env` (`chmod 600 .env`):** Copia `.env.example` y completa `OWNER_ADDRESS`, `BOT_EPOCH`, `BOT_EPOCH_STRICT`, `OWNER_PGP_FINGERPRINT`, `STATE_BACKUP_*` y tus claves de proveedores IA.
4. **Restaura el estado cifrado (conserva identidad OpenPGP, contactos verificados, Comunidad y ajustes):**
   ```bash
   export CONFIG_DIR=/opt/michiflin/.michiflin-state
   python state_backup.py restore
   ```
   Comprueba que existan `accounts/` y `state.json` con permisos `chmod 700`.
5. **Arranca como servicio `systemd`** (`/etc/systemd/system/michiflin.service`):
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
   Activa y verifica: `sudo systemctl daemon-reload && sudo systemctl enable --now michiflin && journalctl -u michiflin -f`.
6. **Verifica en vivo:** Envía `/app` desde tu chat verificado, abre **Inicio → Estado** y **Comunidad**, y confirma versión `6.2.0` y candado de cifrado.
7. **Programa copias cifradas externas** (cron / timer `systemd` diario ejecutando `python state_backup.py save`).
