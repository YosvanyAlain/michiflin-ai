"use strict";

/* ==========================================================================
   Version changelog ("Novedades" / Bot + Miniapp history) — modular component
   ========================================================================== */
/* APP_VERSION / APP_MINIAPP_* / shortMiniappVersion live in core.js. */

var APP_CHANGELOG = [
{"scope":"miniapp","version":"6.2.16","miniapp":"v21","date":"2026-12-25","audience":"public","headline":{"es":"Biblioteca corregida y pasada visual completa","en":"Library fixed and full visual pass"},"items":[{"kind":"fixed","audience":"public","es":"Biblioteca: tarjetas verticales legibles en móvil y escritorio, sin recortes.","en":"Library: readable vertical cards on mobile and desktop, no clipping."},{"kind":"improved","audience":"public","es":"Pasada visual completa de todas las vistas en móvil y escritorio, claro y oscuro.","en":"Full visual pass over every view on mobile and desktop, light and dark."}]},
{"scope":"miniapp","version":"6.2.15","miniapp":"v20","date":"2026-12-24","audience":"public","headline":{"es":"Rediseño visual y comunidad profesional","en":"Visual redesign and professional community"},"items":[{"kind":"new","audience":"public","es":"Nuevo acabado visual en toda la miniapp: más aire, jerarquía clara, tarjetas consistentes y color con presencia, en claro y oscuro.","en":"New visual finish across the miniapp: more air, clear hierarchy, consistent cards and richer colour, in light and dark."},{"kind":"new","audience":"public","es":"Comunidad como red social: entras con tu nombre de Delta Chat, presencia, menciones, mensajes fijados y editor de perfil con vista previa.","en":"Community as a social network: join with your Delta Chat name, presence, mentions, pinned messages and a profile editor with live preview."},{"kind":"improved","audience":"public","es":"Ayuda completa desde una sola fuente, banner con el estado real del bot y aviso previo compacto de actualización.","en":"Complete help from a single source, a banner with the bot's real status and a compact update notice."},{"kind":"improved","audience":"public","es":"Libros con más fuentes y vista en cuadrícula; Web con resultados legibles y Live con la página en grande y controles compactos a un lado.","en":"Books with more sources and grid view; Web with readable results and Live with a large page view and compact side controls."},{"kind":"fixed","audience":"public","es":"La campana de notificaciones se limpia al ver la respuesta y al abrir el aviso.","en":"The notification bell clears when you see the reply and when you open the notice."}]},
{"scope":"bot","version":"6.2.14","miniapp":"v19","date":"2026-12-23","audience":"public","headline":{"es":"Auditoría completa y correcciones","en":"Full audit and fixes"},"items":[{"kind":"fixed","audience":"public","es":"Admisión de cuentas nuevas reparada: nadie verificado se queda sin respuesta.","en":"New-account admission fixed: no verified contact is left unanswered."},{"kind":"improved","audience":"public","es":"Privacidad por rol en estado y cuotas, límites claros en la miniapp y errores de libros distinguibles y reintentables.","en":"Role-based privacy for status and quotas, clear miniapp limits and distinguishable, retryable book errors."},{"kind":"improved","audience":"public","es":"Copias de seguridad podadas y estado más ligero y rápido.","en":"Backups pruned; lighter, faster state."}]},
{"scope":"bot","version":"6.2.14","miniapp":"v19","date":"2026-12-03","audience":"public","headline":{"es":"Mantenimiento de ayuda y navegación","en":"Help and navigation maintenance"},"items":[{"kind":"fixed","audience":"public","es":"Ayuda reorganizada con enlaces verificados, explicación actualizada del Grupo de Ayuda y de las herramientas sin conexión.","en":"Reorganized help with verified links and updated explanations of Help Group and offline tools."},{"kind":"improved","audience":"public","es":"Nombres más coherentes, recorrido accesible y controles de presentación ajustados al perfil de cada usuario.","en":"More consistent names, accessible onboarding and presentation controls matched to each user role."},{"kind":"improved","audience":"public","es":"El reinicio administrativo usa el cierre ordenado para terminar tareas y guardar el estado.","en":"Administrative restart uses orderly shutdown to finish work and save state."}]},
{"scope":"bot","version":"6.2.13","miniapp":"v19","date":"2026-12-03","audience":"public","headline":{"es":"Más divisas de la tabla publicada","en":"More published-table currencies"},"items":[{"kind":"improved","audience":"public","es":"USD, EUR, CAD, MXN, Zelle y Clásica en una tarjeta compacta. La tabla informal y los datos de criptomonedas conservan fuentes y fechas separadas, también sin conexión.","en":"USD, EUR, CAD, MXN, Zelle and Clásica in a compact card. The informal table and cryptocurrency data retain separate sources and timestamps, including offline."}]},
{"scope":"bot","version":"6.2.12","miniapp":"v19","date":"2026-12-03","audience":"public","headline":{"es":"Cotizaciones no confirmadas protegidas","en":"Unconfirmed quotes guarded"},"items":[{"kind":"fixed","audience":"public","es":"MLC no se muestra ni se convierte mientras el campo recibido no esté confirmado contra la tabla publicada de elTOQUE. La protección también cubre las copias guardadas sin conexión.","en":"MLC is not displayed or converted while the received field is unconfirmed against elTOQUE’s published table. This also protects offline saved copies."}]},
{"scope":"bot","version":"6.2.11","miniapp":"v19","date":"2026-12-03","audience":"public","headline":{"es":"Clima compartido sin consultas duplicadas","en":"Shared weather without duplicate requests"},"items":[{"kind":"improved","audience":"public","es":"Las consultas de una misma ubicación reutilizan la información reciente y conservan su fecha original. Si el proveedor falla se conserva la copia guardada.","en":"Lookups for the same location reuse recent information with its original timestamp. A saved copy is retained if the provider fails."}]},
{"scope":"bot","version":"6.2.10","miniapp":"v19","date":"2026-12-03","audience":"public","headline":{"es":"Información guardada más consistente","en":"More consistent saved information"},"items":[{"kind":"improved","audience":"public","es":"El clima comparte la última consulta de cada ubicación sin mezclar preferencias personales. Las respuestas antiguas de tasas ya no sustituyen datos más recientes.","en":"Weather shares the latest lookup for each location without mixing personal preferences. Older rate responses no longer replace newer data."}]},
{"scope":"bot","version":"6.2.9","miniapp":"v19","date":"2026-12-03","audience":"public","headline":{"es":"Navegación centrada en el contenido","en":"Content-focused navigation"},"items":[{"kind":"improved","audience":"public","es":"Resultados identificados por su dominio y páginas sin selectores redundantes. Herramientas de página agrupadas en un menú opcional.","en":"Results identified by their domain and pages without redundant mode selectors. Page tools are grouped in an optional menu."}]},
  {
    "scope": "bot",
    "version": "6.2.8",
    "miniapp": "v19",
    "date": "2026-12-03",
    "audience": "public",
    "headline": {
      "es": "Web más sencilla y directa",
      "en": "Simpler, more direct Web navigation"
    },
    "items": [
      {
        "kind": "improved",
        "audience": "public",
        "es": "Pega un enlace para abrirlo directamente en el lector, sin pasos intermedios. Opciones avanzadas de búsqueda recogidas en un panel opcional.",
        "en": "Paste a link to open it directly in the reader, without intermediate steps. Advanced search controls are grouped in an optional panel."
      }
    ]
  },
  {
    "scope": "bot",
    "version": "6.2.7",
    "miniapp": "v19",
    "date": "2026-12-03",
    "audience": "public",
    "headline": {
      "es": "Administración compacta y navegación estable",
      "en": "Compact administration and stable navigation"
    },
    "items": [
      {
        "kind": "improved",
        "audience": "public",
        "es": "Directorios con búsqueda y páginas, tarjetas compactas y secciones organizadas para móvil y escritorio.",
        "en": "Searchable, paginated directories, compact cards and organized mobile and desktop sections."
      },
      {
        "kind": "fixed",
        "audience": "public",
        "es": "Desplazamiento más estable y mejor ajuste de pestañas en pantallas estrechas.",
        "en": "More stable scrolling and better tab sizing on narrow displays."
      }
    ]
  },
  {
    "scope": "bot",
    "version": "6.2.6",
    "miniapp": "v19",
    "date": "2026-12-03",
    "audience": "public",
    "headline": {
      "es": "Más control de descargas desde Administración",
      "en": "More download controls in Administration"
    },
    "items": [
      {
        "kind": "new",
        "audience": "public",
        "es": "Límites de descarga por rol y reserva de disco ajustables desde Administración.",
        "en": "Role-based download limits and disk reserves adjustable in Administration."
      },
      {
        "kind": "improved",
        "audience": "public",
        "es": "Diagnóstico de la conexión y sin cambio silencioso a conexión directa cuando hay un proxy configurado.",
        "en": "Connection diagnostics and no silent direct fallback when a proxy is configured."
      }
    ]
  },
  {
    "scope": "bot",
    "version": "6.2.5",
    "miniapp": "v19",
    "date": "2026-12-03",
    "audience": "public",
    "headline": {
      "es": "Descargas más controladas y biblioteca simplificada",
      "en": "Better bounded downloads and a simpler library"
    },
    "items": [
      {
        "kind": "improved",
        "audience": "public",
        "es": "Las descargas comprueban el tamaño durante la transferencia, incluso cuando la estimación inicial no está disponible.",
        "en": "Downloads check their size during transfer, even when the initial estimate is unavailable."
      },
      {
        "kind": "fixed",
        "audience": "public",
        "es": "Biblioteca sin importación desde el explorador de archivos. Se conservan la búsqueda, el envío de libros al chat y los archivos guardados anteriormente.",
        "en": "Library without file-picker imports. Search, book delivery to chat and previously saved files are preserved."
      }
    ]
  },
  {
    "scope": "bot",
    "version": "6.2.4",
    "miniapp": "v19",
    "date": "2026-12-03",
    "audience": "public",
    "headline": {
      "es": "Miniapp más ligera y conversaciones más cómodas",
      "en": "A lighter miniapp and smoother conversations"
    },
    "items": [
      {
        "kind": "improved",
        "audience": "public",
        "es": "Grupo de Ayuda con nombres completos, paleta de 24 colores y color personalizado con contraste adaptado.",
        "en": "Help Group with full names, a 24-color palette and custom colors with adaptive contrast."
      },
      {
        "kind": "new",
        "audience": "public",
        "es": "Desliza un mensaje de otra persona para responder; toca una cita o el mensaje fijado para volver al original.",
        "en": "Swipe another person’s message to reply; tap a quote or pinned message to return to the original."
      },
      {
        "kind": "improved",
        "audience": "public",
        "es": "Imágenes y libros solicitados se entregan en el chat. Biblioteca de archivos conservada, sin lector de libros ni herramientas de archivos locales.",
        "en": "Requested images and books are delivered in chat. The file library is preserved, without the ebook reader or on-device file toolkit."
      },
      {
        "kind": "fixed",
        "audience": "public",
        "es": "Inicio más estable, mejor ajuste en pantallas pequeñas y sin resaltados táctiles persistentes. Las versiones anteriores avisan para actualizar sin borrar los datos locales.",
        "en": "A steadier home screen, better small-screen layout and no persistent tap highlights. Previous versions prompt an update without deleting local data."
      }
    ]
  },
  {
    "scope": "bot",
    "version": "6.2.3",
    "date": "2026-12-03",
    "audience": "public",
    "headline": {
      "es": "Navegación ligera",
      "en": "Lightweight browsing"
    },
    "items": [
      {
        "kind": "improved",
        "audience": "public",
        "es": "Lectura optimizada y tamaños de envío personalizados.",
        "en": "Optimized reading and personal delivery sizes."
      }
    ],
    "miniapp": "v19"
  },
  {
    "scope": "bot",
    "version": "6.2.2",
    "miniapp": "v18",
    "date": "2026-12-05",
    "headline": {
      "es": "Mejoras de navegación",
      "en": "Navigation improvements"
    },
    "items": [
      {
        "kind": "improved",
        "es": "Noticias prioriza Bing News RSS con enlaces directos abribles (en lugar de redirecciones cifradas de Google News).",
        "en": "News now prioritizes Bing News RSS with direct openable article URLs (instead of encrypted Google News redirects).",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Imágenes del lector ahora en 3 niveles (No / Ligeras / Nítidas), activadas en Ligeras por defecto, con portada og:image y metadatos editoriales (sitio, autor, fecha y minutos de lectura).",
        "en": "Reader images now support 3 levels (Off / Light / Sharp), defaulting to Light, with og:image cover and editorial metadata (site, author, date, reading time).",
        "audience": "public"
      },
      {
        "kind": "fixed",
        "es": "Eliminados comentarios HTML que se filtraban como texto visible en el lector, limpiados bloques de búsqueda/menús CMS y separadas las portadas de noticias en tarjetas individuales.",
        "en": "Stripped HTML comments that leaked as visible prose in the reader, cleaned CMS search/header chrome, and split portal homepages into individual cards.",
        "audience": "public"
      }
    ],
    "audience": "public"
  },
  {
    "scope": "bot",
    "version": "6.2.0",
    "miniapp": "v15",
    "date": "2026-12-04",
    "headline": {
      "es": "Comunidad rediseñada para móvil, iconos SVG y BlockRun gratuito",
      "en": "Mobile-first Community redesign, SVG icons & free BlockRun AI"
    },
    "items": [
      {
        "kind": "improved",
        "es": "Comunidad movida a su propia tarjeta destacada en la pantalla principal con icono de chat SVG (sin emojis).",
        "en": "Community moved to its own dedicated card on the Home screen with a crisp SVG chat icon (no emojis).",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Diseño móvil a pantalla completa: barra de escritura fija siempre visible sin hacer scroll, buscador plegable e interfaz limpia sin textos innecesarios.",
        "en": "Full-height mobile chat layout: sticky composer always visible without scrolling, collapsible search bar and clutter-free interface.",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Todos los iconos de Comunidad y Feedback reemplazados por iconos vectoriales SVG coherentes en claro y oscuro, con avatares de iniciales.",
        "en": "All Community and Feedback UI icons replaced with crisp monochrome SVG vectors matching light and dark themes, with monogram avatars.",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Salas Anuncios y Guías en modo solo lectura por defecto; solo General queda abierta para conversar.",
        "en": "Notices and Guides rooms set to read-only by default; General stays open for chatting.",
        "audience": "public"
      },
      {
        "kind": "fixed",
        "es": "Eliminación real de mensajes: al borrar un mensaje desaparece por completo sin dejar marcas de 'Mensaje eliminado' para otros usuarios.",
        "en": "True hard-delete for messages: deleted messages vanish completely without leaving 'Message deleted' stubs for others.",
        "audience": "public"
      }
    ],
    "audience": "public"
  },
  {
    "scope": "bot",
    "version": "6.1.0",
    "miniapp": "v14",
    "date": "2026-12-02",
    "headline": {
      "es": "Mejoras de la experiencia",
      "en": "Experience improvements"
    },
    "items": [
      {
        "kind": "improved",
        "es": "Bot enfocado 100% en chat privado y miniapp: deja de interactuar en grupos públicos y sale automáticamente en silencio si alguien lo agrega.",
        "en": "Bot focused 100% on direct chats and miniapp: stops replying in public groups and silently leaves automatically if added.",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Miniapp desglosada en módulos mantenibles: i18n/es.js + en.js, components/, views/ y styles/.",
        "en": "Miniapp refactored into maintainable modules: i18n/es.js + en.js, components/, views/ and styles/.",
        "audience": "public"
      }
    ],
    "audience": "public"
  },
  {
    "scope": "bot",
    "version": "6.0.0",
    "miniapp": "v13",
    "date": "2026-12-01",
    "headline": {
      "es": "Lector integrado, Biblioteca PDF, Tour y Novedades",
      "en": "Built-in reader, PDF Library, Tour & What's new"
    },
    "items": [
      {
        "kind": "new",
        "es": "Lector offline de libros dentro de la miniapp para PDF, EPUB y TXT (zoom, tonos Claro/Sepia/Noche, búsqueda, marcadores, progreso guardado y lectura en voz alta local).",
        "en": "Offline in-app book reader for PDF, EPUB and TXT (zoom, Light/Sepia/Night tones, in-book search, bookmarks, saved progress and local read-aloud).",
        "audience": "public"
      },
      {
        "kind": "new",
        "es": "Tour guiado interactivo en el primer inicio (deslizable, solo aparece una vez y se puede repetir desde Ayuda o Ajustes).",
        "en": "Interactive first-launch guided tour (swipeable, shown once automatically and replayable from Help or Settings).",
        "audience": "public"
      },
      {
        "kind": "new",
        "es": "Sección de Novedades por versión en Configuración y aviso automático único al actualizar.",
        "en": "Versioned What's new section in Settings plus a one-time notice after each upgrade.",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Biblioteca prioriza PDF por defecto con selector rápido para EPUB, TXT o Todos; eliminadas las etiquetas de temas regionales.",
        "en": "Library prioritizes PDF by default with a quick picker for EPUB, TXT or All; removed country-specific topic chips.",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Centro de Ayuda rediseñado con buscador instantáneo, accesos directos y ejemplos prácticos.",
        "en": "Redesigned Help center with instant search, quick shortcuts and practical examples.",
        "audience": "public"
      }
    ],
    "audience": "public"
  },
  {
    "scope": "bot",
    "version": "5.5.0",
    "miniapp": "v12",
    "date": "2026-11",
    "headline": {
      "es": "8 catálogos de libros, 15 utilidades y Agente autónomo",
      "en": "8 book catalogues, 15 utilities & Autonomous Agent"
    },
    "items": [
      {
        "kind": "new",
        "es": "OpenAlex y arXiv añadidos a la Biblioteca (8 catálogos abiertos y descargables).",
        "en": "Added OpenAlex and arXiv to Library (8 open downloadable catalogues).",
        "audience": "public"
      },
      {
        "kind": "new",
        "es": "15 Utilidades integradas (12 herramientas 100% sin conexión y sin guardar historial de entradas).",
        "en": "15 integrated Utilities (12 strictly offline, stateless tools).",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Smart Agent multi-paso con clima, Wikipedia, tasas y cálculo en una sola consulta.",
        "en": "Multi-step Smart Agent combining weather, Wikipedia, rates and calculations in a single query.",
        "audience": "public"
      }
    ],
    "audience": "public"
  },
  {
    "scope": "bot",
    "version": "5.4.0",
    "miniapp": "v11",
    "date": "2026-11",
    "headline": {
      "es": "Rediseño visual, Web | Live y panorama de IA",
      "en": "Visual redesign, Web | Live & AI overview"
    },
    "items": [
      {
        "kind": "new",
        "es": "Interfaz renovada con estilos visuales, acentos de color y modo oscuro afinado.",
        "en": "Refreshed interface with visual styles, accent colors and refined dark mode.",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Separación clara entre búsqueda Web y navegador interactivo Live.",
        "en": "Clear separation between Web search and interactive Live browser.",
        "audience": "public"
      }
    ],
    "audience": "public"
  }
];
var MINIAPP_CHANGELOG = [
  {
    "scope": "miniapp",
    "version": "v21",
    "date": "2026-12-25",
    "audience": "public",
    "headline": {
      "es": "Biblioteca corregida y pasada visual completa",
      "en": "Library fixed and full visual pass"
    },
    "items": [
      {
        "kind": "fixed",
        "audience": "public",
        "es": "Biblioteca: tarjetas verticales legibles en móvil y escritorio, sin recortes.",
        "en": "Library: readable vertical cards on mobile and desktop, no clipping."
      },
      {
        "kind": "improved",
        "audience": "public",
        "es": "Pasada visual completa de todas las vistas en móvil y escritorio, claro y oscuro.",
        "en": "Full visual pass over every view on mobile and desktop, light and dark."
      }
    ],
    "bot": "6.2.16"
  },
  {
    "scope": "miniapp",
    "version": "v19",
    "date": "2026-12-03",
    "audience": "public",
    "headline": {
      "es": "Una experiencia más sencilla",
      "en": "A simpler experience"
    },
    "items": [
      {
        "kind": "improved",
        "audience": "public",
        "es": "Inicio limpio, biblioteca visual y comunidad integrada.",
        "en": "Cleaner home, visual library and integrated community."
      }
    ],
    "bot": "6.2.4"
  },
  {
    "scope": "miniapp",
    "version": "v18",
    "tag": "ui-premium-20261205-v18",
    "bot": "6.2.2",
    "date": "2026-12-05",
    "headline": {
      "es": "Mejoras de navegación",
      "en": "Navigation improvements"
    },
    "items": [
      {
        "kind": "new",
        "es": "Controles rápidos en el lector: tamaño de texto A− / A+ guardado localmente y selector directo de fotos (No / Ligeras / Nítidas) sincronizado con Ajustes.",
        "en": "Quick reader controls: persisted A− / A+ font sizing and 1-tap image toggle (Off / Light / Sharp) synced with Settings.",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Diseño editorial tipo revista: cabecera con sitio, fecha, autor, tiempo de lectura, portada redondeada, tarjetas táctiles para portadas de noticias, citas, código y tablas estilizadas.",
        "en": "Magazine-grade editorial styling: site pill, date, author, reading time, rounded hero cover, tactile news cards, quotes, code blocks and styled tables.",
        "audience": "public"
      },
      {
        "kind": "new",
        "es": "Historial de versiones separado para el Bot y para la Miniapp (.xdc) visible en Configuración y Acerca de.",
        "en": "Dedicated version history for both Bot and Miniapp (.xdc) in Settings and About.",
        "audience": "public"
      }
    ],
    "audience": "public"
  },
  {
    "scope": "miniapp",
    "version": "v17",
    "tag": "ui-premium-20261205-v17",
    "bot": "6.2.1",
    "date": "2026-12-05",
    "headline": {
      "es": "Selector «Leer página / Abrir en Live» al pegar enlaces",
      "en": "«Read page / Open in Live» picker when pasting URLs"
    },
    "items": [
      {
        "kind": "new",
        "es": "Al pegar una URL en Web o Inicio se abre una hoja para elegir entre Leer página (rápido, admite http:// y https://) o Abrir en Live (navegador interactivo HTTPS).",
        "en": "Pasting a URL in Web or Home now opens a sheet to pick Read page (fast, supports http:// and https://) or Open in Live (HTTPS interactive browser).",
        "audience": "public"
      },
      {
        "kind": "improved",
        "es": "Botón «Abrir en Live» añadido en la barra del lector y en la pantalla de error de lectura.",
        "en": "Added «Open in Live» shortcut in the reader toolbar and error card.",
        "audience": "public"
      },
      {
        "kind": "fixed",
        "es": "Validación segura de esquemas en la barra de búsqueda (rechaza ftp://, javascript:, data:, file:// y credenciales en URL).",
        "en": "Hardened URL scheme checks in search bar (rejects ftp://, javascript:, data:, file:// and embedded credentials).",
        "audience": "public"
      }
    ],
    "audience": "public"
  },
  {
    "scope": "miniapp",
    "version": "v16",
    "tag": "ui-premium-20261205-v16",
    "bot": "6.2.1",
    "date": "2026-12-05",
    "headline": {
      "es": "Panel de analíticas 1d/7d/30d y barra de capacidad",
      "en": "1d/7d/30d analytics dashboard & capacity bars"
    },
    "items": [
      {
        "kind": "improved",
        "es": "Ajustes responsivos móviles desde 280 px de ancho.",
        "en": "Responsive mobile layout verified down to 280 px width.",
        "audience": "public"
      }
    ],
    "audience": "public"
  },
  {
    "scope": "miniapp",
    "version": "v15",
    "tag": "ui-premium-20261204-v15",
    "bot": "6.2.0",
    "date": "2026-12-04",
    "headline": {
      "es": "Comunidad móvil a pantalla completa e iconos SVG",
      "en": "Full-screen mobile Community & SVG icons"
    },
    "items": [
      {
        "kind": "improved",
        "es": "Composer fijo inferior en Comunidad, avatares de iniciales e iconos SVG monocromos.",
        "en": "Sticky bottom composer in Community, monogram avatars and monochrome SVG icons.",
        "audience": "public"
      }
    ],
    "audience": "public"
  },
  {
    "scope": "miniapp",
    "version": "v14",
    "tag": "ui-premium-20261202-v14",
    "bot": "6.1.0",
    "date": "2026-12-02",
    "headline": {
      "es": "Mejoras de la experiencia",
      "en": "Experience improvements"
    },
    "items": [
      {
        "kind": "new",
        "es": "Vistas iniciales de Comunidad (#anuncios, #general, #ayuda) y Feedback.",
        "en": "Initial Community (#announcements, #general, #help) and Feedback views.",
        "audience": "public"
      }
    ],
    "audience": "public"
  },
  {
    "scope": "miniapp",
    "version": "v13",
    "tag": "ui-premium-20261201-v13",
    "bot": "6.0.0",
    "date": "2026-12-01",
    "headline": {
      "es": "Lector offline PDF/EPUB/TXT, Tour guiado y Novedades",
      "en": "Offline PDF/EPUB/TXT reader, guided Tour & What's new"
    },
    "items": [
      {
        "kind": "new",
        "es": "Lector de libros con temas Claro/Sepia/Noche, búsqueda y marcadores.",
        "en": "Book reader with Light/Sepia/Night themes, search and bookmarks.",
        "audience": "public"
      },
      {
        "kind": "new",
        "es": "Splash optimizado para Android WebView y centro de Ayuda renovado.",
        "en": "Optimized splash for Android WebView and refreshed Help center.",
        "audience": "public"
      }
    ],
    "audience": "public"
  }
];

