# Auditoría de coherencia y navegación de la miniapp

## Alcance y estado

Revisión del código de la interfaz y pruebas de navegador con un puente simulado, sin acciones sobre cuentas de producción. Se comprueban los perfiles miembro y administrador. Las comprobaciones nuevas cubren español e inglés, Chromium y WebKit, y anchuras de 320, 390 y 1280 píxeles según el escenario.

Este informe distingue revisión de código, ejecución aislada y verificación de producción. Publicar un commit no basta para certificar un despliegue: se exige comprobar la sesión nueva, el paquete recibido y los dos perfiles. La cobertura descrita no equivale a ejecutar todos los servicios externos ni todos los botones destructivos en producción.

## Hallazgos corregidos

| Área | Problema | Corrección |
|---|---|---|
| Ayuda → Utilidades | El botón dirigía a una ruta inexistente (`utilities`). | Dirige a `tools`; probado mediante clic. |
| Ayuda → Utilidades | Confundía herramientas locales con herramientas que consultan al bot e incluía ejemplos inexistentes. | Enumera las 12 herramientas locales y separa conversor, hora y calculadora, que necesitan al bot. |
| Ayuda → Grupo | Describía dos salas antiguas y límites/plazos que no corresponden al grupo actual. | Describe el único Grupo de Ayuda, identidad visible, conversación compartida, adjuntos de hasta 256 KB y Feedback separado. |
| Apps → permisos | La tarjeta Live se añadía también a miembros. | Solo se incorpora para administradores. |
| Ayuda → permisos | Los textos generales de Web y Privacidad mencionaban Live a miembros aunque su tarjeta específica estuviera oculta. | Textos generales sin esa referencia; la explicación específica sigue reservada a administradores. |
| Privacidad | Afirmaba acceso exclusivo de propietarios y almacenamiento únicamente en el dispositivo. | Diferencia miembros, administradores, consultas a servicios, archivos en el chat y almacenamiento local. No promete borrar copias remotas al borrar el chat. |
| Ayuda → Tasas | Lista parcial y obsoleta de monedas. | Remite a las monedas publicadas disponibles, fecha de la fuente y estado de actualización; no promete precios garantizados. |
| Orden de Ayuda | Temas intercalados sin seguir el recorrido de la interfaz. | Introducción/Inicio, IA, Web, herramientas de Apps, Descargas, Ajustes y referencias. |
| Cobertura de Ayuda | Faltaban explicaciones de varias tarjetas. | Añadidas Música/YouTube, Traducción, Clima, Noticias, Notas, Estado y Ajustes, con destinos navegables. |
| Ajustes | «Grupos públicos» abría controles de chat privado y Grupo de Ayuda. | Etiqueta «Chats y Grupo de Ayuda». |
| Navegación directa | La vista administrativa no tenía una protección de presentación equivalente a Live. | Miembros que llegan a esa ruta vuelven a Ajustes; no sustituye la autorización del servidor. |
| Recorrido inicial | Indicadores con semántica incompleta de pestañas. | Grupo de botones con el paso actual anunciado mediante `aria-current`. |
| Terminología | Recorrido y ayuda seguían usando Comunidad para el grupo actual. | Nombre Grupo de Ayuda en esos puntos. |

## Matriz de comprobaciones nuevas

- Ayuda: inspección de todo el texto, incluidos apartados cerrados; búsqueda con cero resultados y restablecimiento; clic en cada botón de destino de los temas.
- Apps: clic en cada tarjeta para ambos perfiles; sin pantalla de recuperación ni desbordamiento horizontal de la página a 320 px.
- Ajustes: apertura de cada categoría para ambos perfiles; título presente, sin recuperación ni desbordamiento de página.
- Rutas principales y secundarias: Inicio, IA, IA personal, chat de Agente, imágenes, Web, YouTube, Música, Apps, Tasas, Clima, Noticias, Traducción, Utilidades, Descargas, Ajustes, Estado de recursos, Notas, Enlaces, estado, Ayuda, historial, Biblioteca, Feedback y Administración para administradores.
- El chat se abre con su parámetro válido `space: agent`; la primera ejecución de esta prueba sin ese parámetro se corrigió como un error del escenario de prueba, no como un defecto de navegación real.
- Las pruebas de Ayuda también ejercitan las vistas Programador y Grupo de Ayuda mediante sus botones.
- Miembros: ausencia de Live también en el contenido cerrado de Ayuda y en Apps; ruta administrativa redirigida.
- Recorrido: selección de pasos y anuncio del paso actual.

