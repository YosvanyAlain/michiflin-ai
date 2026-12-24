# Seguridad y privacidad

Resumen operativo. El detalle vive en [ACCESS_CONTROL.md](ACCESS_CONTROL.md) y [SECURITY.md](../SECURITY.md).

## Acceso

- Solo chats privados cifrados 1:1 de personas admitidas por invitación SecureJoin; sin invitación ni dirección pública en este repo.
- Invitados = usuarios ordinarios. Administración y propietario son roles separados y configurados.
- Revocar permite volver con invitación; bloquear exige desbloqueo y nueva verificación. Un cambio de identidad exige repetir SecureJoin y miniapp nueva.

## Alcances de datos

| Dato | Dónde vive | Qué implica |
|---|---|---|
| Preferencias y copias locales | Instancia de la miniapp en tu dispositivo | No migran solas; el sistema puede recuperar el espacio |
| Estado del bot | Copias cifradas fuera del repo público | Sin claves no se puede leer ni restaurar |
| Consultas a proveedores | Proveedor elegido (IA, búsqueda, traducción…) | Reciben lo que les envías; no incluyas secretos |
| Publicaciones de Comunidad | Grupo de Ayuda | Visibles para los participantes |
| Espacio temporal del Kit | Servidor, sin respaldo | No es archivo permanente: exporta lo importante |

Borrar el chat no garantiza eliminar todas las demás copias.

## Reglas prácticas

- No publiques invitaciones, direcciones de cuentas, tokens, contraseñas, claves privadas, respaldos ni archivos de usuarios, tampoco en Issues.
- Las claves de IA propias se guardan cifradas por usuario; el proveedor elegido las recibe y puede cobrar.
- El kill switch detiene solicitudes nuevas y trabajos cooperativos; lo ya enviado a un proveedor o en entrega puede completarse.
- Fallos de seguridad: notificación privada, sin detalles de explotación en público.
