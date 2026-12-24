# Desarrollo

## Preparar y probar

```bash
python -m pip install -r requirements.txt   # fijado con exactitud; ver requirements.lock
python -m pytest tests/ -x -q
```

Algunas suites (navegador, móvil) necesitan Playwright. La validación de GitHub Actions ejecuta las mismas suites antes de desplegar; un cambio solo de documentación no debe tocar código ni workflows.

## Convenciones que importan

- **Ayuda única.** Todo comando, operación del puente o vista nueva se documenta en `michiflin/help_catalog.py`; las pruebas fallan si falta o si la copia generada para la miniapp se desincroniza.
- **Sin secretos en el repo.** Ni tokens, invitaciones, direcciones, claves ni copias de estado, tampoco en ejemplos o capturas.
- **Salida a internet siempre por el guardián** (`michiflin/net.py`): nada de peticiones directas a URL del usuario sin validar.
- **Dependencias fijadas.** Actualizar una exige regenerar el lock y pasar las suites sin conexión antes de desplegar.
- **Textos cortos.** Interfaz y documentación escaneables: tablas y listas antes que muros de texto.

## Estructura

Ver [arquitectura](arquitectura.md) y el [índice de documentación](README.md).
