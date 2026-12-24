# La miniapp

Miniapp WebXDC ligada al chat privado autorizado. Se pide con `/app` en el chat; abre siempre **el adjunto nuevo**, porque una instancia anterior no se actualiza sola y puede quedar retirada.

## Pestañas

| Pestaña | Para qué |
|---|---|
| **Inicio** | Estado real de conexión, buscador, Comunidad, accesos directos y Ayuda |
| **IA** | Agente en dos modos (sin cuota / IA-API), estudio de imágenes y modelos por proveedor |
| **Web** | Búsqueda, lector ligero, historial, PDF, captura y descarga |
| **Apps** | YouTube, biblioteca, traductor, tasas, clima, noticias, utilidades, estado y administración autorizada |
| **Descargas** | Cola, enlaces guardados y Kit de archivos integrado |
| **Ajustes** | Idioma, apariencia y acento, buscador, modo Nauta, kill switch y ajustes del bot |

## Lo que conviene saber

- **Ayuda integrada.** El centro de Ayuda y la ayuda del chat salen del mismo catálogo (`michiflin/help_catalog.py`): cada comando, operación y vista están documentados una sola vez, por rol.
- **Estado real.** El banner muestra En línea / Conectando / Sin conexión / Mantenimiento según el contacto real con el bot, no un texto fijo.
- **Comunidad.** Primer ingreso automático con tu nombre de Delta Chat; nick y colores editables con vista previa. Detalle: [COMMUNITY.es.md](COMMUNITY.es.md).
- **Avisos.** La campana cuenta resultados no leídos dentro de esa instancia; no son notificaciones del sistema y cada instancia guarda lo suyo.
- **Datos locales.** Cada instancia tiene almacenamiento propio: proyectos, copias del Kit y preferencias no migran solos a una instancia nueva. Exporta lo importante antes de sustituirla.
- **Apariencia.** Temas claro/oscuro/sistema con el sistema de diseño Prism y acentos independientes; respeta movimiento reducido.

## Si abre en blanco

Cierra la vista y escribe `/app` en el mismo chat privado; abre el adjunto nuevo. No borres el chat ni limpies datos como primer intento: puede haber trabajo solo en esa instancia. Si persiste, comunica versiones de Android, Delta Chat y WebView y el código visible; nunca compartas invitaciones ni claves. Alcance de las pruebas: [ANDROID_STARTUP.md](ANDROID_STARTUP.md).

## Modo clásico

`/comandos` activa el chat por comandos y `/modo` cambia entre interfaces. Biblioteca, Live y editores locales viven en la miniapp. Tabla de comandos: [comandos.md](comandos.md).
