"""Single source of truth for Michiflin help: chat pages, miniapp help and
the local model's bounded knowledge about Michiflin itself.

Every chat command, bridge operation and miniapp view must be documented by
exactly one entry below (``commands`` / ``ops`` / ``views``); the test suite
fails when a new command, op or view ships without help, when the generated
``webxdc/views/help-catalog.js`` drifts from this file, or when a localized
body mentions a command in the wrong language.

Bodies may use ``{cmd:key}`` placeholders, rendered with the reader's
localized command name, and ``{version}`` for the bot version.  Entries carry
a role: ``user`` (everyone admitted), ``admin`` (administrators) and
``owner`` (the designated owner plus configured backup/extra administrators).
Surfaces never show an entry above the reader's role, so admin-only features
(for example the Live browser) stay invisible to ordinary members.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field

from . import __version__, names

ROLE_RANK = {"user": 0, "admin": 1, "owner": 2}


@dataclass(frozen=True)
class Section:
    id: str
    icon: str          # miniapp icon name (no emoji in the client package)
    emoji: str         # chat heading glyph
    title_es: str
    title_en: str
    role: str = "user"


@dataclass(frozen=True)
class Entry:
    id: str
    section: str
    title_es: str
    title_en: str
    body_es: str
    body_en: str
    commands: tuple[str, ...] = ()
    ops: tuple[str, ...] = ()
    views: tuple[str, ...] = ()
    route: str = ""                       # miniapp view an "Open" button goes to
    role: str = "user"
    keywords: str = ""                    # extra search terms, both languages
    use: dict[str, tuple[str, str]] = field(default_factory=dict)  # command -> (es, en) usage suffix


SECTIONS: tuple[Section, ...] = (
    Section("start", "bolt", "🚀", "Empezar y acceso", "Getting started and access"),
    Section("web", "web", "🌐", "Búsqueda y lectura web", "Web search and reading"),
    Section("agent", "ai", "🤖", "Agente, modelo local e IA", "Agent, local model and AI"),
    Section("media", "image", "🎨", "Imágenes, video y música", "Images, video and music"),
    Section("downloads", "downloads", "⬇️", "Descargas y cola", "Downloads and queue"),
    Section("library", "book", "📚", "Biblioteca y Kit de archivos", "Library and File Kit"),
    Section("coder", "file", "💻", "Programador", "Coder"),
    Section("community", "chatDots", "💬", "Comunidad y Feedback", "Community and Feedback"),
    Section("utilities", "apps", "🧮", "Utilidades", "Utilities"),
    Section("settings", "settings", "⚙️", "Ajustes, estado y cuotas", "Settings, status and quotas"),
    Section("privacy", "shield", "🔒", "Privacidad y seguridad", "Privacy and safety"),
    Section("miniapp", "apps", "📱", "Vistas de la miniapp", "Miniapp views"),
    Section("problems", "alert", "🛠️", "Problemas frecuentes", "Troubleshooting"),
    Section("admin", "shield", "🛡️", "Administración", "Administration", role="admin"),
)


def _e(*args, **kwargs) -> Entry:
    if "kw" in kwargs:
        kwargs["keywords"] = kwargs.pop("kw")
    return Entry(*args, **kwargs)


ENTRIES: tuple[Entry, ...] = (
    # ---------------------------------------------------------------- start
    _e("access", "start", "Acceso por invitación privada", "Private-invitation access",
       "Michiflin es privado: se entra con el enlace de invitación SecureJoin del administrador y completando la verificación en Delta Chat. Sin admisión el bot no responde ni entrega la miniapp. Si cambias de dirección conservando la misma identidad verificada puedes conservar el acceso; una identidad nueva debe completar la admisión otra vez.",
       "Michiflin is private: you join through the administrator's SecureJoin invitation link and complete verification in Delta Chat. Without admission the bot neither replies nor delivers the miniapp. Changing address while keeping the same verified identity can keep your access; a new identity must complete admission again.",
       kw="acceso invitación securejoin admisión entrar unirse access invitation admission join signup"),
    _e("private-chat", "start", "Solo chat privado 1:1", "Private 1:1 chat only",
       "El bot funciona en tu chat privado con él y en la miniapp. Si alguien lo añade a un grupo público no responde y sale automáticamente; la conversación compartida de los miembros es el Grupo de Ayuda dentro de la miniapp.",
       "The bot works in your private chat with it and in the miniapp. If someone adds it to a public group it stays silent and leaves automatically; the shared member conversation is the Help Group inside the miniapp.",
       kw="grupo público privado 1:1 group public private chat"),
    _e("how-it-works", "start", "Cómo funciona", "How it works",
       "Escríbeme normal o envía un enlace y yo decido qué hacer: buscar, leer, descargar o responder. La miniapp y el bot hablan por este chat (correo), así que cada acción es un mensaje pequeño y puede tardar según la red; los archivos grandes llegan en partes. Los recibos de lectura dependen de Delta Chat y la red: leer no significa que una tarea haya terminado.",
       "Write normally or send a link and I decide what to do: search, read, download or answer. The miniapp and the bot talk through this chat (email), so each action is a small message and may take a while depending on the network; large files arrive in parts. Read receipts depend on Delta Chat and the network: reading does not mean a task is finished.",
       views=("home",), route="home",
       kw="cómo funciona empezar inicio correo lento demora how it works start email slow"),
    _e("app-mode", "start", "Miniapp o comandos de chat", "Miniapp or chat commands",
       "{cmd:app} abre o actualiza la miniapp con todo a mano. {cmd:chat_commands} deja el chat en modo comandos y muestra esta ayuda; {cmd:mode} permite cambiar entre app y comandos. Un comando solo, sin datos (por ejemplo {cmd:capture}), espera el dato en tu siguiente mensaje; tocar un /comando lo copia en la caja de texto.",
       "{cmd:app} opens or updates the miniapp with everything at hand. {cmd:chat_commands} keeps the chat in command mode and shows this help; {cmd:mode} switches between app and commands. A bare command with no data (for example {cmd:capture}) waits for the value in your next message; tapping a /command fills the input box.",
       commands=("app", "chat_commands", "mode"),
       kw="miniapp app comandos modo abrir actualizar command mode open"),
    _e("help-nav", "start", "Ayuda y paginación", "Help and paging",
       "{cmd:help} muestra esta ayuda por secciones ({cmd:help}_N salta a una sección). {cmd:next} y {cmd:back} pasan de página en la ayuda y en cualquier lista de resultados.",
       "{cmd:help} shows this help by section ({cmd:help}_N jumps to a section). {cmd:next} and {cmd:back} turn pages in help and in any result list.",
       commands=("help", "next", "back"), views=("help",),
       use={"help": (" [N]", " [N]")},
       kw="ayuda help siguiente anterior página paginación next back page"),
    _e("sync-update", "start", "Sincronización y actualización de la app", "App sync and updates",
       "Al abrir, la miniapp se sincroniza con el bot (versión, modelos, ajustes, cola y cuotas). Cuando hay una versión nueva puede avisarte sin cambiarla por ti: tú decides cuándo pedir la app nueva en Ajustes → Sincronización o con {cmd:app} en el chat, y tus datos se conservan. Pedir una app nueva no borra las instancias anteriores hasta que la administración retira una versión.",
       "On open, the miniapp syncs with the bot (version, models, settings, queue and quotas). When a new version exists it may notify you without switching for you: you decide when to request the new app under Settings → Sync or with {cmd:app} in chat, and your data is kept. Requesting a new app does not delete previous instances until administration retires a version.",
       ops=("hello", "reinstall"), views=("changelog",), route="changelog",
       kw="sincronizar actualizar versión nueva novedades update sync version whats new changelog"),
    _e("guidance", "start", "Guía y avisos de la interfaz", "Interface guidance and notices",
       "La guía rápida se puede repetir desde Ayuda y los avisos de la interfaz se pueden descartar; esa preferencia se guarda en el bot para tu cuenta. Las Novedades explican qué cambió en cada versión.",
       "The quick tour can be replayed from Help and interface notices can be dismissed; that preference is stored on the bot for your account. What's new explains what changed in each version.",
       ops=("guidance",),
       kw="guía tour avisos descartar novedades guidance tour dismiss notices"),
    # ------------------------------------------------------------------ web
    _e("search", "web", "Buscar en la web", "Search the web",
       "{cmd:search} texto busca en la web y muestra resultados de 5 en 5; toca un resultado para leerlo. En la miniapp, Web busca también en noticias y Wikipedia según el motor elegido. {cmd:more} trae más resultados o amplía una respuesta.",
       "{cmd:search} text searches the web and shows results 5 at a time; tap a result to read it. In the miniapp, Web also searches news and Wikipedia depending on the chosen engine. {cmd:more} brings more results or expands an answer.",
       commands=("search", "more"), ops=("search",), views=("web", "results"), route="web",
       use={"search": (" texto", " text")},
       kw="buscar búsqueda web resultados google duckduckgo wikipedia search results"),
    _e("read", "web", "Leer una página (vista ligera)", "Read a page (light view)",
       "Enviar un enlace lo abre en vista ligera: texto limpio y pocos datos. {cmd:web} URL hace lo mismo a petición, y desde el lector puedes seguir enlaces, pedir más partes de una página larga o pasar a PDF y captura. Algunos sitios bloquean el acceso del bot o piden verificación; en ese caso se detiene sin eludirlo.",
       "Sending a link opens it in the light reader: clean text and little data. {cmd:web} URL does the same on request, and from the reader you can follow links, request more parts of a long page, or switch to PDF and screenshot. Some sites block the bot or ask for verification; then it stops without bypassing it.",
       commands=("web",), ops=("read", "action", "command"), views=("reader",), route="web",
       use={"web": (" URL", " URL")},
       kw="leer página enlace url lector vista ligera read page link reader"),
    _e("pdf", "web", "PDF de una página", "Page as PDF",
       "{cmd:pdf} URL genera un PDF imprimible de la página, con enlaces e imágenes según tus ajustes del lector.",
       "{cmd:pdf} URL builds a printable PDF of the page, with links and images per your reader settings.",
       commands=("pdf",), use={"pdf": (" URL", " URL")},
       kw="pdf imprimir guardar página print save page"),
    _e("capture", "web", "Captura de pantalla", "Screenshot",
       "{cmd:capture} URL envía una captura nítida de la página completa. En Ajustes puedes elegir dispositivo (móvil o PC) y nitidez; más nitidez pesa más datos.",
       "{cmd:capture} URL sends a sharp full-page screenshot. Settings let you choose device (mobile or desktop) and sharpness; sharper means more data.",
       commands=("capture",), use={"capture": (" URL", " URL")},
       kw="captura pantalla foto página screenshot capture"),
    _e("summary", "web", "Resumen con IA de resultados", "AI summary of results",
       "Tras una búsqueda, {cmd:summary} pide una respuesta con IA usando los resultados. También puedes enviar un enlace con «resume» o «traduce» para resumir o traducir esa página.",
       "After a search, {cmd:summary} asks for an AI answer built from the results. You can also send a link with “summarize” or “translate” to summarize or translate that page.",
       commands=("summary",),
       kw="resumen resumir síntesis summary summarize"),
    _e("live", "web", "Navegador Live (administración)", "Live browser (administration)",
       "Live abre un navegador interactivo con capturas y toques reales para páginas que exigen botones o navegación compleja; Web basta para buscar y leer. Live está reservado a administradores: los miembros no lo ven ni pueden abrir sesiones. Las sesiones de sitios guardadas están cifradas y se pueden desconectar desde la app; nunca se muestran sus contenidos.",
       "Live opens an interactive browser with real screenshots and taps for pages that need buttons or complex navigation; Web is enough for search and reading. Live is reserved for administrators: members neither see it nor can open sessions. Saved site sessions are encrypted and can be disconnected from the app; their contents are never shown.",
       ops=("browser_session",), views=("live_web",), route="live_web", role="admin",
       kw="live navegador interactivo sesión sitio browser session"),
    # ---------------------------------------------------------------- agent
    _e("agent", "agent", "Agente: herramientas e IA local", "Agent: tools and local AI",
       "El Agente responde sin gastar cuota de proveedores de IA: usa herramientas gratuitas (búsqueda, clima, tasas, cálculo, traducción) y, si está activado en el servidor, el modelo local. Puede buscar fuentes públicas —la consulta va al buscador— y citarlas; para redactar con modelos externos cambia a Automático o a un modelo concreto, y para proyectos usa el Programador.",
       "The Agent answers without spending AI-provider quota: it uses free tools (search, weather, rates, calculation, translation) and, when enabled on the server, the local model. It can search public sources —the query goes to the search engine— and cite them; to write with external models switch to Automatic or a specific model, and for projects use Coder.",
       ops=("ask",), views=("ai", "chat"), route="ai",
       kw="agente agent herramientas sin cuota local tools no quota"),
    _e("local-model", "agent", "Modelo local y «solo local»", "Local model and “local only”",
       "El modelo local corre en el propio servidor del bot, sin proveedor externo ni cuota de IA; su conocimiento de Michiflin viene de esta misma ayuda (versión {version}) y si algo no está documentado debe decir que no lo sabe y remitirte a {cmd:help}. Escribe «solo local» (o “local only”) para que un turno no salga a Internet ni a APIs: si el modelo local no está disponible, falla cerrado en vez de cambiar a una API externa. Puede equivocarse y no ejecuta acciones privadas ni inicia sesión en cuentas.",
       "The local model runs on the bot's own server, with no external provider or AI quota; its knowledge of Michiflin comes from this same help (version {version}), and anything undocumented it must say it does not know and point you to {cmd:help}. Write “local only” (or «solo local») so a turn never leaves to the Internet or APIs: if the local model is unavailable it fails closed instead of switching to an external API. It can be wrong and it performs no private actions and never logs into accounts.",
       kw="modelo local solo local privacidad offline gguf local model local only"),
    _e("ai-ask", "agent", "Preguntar a la IA", "Ask the AI",
       "Escribe normal y el bot decide, o fuerza una respuesta con IA con {cmd:ai} texto. En la miniapp eliges espacio: Agente (local/herramientas), Agente inteligente (modelo externo con herramientas), Automático (mejor modelo gratuito disponible) o un modelo concreto. Enlace más pregunta resume o analiza esa página.",
       "Write normally and the bot decides, or force an AI answer with {cmd:ai} text. In the miniapp you choose a space: Agent (local/tools), Smart agent (external model with tools), Automatic (best available free model) or a specific model. A link plus a question summarizes or analyzes that page.",
       commands=("ai",), use={"ai": (" texto", " text")},
       kw="ia preguntar chat gpt inteligente automático ai ask smart automatic"),
    _e("attachments-ai", "agent", "Voz, fotos y documentos", "Voice, photos and documents",
       "Envía una nota de voz, foto o documento, con o sin pregunta, y lo transcribo o analizo. En la miniapp puedes adjuntar un archivo a los espacios con IA externa; el Agente local no acepta adjuntos. No incluyas datos sensibles: lo que va a un proveedor externo sale del servidor.",
       "Send a voice note, photo or document, with or without a question, and I transcribe or analyze it. In the miniapp you can attach a file to external-AI spaces; the local Agent takes no attachments. Keep sensitive data out: whatever goes to an external provider leaves the server.",
       kw="voz audio foto imagen documento adjunto transcribir voice photo document attachment transcribe"),
    _e("forget", "agent", "Empezar conversación nueva", "Start a new conversation",
       "{cmd:forget} borra el contexto de la conversación con la IA y empieza de cero. No borra notas, enlaces guardados ni descargas.",
       "{cmd:forget} clears the AI conversation context and starts fresh. It does not delete notes, saved links or downloads.",
       commands=("forget",),
       kw="olvidar reiniciar conversación nuevo forget reset new conversation"),
    _e("models", "agent", "Modelos, rotación y saldo", "Models, rotation and balance",
       "{cmd:model} muestra los modelos disponibles y tu uso de IA de hoy; {cmd:model}_auto vuelve a la rotación automática equilibrada y {cmd:model}_NOMBRE fija una preferencia con respaldo automático si falla. Los usuarios ven solo su propio uso; el detalle de proveedores, saldos y pausas es de administración.",
       "{cmd:model} shows available models and your AI use today; {cmd:model}_auto returns to balanced automatic rotation and {cmd:model}_NAME pins a preference with automatic fallback if it fails. Members see only their own use; provider detail, balances and cooldowns are administration-only.",
       commands=("model",), ops=("models",),
       kw="modelos modelo rotación proveedor cuota saldo models rotation provider"),
    _e("personal-ai", "agent", "APIs personales y aportaciones", "Personal APIs and donations",
       "En IA → APIs personales puedes guardar tus propias claves de proveedor en una bóveda cifrada ligada a tu chat individual cifrado; nunca se devuelve una clave a la app. Aportar una API al bot es opcional, exige consentimiento expreso y un límite diario, y puedes retirar la aportación cuando quieras. Las APIs personales pueden generar cargos en tu cuenta del proveedor.",
       "Under AI → Personal APIs you can store your own provider keys in an encrypted vault tied to your encrypted one-to-one chat; a key is never returned to the app. Donating an API to the bot is optional, needs explicit consent and a daily limit, and you can withdraw the donation at any time. Personal APIs may charge your provider account.",
       ops=("personal_ai",), views=("personal_ai",), route="personal_ai",
       kw="api personal clave bóveda aportar donar personal key vault donate"),
    _e("accounts", "agent", "Cuentas conectadas (YouTube, Facebook, TikTok)", "Connected accounts (YouTube, Facebook, TikTok)",
       "Desde la miniapp puedes conectar tus cuentas oficiales en modo de solo lectura (por ejemplo suscripciones y canales de YouTube) con autorización por dispositivo; los tokens no entran en la app y puedes desconectar cuando quieras. Solo funciona en tu instancia privada verificada.",
       "From the miniapp you can connect your official accounts read-only (for example YouTube subscriptions and channels) with device authorization; tokens never enter the app and you can disconnect at any time. It only works in your verified private instance.",
       ops=("youtube_account", "facebook_account", "tiktok_account"),
       kw="cuenta youtube facebook tiktok conectar suscripciones account connect subscriptions"),
    # ---------------------------------------------------------------- media
    _e("image", "media", "Generar imágenes", "Generate images",
       "{cmd:image} texto genera una imagen con la fuente seleccionada; en la miniapp, Imágenes permite elegir fuente y tamaño (512, 768 o 1024) según disponibilidad y cuota diaria de imágenes. Describe sujeto, estilo y composición para mejores resultados.",
       "{cmd:image} text generates an image with the selected source; in the miniapp, Images lets you pick source and size (512, 768 or 1024) subject to availability and the daily image quota. Describe subject, style and composition for better results.",
       commands=("image",), ops=("image",), views=("images",), route="images",
       use={"image": (" texto", " text")},
       kw="imagen dibujar dibujo generar genero foto arte image draw generate picture"),
    _e("videos", "media", "Buscar videos de YouTube", "Search YouTube videos",
       "{cmd:videos} texto busca videos de YouTube; desde un resultado puedes pedir video o audio en la calidad que elijas. Buscar no garantiza que la descarga esté disponible: el servicio puede pedir verificación o rechazar un archivo.",
       "{cmd:videos} text searches YouTube videos; from a result you can request video or audio at your chosen quality. Search does not guarantee download availability: the service may require verification or reject a file.",
       commands=("videos",), ops=("youtube_search", "youtube_thumbs"), views=("youtube",), route="youtube",
       use={"videos": (" texto", " text")},
       kw="videos youtube buscar video search"),
    _e("music", "media", "Música", "Music",
       "En Apps → Música buscas canciones y pides el archivo de audio; llega al chat y su estado se sigue en Descargas. Como en video, la disponibilidad depende del servicio de origen.",
       "Under Apps → Music you search songs and request the audio file; it arrives in chat and its status is tracked in Downloads. As with video, availability depends on the source service.",
       ops=("music_search", "music_item"), views=("music", "music_item"), route="music",
       kw="música canciones audio music songs"),
    _e("transcript", "media", "Subtítulos como texto", "Subtitles as text",
       "{cmd:transcript} URL extrae los subtítulos de un video como texto de pocos KB, ideal con pocos datos. Si el video no tiene subtítulos, se avisa sin descargar el video.",
       "{cmd:transcript} URL extracts a video's subtitles as a few-KB text, ideal on low data. If the video has no subtitles, you are told without downloading the video.",
       commands=("transcript",), views=("transcript",),
       use={"transcript": (" URL", " URL")},
       kw="subtítulos transcripción texto video subtitles transcript"),
    # ------------------------------------------------------------ downloads
    _e("video-audio", "downloads", "Descargar video o audio", "Download video or audio",
       "{cmd:video} y {cmd:audio} aceptan una URL o texto para buscar en YouTube, con calidad opcional delante (baja, media, alta o un número como 360 o 64). Los videos y audios largos llegan en partes que se reproducen solas; la calidad por defecto se cambia en Ajustes o con {cmd:calidad}.",
       "{cmd:video} and {cmd:audio} take a URL or text to search YouTube, with optional quality first (low, medium, high or a number like 360 or 64). Long videos and audio arrive in parts that play on their own; the default quality is set in Settings or with {cmd:calidad}.",
       commands=("video", "audio"),
       use={"video": (" [calidad] URL o texto", " [quality] URL or text"),
            "audio": (" [calidad] URL o texto", " [quality] URL or text")},
       kw="descargar video audio mp3 calidad download quality"),
    _e("info-estimate", "downloads", "Calidades y estimación antes de bajar", "Qualities and estimate before downloading",
       "{cmd:info} URL muestra calidades y tamaños disponibles antes de descargar. {cmd:estimar} URL estima MB y número de partes por calidad para cuidar tus datos.",
       "{cmd:info} URL shows available qualities and sizes before downloading. {cmd:estimar} URL estimates MB and part count per quality to protect your data.",
       commands=("info", "estimar"),
       use={"info": (" URL", " URL"), "estimar": (" URL", " URL")},
       kw="info calidades tamaños estimar mb partes sizes estimate"),
    _e("quality-preset", "downloads", "Presets de calidad", "Quality presets",
       "{cmd:calidad} sin argumentos muestra tu calidad actual; {cmd:calidad} audio64, v360, v480, max50 o ahorro aplica un preset de video y audio de una vez.",
       "{cmd:calidad} with no arguments shows your current quality; {cmd:calidad} audio64, v360, v480, max50 or ahorro applies a video+audio preset at once.",
       commands=("calidad",), use={"calidad": (" preset", " preset")},
       kw="calidad preset ahorro datos quality preset data saver"),
    _e("download-file", "downloads", "Descargar cualquier archivo", "Download any file",
       "{cmd:download} URL baja cualquier archivo y lo envía en partes si es grande. Otros archivos: abre la parte .001 con 7-Zip o ZArchiver, o únelas en la miniapp con el Kit de archivos.",
       "{cmd:download} URL fetches any file and sends it in parts when large. Other files: open the .001 part with 7-Zip or ZArchiver, or join them in the miniapp with the File Kit.",
       commands=("download",), use={"download": (" URL", " URL")},
       kw="descargar archivo partes 001 zip download file parts"),
    _e("queue", "downloads", "Cola de descargas", "Download queue",
       "{cmd:queue} lista tus trabajos y acciones; {cmd:queue}_N detalla uno y {cmd:queue} con la palabra de limpiar vacía los terminados. En la miniapp, Descargas muestra lo mismo con botones. Cada persona ve y controla solo su cola.",
       "{cmd:queue} lists your jobs and actions; {cmd:queue}_N details one and {cmd:queue} with the clear word empties finished ones. In the miniapp, Downloads shows the same with buttons. Each person sees and controls only their own queue.",
       commands=("queue",), ops=("queue",), views=("downloads",), route="downloads",
       use={"queue": (" [N]", " [N]")},
       kw="cola descargas trabajos estado queue jobs downloads"),
    _e("queue-actions", "downloads", "Pausar, seguir, cancelar y reintentar", "Pause, resume, cancel and retry",
       "Con el número de trabajo N: {cmd:pause}_N pausa, {cmd:resume}_N o {cmd:send}_N sigue enviando, {cmd:cancel}_N cancela y {cmd:retry}_N repite uno fallido. {cmd:resend}_N_P reenvía la parte P y {cmd:schedule}_N_2230 programa el envío desde las 22:30.",
       "With job number N: {cmd:pause}_N pauses, {cmd:resume}_N or {cmd:send}_N resumes sending, {cmd:cancel}_N cancels and {cmd:retry}_N retries a failed job. {cmd:resend}_N_P resends part P and {cmd:schedule}_N_2230 schedules sending from 22:30.",
       commands=("pause", "resume", "send", "cancel", "retry", "resend", "schedule"),
       use={"pause": ("_N", "_N"), "resume": ("_N", "_N"), "send": ("_N", "_N"),
            "cancel": ("_N", "_N"), "retry": ("_N", "_N"),
            "resend": ("_N_P", "_N_P"), "schedule": ("_N_2230", "_N_2230")},
       kw="pausar seguir enviar cancelar reintentar reenviar programar pause resume cancel retry resend schedule"),
    _e("saved-links", "downloads", "Enlaces para después", "Links for later",
       "{cmd:enlace} URL guarda un enlace para bajar o leer después; {cmd:enlaces} lista los pendientes y {cmd:procesar_enlace} procesa el siguiente. En la miniapp están en Descargas → Enlaces.",
       "{cmd:enlace} URL saves a link to download or read later; {cmd:enlaces} lists pending ones and {cmd:procesar_enlace} processes the next. In the miniapp they live under Downloads → Links.",
       commands=("enlace", "enlaces", "procesar_enlace"), ops=("enlaces",), views=("links",),
       use={"enlace": (" URL", " URL")},
       kw="enlaces guardar después leer luego links save later"),
    _e("delivery", "downloads", "Envío en partes y horarios", "Parted delivery and schedules",
       "El tamaño de parte, el empaque (partes, 7z o zip), el lote, la pausa entre partes, la ventana horaria y el tope diario se ajustan en {cmd:settings}. Programar de noche y bajar la calidad son las formas de ahorrar datos y buzón.",
       "Part size, packing (parts, 7z or zip), batch, pause between parts, time window and daily cap are set in {cmd:settings}. Scheduling at night and lowering quality are the ways to save data and mailbox space.",
       kw="partes envío ventana noche lote tope delivery parts window batch cap"),
    # -------------------------------------------------------------- library
    _e("books", "library", "Biblioteca de libros", "Book library",
       "En Apps → Biblioteca buscas libros y artículos libres en 10 catálogos (DOAB, Semantic Scholar, Open Library, Internet Archive, Project Gutenberg, OpenAlex, arXiv, Standard Ebooks, Google Books y Wikisource), en cuadrícula, y eliges el formato disponible: PDF, EPUB o TXT. Solo se muestran fichas con archivo descargable confirmado y sin duplicar la misma obra entre catálogos. El archivo llega al chat; ábrelo con una aplicación compatible. En el chat puedes pedir «busca un libro de …».",
       "Under Apps → Library you search free books and papers across 10 catalogues (DOAB, Semantic Scholar, Open Library, Internet Archive, Project Gutenberg, OpenAlex, arXiv, Standard Ebooks, Google Books and Wikisource), in a grid, and pick an available format: PDF, EPUB or TXT. Only records with a confirmed downloadable file are shown, without duplicating the same work across catalogues. The file arrives in chat; open it with a compatible app. In chat you can ask “find a book about …”.",
       ops=("books",), views=("books",), route="books",
       kw="biblioteca libros epub pdf gutenberg catálogos library books catalogue"),
    _e("filekit", "library", "Kit de archivos", "File Kit",
       "En Descargas → Kit de archivos trabajas en un espacio temporal aislado del servidor, con límites de tamaño y tiempo: importar desde el móvil o desde una descarga, unir partes .001 compatibles, dividir, descomprimir archivos compatibles (zip, 7z, rar, con contraseña si la tiene), renombrar en lote y enviar el resultado al chat. Importar crea una copia en el servidor; el original del teléfono no se mueve.",
       "Under Downloads → File Kit you work in an isolated temporary server space with size and time limits: import from your phone or from a download, join compatible .001 parts, split, extract compatible archives (zip, 7z, rar, with password when set), bulk-rename and send the result to chat. Importing creates a server copy; the phone original does not move.",
       ops=("filekit",),
       kw="kit archivos unir partes dividir descomprimir zip 7z rar contraseña filekit join split extract"),
    # ---------------------------------------------------------------- coder
    _e("coder", "coder", "Programador", "Coder",
       "Describe un programa o página y el modelo escribe los archivos; con aislamiento puede probar y corregir dentro de límites de cupo, tamaño y operaciones externas por proyecto. La miniapp guarda los archivos, ofrece vista previa segura de páginas y arma el ZIP para enviarlo al chat. El código se envía al proveedor elegido; escribe «solo local» para una tarea sin APIs cuando el modelo local esté disponible.",
       "Describe a program or page and the model writes the files; with isolation it can test and fix within quota, size and per-project external-operation limits. The miniapp keeps the files, offers a safe page preview and builds the ZIP to send to chat. Code goes to the chosen provider; write “local only” for a task without APIs when the local model is available.",
       ops=("code",), views=("coder",), route="coder",
       kw="programador código programar página web zip coder code program"),
    # ------------------------------------------------------------ community
    _e("community", "community", "Grupo de Ayuda (comunidad)", "Help Group (community)",
       "Desde Inicio → Grupo de Ayuda te unes con un nombre —la primera vez se propone tu nombre de Delta Chat— y personalizas avatar y color. Es una sola conversación compartida: mensajes y adjuntos (hasta 256 KB) son visibles para quienes participan. Hay presencia, indicador de escribiendo, respuestas, reacciones, menciones, mensajes fijados, búsqueda y salto a los nuevos. No publiques datos privados.",
       "From Home → Help Group you join with a name —your Delta Chat name is suggested the first time— and customize avatar and color. It is one shared conversation: messages and attachments (up to 256 KB) are visible to participants. There is presence, a typing indicator, replies, reactions, mentions, pinned messages, search and jump-to-new. Do not post private data.",
       ops=("community",), views=("community",), route="community",
       kw="comunidad grupo ayuda miembros menciones fijados presencia community group mentions pinned presence"),
    _e("feedback", "community", "Feedback privado", "Private Feedback",
       "Feedback envía una consulta o sugerencia al administrador sin publicarla en el Grupo de Ayuda, y puedes seguir la respuesta en la misma vista. En el chat también puedes escribir «sugerencia: …» y queda registrada.",
       "Feedback sends a question or suggestion to the administrator without posting it in the Help Group, and you can follow the reply in the same view. In chat you can also write “suggestion: …” and it gets recorded.",
       ops=("feedback",), views=("feedback",), route="feedback",
       kw="feedback sugerencia administrador privado ticket suggestion admin"),
    _e("public-groups", "community", "Grupos públicos (dueño)", "Public groups (owner)",
       "La gestión de grupos públicos es del dueño, desde su miniapp en el chat individual cifrado y con la misma clave presente en el grupo; si la solicitud venció se repite el comando de activación que indica el propio aviso.",
       "Public-group management belongs to the owner, from their miniapp in the encrypted one-to-one chat with the same key present in the group; if the request expired, repeat the activation command the notice itself indicates.",
       ops=("public_groups",), role="owner",
       kw="grupos públicos dueño activar public groups owner"),
    # ------------------------------------------------------------ utilities
    _e("translate", "utilities", "Traductor", "Translator",
       "{cmd:translate} [idioma] texto traduce sin gastar IA (por ejemplo «inglés hola»). En la miniapp eliges idiomas de origen y destino; el texto se envía al bot y necesita conexión.",
       "{cmd:translate} [language] text translates without spending AI (for example “spanish hello”). In the miniapp you pick source and target languages; the text goes to the bot and needs a connection.",
       commands=("translate",), ops=("translate",), views=("translate",), route="translate",
       use={"translate": (" [idioma] texto", " [language] text")},
       kw="traducir traductor idioma translate translator language"),
    _e("rates", "utilities", "Tasas de elTOQUE", "elTOQUE rates",
       "{cmd:rate} muestra las tasas de referencia de elTOQUE; {cmd:rate} EUR filtra una moneda y {cmd:rate} 100 EUR calcula. BTC y USDT (TRC20) van por USD representado: para calcular usa USD_BTC o USD_USDT_TRC20. Las conversiones y gráficos son cálculos de Michiflin, no una nueva cotización ni precios garantizados; revisa la fecha de la fuente en Tasas.",
       "{cmd:rate} shows elTOQUE reference rates; {cmd:rate} EUR filters one currency and {cmd:rate} 100 EUR calculates. BTC and USDT (TRC20) are per represented USD: use USD_BTC or USD_USDT_TRC20 to calculate. Conversions and charts are Michiflin calculations, not new quotes or guaranteed prices; check the source date in Rates.",
       commands=("rate",), ops=("rates",), views=("rates",), route="rates",
       kw="tasas dólar euro eltoque cambio rates dollar exchange"),
    _e("weather", "utilities", "Clima", "Weather",
       "{cmd:weather} ciudad da el pronóstico; en la miniapp puedes fijar tu ciudad y ver una respuesta guardada sin conexión, aunque obtener una nueva necesita al bot. Comprueba ubicación, hora y estado de los datos.",
       "{cmd:weather} city gives the forecast; in the miniapp you can pin your city and see a cached response offline, though a fresh one needs the bot. Check location, time and data status.",
       commands=("weather",), ops=("weather", "weather_settings"), views=("weather",), route="weather",
       use={"weather": (" ciudad", " city")},
       kw="clima tiempo pronóstico lluvia weather forecast"),
    _e("news", "utilities", "Noticias", "News",
       "{cmd:news} tema trae titulares; en la miniapp, Noticias permite abrir una fuente para leerla en vista ligera. Resultados y lectura dependen de la conexión y del sitio.",
       "{cmd:news} topic brings headlines; in the miniapp, News lets you open a source in the light reader. Results and reading depend on connectivity and the site.",
       commands=("news",), views=("news",), route="news",
       use={"news": (" tema", " topic")},
       kw="noticias titulares prensa news headlines"),
    _e("tools-bot", "utilities", "Conversor, hora y calculadora", "Converter, time and calculator",
       "{cmd:convert} 10 km a mi convierte unidades y temperaturas, {cmd:time} ciudad da la hora local y {cmd:calc} 2+2 calcula. Estas tres consultan al bot y necesitan conexión.",
       "{cmd:convert} 10 km to mi converts units and temperatures, {cmd:time} city gives local time and {cmd:calc} 2+2 calculates. These three contact the bot and need a connection.",
       commands=("convert", "time", "calc"), ops=("tool",),
       use={"convert": (" 10 km a mi", " 10 km to mi"), "time": (" ciudad", " city"),
            "calc": (" 2+2", " 2+2")},
       kw="convertir unidades hora calculadora convert units clock calculator"),
    _e("utilities-offline", "utilities", "Utilidades sin conexión", "Offline utilities",
       "En Apps → Utilidades hay 15 herramientas locales: QR, consumo de datos, división de cuentas, texto, porcentajes, contraseñas, URL, fechas, JSON, Base64, hash, color, UUID, slug y JWT. Funcionan sin consultar al bot y los campos sensibles se procesan en la miniapp.",
       "Under Apps → Utilities there are 15 local tools: QR, data usage, bill splitting, text, percentages, passwords, URL, dates, JSON, Base64, hash, color, UUID, slug and JWT. They work without contacting the bot and sensitive fields are processed in the miniapp.",
       views=("tools", "apps"), route="tools",
       kw="utilidades qr contraseña json base64 hash offline utilities password"),
    _e("notes", "utilities", "Notas personales", "Personal notes",
       "{cmd:nota} texto guarda una nota, {cmd:notas} las lista y {cmd:borrar_nota} N borra la número N. Las notas de la miniapp viven en esa instalación: conserva copia de lo importante antes de borrar sus datos o cambiar de instalación.",
       "{cmd:nota} text saves a note, {cmd:notas} lists them and {cmd:borrar_nota} N deletes number N. Miniapp notes live in that installation: keep a copy of anything important before clearing its data or changing installations.",
       commands=("nota", "notas", "borrar_nota"), ops=("notas",), views=("notes",),
       use={"nota": (" texto", " text"), "borrar_nota": (" N", " N")},
       kw="notas nota guardar apuntes notes save"),
    # ------------------------------------------------------------- settings
    _e("settings", "settings", "Ajustes", "Settings",
       "{cmd:settings} lista todos los ajustes tocables y {cmd:set}_NOMBRE_VALOR cambia uno (idioma, video, audio, formato, parte, empaque, lote, pausa, ventana, auto, tope, página del lector, imágenes, enlaces, captura, nitidez, avisos, progreso, reacciones, tamaño de imagen y modo de chat). En la miniapp, Ajustes personaliza idioma y apariencia y revisa conexión, caché y privacidad. Algunos ajustes son solo de administración.",
       "{cmd:settings} lists every tappable setting and {cmd:set}_NAME_VALUE changes one (language, video, audio, format, part, packing, batch, delay, window, auto, cap, reader page, images, links, capture, sharpness, notices, progress, reactions, image size and chat mode). In the miniapp, Settings customizes language and appearance and reviews connection, cache and privacy. Some settings are administration-only.",
       commands=("settings", "set"), ops=("settings",), views=("settings",), route="settings",
       kw="ajustes configuración idioma apariencia settings language appearance"),
    _e("health-status", "settings", "Estado y salud", "Status and health",
       "{cmd:estado} da un resumen corto de tu sesión (cola, notas, enlaces e IA) y {cmd:health} el estado con tus cuotas; la administración ve además disco, reinicio y herramientas. Una pantalla guardada en la miniapp no confirma por sí sola que el servicio esté conectado ahora: mira la fecha de la respuesta.",
       "{cmd:estado} gives a short session summary (queue, notes, links and AI) and {cmd:health} the status with your quotas; administration also sees disk, restart and tools. A cached miniapp screen alone does not confirm the service is connected now: check the response date.",
       commands=("estado", "health"), ops=("estado", "health"), views=("estado", "health"),
       route="health",
       kw="estado salud sesión cola cuotas status health session"),
    _e("quotas", "settings", "Cuotas y límites diarios", "Daily quotas and limits",
       "Para repartir con justicia hay límites por persona y día: consultas e intentos de IA, imágenes, proyectos del Programador, MB enviados, trabajos simultáneos y una reserva de IA para administración; 0 significa sin límite y la administración no tiene cuota. Superar el presupuesto diario de MB no te niega el servicio: te atiende después. Tu uso se ve en {cmd:model}, {cmd:health} y en la miniapp; las cuotas se renuevan cada día.",
       "For fair sharing there are per-person daily limits: AI requests and attempts, images, Coder projects, MB sent, simultaneous jobs and an AI reserve for administration; 0 means no limit and administration has no quota. Exceeding the daily MB budget does not deny service: you are served later. Your use shows in {cmd:model}, {cmd:health} and the miniapp; quotas renew daily.",
       kw="cuotas límite diario intentos presupuesto quotas daily limit attempts budget"),
    _e("save-data", "settings", "Ahorrar datos", "Saving data",
       "Prefiere el Agente local, baja la calidad de media y el tamaño de página del lector en Ajustes, pide subtítulos en vez de video, estima con {cmd:estimar} antes de bajar y programa envíos nocturnos si tu buzón es justo.",
       "Prefer the local Agent, lower media quality and reader page size in Settings, ask for subtitles instead of video, estimate with {cmd:estimar} before downloading and schedule night sends if your mailbox is tight.",
       kw="ahorrar datos consumo mb save data usage"),
    # -------------------------------------------------------------- privacy
    _e("privacy", "privacy", "Qué sale y qué no", "What leaves and what does not",
       "Tus consultas van al bot y, cuando corresponde, al proveedor de IA o servicio elegido (buscador, clima, tasas, biblioteca); el Agente con «solo local» no sale a Internet. El Grupo de Ayuda comparte lo publicado con sus participantes y Feedback solo con la administración. Ajustes y cachés locales pertenecen a esta instalación; borrar el chat no garantiza borrar copias del servidor, de proveedores o de otros participantes.",
       "Your requests go to the bot and, when applicable, to the chosen AI provider or service (search, weather, rates, library); the Agent with “local only” never leaves to the Internet. The Help Group shares posts with its participants and Feedback only with administration. Local settings and caches belong to this installation; deleting the chat does not guarantee deletion of server, provider or other participants' copies.",
       kw="privacidad datos proveedor servidor caché borrar privacy data provider cache delete"),
    _e("privacy-counters", "privacy", "Contadores sin contenido", "Counters without content",
       "El uso por persona se cuenta con contadores diarios (cuántas consultas, imágenes o MB), nunca qué preguntaste o descargaste. Las claves personales y las sesiones de sitios se guardan cifradas y no se devuelven a la app.",
       "Per-person use is tracked with daily counters (how many requests, images or MB), never what you asked or downloaded. Personal keys and site sessions are stored encrypted and never returned to the app.",
       kw="contadores uso historial cifrado counters usage history encrypted"),
    # -------------------------------------------------------------- miniapp
    _e("miniapp-tabs", "miniapp", "Pestañas principales", "Main tabs",
       "La miniapp se organiza en Inicio, IA, Web, Apps, Descargas y Ajustes. Inicio reúne accesos y Grupo de Ayuda; IA, el Agente, modelos, imágenes y Programador; Web, búsqueda y lectura; Apps, biblioteca, utilidades, YouTube, música, tasas, clima, noticias y traductor; Descargas, cola, Kit y enlaces; Ajustes, apariencia, sincronización, privacidad y, solo para administradores, Administración.",
       "The miniapp is organized into Home, AI, Web, Apps, Downloads and Settings. Home gathers shortcuts and the Help Group; AI, the Agent, models, images and Coder; Web, search and reading; Apps, library, utilities, YouTube, music, rates, weather, news and translator; Downloads, queue, Kit and links; Settings, appearance, sync, privacy and, for administrators only, Administration.",
       kw="pestañas inicio ia web apps descargas ajustes tabs home navigation"),
    _e("miniapp-offline", "miniapp", "Qué funciona sin conexión", "What works offline",
       "Sin conexión con el bot siguen las utilidades locales, tus notas de la instalación, la ayuda y las respuestas guardadas (marcadas con su fecha). Buscar, leer, descargar, la IA externa, el Programador, la comunidad y cualquier dato nuevo necesitan que el bot responda por el chat.",
       "Without a bot connection, local utilities, your installation notes, help and cached responses (marked with their date) still work. Search, reading, downloads, external AI, Coder, community and any fresh data need the bot to answer through the chat.",
       kw="sin conexión offline caché guardado cached"),
    # ------------------------------------------------------------- problems
    _e("problem-no-reply", "problems", "No responde o tarda", "No reply or slow",
       "La miniapp y el bot hablan por correo: espera unos minutos y revisa tu conexión y el buzón antes de repetir, para no duplicar trabajos. Si la app quedó con peticiones atascadas, Ajustes → Sincronización permite reparar la sincronización; si sigue, pide una app nueva con {cmd:app}. Un aviso de mantenimiento significa pausa segura: las colas se conservan.",
       "The miniapp and bot talk by email: wait a few minutes and check your connection and mailbox before retrying, to avoid duplicating work. If the app has stuck requests, Settings → Sync can repair synchronization; if it persists, request a new app with {cmd:app}. A maintenance notice means a safe pause: queues are kept.",
       ops=("repair", "maintenance_notice"),
       kw="no responde tarda atascado reparar sincronización mantenimiento slow stuck repair maintenance"),
    _e("problem-expired-link", "problems", "Enlace o botón caducado", "Expired link or button",
       "Los enlaces tocables de resultados caducan y solo valen para ti y para esa acción. Si dice que caducó, pide el resultado otra vez (busca o envía el enlace de nuevo) para obtener uno nuevo.",
       "Tappable result links expire and are valid only for you and that action. If it says expired, request the result again (search or send the link again) to get a fresh one.",
       kw="caducado expirado enlace botón expired link button"),
    _e("problem-download", "problems", "Una descarga falla", "A download fails",
       "Revisa el trabajo en {cmd:queue}: {cmd:retry}_N repite uno fallido y {cmd:resend}_N_P reenvía una parte perdida. Si el servicio pide verificación o rechaza el archivo, baja la calidad, prueba solo audio o subtítulos, o guarda el enlace con {cmd:enlace} para después. Las partes .001 se unen en el Kit de archivos.",
       "Check the job in {cmd:queue}: {cmd:retry}_N retries a failed one and {cmd:resend}_N_P resends a lost part. If the service asks for verification or rejects the file, lower quality, try audio-only or subtitles, or save the link with {cmd:enlace} for later. The .001 parts join in the File Kit.",
       kw="descarga falla error reintentar parte perdida download fails retry"),
    _e("problem-quota", "problems", "Cuota agotada o modelo en pausa", "Quota used up or model paused",
       "Si llegaste a tu cuota diaria de IA, imágenes o proyectos, espera a la renovación diaria o usa el Agente local, que no gasta cuota de proveedores. Un modelo en pausa se recupera solo; {cmd:model}_auto rota a otro disponible. Cada llamada a un proveedor cuenta como intento, también si falla.",
       "If you reached your daily AI, image or project quota, wait for the daily renewal or use the local Agent, which spends no provider quota. A paused model recovers on its own; {cmd:model}_auto rotates to an available one. Every provider call counts as an attempt, including failed ones.",
       kw="cuota agotada límite modelo pausa proveedor quota exhausted paused"),
    _e("problem-old-app", "problems", "App vieja o que no abre", "Old app or app that will not open",
       "Pide la miniapp más reciente con {cmd:app} en el chat; si una instancia quedó dañada, {cmd:app} con la palabra de recuperar envía una de reemplazo. Tus notas y ajustes locales viven en cada instalación, así que conserva copia de lo importante antes de abandonar una.",
       "Request the latest miniapp with {cmd:app} in chat; if an instance is damaged, {cmd:app} with the recover word sends a replacement. Your local notes and settings live in each installation, so keep a copy of anything important before abandoning one.",
       kw="app vieja actualizar recuperar no abre old app recover update"),
    _e("problem-access", "problems", "Sin acceso", "No access",
       "Si el bot no te admite, necesitas la invitación privada vigente del administrador y completar SecureJoin; una identidad nueva o un acceso retirado o bloqueado deben repetir la invitación. El Feedback y el Grupo de Ayuda requieren estar admitido.",
       "If the bot does not admit you, you need the administrator's current private invitation and must complete SecureJoin; a new identity or a removed or blocked access must repeat the invitation. Feedback and the Help Group require admission.",
       kw="sin acceso bloqueado bloquearon entro entrar invitación admisión no access blocked invitation join"),
    # ---------------------------------------------------------------- admin
    _e("admin-roles", "admin", "Roles: usuario, administrador y dueño", "Roles: member, administrator and owner",
       "El usuario admitido usa bot y miniapp con sus cuotas y ve solo sus datos. El administrador (dueño designado y administradores de respaldo o extra configurados) ve Administración, el navegador Live, datos globales y puede gestionar accesos, límites y mantenimiento. Algunas acciones —invitación, cierre de acceso y mantenimiento— exigen ser dueño o administrador autorizado, no basta ser usuario.",
       "An admitted member uses bot and miniapp with their quotas and sees only their data. The administrator (designated owner plus configured backup or extra administrators) sees Administration, the Live browser and global data, and can manage access, limits and maintenance. Some actions —invitation, closing access and maintenance— require being the owner or an authorized administrator; being a member is not enough.",
       views=("admin",), route="admin", role="admin",
       kw="roles administrador dueño usuario permisos roles administrator owner permissions"),
    _e("admin-panel", "admin", "Panel y comando de administración", "Administration panel and command",
       "{cmd:admin} resume usuarios, intentos ajenos y estado; sus subacciones permiten, quitan o bloquean direcciones, muestran registros, activan o apagan alertas y reinician el servidor. El panel de la miniapp añade límites de transferencia, pausa de cola, restablecer uso, limitar personas y comprobación de red. Quitar o bloquear exige repetir SecureJoin para volver.",
       "{cmd:admin} summarizes users, foreign attempts and status; its sub-actions allow, remove or block addresses, show logs, toggle alerts and restart the server. The miniapp panel adds transfer limits, queue pause, usage reset, per-person limiting and network check. Removal or blocking requires repeating SecureJoin to return.",
       commands=("admin",), ops=("admin",), role="admin",
       kw="admin usuarios bloquear registros alertas reiniciar límites users block logs alerts restart"),
    _e("admin-invite", "admin", "Enlace de invitación", "Invitation link",
       "{cmd:invitacion} devuelve tu enlace de invitación listo para copiar, también desde el panel; compártelo solo con quien quieras dentro, porque quien lo usa abre un chat verificado contigo. Puede refrescarse para invalidar el anterior.",
       "{cmd:invitacion} returns your invitation link ready to copy, also from the panel; share it only with people you want in, because whoever uses it opens a verified chat with you. It can be refreshed to invalidate the previous one.",
       commands=("invitacion",), ops=("invitacion",), role="owner",
       kw="invitación enlace copiar refrescar invitation link copy refresh"),
    _e("admin-owner-only", "admin", "Cerrar o abrir el acceso", "Close or open access",
       "{cmd:owner_only} controla el acceso privado de la sesión: cerrar deja entrar solo al dueño y su administrador de respaldo; abrir exige confirmación con código y duración, y los accesos históricos no se reactivan solos. Con admisión automática por invitación, quien completa la invitación privada entra; sin ella, cada dirección se autoriza a mano.",
       "{cmd:owner_only} controls the session's private access: closing admits only the owner and configured backup administrator; opening requires a confirmation code and duration, and historic grants do not reactivate on their own. With automatic invitation admission, whoever completes the private invitation enters; without it, each address is authorized manually.",
       commands=("owner_only",), ops=("owner_only",), role="owner",
       kw="solo dueño cerrar abrir acceso owner only close open access"),
    _e("admin-maintenance", "admin", "Mantenimiento", "Maintenance",
       "{cmd:maintenance} sí activa una pausa global segura (tareas y colas se detienen y se avisa en el perfil y la app) y {cmd:maintenance} no la levanta conservando pausas manuales y permisos. Funciona por texto aunque la miniapp del dueño no esté disponible.",
       "{cmd:maintenance} yes enables a safe global pause (work and queues stop and profile and app show a notice) and {cmd:maintenance} no lifts it keeping manual pauses and permissions. It works by text even if the owner's miniapp is unavailable.",
       commands=("maintenance",), role="owner",
       use={"maintenance": (" sí|no", " yes|no")},
       kw="mantenimiento pausa global maintenance pause"),
    _e("admin-purge-github", "admin", "Limpiar salida y GitHub", "Purge outbox and GitHub",
       "{cmd:purge} borra envíos atascados del buzón de salida (solo de este chat si el historial es privado). {cmd:github} consulta tu cuenta y notificaciones de GitHub, con subacciones de cuenta y notificaciones.",
       "{cmd:purge} drops stuck messages from the outbox (only this chat when history is private). {cmd:github} checks your GitHub account and notifications, with account and notifications sub-actions.",
       commands=("purge", "github"), role="admin",
       kw="limpiar purgar salida github notificaciones purge outbox notifications"),
)

_SECTION_BY_ID = {section.id: section for section in SECTIONS}
_ENTRY_BY_ID = {entry.id: entry for entry in ENTRIES}
_CMD_PLACEHOLDER = re.compile(r"\{cmd:([a-z_]+)\}")


def section(section_id: str) -> Section:
    return _SECTION_BY_ID[section_id]


def entry(entry_id: str) -> Entry:
    return _ENTRY_BY_ID[entry_id]


def visible(entry: Entry, role: str = "user") -> bool:
    return ROLE_RANK[entry.role] <= ROLE_RANK.get(role, 0)


def entries_for(role: str = "user") -> tuple[Entry, ...]:
    return tuple(item for item in ENTRIES if visible(item, role))


def render(text: str, locale: str) -> str:
    """Resolve {cmd:key} and {version} placeholders for one language."""
    text = _CMD_PLACEHOLDER.sub(lambda match: names.cmd(locale, match.group(1)), text)
    return text.replace("{version}", __version__)


def title(item: Entry, locale: str) -> str:
    return item.title_en if locale == "en" else item.title_es


def body(item: Entry, locale: str) -> str:
    return render(item.body_en if locale == "en" else item.body_es, locale)


def command_line(item: Entry, locale: str) -> str:
    """Localized command spellings with usage, e.g. /buscar texto · /mas."""
    parts = []
    for key in item.commands:
        suffix = item.use.get(key, ("", ""))[1 if locale == "en" else 0]
        parts.append(names.cmd(locale, key) + suffix)
    return " · ".join(parts)


def documented(kind: str) -> dict[str, str]:
    """ref -> entry id for kind in commands/ops/views (duplicates keep first)."""
    found: dict[str, str] = {}
    for item in ENTRIES:
        for ref in getattr(item, kind):
            found.setdefault(ref, item.id)
    return found


def duplicates(kind: str) -> list[str]:
    seen: set[str] = set()
    repeated: list[str] = []
    for item in ENTRIES:
        for ref in getattr(item, kind):
            if ref in seen:
                repeated.append(ref)
            seen.add(ref)
    return repeated


def catalog_version() -> str:
    """Bot version plus a content digest: any help change bumps knowledge."""
    payload = json.dumps(_payload(include_admin=True), ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]
    return f"{__version__}+help.{digest}"


# --------------------------------------------------------------------------
# Chat rendering: index page plus short section pages (<=18 lines each).
# --------------------------------------------------------------------------
def _chat_entry_line(item: Entry, locale: str) -> str:
    commands = command_line(item, locale)
    head = f"{commands} – " if commands else f"• {title(item, locale)}: "
    return head + body(item, locale)


def chat_pages(locale: str, admin: bool = False) -> list[str]:
    role = "owner" if admin else "user"
    en = locale == "en"
    grouped: list[tuple[Section, list[Entry]]] = []
    for sec in SECTIONS:
        items = [item for item in ENTRIES if item.section == sec.id and visible(item, role)]
        if items:
            grouped.append((sec, items))
    section_pages: list[str] = []
    starts: list[int] = []
    for sec, items in grouped:
        starts.append(len(section_pages) + 2)  # page 1 is the index
        heading = f"{sec.emoji} {sec.title_en if en else sec.title_es}"
        lines = [_chat_entry_line(item, locale) for item in items]
        for offset in range(0, len(lines), 12):
            chunk = lines[offset:offset + 12]
            suffix = "" if offset == 0 else (" (cont.)" if en else " (cont.)")
            section_pages.append(heading + suffix + "\n\n" + "\n".join(chunk))
    help_cmd = names.cmd(locale, "help")
    index = [
        (f"Michiflin AI v{__version__} · Chat commands ({names.cmd(locale, 'app')} opens the full miniapp)."
         if en else
         f"Michiflin AI v{__version__} · Comandos del chat ({names.cmd(locale, 'app')} abre la miniapp completa)."),
        ("Write normally or send a link; I decide what to do. Sections:" if en
         else "Escríbeme normal o envía un enlace; yo decido qué hacer. Secciones:"),
    ]
    index += [f"{help_cmd}_{page} {sec.emoji} {sec.title_en if en else sec.title_es}"
              for (sec, _items), page in zip(grouped, starts)]
    index.append(
        "Tapping a /command fills the input box; a bare command waits for the value in your next message."
        if en else
        "Tocar un /comando lo copia en la caja de texto; un comando solo espera el dato en tu siguiente mensaje.")
    return ["\n".join(index), *section_pages]


# --------------------------------------------------------------------------
# Miniapp payload (generated JS) and retrieval for the local model.
# --------------------------------------------------------------------------
def _section_payload(sec: Section) -> dict:
    return {"id": sec.id, "icon": sec.icon, "role": sec.role,
            "es": sec.title_es, "en": sec.title_en}


def _entry_payload(item: Entry) -> dict:
    # Bridge op names and view ids are internal bookkeeping for the coverage
    # tests; they never ship to the client or render in the help UI.
    return {"id": item.id, "section": item.section, "role": item.role,
            "route": item.route, "keywords": item.keywords,
            "es": {"title": item.title_es, "body": render(item.body_es, "es"),
                   "commands": command_line(item, "es")},
            "en": {"title": item.title_en, "body": render(item.body_en, "en"),
                   "commands": command_line(item, "en")}}


def _payload(include_admin: bool = False) -> dict:
    """Client catalog. By default only member entries: administration and
    owner topics do not travel inside the miniapp package at all, so
    extracting the .xdc cannot reveal them."""
    entries = ENTRIES if include_admin else tuple(
        item for item in ENTRIES if item.role == "user")
    section_ids = {item.section for item in entries}
    return {
        "version": __version__,
        "sections": [_section_payload(sec) for sec in SECTIONS
                     if sec.id in section_ids],
        "entries": [_entry_payload(item) for item in entries],
    }


def admin_payload() -> dict:
    """Administration/owner entries, delivered over the bridge only to
    accounts the bot has verified as administrators (see op_hello)."""
    entries = tuple(item for item in ENTRIES if item.role != "user")
    section_ids = {item.section for item in entries}
    return {
        "sections": [_section_payload(sec) for sec in SECTIONS
                     if sec.id in section_ids],
        "entries": [_entry_payload(item) for item in entries],
    }


def js_source() -> str:
    """Deterministic generated member catalog; regenerate, never hand-edit.

    Administration entries are excluded on purpose: they reach verified
    administrators over the bridge (admin_payload), never inside the .xdc.
    """
    payload = _payload()
    payload["catalog"] = catalog_version()
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return ('"use strict";\n'
            "/* Generated from michiflin/help_catalog.py by tools/build_help_catalog.py.\n"
            "   Do not edit by hand: the test suite fails when this file drifts. */\n"
            f"var MICHIFLIN_HELP = {data};\n")


def _normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKD", (text or "").casefold())
    return "".join(char for char in folded if not unicodedata.combining(char))


_STOP = frozenset(_normalize(word) for word in (
    "que como cual cuales donde cuando quien para por con sin una uno unos unas los las del "
    "the what how which where when who for with without and or can you does do is are in on of to a an "
    "michiflin miniapp bot ayuda help puedo puede quiero saber dime explicame explica".split()))


def _tokens(text: str) -> list[str]:
    return [token for token in re.findall(r"[a-z0-9_]+", _normalize(text))
            if len(token) > 2 and token not in _STOP]


def _field_tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_]+", _normalize(text)))


def _matches(token: str, field_tokens: set[str]) -> bool:
    if token in field_tokens:
        return True
    # Light stemming for verb forms: descargo/descargar, bloquearon/bloqueado.
    return len(token) >= 6 and any(
        len(other) >= 6 and (other.startswith(token[:6]) or token.startswith(other[:6]))
        for other in field_tokens)


def search(query: str, locale: str = "es", role: str = "user", limit: int = 4) -> list[tuple[int, Entry]]:
    """Ranked catalog hits for a question; empty means 'not documented'."""
    tokens = _tokens(query)
    if not tokens:
        return []
    phrase = " ".join(tokens)
    scored: list[tuple[int, int, Entry]] = []
    for order, item in enumerate(ENTRIES):
        if not visible(item, role):
            continue
        title_tokens = _field_tokens(title(item, locale) + " " + item.title_es + " " + item.title_en)
        keyword_tokens = _field_tokens(item.keywords)
        body_tokens = _field_tokens(body(item, locale))
        command_tokens = _field_tokens(" ".join(
            f"{names.name('es', key)} {names.name('en', key)} {key}" for key in item.commands))
        score = 0
        for token in tokens:
            if _matches(token, title_tokens):
                score += 3
            if _matches(token, keyword_tokens):
                score += 3
            if _matches(token, command_tokens):
                score += 4
            if _matches(token, body_tokens):
                score += 1
        if len(tokens) > 1 and phrase in _normalize(
                f"{item.title_es} {item.title_en} {item.keywords}"):
            score += 4
        if score:
            scored.append((score, -order, item))
    scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return [(score, item) for score, _order, item in scored[:limit]]


_HELP_INTENT = re.compile(
    r"(?i)\b(michiflin|miniapp|mini-app|bot|comandos?|commands?|ayuda|help|"
    r"grupo de ayuda|help group|programador|coder|file ?kit|kit de archivos|"
    r"solo local|local only|modelo local|local model|agente|agent|"
    r"cuotas?|quotas?|descarg\w*|download\w*|biblioteca|library|comunidad|community|"
    r"feedback|invitaci\w*|invitation|securejoin|ajustes|settings|live|"
    r"navegador|browser|partes|bloque\w*|acceso|access|biblioteca|libros|books|"
    r"/[a-z][a-z0-9_]*)\b")


def is_help_question(query: str) -> bool:
    """True when the question is about Michiflin itself, not general knowledge."""
    return bool(_HELP_INTENT.search(query or ""))


def unknown_answer(locale: str) -> str:
    help_cmd = names.cmd(locale, "help")
    if locale == "en":
        return (f"I don't know: that is not documented in Michiflin help "
                f"(version {catalog_version()}). Check {help_cmd} in chat or "
                f"Help in the miniapp ({names.cmd(locale, 'app')}).")
    return (f"No lo sé: eso no está documentado en la ayuda de Michiflin "
            f"(versión {catalog_version()}). Consulta {help_cmd} en el chat o "
            f"Ayuda en la miniapp ({names.cmd(locale, 'app')}).")


def knowledge_block(query: str, locale: str = "es", role: str = "user",
                    max_chars: int = 1800) -> str:
    """Bounded, versioned catalog excerpt for one question ('' if unknown).

    Only the best-matching entries are injected, never the whole catalog,
    and admin/owner entries are excluded for ordinary members.
    """
    ranked = search(query, locale, role, limit=4)
    hits = [(score, item) for score, item in ranked if score >= 4]
    if not hits or ranked[0][0] < 6:
        return ""
    en = locale == "en"
    lines = [
        (f"Michiflin help catalog {catalog_version()} (bot v{__version__}). "
         "Answer ONLY from these entries about Michiflin; copy command names "
         "and routes exactly. If the entries do not answer the question, say "
         f"you don't know and point to {names.cmd(locale, 'help')}. "
         "Never invent commands, views, quotas or features.")
        if en else
        (f"Catálogo de ayuda de Michiflin {catalog_version()} (bot v{__version__}). "
         "Responde SOLO desde estas entradas sobre Michiflin; copia los "
         "comandos y rutas tal cual. Si las entradas no responden la pregunta, "
         f"di que no lo sabes y remite a {names.cmd(locale, 'help')}. "
         "Nunca inventes comandos, vistas, cuotas ni funciones.")
    ]
    for _score, item in hits:
        sec = section(item.section)
        commands = command_line(item, locale)
        route = f" Miniapp: {item.route}." if item.route else ""
        block = (f"[{sec.title_en if en else sec.title_es}] {title(item, locale)}: "
                 f"{body(item, locale)}"
                 + (f" Commands: {commands}." if en and commands else
                    f" Comandos: {commands}." if commands else "")
                 + route)
        if sum(len(line) + 1 for line in lines) + len(block) > max_chars and len(lines) > 1:
            break
        lines.append(block)
    return "\n".join(lines)[:max_chars]


def invented_commands(text: str, locale: str) -> list[str]:
    """Slash-commands in a model answer that do not exist in this language."""
    valid = {names.name(locale, key) for key in names.COMMANDS}
    valid |= {f"{names.name(locale, key)}_{names.word(locale, word)}"
              for key in names.COMMANDS for word in names.WORDS}
    found = []
    for token in re.findall(r"/([a-z][a-z0-9_]*)", (text or "").casefold()):
        base = token
        while base and base not in valid:
            base = base.rpartition("_")[0]
        if not base:
            found.append("/" + token)
    return found


_LOCAL_ONLY_WRAPPER = re.compile(
    r"(?i)\b(?:solo|s[oó]lo|exclusivamente|únicamente|unicamente)\s+(?:con\s+)?(?:ia\s+)?local\b|"
    r"\blocal\s+only\b")
_HOW_TO = re.compile(r"(?i)^\s*(¿|¡)?\s*(cómo|como|how|dónde|donde|where|qué comando|what command|puedo|can i)\b")


def _cleaned_query(query: str) -> str:
    cleaned = _LOCAL_ONLY_WRAPPER.sub(" ", query or "").strip(" :,-¿?¡!")
    # "¿qué es solo local?" asks about the phrase itself: keep the original.
    return cleaned if len(_tokens(cleaned)) >= 2 else (query or "")


def knowledge_for(query: str, locale: str = "es", role: str = "user") -> tuple[str, bool]:
    """(bounded knowledge block, is-this-about-Michiflin) for one question.

    Explicit Michiflin questions always count; a bare how-to only counts
    when the catalog matches it strongly, so general knowledge questions
    keep flowing to the model without catalog injection.
    """
    # "solo local: <task>" is a privacy opt-out for a task, not a question
    # about the local model; judge intent on the task that remains.
    cleaned = _cleaned_query(query)
    block = knowledge_block(cleaned, locale, role)
    if is_help_question(cleaned):
        return block, True
    ranked = search(cleaned, locale, role, limit=1)
    if block and ranked and ranked[0][0] >= 10 and _HOW_TO.search(cleaned):
        return block, True
    return "", False


def extractive_answer(query: str, locale: str = "es", role: str = "user") -> str:
    """Documented answer without the model: top entry verbatim, or unknown."""
    ranked = search(_cleaned_query(query), locale, role, limit=1)
    if not ranked or ranked[0][0] < 6:
        return unknown_answer(locale)
    item = ranked[0][1]
    commands = command_line(item, locale)
    route = ""
    if item.route:
        route = (f"\nMiniapp: {item.route} ({names.cmd(locale, 'app')})." if locale == "en"
                 else f"\nMiniapp: {item.route} ({names.cmd(locale, 'app')}).")
    tail = (f"\nCommands: {commands}" if locale == "en" else f"\nComandos: {commands}") if commands else ""
    return f"{title(item, locale)}: {body(item, locale)}{tail}{route}"
