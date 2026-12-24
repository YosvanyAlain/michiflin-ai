# Michiflin AI

**Tu internet por correo.** Bot privado de [Delta Chat](https://delta.chat) para buzones con poca cuota y conexiones lentas y caras. Busca y lee la web, responde con o sin IA, crea imágenes y código y descarga archivos, entregándolo todo como mensajes pequeños y una miniapp WebXDC.

<p align="center">
  <img src="docs/media/es/home.png" width="190" alt="Inicio de la miniapp">
  <img src="docs/media/es/agent.png" width="190" alt="El agente responde">
  <img src="docs/media/es/web-reader.png" width="190" alt="Lector web">
  <img src="docs/media/es/downloads.png" width="190" alt="Descargas en partes">
</p>

<p align="center">
  <a href="docs/README.md"><b>Documentación</b></a> ·
  <a href="docs/GUIDE.md"><b>Guía de uso (EN)</b></a> ·
  <a href="docs/comandos.md"><b>Comandos</b></a> ·
  <a href="CHANGELOG.md"><b>Cambios</b></a> ·
  <a href="README.md"><b>English</b></a>
</p>

> **Privado por diseño.** El acceso es solo por invitación privada SecureJoin; no hay invitación ni dirección del bot en este repositorio. Atiende chats cifrados 1:1 y su miniapp, no grupos públicos.

## Qué hace

| Área | Lo esencial |
|---|---|
| **Web** | Búsqueda, lector ligero con enlaces tocables, PDF y capturas a pedido, noticias y Wikipedia |
| **Agente e IA** | Agente sin cuota que busca y cita fuentes; modo IA/API opcional entre proveedores gratuitos con relevo; modelo local GGUF acotado |
| **Multimedia** | Generación de imágenes, búsqueda en YouTube, subtítulos, música |
| **Descargas** | Video, audio y archivos en partes según el buzón (10 MB para `@nauta.cu`, 20 MB para el resto), cola justa, reanudación y huellas |
| **Biblioteca y Kit** | Catálogos de libros (PDF/EPUB/TXT), espacio temporal del servidor, extracción de comprimidos y unión de partes |
| **Programador** | Describe, escribe, comprueba y corrige programas en un sandbox aislado; exporta miniapps `.xdc` |
| **Comunidad** | Grupo de Ayuda privado con respuestas, reacciones y búsqueda; Feedback en tickets privados |
| **Utilidades** | Traductor, tasas de elTOQUE, clima, noticias, conversor, calculadora y notas; varias funcionan sin conexión en la miniapp |
| **Administración** | Panel en vivo (CPU, memoria, disco, cola, sesión), control de acceso, mantenimiento y kill switch |

## La miniapp

Miniapp WebXDC ligada al chat autorizado, en español e inglés, con temas claro/oscuro y el sistema de diseño Prism. Pestañas: **Inicio · IA · Web · Apps · Descargas · Ajustes**. Incluye recorrido guiado, centro de Ayuda con buscador alimentado por el mismo catálogo que la ayuda del chat y banner con el estado real de conexión.

También hay modo clásico por comandos: `/app` para la miniapp, `/comandos` para el chat y `/modo` para cambiar. Lista completa: [docs/comandos.md](docs/comandos.md).

## Cómo funciona

```text
Delta Chat (1:1 cifrado) ──► bot (Python) ──► web / proveedores IA / descargas
        ▲                         │
        └──── miniapp (WebXDC) ───┘   estado: copias cifradas fuera de este repo
```

- **Bot:** paquete Python en [`michiflin/`](michiflin/), entrada [`bot.py`](bot.py). Ayuda, comandos y vistas comparten un solo catálogo ([`michiflin/help_catalog.py`](michiflin/help_catalog.py)): la ayuda del chat, la de la miniapp y el conocimiento del modelo local no se desincronizan.
- **Miniapp:** fuente WebXDC modular en [`webxdc/`](webxdc/) (`core.js`, `app.js`, `views/`, `styles/`, `i18n/`).
- **Hosting:** sesiones temporales en GitHub Actions ([notas de despliegue](docs/despliegue.md)); el estado vive en copias cifradas fuera de este repo público. Es un despliegue personal, no un servicio público.
- **Salida segura:** las peticiones del usuario pasan un guardián de URL pública (bloqueo SSRF/red privada, revisión de redirecciones y puertos) en [`michiflin/net.py`](michiflin/net.py) y [`michiflin/egress.py`](michiflin/egress.py).

## Estructura del repo

| Ruta | Contenido |
|---|---|
| `michiflin/` | Paquete del bot: comandos, agente, descargas, comunidad, Kit, Live, administración |
| `webxdc/` | Fuente de la miniapp (HTML/CSS/JS) |
| `docs/` | Documentación: empieza en [docs/README.md](docs/README.md) |
| `tests/` | Suites de prueba (lógica, navegador, móvil, notificaciones, Kit) |
| `tools/` | Utilidades de mantenimiento y capturas |
| `.github/workflows/` | Sesión del bot y validación |

## Desarrollo

<details>
<summary>Ejecutar las comprobaciones en local</summary>

```bash
python -m pip install -r requirements.txt   # versiones fijadas; ver requirements.lock
python -m pytest tests/ -x -q               # suite completa; algunas suites piden Playwright
```

Las dependencias están fijadas con exactitud para instalaciones reproducibles. Nunca subas secretos, invitaciones, direcciones de cuentas ni copias de estado: ver [SECURITY.md](SECURITY.md).

</details>

<details>
<summary>Configuración de un vistazo</summary>

Por defecto, cerrado: `OWNER_ONLY=1`, `INVITE_AUTO_ACCESS=0`. El despliegue personal actual activa expresamente la admisión por invitación (`OWNER_ONLY=0`, `INVITE_AUTO_ACCESS=1`) con dirección del propietario obligatoria. Las claves de IA son opcionales; los proveedores reciben las consultas que se les envían. Detalle: [docs/despliegue.md](docs/despliegue.md) y [docs/seguridad.md](docs/seguridad.md).

</details>

## Privacidad y seguridad

- Solo miembros admitidos y verificados en chats 1:1 cifrados; la administración es de los administradores configurados.
- Las consultas llegan al bot y a los proveedores elegidos; datos locales, estado del servidor y publicaciones del grupo tienen alcances distintos: borrar el chat no borra todas las copias.
- Las descargas tienen tope de tamaño, se parten para buzones pequeños y no prometen contenido privado ni con DRM.
- Los fallos de seguridad se notifican en privado, nunca en un issue público con detalles de explotación: [SECURITY.md](SECURITY.md).

## Documentación

Empieza en el [índice de documentación](docs/README.md). Lo más leído: [guía de uso](docs/GUIDE.md) · [comandos](docs/comandos.md) · [miniapp](docs/miniapp.md) · [descargas](docs/descargas.md) · [arquitectura](docs/arquitectura.md) · [despliegue](docs/despliegue.md) · [seguridad](docs/seguridad.md).

## Colaboraciones y apoyo de hosting

Propuestas, informes de accesibilidad, mejoras de documentación e ideas de hosting son bienvenidas en [Issues](https://github.com/YosvanyAlain/michiflin-ai/issues), sin invitaciones, direcciones, tokens ni archivos de usuarios. Una oferta de hosting debe detallar sistema, recursos, tráfico, disponibilidad, coste, copias, privacidad y aislamiento; cualquier traslado exige copia verificada y relevo planificado con una sola instancia. No hay cuenta de pago ni dirección cripto oficial: acuerda antes un método verificado con el autor.

## Licencia

Todos los derechos reservados. El código se publica para leerlo y aprender; ejecutarlo para otras personas o redistribuirlo requiere permiso. Ver [LICENSE](LICENSE).
