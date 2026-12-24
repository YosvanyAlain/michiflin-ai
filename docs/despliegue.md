# Despliegue

## Estado actual

Despliegue personal en sesiones temporales de GitHub Actions, con relevo entre sesiones y copias de estado cifradas fuera de este repo público. No es un servicio público ni un hosting permanente: usar Actions como servidor continuo puede llevar a restricciones, y el cambio de sesión puede perder trabajo temporal no respaldado.

## Configuración esencial

| Variable | Defecto seguro | Despliegue actual |
|---|---|---|
| `OWNER_ONLY` | `1` (cerrado) | `0` con admisión por invitación |
| `INVITE_AUTO_ACCESS` | `0` | `1` tras SecureJoin verificado |
| `OWNER_ADDRESS` | — | Obligatoria |
| Claves de IA | Opcionales | Solo proveedores configurados reciben consultas |

El resto de variables y su semántica viven junto al código que las lee (`michiflin/config.py`). Los secretos van en el almacén del hosting, nunca en el repo.

## Antes de desplegar

1. Validación completa en verde (lógica, navegador, móvil, notificaciones, Kit).
2. Copia cifrada verificada y relevo con una sola instancia activa.
3. Si cambia la miniapp: aviso previo a los usuarios y `/app` nuevo; las instancias retiradas dejan de operar.
4. Verificación en vivo desde una cuenta real admitida, no solo tests.

## Moverlo a otro servidor

Guía paso a paso: [MIGRATION.es.md](MIGRATION.es.md). Copias, retención y recuperación: [BACKUP_MAINTENANCE.md](BACKUP_MAINTENANCE.md).