## Primera pasada: regresiones relacionadas

Se ejecutan adicionalmente las baterías existentes de permisos Live, interfaz bilingüe, apertura lenta y errores del Grupo de Ayuda, conversación y perfil del grupo, reacciones, administración compacta, límites administrativos, lector web, biblioteca móvil, ausencia de importador y navegación de notificaciones. Resultado: **150 escenarios de navegador distintos aprobados** (130 de regresión, 10 nuevos de coherencia y 10 adicionales del grupo), más **17 pruebas de lógica aprobadas**. La ejecución ampliada inicial incluía 8 escenarios de coherencia que después se volvieron a ejecutar en la batería final de 10; no se cuentan dos veces. La batería inicial de 28 está incluida en las 130 regresiones. Los registros conservan también los fallos iniciales del escenario de chat sin parámetro válido.

## Límites de la evidencia

- El puente simulado valida la interfaz, no la disponibilidad actual de proveedores externos.
- No se han enviado mensajes a usuarios reales, eliminado conversaciones, desconectado cuentas ni ejecutado envíos masivos.
- Los estados lentos, de error y recuperación se cubren con las baterías específicas; no se afirma que cada combinación imaginable de error esté cubierta en cada botón.
- Las acciones con coste, generación o descarga real no se han repetido para esta auditoría.
- No se certifica un recorrido exhaustivo de todos los botones internos de todos los formularios en producción. Las acciones destructivas o con coste se comprueban con datos sintéticos, no con datos reales de usuarios.

## Ampliación de mantenimiento 6.2.14

- Inventario de **159 vistas** en seis configuraciones: miembro/administrador y español/Chromium/320 px, inglés/WebKit/390 px, español/Chromium/1280 px. Se registran **1.386 apariciones de controles**; no son 1.386 funciones distintas ni implica pulsar automáticamente acciones destructivas.
- Revisión de nombres accesibles considerando también etiquetas HTML asociadas. Corregidos el campo de cantidad y el selector de moneda del conversor. El inventario final no encuentra controles visibles sin nombre en esas pantallas.
- Navegación de teclado: pestañas principales, Ajustes según el diseño móvil o de escritorio y regreso desde el Grupo de Ayuda a su categoría de Ajustes. Se anuncia la sección activa con `aria-current`.
- Reinicio administrativo: sustituido el cierre inmediato del proceso por el cierre ordenado existente, que drena trabajo, intenta vaciar envíos y guarda estado antes de cerrar el núcleo. Pruebas sintéticas verifican un único despacho, la llamada al cierre ordenado y que un rechazo de GitHub no detiene el bot.
- Eliminadas cuatro declaraciones sin uso en código del servidor; sin cambios de credenciales, proveedores o integración de almacenamiento.
- Traducciones: las dos lenguas contienen las mismas **1.458 claves**. Comprobación sintáctica de módulos JavaScript y análisis estático Python de código y pruebas modificadas.
- Paquete: comprobación de CRC, entradas esperadas, correspondencia de sus **30 recursos** con el código empaquetado y límite de 500.000 bytes; las hojas de estilo se comparan con su transformación de empaquetado, no con el archivo fuente sin procesar.
- Navegación literal: no quedan destinos desconocidos entre las llamadas estáticas `go`, `goTab` y `swap` de los módulos revisados. Esta comprobación complementa, pero no sustituye, los clics de navegador y los destinos construidos dinámicamente.

### Ajustes de pruebas obsoletas

La batería completa localizó contratos antiguos en pruebas, además de los defectos del producto:

