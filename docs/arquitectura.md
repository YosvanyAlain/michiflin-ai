# Arquitectura

## Piezas

| Pieza | Dónde | Qué hace |
|---|---|---|
| Bot | `bot.py`, `michiflin/` | Comandos, agente, descargas, comunidad, Kit, Live, administración |
| Miniapp | `webxdc/` | WebXDC modular: `core.js`, `app.js`, `views/`, `styles/`, `i18n/` |
| Ayuda única | `michiflin/help_catalog.py` | Cada comando, operación del puente y vista, documentados una vez por rol |
| Salida segura | `michiflin/net.py`, `michiflin/egress.py` | Guardián de URL pública, DNS fijado, redirecciones y puertos revisados |
| Estado | Fuera del repo público | Copias cifradas; sin las claves, irrecuperable |
| Hosting | `.github/workflows/` | Sesiones temporales del bot y validación previa al despliegue |

## Flujo de una petición

1. Llega un mensaje cifrado 1:1 de una persona admitida (o una operación de su miniapp).
2. El bot valida acceso, rol, cuotas y modo (miniapp o comandos).
3. Si hay salida a internet, la URL pasa el guardián: solo HTTP(S) público, sin red privada, con cada redirección revisada.
4. La respuesta vuelve como mensajes pequeños; los archivos, en partes según el buzón.

## Decisiones que se notan

- **Sin grupos públicos.** Solo chats 1:1 cifrados y la miniapp; admisión por invitación SecureJoin.
- **Ayuda sin deriva.** Chat, miniapp y modelo local leen el mismo catálogo; las pruebas fallan si algo nuevo no se documenta.
- **Descargas defensivas.** Sonda previa de tipo/tamaño real, reanudación validada, topes de tamaño, disco y cola justa.
- **Compatibilidad acotada.** Las instancias de miniapp retiradas dejan de operar el bot; se pide `/app` y se abre el adjunto nuevo.
- **Hosting temporal honesto.** GitHub Actions no es un servidor permanente: sesiones con relevo y copias cifradas, con los límites que eso impone ([despliegue](despliegue.md)).
