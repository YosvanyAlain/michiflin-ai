# Visual QA — regla móvil + escritorio

Decisión de Yosvany (2026-12-24): **cada cambio de miniapp se testea en vista
móvil y de escritorio** antes de darlo por bueno.

## Checklist por cambio

- Viewports: móvil 360×740 y 390×844, escritorio 1280×900.
- Temas: claro y oscuro.
- Vistas tocadas + inicio, biblioteca, comunidad, ayuda y ajustes.
- Sin desborde horizontal; nada cortado ni solapado.
- Táctiles ≥44px; inputs/selects ≥16px de fuente.
- Contraste AA; densidad compacta; sin textos descriptivos excesivos.
- Capturas antes/después inspeccionadas, no solo generadas.
- Test responsive en la suite cuando el arreglo es de layout
  (ejemplo: `test_book_grid_cards_fit_mobile_and_desktop`).
