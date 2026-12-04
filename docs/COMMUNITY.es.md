# Comunidad privada y Feedback (`v6.2.0`)

Michiflin AI incluye un espacio privado de **Comunidad** por alias y un sistema de **Feedback** por tickets directamente dentro de la miniapp WebXDC (**Inicio → Comunidad**).

> **English:** see [COMMUNITY.md](COMMUNITY.md).

## Garantías de privacidad

- **Cero correos ni claves visibles:** Solo se muestran el alias elegido (`3–20` caracteres) y un avatar circular con iniciales y color. Las direcciones reales se mapean a identificadores internos opacos.
- **Pull-only (sin notificaciones molestas):** La vista (`webxdc/views/community.js`) se carga bajo demanda. Quien nunca entra a Comunidad recibe **cero** actualizaciones ni notificaciones en Delta Chat.
- **Eliminación real (*hard-delete*):** Borrar un mensaje o purgar a un usuario lo elimina por completo del estado (junto con su imagen temporal) y notifica `removed_ids` en la sincronización delta, sin dejar marcas de *"Mensaje eliminado"*.
- **Mensajes efímeros e imágenes temporales:** Los mensajes caducan según el TTL de la sala y admiten temporizador por mensaje (`15m`, `1h`, `24h`). Los anuncios fijados sin temporizador propio permanecen visibles. Las imágenes se comprimen en el cliente sin metadatos EXIF (`≤ 62 KB`, límite servidor `64 KB`), se borran a las **4 horas** y quedan **excluidas de las copias de seguridad**.

## Salas

Barra fija y centrada de 3 salas (sin recorte en móvil):

| ID | Etiqueta ES | Etiqueta EN | Modo por defecto | TTL por defecto |
|---|---|---|---|---|
| `anuncios` | **Anuncios** | **Notices** | Solo lectura (`admin_only`, `locked`) | 168 h (7 d) |
| `general` | **General** | **General** | Abierta | 72 h (3 d) |
| `ayuda` | **Guías** | **Guides** | Solo lectura (`locked`, editable por staff) | 168 h (7 d) |

## Moderación (`Admin` / `Mod`)

- **Por sala:** TTL (`24 h` / `72 h` / `7 d`), modo lento (`0` / `10` / `30` / `60 s`), bloqueo solo lectura, bloqueo de enlaces y `clear_room` / `reset_all` (solo admin).
- **Por usuario:** silenciar (`1 h` / `24 h`), *shadow-mute*, purgar últimos 15 mensajes (borrado real), ban/desban (incluye huella OpenPGP), nombrar/quitar moderadores (solo admin), cola de reportes y registro de auditoría.

## Feedback por tickets (`#FB-NNN`)

- **Usuarios:** Envían tickets privados por categoría (*Sugerencia*, *Error*, *IA*, *Otro*) y consultan/responden sus propios tickets.
- **Administrador:** Ve una **bandeja de entrada** limpia (sin formulario de auto-envío) con tarjetas codificadas por color, filtro de estado (*Abiertos / Cerrados / Todos*), chips de categoría con contadores en vivo, respuesta rápida, cerrar/reabrir y eliminar.
