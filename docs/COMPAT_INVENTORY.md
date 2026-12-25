# Inventario de `michiflin/compat/` (2026-12-22)

Qué retiene cada snapshot de paquetes WebXDC anteriores, por qué, qué lo
referencia y qué compatibilidad declara hoy. **Nada se borró**: cada
directorio está referenciado por `michiflin/app_compat.py` y sus funciones
por el bot, herramientas de diagnóstico o tests; la retirada es una decisión
de política por etapas (abajo), no una limpieza mecánica.

## Política declarada hoy

- `docs/GUIDE.md`: el despliegue del dueño corre con
  `REVOKE_LEGACY_MINIAPPS=1` y `MINIAPP_CURRENT_ONLY=1`; los metadatos de
  compatibilidad apoyan tests de regresión aislados y otras políticas de
  instalación, y no anulan ese corte. Paquetes anteriores no se comunican
  con el bot en ese despliegue.
- En código, `miniapp.compatible_build()` admite el paquete actual y, solo
  si `MINIAPP_CURRENT_ONLY` está apagado, `stable-v19`, `community-v19`
  y `prism-v20` (builds desplegadas el 2026-12-24, admitidas solo durante
  la ventana de aviso hasta el 27/12/2026 10:00 America/Havana) y `618c355`
  («previous»). Ese «previous» es además la única build que puede usar
  sobres filekit v1 (`miniapp.filekit_build_class()`): retirar su registro
  retira v1.
- El resto de snapshots solo alimenta `miniapp.discloses_infobars()` (qué
  builds pueden ocultar el aviso del navegador gráfico en Live, dueño) y
  herramientas de diagnóstico; no admiten tráfico por sí solos.
- `runtime_extensions` puede aprovisionar bytes exactos de compatibilidad
  desde el bundle privado del dueño (`configure_archive_root`); por eso un
  snapshot que no verifica en este árbol puede verificar en producción.

## Mecanismos

1. **Pinned por fuentes** (`_pinned_build`): manifiesto de hashes + archivos
   retenidos para los nombres «replaced»; el resto se lee del `webxdc/`
   actual y debe coincidir con el manifiesto. Falla cerrado (`""`) si el
   manifiesto no es subconjunto de `APP_FILES` o un hash no coincide.
2. **Registrado por huella** (`_registered_build` + `known-builds.json`,
   fijado por SHA-256 en código): solo `manifest.json` en el repo; la build
   se resuelve por hash de epoch. Es el modelo ligero ya usado por
   `e8a104c`, `ec7e67e` y `pre-refresh`.
3. **Registro de release** (`ui-release-builds.json`, fijado por SHA-256):
   builds exactas de una release para diagnóstico (`shipped_ui_build`).

## Tabla

| Directorio | Bytes | Archivos | Claves manifiesto | Mecanismo | Referenciado por | Admite tráfico |
|---|---:|---:|---:|---|---|---|
| `stable-v19/` | 979.792 | 14 | 53 | pinned | `stable_v19_build` ← `compatible_build`, tests | Sí, si no current-only |
| `community-v19/` | 570.702 | 10 | 35 | pinned | `community_v19_build` ← `compatible_build`, tests | Sí, si no current-only |
| `prism-v20/` | 211.517 | 7 | 36 | pinned | `prism_v20_build` ← `compatible_build`, tests | Sí, si no current-only |
| `618c355/` | 453.666 | 9 | 26 | pinned | `previous_build` ← `compatible_build`, diagnóstico, tests | Sí, si no current-only (y filekit v1) |
| `58a0657/` | 314.167 | 8 | 26 | pinned | `recent_build` ← `discloses_infobars`, diagnóstico, tests | No |
| `582d273/` | 345.261 | 8 | 26 | pinned | `latest_build` ← `discloses_infobars`, diagnóstico | No |
| `mobile-before/` | 525.594 | 8 | 27 | pinned | `mobile_previous_build` ← `discloses_infobars` | No |
| `polish-before/` | 804.799 | 9 | 29 | pinned | `polish_previous_build` ← `discloses_infobars`, tests | No |
| `community-before/` | 452.425 | 7 | 29 | pinned + manifiesto fijado | `community_previous_build` ← diagnóstico, tests | No |
| `e8a104c/` | 2.395 | 1 | 26 | registrado | `published_build` ← `discloses_infobars`, diagnóstico, tests | No |
| `ec7e67e/` | 2.474 | 1 | 27 | registrado | `audit_base_build` ← `discloses_infobars`, diagnóstico, tests | No |
| `pre-refresh/` | 2.474 | 1 | 27 | registrado | `pre_refresh_build` ← `discloses_infobars`, tests | No |
| `known-builds.json` | 1.009 | — | — | registro fijado | `_registered_build` | — |
| `ui-release-builds.json` | 204 | — | — | registro fijado | `shipped_ui_build` ← diagnóstico, tests | — |

Total: 3.883.047 bytes en directorios (≈3,7 MiB), de los que 3.875.704 son
fuentes retenidas de snapshots pinned.

## Estado de verificación en este árbol (sin epoch real)

- Los snapshots pinned devuelven `""` con el `APP_FILES` actual: sus
  manifiestos nombran archivos que ya no se empaquetan (`i18n.js`,
  `filekit-store.js`, `vendor/7zip/…`, etc.), así que la comprobación de
  subconjunto falla cerrado. Además, en `582d273`, `58a0657`, `618c355`,
  `community-before`, `mobile-before` y `polish-before` los
  `app.css`/`app.js`/`core.js` retenidos no coinciden con el hash de su
  manifiesto (en `stable-v19` sí coinciden todos). Esto puede ser
  intencional (fail-closed; el bundle privado aprovisiona los bytes
  exactos), pero significa que **no se puede demostrar desde este repo que
  sean referencias muertas**.
- Los registrados sí resuelven para los epochs conocidos (tests con epoch
  sintético: `e8a104c` → `4ac9c2697e`, `ec7e67e` → `c8a5f423ba`,
  `pre-refresh` → `55cacec817`) y fallan cerrado para epochs desconocidos.
- Ningún archivo retenido sobra respecto a su manifiesto: no hay extras
  borrables sin cambiar la verificación.

## Plan de reducción por etapas (decisión del dueño)

1. **Observar**: confirmar en producción `MINIAPP_CURRENT_ONLY=1` +
   `REVOKE_LEGACY_MINIAPPS=1` sostenidos y cero instancias con builds
   anteriores en el estado (herramienta `tools/diagnose_sync_snapshot.py`)
   durante una ventana acordada.
2. **Convertir a huellas**: pasar los snapshots pinned que se quieran seguir
   reconociendo al modelo registrado (`known-builds.json`), calculando las
   builds con el epoch desplegado en el entorno del dueño. Ahorro potencial:
   ~3,87 MB de fuentes; quedan solo manifiestos (~2,5 KB por snapshot).
3. **Retirar `discloses_infobars` legacy**: con current-only permanente, las
   ramas polish/mobile/pre-refresh/audit/published/latest/recent dejan de
   tener efecto; borrar funciones, directorios y sus tests en un mismo
   cambio revisado.
4. **Retirar admisión anterior**: `stable-v19` y `618c355` al final, junto
   con la aceptación de sobres filekit v1, cuando ninguna instalación
   admitida dependa de ellos. Hasta entonces son la única compatibilidad
   que concede tráfico.
5. Cada etapa con su test: el inventario de este documento y
   `tests/test_grupo4_miniapp.py` fijan que todo directorio está
   referenciado y que los registros coinciden con sus hashes fijados.