// Standing release policy: storage integration work is never public release copy,
// irrespective of maintenance status. Tag internal changes before adding them.
function publicChangelogReleases(releases) {
  const unavailable = value => !cache.admin && /\bLive\b/i.test(JSON.stringify(value));
  const internalStorage = value => /\b(?:s3|todus)\b/i.test(JSON.stringify(value));
  return releases.filter(rel => rel.audience === "public" && !internalStorage(rel.headline) && !internalStorage(rel.topics || []) && !unavailable(rel.headline))
    .map(rel => ({...rel, items: (rel.items || []).filter(item => item.audience === "public" && !internalStorage(item) && !unavailable(item))})).filter(rel => rel.items.length > 0);
}
function renderChangelogNodes(releases) {
  const es = lang() !== "en";
  const badgeText = {
    new: es ? "Nuevo" : "New",
    improved: es ? "Mejorado" : "Improved",
    fixed: es ? "Corregido" : "Fixed",
  };
  return publicChangelogReleases(releases).map((rel, idx) => {
    const isMiniapp = rel.scope === "miniapp";
    const mainChip = isMiniapp ? `App ${rel.version}` : `Bot v${rel.version}`;
    const companionChip = isMiniapp
      ? (rel.bot ? `Bot v${rel.bot}` : "")
      : (rel.miniapp ? `App ${rel.miniapp}` : "");
    const isCurrent = isMiniapp ? rel.version === APP_MINIAPP_VERSION : rel.version === APP_VERSION;
    return h("article", { class: "card cl-release" + (isCurrent ? " is-latest" : "") },
      h("div", { class: "cl-head" },
        h("span", { class: "chip" + (isCurrent ? " ok" : " subtle") }, mainChip),
        companionChip ? h("span", { class: "chip subtle" }, companionChip) : null,
        isCurrent && idx === 0 ? h("span", { class: "cl-current" }, es ? "Actual" : "Current") : null,
        h("small", { class: "muted" }, rel.date)),
      rel.tag ? h("small", { class: "muted cl-tag" }, rel.tag) : null,
      h("h3", { class: "cl-title" }, es ? rel.headline.es : rel.headline.en),
      h("details", { class: "cl-details" }, h("summary", {}, es ? "Ver cambios" : "View changes"),
      h("ul", { class: "cl-list" }, rel.items.filter(item => item.audience === "public").map(item => h("li", {},
        h("span", { class: "cl-badge", "data-kind": item.kind }, badgeText[item.kind] || item.kind),
        h("span", {}, es ? item.es : item.en))))));
  });
}

