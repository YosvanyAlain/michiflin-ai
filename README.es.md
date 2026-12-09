# Michiflin AI (español)

**Tu internet por correo.** Michiflin AI es un bot privado de [Delta Chat](https://delta.chat) que busca, lee páginas web, ofrece respuestas opcionales de proveedores de IA, crea imágenes y descarga archivos, y lo entrega todo como mensajes pequeños en el chat. Está pensado para buzones con poca cuota y conexiones lentas y caras.

Este documento es un anexo breve. La documentación completa está en inglés: [README](README.md) y [guía de uso](docs/GUIDE.md).

<p align="center">
  <img src="docs/media/es/home.png" width="200" alt="Inicio de la miniapp">
  <img src="docs/media/es/agent.png" width="200" alt="El agente responde una pregunta">
  <img src="docs/media/es/web-reader.png" width="200" alt="Página web en el lector">
  <img src="docs/media/es/downloads.png" width="200" alt="Descarga enviada en partes">
</p>

<p align="center">
  <a href="docs/COMMUNITY.es.md"><b>Comunidad</b></a> ·
  <a href="docs/AI_PROVIDERS.es.md"><b>Proveedores IA</b></a> ·
  <a href="docs/MIGRATION.es.md"><b>Hosting y migración</b></a> ·
  <a href="docs/GUIDE.md"><b>Guía de uso (EN)</b></a> ·
  <a href="CHANGELOG.md"><b>Cambios (v6.2.0)</b></a> ·
  <a href="README.md"><b>English</b></a>
</p>

## Qué ofrece (`v6.2.0`)

- **Miniapp privada y enfoque 100 % en chats directos.** El bot atiende únicamente chats cifrados 1:1 y su miniapp WebXDC: no responde en grupos públicos (`GROUP_PUBLIC_TOOLS=0`) y sale automáticamente en silencio si lo agregan (`AUTO_LEAVE_GROUPS=1`). Las cuentas multi-relay de Delta Chat 2.62+ que rotan entre varias direcciones mantienen acceso y miniapp intactos mediante su huella OpenPGP verificada. Las miniapps antiguas se bloquean automáticamente al entregarse una versión nueva.
- **Comunidad privada y Feedback (solo alias, cero correos).** Accesible desde su propia tarjeta destacada **Comunidad** en **Inicio**, con iconos vectoriales SVG (sin emojis en la UI), avatares de iniciales y barra de escritura fija en móvil:
  - Barra fija y centrada con 3 salas: **`Anuncios`** (solo lectura por defecto), **`General`** (abierta) y **`Guías`** (solo lectura por defecto).
  - Arquitectura *pull-only*: cero notificaciones si no entras. **Eliminación real** sin dejar avisos de *"Mensaje eliminado"*, temporizador por mensaje (`15m` / `1h` / `24h`), encuestas, reacciones, respuestas, imágenes temporales ≤ 64 KB sin EXIF (purgadas en 4 h y excluidas de backups) y moderación `Admin` / `Mod`.
  - **Feedback por tickets (`#FB-NNN`):** los usuarios envían tickets privados por categoría; el administrador ve una bandeja limpia de tarjetas filtrable por estado y categoría (sin formulario de auto-envío). Ver [guía de Comunidad y Feedback](docs/COMMUNITY.es.md).
- **Biblioteca y lector offline integrado.** Busca en 8 catálogos abiertos (Open Library, Internet Archive, Project Gutenberg, OpenAlex, arXiv, Standard Ebooks, Google Books y Wikisource) priorizando **PDF por defecto** (y EPUB/TXT). Los libros guardados se leen sin conexión dentro de la miniapp: PDF.js con zoom, tonos Claro/Sepia/Noche y búsqueda; EPUB paginado seguro; TXT con tipografía, marcadores, progreso y lectura en voz alta local.
- **Tour inicial, Novedades y WebXDC modular.** Recorrido guiado de primer inicio, centro de Ayuda con buscador y registro de cambios bilingüe. El código frontend está modularizado en `webxdc/` (`core.js`, `app.js`, `i18n/{es,en,index}.js`, `components/`, `views/`, `styles/`).
- **Un agente que no necesita IA.** En el agente sin cuota de modelos, escribe normal o pega un enlace; busca, lee las fuentes y arma la respuesta con citas, además de calculadora, clima, tasas, traducción y resúmenes. Opcionalmente puede usar IA local GGUF (`Qwen 3.5 4B`) en pruebas acotadas.
- **Un agente, dos modos.** En la misma vista puedes elegir sin cuota de modelos o con IA/API; este último permite selección automática o modelo exacto, hasta cuatro pasos y adjuntos compatibles.
- **IA gratuita mediante proveedores remotos (12+ activos).** Reparte las consultas entre Gemini, Groq, Mistral, Z.AI, OpenRouter, Cloudflare, BazaarLink, OrcaRouter, opcionales SambaNova, NVIDIA NIM y Cohere, más las pasarelas sin clave **OVHcloud**, **Kilo** y **BlockRun**, y **LLM7** (requiere token gratuito). GitHub Models (`ghmodels`) fue retirado (`ENABLE_RETIRED_GHMODELS=0`). Ver [detalle de proveedores](docs/AI_PROVIDERS.es.md).
- **Navegación ligera.** Las páginas llegan como texto compacto con enlaces que se tocan. PDF y capturas a pedido. La búsqueda web normal usa el servicio MCP gratuito de You.com sin clave, con un margen local de 90 intentos diarios; el proveedor puede imponer otros límites. La búsqueda avanzada usa la API configurada, que puede tener costo, sin cambio automático a la normal si falla. Noticias, videos y Wikipedia usan sus propias fuentes.
- **Descargas para planes de datos por correo.** Videos, audios y archivos se dividen en partes: 10 MB por defecto para `@nauta.cu` y 20 MB para las demás direcciones; si el proveedor rechaza explícitamente el tamaño antes de entregar cualquier parte, el bot reintenta con partes menores. Los enlaces multimedia usan los extractores de yt-dlp para muchos sitios además de YouTube y enlaces directos; la cobertura varía según la fuente y no se promete descargar contenido privado o con DRM. Las partes de video y audio se reproducen solas; las demás son partes numeradas con huella SHA-256. Se pueden configurar límites verificados más estrictos por buzón. Los archivos `.xdc` llegan como miniapps que se abren en el chat.
- **Uso compartido con invitación privada.** El operador puede activar la entrada automática tras completar la verificación cifrada de SecureJoin, sin aprobar a cada persona. Los invitados son usuarios, no administradores. Las descargas toman turnos por persona y por trabajo, con protecciones de capacidad y disco; los registros antiguos no conceden acceso por sí solos.
- **Kit de archivos y unión de partes.** Organiza copias, selecciona por carpeta y renombra en lote con vista previa y deshacer. El unidor integrado admite partes crudas y segmentos multimedia compatibles; solo verifica lo que tenga huellas disponibles. En el servidor temporal puede unir partes crudas y listar y extraer archivos seleccionados de RAR compatibles. [Límites y privacidad](docs/FILE_KIT.md).
- **Programador.** Describe un programa o una página web; los modelos gratis de código escriben archivos, comprueban automáticamente la sintaxis de Python y, si hay sandbox, JavaScript y C/C++; compilan Java si está disponible `javac`; ejecutan pruebas permitidas en un entorno aislado sin internet ni claves y corrigen errores. Revisa el diff por archivo y deshaz el último cambio del proyecto desde la app. Prueba las páginas dentro de la app y exporta las mini apps de Delta Chat como archivos `.xdc` listos para abrir y con el nombre del proyecto (o el código en ZIP). Si solo le preguntas algo, responde sin programar.
- **Útil sin IA.** Traducción (hasta 4500 caracteres; su proveedor externo puede limitarla), conversión, hora local, clima y pronóstico de Open-Meteo, noticias, tasas informales y calculadora. Las tasas e históricos usan la API autorizada de elTOQUE. Las conversiones y escenarios se identifican como cálculos propios; su autorización por el proveedor no está confirmada y el operador puede desactivarlos. No se usa scraping como respaldo.
- **Privacidad y acceso.** El modo seguro por defecto es solo para el dueño; las invitaciones automáticas requieren activación expresa. Una invitación es una credencial: quien la reciba puede compartirla con otros, así que entrégala solo en privado. El dueño y su administrador de respaldo conservan los controles sensibles. Las notas y espacios se separan por persona; los enlaces en cola, metadatos y algunos archivos temporales pueden conservarse. Los proveedores de IA reciben las consultas; no incluyas contraseñas ni claves privadas. El navegador Live permite intentar un inicio de sesión por sitio y guardar la sesión cifrada por persona si se solicita explícitamente; esto no garantiza que el proveedor acepte el navegador ni el acceso. Las conexiones oficiales antiguas pueden conservarse en copias cifradas aunque ya no tengan tarjetas en la interfaz. Las cookies globales de `yt-dlp` son solo para administración. Consulta el [alcance de acceso web](docs/WEB_ACCESS.md).
- **Administración.** Un panel en vivo muestra CPU, memoria, disco, red, tiempos de respuesta, la cola y la sesión del servidor, ejecuta una prueba de rendimiento acotada y muestra el uso del dueño sin activar ni borrar registros históricos ajenos.

**Identidad nueva:** el procedimiento de corte solo acepta una cuenta distinta cuyo dueño haya verificado por canal independiente. Primero guarda y comprueba una copia cifrada completa de los datos que estén presentes, separa los vínculos antiguos y verifica la nueva cuenta; un sello privado impide volver silenciosamente a una copia de la identidad anterior. El nuevo chat exige contacto verificado, cifrado y huella pública del dueño. Los trabajos anteriores se conservan, pero no se reanudan con identificadores de chat viejos. Los datos locales de una miniapp no migran automáticamente y los archivos que ya no estén en el servidor no aparecen por arte de magia en la copia.

## La miniapp

<p align="center">
  <img src="docs/media/es/clip-tour.gif" width="260" alt="Recorrido por la miniapp">
  <img src="docs/media/es/clip-web.gif" width="260" alt="Buscar y leer una página">
</p>
<p align="center"><sub>Recorrido de una interfaz anterior · datos simulados (<a href="docs/media/es/clip-tour.mp4">MP4</a>) · Buscar y leer (<a href="docs/media/es/clip-web.mp4">MP4</a>). El saludo del vídeo precede a la cuenta regresiva de esta candidata.</sub></p>

| Pestaña | Para qué sirve |
|---|---|
| **Inicio** | Banner de cuenta regresiva, buscador, tarjeta dedicada de **Comunidad**, accesos directos y Ayuda |
| **IA** | Agente unificado en dos modos, estudio de imágenes y tarjetas de modelos por proveedor y categoría |
| **Web** | Resultados del buscador elegido, lector, historial, PDF, captura y descarga |
| **Apps** | YouTube, biblioteca, traductor, tasa, clima, noticias, utilidades, estado y administración autorizada |
| **Descargas** | Cola, enlaces guardados y kit integrado: copias locales, servidor temporal, selección, acciones masivas, comprimidos y unión |
| **Ajustes** | Idioma, apariencia, estilo visual y acento; buscador, modo Nauta, Kill switch y ajustes del bot |

El lector web muestra una versión simplificada y paginada. Las miniaturas pequeñas están desactivadas por defecto y se activan en **Ajustes → Búsqueda y clima → Imágenes en páginas**. La navegación visual Live necesita un cliente compatible con tiempo real. La candidata adapta el paginador a pantallas estrechas; la app ya instalada no cambia por sí sola. Consulta [ajustes, privacidad y límites del lector](docs/navegacion-web.md).

En Live, la vista móvil reúne navegación y escritura; Zoom amplía la imagen. **Opciones de sesión** y **Más controles** agrupan los ajustes. **Guardar sesión** siempre pide confirmación y el modo temporal no carga ni guarda sesiones. Algunos sitios pueden rechazar el navegador controlado; la interfaz ya no ofrece abrir la dirección en el dispositivo. Consulta [privacidad, consentimiento y límites de Live](docs/WEB_ACCESS.md).

<p align="center">
  <img src="docs/media/es/ai.png" width="200" alt="Espacios de IA">
  <img src="docs/media/es/images.png" width="200" alt="Estudio de imágenes">
  <img src="docs/media/es/apps.png" width="200" alt="Apps">
  <img src="docs/media/es/settings.png" width="200" alt="Ajustes">
</p>

En **Ajustes** puedes elegir entre 13 estilos: Michiflin, Material You inspirado, Océano, Nácar, Ónix, Esmeralda, Zafiro, Amatista, Rubí, Cobre, Ártico, Moca y Aurora. Cada uno admite claro, oscuro o sistema y acentos independientes. Material You es una inspiración: no extrae los colores del dispositivo. El primer banner muestra la cuenta regresiva estimada hasta el reinicio del bot; si no hay una respuesta reciente, indica que se desconoce y puedes tocarlo para actualizar. Los banners respetan movimiento reducido; el clima usa la observación guardada de Open-Meteo sin consultas adicionales para animarlo. Para el clima escribe y elige tu ciudad: no se consulta la ubicación del dispositivo y la actualización automática requiere activación expresa.

Solo la campana muestra el contador de avisos no leídos y se mueve en silencio mientras los haya, salvo si el sistema pide movimiento reducido. Ábrela para consultar, ocultar o eliminar avisos sin borrar resultados ni mensajes. Iniciar una solicitud no crea un aviso de respuesta; el progreso de la cola es independiente. Si la espera termina localmente sin respuesta, queda un registro en el centro de notificaciones, sin indicador de respuesta; una respuesta que llegue después de ese límite podría no mostrarse, así que revisa cargos y descargas antes de repetir. Al tocar una sección se puede abrir el resultado no leído más reciente; **Ver respuestas pendientes** o la campana dan acceso a los demás sin borrarlos, incluso cuando comparten chat, solicitudes de imagen o cola. Un resultado fuera del encuadre, dentro de una sección cerrada, cubierto por una hoja o aún en transición permanece pendiente hasta mostrarse. En el chat, una respuesta nueva no desplaza a quien está leyendo mensajes anteriores. Los avisos generales se marcan como vistos cuando sus filas aparecen en el centro de notificaciones. Hasta seis resultados compartidos de búsquedas, utilidades, páginas, transcripciones, fichas musicales, traducciones o consultas de clima se conservan 12 horas (máximo 180 kB cada uno), si caben en el almacenamiento local. Si el almacenamiento falla o una respuesta es demasiado grande, el resultado o error puede quedar solo en memoria durante esa apertura. Si falta o caduca, se informa sin repetir la consulta. También se guardan la última traducción, el último clima y detalles acotados de fallos de imagen o de descargas. Al abrir una respuesta antigua del Programador, se muestra su resumen si sigue disponible; los archivos corresponden al proyecto actual. Los errores de imagen incluyen la descripción solicitada y pueden quitarse en la vista o al limpiar avisos de imágenes o historial en Ajustes. Son avisos dentro de esa miniapp, no notificaciones del sistema; el almacenamiento puede fallar o ser independiente entre instancias.

Si no se puede guardar el seguimiento mínimo, la app avisa y no envía la solicitud. Si solo falta espacio para las copias de reenvío, conserva el seguimiento pero algunas solicitudes no se podrán reenviar desde la app. Si falla el guardado al terminar una respuesta, se evitan duplicados durante esa apertura, pero no se garantiza el estado al cerrar y reabrir: comprueba cargos y descargas antes de repetir.

En **Ajustes → Sincronización** se muestran los últimos tiempos observados durante esa apertura, sin enviar datos adicionales. Son estimaciones desde el envío original hasta que la app procesa una respuesta o error; pueden incluir tiempo con la app cerrada, reenvíos, correo y espera del bot, y el reloj del dispositivo puede influir. No identifican por sí solos el origen de una demora. Las actualizaciones silenciosas de tasas y clima esperan si hay una sincronización o tarea visible pendiente e intentan respetar el intervalo anunciado por el cliente (10 segundos si no lo indica) desde el último envío observado en esa apertura. Las tareas del usuario no se retrasan por esta regla; los tiempos reales siguen dependiendo del transporte y los servicios.

## Descargas y kit de archivos

<p align="center"><img src="docs/media/es/clip-download.gif" width="260" alt="Estados simulados de la cola"></p>
<p align="center"><sub>Cola de ejemplo con datos simulados (<a href="docs/media/es/clip-download.mp4">MP4</a>). El recorrido de unión actual muestra el kit integrado.</sub></p>

En **Descargas → Kit de archivos** trabaja con copias de Android o iOS: importa, organiza, selecciona por carpeta, previsualiza renombrados masivos y deshaz cambios. Los nombres largos pueden recorrerse. Las copias locales pertenecen a esa instancia y el sistema puede recuperarlas; los originales del teléfono no se cambian automáticamente.

El unidor integrado ordena partes numeradas y comprueba huecos conocidos. Si conoces la huella SHA-256 original, puedes comprobarla; sin el total o la huella no se puede saber siempre si falta la última parte. La unión de partes crudas también puede ejecutarse por bloques en el servidor temporal para reconstruir un RAR. La unión/remux de medios compatibles permanece en el dispositivo. ZIP y 7z están disponibles con los límites de la plataforma; el servidor puede listar RAR compatibles, incluso cifrados y multipartes, y extraer únicamente lo seleccionado cuando el motor y los recursos lo permiten. Los archivos sólidos pueden requerir procesar datos anteriores. Consulta [pasos, privacidad y límites](docs/FILE_KIT.md).

El servidor de trabajo **no es almacenamiento permanente ni está incluido en el respaldo del estado**. Exporta y verifica las copias importantes; guardar piezas en Archivos, y no en Fotos, ayuda a conservar sus nombres. Las pruebas automatizadas con Chromium y WebKit no sustituyen una prueba en teléfonos físicos.

## Si la miniapp abre en blanco

Cierra esa vista y escribe `/app` en el mismo chat privado autorizado. Abre **el adjunto nuevo**: volver a abrir uno anterior no actualiza su JavaScript. No borres el chat, limpies los datos ni reinstales como primer intento; puede haber trabajo guardado solo en esa instancia.

La corrección aísla errores de vista, valida la cola en caché y tolera funciones de voz no disponibles. Si continúa, comunica las versiones de Android, Delta Chat y Android System WebView, junto al código visible; nunca compartas invitaciones ni claves. Las pruebas de navegador no certifican todos los teléfonos. [Alcance de las pruebas](docs/ANDROID_STARTUP.md).

Los recorridos usan el renderizador actual, un puente sin conexión con datos simulados y fotogramas sostenidos: no representan velocidad del correo, disponibilidad real de proveedores ni una prueba física. [Cómo regenerarlos](docs/media/README.md).

## Uso del chat

El bot entrega únicamente la miniapp privada, sin texto de bienvenida. Si escribes directamente, explica las opciones sin ejecutar la primera solicitud. Elige `/comandos` para activar chat y consultar las funciones disponibles, o `/app` para la miniapp. Recuerda la elección por chat privado; `/modo` permite cambiar después. No se analiza ni se borra un adjunto antes de elegir, ni se reejecuta el mensaje bloqueado.

La biblioteca, Live y los editores locales requieren la miniapp: no todas sus funciones tienen equivalente por comandos. La biblioteca actual guarda originales para exportarlos y abrirlos en otra aplicación; no incluye lectura interna. El idioma del chat utiliza tu preferencia o el idioma detectado de tu mensaje, no el del propietario. Los controles autenticados de seguridad y las importaciones firmadas del kit mantienen sus verificaciones. Consulta el [comportamiento de las interfaces](docs/silent-onboarding.md) y la [guía de archivos y conservación de la biblioteca](docs/lector-biblioteca-actualizacion.md).

El ajuste **Uso del chat** → *App y comandos* activa el modo clásico, con comandos en español e inglés (`/ayuda`, `/web`, `/buscar`, `/bajar`, `/ia`, `/traducir`, `/clima`, `/tasa`, `/ajustes`…). La lista completa está en la [guía](docs/GUIDE.md#classic-chat-mode).

## Instalación

La configuración y la puesta en marcha se describen en el [README](README.md#configuration). La configuración segura general es `OWNER_ONLY=1` y `INVITE_AUTO_ACCESS=0`. El workflow de este despliegue habilita expresamente `OWNER_ONLY=0` y `INVITE_AUTO_ACCESS=1`; se exige `OWNER_ADDRESS`, se conserva el administrador de respaldo si está configurado y no se reactivan listas antiguas. Las claves de IA son opcionales; los proveedores reciben las consultas y el código, por lo que no debes incluir contraseñas ni claves privadas.

Si se autoriza la recuperación por correo, una dirección permitida puede cambiar de clave sin demostrar la anterior. **Una dirección suplantada podría obtener sus permisos**, aunque el transporte esté cifrado. En el modo de invitación esa recuperación se limita a los administradores; los invitados deben verificar su nueva clave con SecureJoin. Los trabajos del chat antiguo y el almacenamiento de la miniapp anterior se conservan, pero no se trasladan automáticamente.

## Control del acceso

Con las invitaciones automáticas activadas, quien complete la invitación privada y la verificación cifrada recibe acceso ordinario y un solo adjunto miniapp sin texto, sin aprobación individual ni comandos. Al abrirla, su interfaz usa el idioma del sistema salvo una preferencia explícita guardada. El propietario puede cerrar o reabrir el acceso desde **Administración → Control de acceso · OWNER_ONLY**, con confirmación. Las aperturas pueden ser temporales o permanecer hasta el cierre; la política y los vínculos se respaldan de forma cifrada. Si falla el respaldo de un cierre, este sigue activo localmente, pero no se garantiza tras reiniciar hasta corregirlo. `MAINTENANCE_MODE` prevalece. Una entrega ya pasada al core de correo podría completarse.

El administrador puede revocar o bloquear una cuenta sin borrar su historial. Una cuenta bloqueada necesita desbloqueo y una nueva verificación; una revocación simple permite volver a entrar con la invitación. Un cambio de clave de un invitado requiere repetir SecureJoin y una miniapp nueva; los trabajos y datos de la instancia anterior no se trasladan solos. El modo anterior de aprobación individual sigue disponible cuando la admisión por invitación está desactivada. Consulta el [detalle del control de acceso](docs/ACCESS_CONTROL.md).

## Seguridad y pausa

El dueño puede activar **Mantenimiento y aviso** en Administración, personalizar el aviso en español e inglés, elegir una duración de hasta un año o finalizarlo manualmente. Está desactivado por defecto y solo se modifica al guardar explícitamente. Las tareas se detienen de forma cooperativa; las personas autorizadas ven el aviso al interactuar, sin envíos masivos, y la cola puede continuar, sin cambiar permisos ni pausas individuales. Una solicitud, cobro o entrega ya iniciados pueden terminar. Abrir una instancia anterior no envía automáticamente otra. Este despliegue activa `REVOKE_LEGACY_MINIAPPS=1` y `MINIAPP_CURRENT_ONLY=1`: al actualizar el bot, los paquetes anteriores, incluso reenviados, no pueden operar el bot. Puede aparecer un aviso orientativo si una app anterior envía una actualización; su entrega no está garantizada. Pide `/app` de forma explícita en el chat privado cifrado y autorizado y abre el adjunto nuevo. No se borran los mensajes ni los datos locales anteriores; cada instancia tiene su propio almacenamiento y los proyectos no se trasladan automáticamente. Como se compara la huella exacta, futuros cambios a los archivos de la miniapp también requerirán pedir una nueva.

En **Ajustes → Kill switch** o con `/kill_switch sí|no` se bloquean nuevas solicitudes y se interrumpen cooperativamente descargas y empaquetado; los trabajos quedan en cola. Al desactivar, la cola puede continuar, pero hay que repetir las consultas de IA/agente interrumpidas. No se puede retirar una petición ya enviada a un proveedor, una lectura de red puede tardar hasta su timeout y una parte que ya entra en la entrega a Delta Chat puede llegar. Se registra la intención de envío y, ante una entrega incierta, se pausa en vez de reenviar a ciegas. Una copia de seguridad desactualizada o una interrupción del transporte impiden garantizar ausencia absoluta de duplicados: revisa el chat antes de repetir. No se purga el buzón de salida ni el estado histórico automáticamente.

**Mis APIs y modelos** permite a cada persona autorizada registrar y elegir explícitamente un proveedor propio. La clave se cifra antes del envío en clientes compatibles y se guarda cifrada por usuario, usando `WEB_SESSION_KEY` estable. El servidor elegido recibe la clave y las consultas y puede cobrar; descubrir un modelo no demuestra que todas sus capacidades funcionen. La pérdida o rotación de la clave maestra impide leer la bóveda anterior si no se dispone de una copia y la clave originales.

`NAUTA_STRICT=1` fija un máximo de 10 MB por parte sin elevar límites verificados inferiores. `KILL_SWITCH` y `NAUTA_STRICT` son valores iniciales: prevalece el estado guardado. El respaldo cifrado puede contener metadatos, notas y copias pequeñas de adjuntos; trátalo como sensible.

## Hospedaje temporal y copias

El despliegue actual en GitHub Actions es **temporal**: usarlo como servidor permanente puede llevar a restricciones o suspensión. El workflow se detiene si falta el respaldo establecido. Las nuevas copias cifradas se verifican en assets privados, sin acumular commits. La sesión nueva desactiva la rotación de instantáneas; una sesión anterior ya iniciada conserva su política hasta terminar. Esta configuración excluye copias de audio y vídeo dentro de los adjuntos, archivos `.tmp` y la cola temporal `/tmp/michiflin-queue`: no es un archivo completo y el cambio de corredor puede perder bytes y progreso. La copia periódica se intenta cada 30 minutos y puede ser más antigua si falla; al acumularse copias, puede agotarse el espacio y fallar el siguiente guardado. Consulta [mantenimiento y recuperación](docs/BACKUP_MAINTENANCE.md).

## Documentación y paquete de código

El repositorio no almacena PDFs generados para mantener el historial ligero. Toda la documentación viva se mantiene en Markdown en español e inglés:

- [Comunidad y Feedback](docs/COMMUNITY.es.md) ([EN](docs/COMMUNITY.md))
- [Proveedores de IA y cuotas](docs/AI_PROVIDERS.es.md) ([EN](docs/AI_PROVIDERS.md))
- [Guía de hosting y migración](docs/MIGRATION.es.md) ([EN](docs/MIGRATION.md))
- [Mantenimiento y copias](docs/BACKUP_MAINTENANCE.md) · [Control de acceso](docs/ACCESS_CONTROL.md) · [Kit de archivos](docs/FILE_KIT.md)
- [Historial de cambios](CHANGELOG.md)

El ZIP opcional de entrega (`send_owner_documents`) omite `docs/media`, archivos PDF y los dos archivos XZ regenerables para respetar el límite de adjuntos, conservando las fuentes gzip originales completas. Tras comprobar `SHA256SUMS.txt`, ejecuta `python tools/restore_compact_sources.py` antes de construir la miniapp. El script solo publica archivos con las huellas fijadas y nunca sobrescribe otros distintos.

## Colaboraciones, sugerencias y apoyo de hospedaje

Michiflin es un proyecto independiente. Son bienvenidas propuestas, pruebas, informes de accesibilidad, mejoras de documentación, revisión del código y ayuda para encontrar un hospedaje adecuado. Usa los [Issues del repositorio](https://github.com/YosvanyAlain/michiflin-ai/issues) para ideas que no sean sensibles: explica objetivo, plataforma, pasos y resultado esperado, e identifica los ejemplos simulados. **No publiques invitaciones, direcciones de cuentas, tokens, contraseñas, archivos de usuarios, claves privadas ni respaldos de estado.** Para fallos de seguridad utiliza la notificación privada de GitHub si está habilitada o un canal privado ya establecido; no difundas detalles de explotación antes de coordinar.

Una oferta de hospedaje debe detallar sistema operativo, recursos y tráfico, disponibilidad, costes, copias, privacidad, aislamiento y administración. El traslado requiere una copia verificada y un relevo planificado con una sola instancia; no entregues credenciales antes de una revisión de confianza y seguridad. Las colaboraciones y ofertas necesitan el acuerdo expreso del autor y están sujetas a [LICENSE](LICENSE).

No se publica una cuenta, enlace de pago o dirección de criptomonedas oficial. Si deseas hacer una donación, acuerda primero con el autor un método verificado; no envíes dinero a direcciones no comprobadas.

## Licencia

Todos los derechos reservados. El código se publica solo para leerlo y aprender; ejecutarlo para otras personas o redistribuirlo requiere permiso. Consulta [LICENSE](LICENSE).

## Traducción sin cuota de IA

El traductor envía el texto al proveedor externo: el servicio habitual de Google, LibreTranslate si el operador lo configura o Apertium beta como alternativa independiente. No envíes secretos: el proveedor puede conservar los datos y aplicar límites. Apertium es orientativo, marca algunas palabras desconocidas con `*` y no admite todos los pares de idiomas. Si la detección es dudosa, elige el idioma de origen. La app indica el servicio; ninguno garantiza disponibilidad o traducción ilimitada. El operador puede desactivar el respaldo con `APERTIUM_ENABLED=0`.

## Tasas de elTOQUE

La API oficial comparte una consulta aproximadamente cada cinco minutos mientras el bot esté activo (`ELTOQUE_REFRESH_SECONDS`, 120–3600 segundos). El banner abre la misma vista compacta de tasas. La antigüedad y cualquier ausencia de datos se indican sin inventar valores. El histórico de 7, 14 o 30 días usa solo ventanas consultadas; la zona horaria de la API no está documentada.

Los códigos originales se conservan: `ECU` se presenta como EUR porque coincide con el euro publicado en el sitio de elTOQUE, aunque ese alias no está definido en el contrato de la API. BTC y USDT (TRC20) se muestran por dólar representado, no por una moneda completa; TRX se muestra por unidad. Para convertir importes representados en cripto, usa `USD_BTC` o `USD_USDT_TRC20`, no BTC o USDT como monedas completas. La API puede devolver menos códigos que el sitio web.

El conversor y el escenario ilustrativo están activados por petición del operador (`ELTOQUE_DERIVED_CALCULATIONS=1` por defecto), identificados como **cálculos propios de Michiflin**, no como cotizaciones ni pronósticos de elTOQUE. Los datos originales no se modifican. La autorización para esos derivados no se ha confirmado; revisa las [condiciones del proveedor](https://eltoque.com/api-tasas-de-eltoque-terminos-y-condiciones-de-uso) o desactívalos con `ELTOQUE_DERIVED_CALCULATIONS=0`. Los enlaces oficiales pueden copiarse si WebXDC no permite abrirlos.

Los mensajes nuevos autorizados, incluido `/app`, se marcan como leídos con el mecanismo real de Delta Chat después de guardar el punto de control. El acuse depende de la configuración y la entrega; no confirma que el trabajo haya terminado. Los mensajes rechazados y los mensajes antiguos sembrados inicialmente en el cursor no generan acuses deliberados. La [guía de recuperación](docs/RECOVER_OWNER_HISTORY.md) explica la copia independiente del historial del dueño, que no restaura una cuenta o sus claves.

Las imágenes generadas se entregan directamente como adjuntos en el chat de DeltaChat. La miniapp conserva el estado de la solicitud y el aviso de envío, no una galería ni los archivos de las fotos generadas.
