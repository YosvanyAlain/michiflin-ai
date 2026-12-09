# Kit de archivos / File Kit

## Español

**Descargas → Kit de archivos** trabaja únicamente en el espacio temporal del servidor del usuario autorizado. Se retiraron el espacio del dispositivo, su almacenamiento, el unidor multimedia y los motores WebAssembly del paquete cliente.

- Se conservan la carga e importación de descargas, carpetas, renombrado, copiado, movimiento, borrado e historial del espacio del host.
- El host conserva la creación y extracción de archivos compatibles, volúmenes, contraseñas y la unión de partes `.001` consecutivas. La unión multimedia local ya no está disponible.
- La selección y extracción de entradas RAR se realizan en el servidor, con sus comprobaciones de rutas, enlaces, colisiones y límites.
- Las previsualizaciones y la edición de texto acceden a copias del host mediante el puente cifrado. No se incluye un motor de archivos local. La edición rechaza escrituras sobre versiones cambiadas.
- Los resultados se pueden entregar como archivos por chat/correo, incluidas partes cuando corresponda. Los archivos elegidos en el teléfono no se modifican ni se borran.

Los recursos del motor, las licencias y el código fuente correspondiente están en `michiflin/host_archive/`. Deben acompañar al backend; no se distribuyen en el `.xdc`.

## English

**Downloads → File Kit** works only in the authorized user's temporary host workspace. The on-device workspace, its storage, local media joiner and client archive engines have been removed.

Host uploads, download imports, folders, rename/copy/move/delete, history, compatible archive creation/extraction, split volumes, passwords and consecutive raw `.001` joining remain. Selective RAR extraction retains its server-side safety checks. Text preview/editing uses the encrypted bridge, with stale-write checks. Files selected on a device are never modified or deleted.

Results can be delivered as chat/mail files, including multipart delivery where appropriate. Archive resources, licenses and corresponding sources live under `michiflin/host_archive/` and must accompany the backend, not the `.xdc`.