function openWhatsNewSheet(markSeen = true) {
  const es = lang() !== "en";
  const latest = APP_CHANGELOG[0];
  const latestApp = MINIAPP_CHANGELOG[0];
  const dismiss = () => { if (markSeen) store.set("changelog.seen", `${APP_VERSION}:${APP_MINIAPP_VERSION}`); closeSheet(); };
  const body = h("div", { class: "whatsnew-sheet" },
    ...renderChangelogNodes([latest, latestApp]),
    h("div", { class: "row end wrap" },
      h("button", { class: "btn ghost", onclick: () => { dismiss(); go("changelog"); } }, es ? "Ver historial completo" : "Full history"),
      h("button", { class: "btn primary", onclick: dismiss }, es ? "Entendido" : "Got it")));
  openSheet(es ? `Novedades · v${latest.version} (${APP_MINIAPP_VERSION})` : `What's new · v${latest.version} (${APP_MINIAPP_VERSION})`, body,
    () => { if (markSeen) store.set("changelog.seen", `${APP_VERSION}:${APP_MINIAPP_VERSION}`); });
}

function registerChangelogView() {
  if (typeof VIEWS === "undefined") return;
  VIEWS.changelog = {
    tab: "home",
    title: () => lang() === "en" ? "Version history" : "Historial de versiones",
    render(main, params = {}) {
      const es = lang() !== "en";
      const activeVer = (typeof cache !== "undefined" && cache.version) || APP_VERSION;
      const activeRelease = (typeof cache !== "undefined" && cache.release) || APP_MINIAPP_RELEASE;
      const activeAppShort = shortMiniappVersion(activeRelease);
      const activeBuild = (typeof cache !== "undefined" && cache.build) || "";
      store.set("changelog.seen", `${APP_VERSION}:${APP_MINIAPP_VERSION}`);

      let filter = ["all", "bot", "miniapp"].includes(params.tab) ? params.tab : "all";
      const listBox = h("div", { class: "stack" });
      const drawList = () => {
        if (filter === "bot") {
          fill(listBox, ...renderChangelogNodes(APP_CHANGELOG));
        } else if (filter === "miniapp") {
          fill(listBox, ...renderChangelogNodes(MINIAPP_CHANGELOG));
        } else {
          fill(listBox,
            h("h3", { class: "cl-section-label" }, es ? "Miniapp (.xdc)" : "Miniapp (.xdc)"),
            ...renderChangelogNodes(MINIAPP_CHANGELOG),
            h("h3", { class: "cl-section-label" }, es ? "Bot (servidor)" : "Bot (server)"),
            ...renderChangelogNodes(APP_CHANGELOG));
        }
      };
      const switcher = segmented(filter, [
        ["all", es ? "Todo" : "All", "apps"],
        ["miniapp", es ? `Miniapp (${activeAppShort})` : `Miniapp (${activeAppShort})`, "web"],
        ["bot", `Bot (v${activeVer})`, "tools"],
      ], (val) => { filter = val; drawList(); });

      add(main,
        h("div", { class: "card cl-hero" },
          h("div", { class: "row" },
            h("span", { class: "space-icon", "data-tone": "info" }, icon("info")),
            h("div", { class: "grow" },
              h("b", {}, "Michiflin AI"),
              h("p", { class: "muted small" }, es
                ? "Historial de versiones del bot (servidor) y de la miniapp (.xdc)."
                : "Version history for both the bot (server) and the miniapp (.xdc)."))),
          h("div", { class: "cl-versions-strip" },
            h("div", { class: "cl-ver-pill" },
              h("small", { class: "muted" }, es ? "Bot" : "Bot"),
              h("b", {}, `v${activeVer}`)),
            h("div", { class: "cl-ver-pill" },
              h("small", { class: "muted" }, "Miniapp"),
              h("b", {}, activeAppShort)),
            null),
          h("div", { class: "row wrap" },
            h("small", { class: "muted grow cl-tag" }, [activeRelease, activeBuild].filter(Boolean).join(" · ")),
            h("button", { class: "btn ghost small", onclick: () => openOnboarding(true) }, icon("apps"), " ", es ? "Repetir tour" : "Replay tour"))),
        switcher,
        listBox);
      drawList();
    },
  };
}