1. Dos escenarios del recorrido exigían mencionar el Kit de archivos retirado de la miniapp. Ahora comprueban entrega al chat, lector externo, Grupo de Ayuda y envío de consultas a servicios.
2. Dos escenarios nuevos de teclado intentaban enfocar el engranaje móvil cuando está oculto en escritorio. Ahora usan el control visible de cada diseño.
3. Tres escenarios de biblioteca prohibían incluso mencionar Administración en notas públicas, esperaban un contador vacío visible y utilizaban el importador retirado. Ahora comprueban ausencia de identidades privadas, biblioteca vacía contraída, ausencia del importador y conservación de un archivo histórico sembrado directamente en una base de datos de prueba.

4. Un escenario suponía que el primer elemento del historial combinado era siempre el bot. Se comprueba la versión actual dentro del filtro Bot, preservando el diseño que muestra primero la miniapp en el historial combinado.

No se recuperó ninguna función retirada para satisfacer una prueba antigua. Los fallos iniciales y sus reejecuciones se conservan en la evidencia de mantenimiento.

### Aislamiento real y archivos grandes

Además de las simulaciones, se ejecutó la batería optativa con namespaces Linux y lectores nativos construidos desde fuentes fijadas: **95 escenarios aprobados y 151 subpruebas**. La única omisión de esa ejecución, el caso de streaming de **600 MiB**, se ejecutó después por separado y también aprobó. Se usaron exclusivamente archivos sintéticos, servidores de prueba y espacios temporales; no archivos o cuentas de usuarios.

Las advertencias TLS de esas pruebas corresponden a servidores locales de prueba con certificado autofirmado. No se desactivó la verificación TLS de producción.

### Validación continua reparada

La revisión de mantenimiento encontró referencias explícitas a **11 archivos de pruebas retirados** en la validación continua. Se sustituyeron las listas de ejecución obsoletas por descubrimiento determinista de todos los archivos de pruebas actuales, repartidos sin duplicados entre las cinco categorías existentes. Los casos nuevos, también en subdirectorios, entran automáticamente en la matriz.

Se mantienen los controles estáticos existentes sobre archivos vigentes y se añaden comprobaciones de los módulos de interfaz y del nuevo selector de pruebas. Se retiraron declaraciones sin uso que impedían esos controles, conservando las llamadas y aserciones de las pruebas. Las **71 pruebas** de selección, configuración de mantenimiento, aislamiento del flujo de producción y diagnósticos relacionados aprobaron. La validación no inicia otro bot ni modifica el flujo de producción o sus credenciales.

### Cierre de la batería ampliada

- Primera partición completa de servidor: **1.781 pruebas aprobadas**, 88 subpruebas y 15 omisiones condicionadas por el entorno.
- Partición completa de interfaz y módulos relacionados: **824 aprobadas**, 184 subpruebas y 15 omisiones condicionadas. La primera ejecución registró ocho fallos en los contratos de prueba descritos arriba; sus correcciones se comprobaron después en ejecuciones de cierre de **34**, **4** y **7** pruebas aprobadas, sin fallos pendientes en esos casos. Las repeticiones no se suman como pruebas distintas.
- Ejecución local del grupo lógico definitivo de CI, con sus indicadores de integración: **1.752 aprobadas**, 62 subpruebas y ninguna omitida. Se solapa con las baterías anteriores.
- Ejecución local del grupo completo de archivos, con WebKit, aislamiento y caso grande habilitados: **60 aprobadas**, 55 subpruebas y ninguna omitida. También se solapa con otras baterías.
- Las pruebas nuevas de selección de CI y cantidad accesible, y las reejecuciones corregidas, dejan **más de 2.600 casos distintos aprobados**. Las integraciones optativas se detallan por separado para no inflar el total con repeticiones.
- Todos los controles estáticos vigentes de la validación continua aprobaron, incluidos los tres programas de prueba JavaScript y la sintaxis de los módulos de interfaz.

La emulación de navegador no certifica un dispositivo Android físico ni un motor antiguo no instalado. La disponibilidad actual de proveedores externos se distingue de la corrección de la interfaz y del aislamiento local.
