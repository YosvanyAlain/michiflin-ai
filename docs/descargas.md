# Descargas

Video, audio y archivos llegan partidos para buzones pequeños, con cola justa por persona y por trabajo.

## Cómo pedir una descarga

- **Miniapp:** Descargas → pegar el enlace, o desde Web/YouTube en el resultado.
- **Chat:** `/bajar <enlace>` para archivos; `/video` y `/audio` para multimedia; `/info` estima antes de bajar; `/cola` muestra y gestiona la cola (`/pausar`, `/seguir`, `/cancelar`, `/reintentar`).

## Partes y límites

| Concepto | Valor |
|---|---|
| Parte por defecto | 10 MB para `@nauta.cu`, 20 MB para el resto; reintento con partes menores si el proveedor rechaza el tamaño |
| Tope por archivo | `MAX_FILE_MB` (1.024 MB por defecto), además de cuotas por persona y disco disponible |
| Reanudación | Por rangos HTTP con validación de identidad del origen cuando el servidor lo permite |
| Entrega | Partes numeradas con huella; video/audio en segmentos reproducibles; `.xdc` como miniapp |

No se promete contenido privado, con DRM ni de sitios que bloqueen la descarga; la cobertura multimedia depende de los extractores de yt-dlp y del origen.

## Enlaces directos y de compartido

El bot resuelve páginas de compartido conocidas antes de descargar (`michiflin/files.py`):

| Origen | Formas aceptadas |
|---|---|
| **Google Drive** | `drive.google.com/file/d/<id>/view…`, `…/open?id=<id>`, `…/uc?export=download&id=<id>` |
| Dropbox | Enlace de compartido (se fuerza `dl=1`) |
| MediaFire | Página de compartido con enlace directo |
| GitHub | `github.com/<repo>/blob/<ruta>` → contenido raw |

### Google Drive, en detalle

Un enlace **público** («cualquiera con el enlace») de un **archivo** funciona: el bot extrae el identificador y descarga desde `drive.usercontent.google.com` con confirmación automática, así que la página intermedia de aviso de virus de los archivos grandes no bloquea la descarga. El nombre y el tamaño salen de la respuesta real, y el archivo se entrega en partes como cualquier otro.

No funciona, y el bot lo dice como página web o error de acceso:

- **Carpetas** de Drive (`/drive/folders/…`): comparte el archivo concreto.
- **Documentos nativos** (Docs/Sheets/Slides sin exportar): descárgalos antes en un formato de archivo o compártelos exportados.
- Enlaces **privados** o que exigen iniciar sesión: el bot no tiene tu cuenta de Google.
- Archivos por encima del tope o de tu cuota: se rechazan antes de descargar.

## Kit de archivos

Para unir partes, extraer comprimidos y organizar copias en el espacio temporal del servidor: [FILE_KIT.md](FILE_KIT.md). Ese espacio no es almacenamiento permanente ni entra en el respaldo del estado.
