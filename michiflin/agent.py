"""Plain-message agent: detects intent and answers with the cheapest adequate tool.

Order: local replies → URLs → images → calculator/weather/rates/news → encyclopedia →
optional loopback GGUF for chat/code and bounded web research. Without that explicitly
enabled engine, the existing model-free web answer remains the fallback.
"""
from __future__ import annotations

import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from . import ai, answer, answer_inline, chat, config, documents, extras, help_catalog, images, links, local_ai, names, pager, progress, state, tools, web
from .util import compact, first_url, local_today, tr

GREETINGS = re.compile(r"^(hola+|buenas( tardes| noches| d[ií]as)?|buenos d[ií]as|hey|hi|hello|ey|saludos|qu[eé] tal|klk)[\s!.,😀-🙏]*$", re.I)
CAPABILITIES = re.compile(
    r"^(?:(?:hola|oye|dime|cu[eé]ntame|por favor|please|hi|hey|tell me)[,\s]+)*"
    r"(?:qu[eé] (?:puedes|sabes|puedo|puede) hacer|qu[eé] eres capaz de hacer|qu[eé] haces|para qu[eé] sirves|c[oó]mo funcionas|qui[eé]n eres|"
    r"qu[eé] (?:funciones|herramientas|capacidades) tienes|ayuda|help|what can (?:you|i) do|what do you do|"
    r"who are you|how do you work|what you can do|what are your (?:features|capabilities))"
    r"(?:\s+(?:aqu[ií]|en este modo|michiflin|este agente|por favor|please|here))?[\s?!.¿¡]*$", re.I)
FOLLOW_MORE = re.compile(r"^(?:m[aá]s|m[aá]s detalles|ampl[ií]a(?:lo)?|cu[eé]ntame m[aá]s|contin[uú]a|"
                         r"more|more details|tell me more|continue)[\s?!.]*$", re.I)
FOLLOW_SUMMARY = re.compile(r"^(?:res[uú]melo|res[uú]mela|resume|resumen|summari[sz]e it|summary)[\s?!.]*$", re.I)
FOLLOW_CITY = re.compile(r"^(?:y|and|what about)\s+(?:en|in)?\s*([\w\sáéíóúñ,.-]{2,60})[?!.]*$", re.I)
FEEDBACK = re.compile(
    r"^(?:quiero\s+|quisiera\s+|puedo\s+|i\s+(?:want|would like)\s+to\s+)?"
    r"(?:enviar|mandar|dejar|hacer|send|leave|submit)?\s*(?:una\s+|un\s+|a\s+)?"
    r"(?:sugerencia|feedback|queja|reclamo|reporte|suggestion|complaint)"
    r"(?:\s*[:\-]\s*(.+))?[\s?!.]*$", re.I)
LIBRARY = re.compile(
    r"^(?:(?:busca(?:r|me)?|búscame|encuentra(?:me)?|quiero(?:\s+leer)?|dame|find|search(?:\s+for)?|i\s+want\s+to\s+read)\s+)?"
    r"(?:(?:un|una|el|la|los|las|a|the)\s+)?(?:libros?|books?|biblioteca|library)"
    r"(?:\s+(?:de|sobre|about|by)\s+(.{2,120}?))?[\s?!.]*$", re.I)
THANKS = re.compile(r"^(gracias|muchas gracias|thanks|thank you|ok|okay|vale|listo|perfecto|genial|👍|🙏|❤️)[\s!.]*$", re.I)
WEATHER = re.compile(r"\b(clima|tiempo|temperatura|pron[oó]stico|llover[aá]?|lluvia|weather|forecast)\b.*?\b(en|de|para|in|for)\s+([\w\sáéíóúñ,.-]{2,60})\??$", re.I)
CURRENCY = {"dolar": "USD", "dólar": "USD", "dolares": "USD", "dólares": "USD", "usd": "USD", "euro": "EUR", "euros": "EUR",
            "eur": "EUR", "mlc": "MLC", "cup": "CUP", "pesos": "CUP", "peso": "CUP", "zelle": "ZELLE", "usdt": "USDT",
            "cad": "CAD", "mxn": "MXN"}
CONVERT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(" + "|".join(CURRENCY) + r")\b.*?\b(?:en|a|to|in)\s+(" + "|".join(CURRENCY) + r")\b", re.I)
RATE = re.compile(r"\b(tasa|tasas|cambio|precio|cu[aá]nto est[aá]|a c[oó]mo est[aá]|vale)\b.*\b(d[oó]lar|usd|euro|eur|mlc|usdt|divisa)", re.I)
NEWS = re.compile(r"^(noticias|[uú]ltimas noticias|titulares|news|headlines)\b\s*(de|sobre|about|on)?\s*(.*)$", re.I)
VIDEO_SEARCH = re.compile(r"^(?:(?:busca(?:r|me)?|b[uú]scame|encuentra(?:me)?|dame|mu[eé]strame|quiero(?: ver| escuchar)?|pon(?:me)?|find|show me|search(?: for)?)\s+)?"
                          r"(?:(?:unos?|unas|los|las|algunos|el|la|some|the)\s+)?(?:videos?|v[ií]deos?|clips?|canci[oó]n(?:es)?|m[uú]sica|songs?|music)\s+"
                          r"(?:de|del|sobre|con|of|about|by|from)\s+(.{2,120}?)(?:\s+(?:en|on)\s+youtube)?[?.!]*$", re.I)
YOUTUBE_SEARCH = re.compile(r"^(?:busca(?:r|me)?|b[uú]scame|search)?\s*(?:en|on)\s+youtube\s+(.{2,120})$|^(.{2,120}?)\s+(?:en|on)\s+youtube[?.!]*$", re.I)
SEARCH = re.compile(
    r"^(?:(?:por favor|please)[,\s]+)?"
    r"(?:(?:puedes|podr[ií]as|podr[ií]a|quiero que|can you|could you|would you)\s+)?"
    r"(busca(?:r|me)?|b[uú]scame|investiga(?:r|me)?|invest[ií]game|consulta(?:r)?|"
    r"search(?: for)?|look up|google)\s+(.+)$", re.I)
# Language names are not themselves requests to write or debug code. The
# narrower guard below prevents current personal code/tasks from becoming web
# searches, while allowing public questions such as current Python releases.
_CODE_TASK = re.compile(
    r"```|\b(?:c[oó]digo|code|script|algoritmo|algorithm|funci[oó]n|function|error|traceback|"
    r"exception|bug|depura(?:r)?|debug|compil(?:a|ar|e|ing|er)|programa(?:r)?|"
    r"escribe|escribir|crea|crear|write|create|implement|fix|arregla|corrige)\b", re.I)
_PRIVATE_CURRENT = re.compile(
    r"\b(?:yo|mi|mis|me|m[ií]o|m[ií]a|t[uú]|tus|tuy[oa]s?|tengo|tuve|uso|instal[eé]|personal|nuestro|nuestros|nuestra|nuestras|"
    r"my|mine|myself|i|i['’]m|i['’]ve|i['’]d|your|yours|you|"
    r"contrase(?:ñ|n)a|password|token|secret|secreto|diagn[oó]stico|diagnosis|"
    r"historia cl[ií]nica|medical record|expediente|cuenta bancaria|bank account)\b", re.I)
DEFINITION = re.compile(r"^(qu[eé] es|qu[eé] son|qui[eé]n es|qui[eé]n fue|qui[eé]nes son|qu[eé] significa|definici[oó]n de|what is|what are|who is|who was|define)\s+(.{2,80}?)\??$", re.I)
CURRENT = re.compile(r"\b(hoy|ahora|actual|actualmente|[uú]ltim[oa]s?|reciente|esta semana|este mes|este a[nñ]o|202[5-9]|precio|cotizaci[oó]n|resultado|marcador|qui[eé]n gan[oó]|cu[aá]ndo (es|ser[aá]|juega)|today|now|current|latest|recent|price|score|who won|this week)\b", re.I)
CODE = re.compile(r"```|\b(python|javascript|typescript|java|kotlin|c\+\+|c#|golang|rust|php|sql|bash|regex|html|css|react|node|django|flask|api|json|error|traceback|exception|bug|compil|funci[oó]n|function|script|c[oó]digo|code|programa|algoritmo|git)\b", re.I)
# A mere mention of “today” can be personal chat, not permission to search.
# Route only recognizably factual questions automatically; explicit “search”
# remains available when this conservative heuristic does not recognize one.
_CURRENT_QUESTION = re.compile(r"^(?:qu[eé]|qui[eé]n(?:es)?|cu[aá]l(?:es)?|cu[aá]ndo|d[oó]nde|cu[aá]nt[oa]s?|what|who|which|when|where|how\s+(?:much|many))\b", re.I)
_PERSONAL_CONTEXT = re.compile(
    r"\b(?:yo|mi|mis|me|m[ií]o|m[ií]a|my|mine|myself|i|t[uú]|tus|tuy[oa]s?|you|your|yours)\b", re.I)
REASON = re.compile(r"\b(explica|explicame|expl[ií]came|por qu[eé]|analiza|compara|eval[uú]a|demuestra|resuelve|razona|calcula|plan|estrategia|ventajas|desventajas|explain|why|analy[sz]e|compare|prove|solve|reason|pros and cons)\b", re.I)
TRANSLATE = re.compile(r"^(?:traduce(?:me)?|traducir|tradúceme|translate)\s+(?:(?:al?|en|to|into)\s+)?(ingl[eé]s|espa[nñ]ol|franc[eé]s|portugu[eé]s|"
                       r"italiano|alem[aá]n|ruso|chino|japon[eé]s|english|spanish|french|portuguese|italian|german|russian|chinese|japanese)\s*:?\s+(.+)$|"
                       r"^(?:traduce(?:me)?|traducir|tradúceme|translate)\s+(.+?)\s+(?:al?|en|to|into)\s+(ingl[eé]s|espa[nñ]ol|franc[eé]s|portugu[eé]s|italiano|"
                       r"alem[aá]n|ruso|chino|japon[eé]s|english|spanish|french|portuguese|italian|german|russian|chinese|japanese)[.!]*$", re.I | re.S)
UNITS = re.compile(r"^(?:convierte|convertir|pasa|cu[aá]nto(?:s|as)? (?:son|es)|convert|how many \w+ (?:is|are))?\s*(-?\d+(?:[.,]\d+)?\s*[^\s\d]+)\s+"
                   r"(?:a|en|to|in)\s+([^\s?]+)\s*\??$", re.I)
CLOCK = re.compile(r"^(?:qu[eé] hora es|hora)\s+(?:en|in)\s+(.{2,60}?)\??$|^what time is it in\s+(.{2,60}?)\??$", re.I)
SUMMARY_URL = re.compile(r"\b(resume|resumen|resumir|res[uú]meme|qu[eé] dice|explica|traduce|summari[sz]e|summary|translate|tl;?dr)\b", re.I)


@dataclass
class Memory:
    turns: deque = field(default_factory=lambda: deque(maxlen=8))
    last_query: str = ""
    last_kind: str = ""
    last_results: list[Any] = field(default_factory=list)
    document: Any = None
    document_at: float = 0.0
    updated: float = field(default_factory=time.time)
    address: str = ""  # whose context this is; a chat alone is not an identity


_memory: dict[int, Memory] = {}
_lock = threading.Lock()


def memory(chat_id: int) -> Memory:
    # This holds an uploaded document and past results, so it is bound to the
    # person as well as the chat: if the same chat is ever seen with another
    # sender, start a fresh context instead of handing over the previous one.
    address = (chat.sender() or "").strip().lower()
    with _lock:
        item = _memory.get(chat_id)
        stale = item is not None and time.time() - item.updated > 3600
        foreign = item is not None and bool(address) and bool(item.address) and item.address != address
        if item is None or stale or foreign:
            item = Memory(address=address)
            _memory[chat_id] = item
        elif address and not item.address:
            item.address = address
        item.updated = time.time()
        return item


def forget_except(keep: str) -> int:
    """Drop every in-memory context that is not the given person's.

    Closing access revokes the guests, but their uploaded document and past
    results would otherwise sit in this process until the hourly expiry. An
    emergency close should take the content with it, not only the permission.
    """
    keeper = (keep or "").strip().lower()
    dropped = 0
    with _lock:
        for chat_id, item in list(_memory.items()):
            if not keeper or item.address != keeper:
                _memory.pop(chat_id, None)
                dropped += 1
    local_ai.forget_except(keeper)
    return dropped


def forget(chat_id: int) -> None:
    with _lock:
        _memory.pop(chat_id, None)
    address = chat.sender() or ""
    local_ai.forget(chat_id, address)
    if address:
        # A reset also discards undelivered inline portions; it must not affect
        # any other person's pending answer or the app's saved visible history.
        from . import miniapp
        miniapp._inline_pages.forget(address)


def system_prompt(locale: str) -> str:
    language = "English" if locale == "en" else "Spanish (neutral, Cuban-friendly)"
    now = datetime.now(config.LOCAL_ZONE).strftime("%Y-%m-%d %H:%M")
    return (f"{config.AI_SYSTEM_PROMPT}\nCurrent date and time: {now} ({config.TIMEZONE_NAME}). Reply in {language}. "
            "Plain text for a chat app: prefer readable paragraphs and lists, and at most light *bold*. "
            "Give the detail the task needs; do not impose an arbitrary word limit.")


def pick_role(text: str) -> str:
    if len(text) > 3500:
        return "long"
    if CODE.search(text):
        return "code"
    if REASON.search(text) or len(text) > 600:
        return "reason"
    return "fast" if len(text) < 80 else "chat"


def ask(chat_id: int, text: str, locale: str, role: str = "", context: str = "", remember: bool = True) -> str:
    item = memory(chat_id)
    messages = [{"role": "system", "content": system_prompt(locale)}]
    for turn_role, content in item.turns:
        messages.append({"role": turn_role, "content": content})
    prompt = f"{context}\n\n{text}".strip() if context else text
    if item.document is not None and time.time() - item.document_at < 1800 and not context:
        prompt = documents.prompt(text, item.document)
        role = role or "long"
    messages.append({"role": "user", "content": prompt})
    result = ai.complete(messages, role or pick_role(text))
    if not result.ok:
        return ai.describe_error(result.error, locale, result)
    if remember:
        item.turns.append(("user", compact(text, 1500)))
        item.turns.append(("assistant", compact(result.text, 1500)))
    item.last_query, item.last_kind = text, "ai"
    return f"{result.text}\n\n— {result.signature()}"


def reply(chat_id: int, query: str, locale: str, results: list[tools.Result] | None = None, limit: int = 4) -> str:
    """Model-free answer: encyclopedia, search results and the top pages, ranked locally into a few cited sentences."""
    progress.phase("🔎 Buscando y leyendo fuentes…", "🔎 Searching and reading sources…")
    sources = answer.gather(query, locale, results, pages=3 if limit <= 4 else 5)
    state.check_work_allowed()
    text, cited = answer.compose(query, sources, locale, limit)
    if not text and results is None:  # keyless search fails now and then; one more pass with the bare topic
        sources = answer.gather(answer.topic(query), locale, None, pages=3)
        text, cited = answer.compose(query, sources, locale, limit)
    item = memory(chat_id)
    item.last_query, item.last_kind = query, "answer"
    if not text:
        hits = results if results is not None else []
        if hits:
            entries = "\n".join(links.entry(index, hit.title, hit.url, hit.snippet) for index, hit in enumerate(hits[:5], 1))
            return tr(locale, "🔎 No encontré una respuesta directa. Estas fuentes pueden ayudar:\n\n",
                      "🔎 No direct answer found. These sources may help:\n\n") + entries
        return tr(locale, "🤔 No encontré fuentes claras sobre esa consulta. Prueba con el tema y un lugar o fecha; también puedes decir ‘busca …’ o preguntarme qué puedo hacer.",
                  "🤔 I found no clear sources for that question. Try a topic with a place or date; you can also say ‘search …’ or ask what I can do.")
    tail = "\n".join(f"[{index}] {compact(source.title, 70)} · {links.command('v', source.url)}" for index, source in enumerate(cited, 1))
    more_hint = names.cmd(locale, "more") + tr(locale, " → más detalle", " → more detail")
    return f"💡 {text}\n\n{tail}\n\n{more_hint}".replace("\n\n\n\n", "\n\n")


SEARCH_RESULTS, PAGE_SIZE = 20, 5


def _search_reply(chat_id: int, query: str, locale: str) -> str:
    item = memory(chat_id)
    progress.phase("🔎 Buscando en la web…", "🔎 Searching the web…")
    try:
        results = tools.search(query, locale, SEARCH_RESULTS)
    except Exception:
        results = []
    item.last_query, item.last_kind, item.last_results = query, "search", results
    if not results:
        return reply(chat_id, query, locale, [])
    entries = [links.entry(index, result.title, result.url, result.snippet) for index, result in enumerate(results, 1)]
    return pager.show(chat_id, pager.Pager(f"🔎 {compact(query, 80)}", pager.chunk(entries, PAGE_SIZE), locale, "search",
                                           tr(locale, "💡 /resumen → respuesta extraída de estos resultados",
                                              "💡 /summary → answer extracted from these results")))


def video_reply(chat_id: int, query: str, locale: str, kind: str = "video", quality: int = 0) -> str:
    """Video search list with tap commands to download as video or audio."""
    progress.phase("🎬 Buscando videos…", "🎬 Searching videos…")
    results = tools.video_search(query, locale)
    if not results:
        return tr(locale, "🎬 Sin resultados de video. Prueba otras palabras o /buscar.", "🎬 No video results. Try other words or /search.")
    item = memory(chat_id)
    item.last_query, item.last_kind, item.last_results = query, "videos", results
    video_suffix = str(quality) if kind == "video" and quality else ""
    audio_suffix = str(quality) if kind == "audio" and quality else ""
    entries = []
    for index, result in enumerate(results, 1):
        video = links.command("vid", result.url, video_suffix)
        audio = links.command("a", result.url, audio_suffix)
        actions = f"🎧 {audio} · 🎬 {video}" if kind == "audio" else f"🎬 {video} · 🎧 {audio}"
        entries.append(f"{index}. {compact(result.title, 110)}\n   {result.snippet}\n   {actions} · ⚙️ {links.command('info', result.url)}")
    tail = tr(locale, "🎬 video · 🎧 audio · ⚙️ calidades y tamaños", "🎬 video · 🎧 audio · ⚙️ qualities and sizes")
    return pager.show(chat_id, pager.Pager(f"🎬 {compact(query, 80)}", pager.chunk(entries, PAGE_SIZE), locale, "videos", tail))


def summary(chat_id: int, locale: str) -> str:
    """Answer extracted from the last search results."""
    item = memory(chat_id)
    if not item.last_query or item.last_kind not in {"search", "wiki", "videos", "answer"}:
        return tr(locale, "ℹ️ Primero haz una búsqueda con /buscar.", "ℹ️ Run a /search first.")
    return reply(chat_id, item.last_query, locale, (item.last_results or [])[:8] or None)


def more(chat_id: int, locale: str) -> str:
    """More of the last thing: the next page of a list, else a longer answer from more sources."""
    current = pager.current(chat_id)
    item = memory(chat_id)
    if current is not None and current.kind in {"search", "videos"} and item.last_kind == current.kind:
        if current.has_next():
            return pager.move(chat_id, 1, locale)
        return summary(chat_id, locale) if current.kind == "search" else tr(locale, "ℹ️ No hay más resultados.", "ℹ️ No more results.")
    if not item.last_query:
        return tr(locale, "ℹ️ No hay una consulta anterior para ampliar.", "ℹ️ There is no previous query to expand.")
    return reply(chat_id, item.last_query, locale, item.last_results or None, limit=8)


def send_image(chat_id: int, prompt: str, locale: str) -> None:
    result = images.generate(prompt)
    if result.error in {"person_quota", "attempt_quota"}:
        from . import usage

        chat.text(chat_id, "⚠️ " + usage.limit_text("attempt" if result.error == "attempt_quota" else "image", locale))
        return
    if not result.data:
        reason = {"no_source": tr(locale, "no hay generadores configurados", "no generators are configured"),
                  "quota": tr(locale, "las cuotas gratuitas de imagen se agotaron por hoy", "free image quotas are used up for today")}.get(
            result.error, tr(locale, "los generadores no respondieron", "the generators did not answer"))
        chat.text(chat_id, f"⚠️ {tr(locale, 'Imagen', 'Image')}: {reason}.")
        return
    target = config.TEMP_ROOT / f"img-{images.stamp()}.jpg"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(result.data)
    chat.send(chat_id, f"🎨 {compact(images.clean_prompt(prompt), 160)}\n— {result.source}", file=target, filename=target.name, viewtype="Image")


def handle(chat_id: int, text: str, locale: str, history: list[Any] | None = None, *, scope: str = "") -> local_ai.Result | None:
    """Route through free tools or an opt-in loopback model; never spend provider AI quota.

    Return the local result, when used, so the existing miniapp can label its
    output without guessing from text. Ordinary chat callers can ignore it.
    """
    with ai.isolated():
        return _handle(chat_id, text, locale, history, scope=scope)


def _handle(chat_id: int, text: str, locale: str, history: list[Any] | None = None, *, scope: str = "") -> local_ai.Result | None:
    address = (chat.sender() or "").strip().lower()
    stripped = text.strip().strip("\"“”‘’«»").replace("¿", "").replace("¡", "").strip()
    # An explicit local-only request must win before URL, weather, rates,
    # search, translation or other network tools. If the local model is
    # unavailable, local_reply fails closed rather than trying an online API.
    from . import collab_agent
    if collab_agent.local_only(text):
        return local_reply(chat_id, stripped, locale, history, research=False, scope=scope)
    item = memory(chat_id)
    local_privacy = local_ai.privacy_mode()
    # A client-supplied history is not authenticated. During the local test or
    # its fallback, use only server-owned history for conversational context.
    topic_history = local_ai.history(chat_id, address, scope) if local_privacy else (history or [])
    if not item.last_query and (answer_inline.is_continue(stripped) or FOLLOW_MORE.match(stripped)
                                or FOLLOW_SUMMARY.match(stripped) or FOLLOW_CITY.match(stripped)):
        prior = next((str(turn[1])[:6000] for turn in reversed(topic_history[-12:])
                      if isinstance(turn, list) and len(turn) == 2 and turn[0] == "user" and isinstance(turn[1], str)), "")
        if prior:
            previous_weather = WEATHER.search(prior.strip(" ¿¡?"))
            item.last_query = prior
            item.last_kind = "weather" if previous_weather else "answer"
    if GREETINGS.match(stripped):
        chat.text(chat_id, tr(locale, "👋 ¡Hola! Pregúntame lo que quieras o pega un enlace. Busco, leo las fuentes y te traigo lo esencial.",
                              "👋 Hi! Ask me anything or paste a link. I search, read the sources and bring you the essentials."))
        return
    if CAPABILITIES.match(stripped):
        if local_ai.test_unavailable():
            chat.text(chat_id, tr(locale,
                "⚠️ La prueba de IA local no está disponible en esta sesión. No enviaré conversaciones o código automáticamente "
                "a un buscador ni a un proveedor de IA. Puedes pedir ‘busca ...’ para consultar fuentes públicas.",
                "⚠️ The local AI test is unavailable in this session. I will not automatically send conversations or code "
                "to a search engine or AI provider. You can ask ‘search ...’ for public sources."))
            return
        if local_ai.ready():
            # Only the opted-in owner in the verified current app can use
            # collaboration; don't falsely describe that mode as API-free.
            from . import collab_agent
            collab_scope = scope.split(":", 1)[0] if scope else ""
            if collab_agent.authorized(collab_scope):
                chat.text(chat_id, tr(locale,
                    "Soy Michiflin AI, el asistente de este bot en Delta Chat. "
                    "La IA local coordina las respuestas; cuando haga falta puedo usar modelos o APIs autorizadas "
                    "(búsqueda, código, imagen) según la configuración. Eso puede enviar datos a esos servicios "
                    "y las APIs personales pueden generar cargos. Escribe «solo local» si no quieres salidas externas. "
                    "Puedo conversar, redactar, explicar, traducir, calcular, clima y tasas. "
                    "No inicio sesión ni actúo en cuentas ajenas.",
                    "I'm Michiflin AI, the assistant for this Delta Chat bot. "
                    "Local AI coordinates replies; when needed I may use authorized models or APIs "
                    "(search, code, images) per configuration. That can send data outward and personal APIs may incur charges. "
                    "Write “local only” if you want no external calls. "
                    "I can chat, write, explain, translate, calculate, and check weather and rates. "
                    "I don't log into your accounts."))
                return
            chat.text(chat_id, tr(
                locale,
                "Soy Michiflin AI. En este modo uso solo IA local: conversación, redacción y ayuda con código "
                "sin gastar cuotas de proveedores de IA. También puedo buscar fuentes públicas (la consulta va al buscador), "
                "resumir, traducir, calcular y consultar clima, noticias y tasas. "
                "Puedo equivocarme; no ejecuto acciones privadas. Para proyectos grandes usa Programador.",
                "I'm Michiflin AI. In this mode I use local AI only: chat, writing and code help "
                "without spending AI-provider quota. I can also search public sources (your query goes to the provider), "
                "summarize, translate, calculate and check weather, news and rates. "
                "I can be wrong; I don't perform private actions. Use Coder for larger projects."))
            return
        chat.text(chat_id, tr(
            locale,
            "Soy Michiflin AI. Ahora trabajo solo con herramientas gratuitas, sin modelo de IA:\n"
            "• Búsqueda web y extractos\n• Wikipedia y resúmenes\n• Traducir y calcular\n"
            "• Clima, tasas y noticias\n• Enlaces y videos\n\n"
            "Ejemplos: «clima en La Habana», «convierte 5 km a millas», «traduce al inglés buenos días». "
            "Di «más» para ampliar. Para redactar con modelo, cambia a Con IA; para proyectos, Programador.",
            "I'm Michiflin AI. Right now I only use free tools, no AI model:\n"
            "• Web search and excerpts\n• Wikipedia and summaries\n• Translate and calculate\n"
            "• Weather, rates and news\n• Links and videos\n\n"
            "Examples: “weather in Havana”, “convert 5 km to miles”, “translate to Spanish good morning”. "
            "Say “more” to expand. For model writing switch to With AI; for projects use Coder."))
        return
    match = FEEDBACK.match(stripped)
    if match:
        content = (match.group(1) or "").strip()
        if len(content) >= 5:
            from . import community_chat
            try:
                result = community_chat.handle_feedback(
                    address, {"do": "submit", "category": "idea", "text": content[:1200]}, locale)
                code = result.get("ticket", {}).get("id", "")
                chat.text(chat_id, tr(locale, f"💬 ¡Gracias! Tu sugerencia quedó registrada ({code}). Puedes seguirla en la mini-app, en Comunidad.",
                                      f"💬 Thanks! Your suggestion was recorded ({code}). You can follow it in the mini-app under Community."))
            except Exception:
                chat.text(chat_id, tr(locale, "⚠️ No pude registrar la sugerencia ahora. Prueba en la mini-app, en Comunidad → Sugerencias.",
                                      "⚠️ I could not record the suggestion now. Try the mini-app, under Community → Suggestions."))
        else:
            chat.text(chat_id, tr(locale,
                "💬 Claro: escribe «sugerencia: …» aquí mismo y la registro, o usa la mini-app en Comunidad → Sugerencias. "
                "También puedo buscar y leer fuentes, descargar, traducir, calcular, consultar clima y tasas, y buscar libros en la biblioteca.",
                "💬 Sure: write “suggestion: …” right here and I will record it, or use the mini-app under Community → Suggestions. "
                "I can also search and read sources, download, translate, calculate, check weather and rates, and find books in the library."))
        return
    match = LIBRARY.match(stripped)
    if match:
        query = (match.group(1) or "").strip(" ?.,")
        if not query:
            chat.text(chat_id, tr(locale,
                "📚 Puedo buscar en la biblioteca: dime «busca un libro de …» con título o autor, o abre la mini-app en Libros para explorar y descargar.",
                "📚 I can search the library: say “find a book about …” with a title or author, or open the mini-app under Books to browse and download."))
            return
        from . import book_library
        try:
            result = book_library.bounded_source_search("gutenberg", query, 1, "", refresh=False, locale=locale)
            books = result.get("books", [])[:5]
        except Exception:
            books = []
            chat.text(chat_id, tr(locale,
                "📚 La biblioteca no respondió a tiempo. Inténtalo de nuevo en unos minutos o abre la mini-app en Libros.",
                "📚 The library did not answer in time. Try again in a few minutes or open the mini-app under Books."))
            return
        if not books:
            chat.text(chat_id, tr(locale,
                f"📚 No encontré libros de «{query}» en Gutenberg. Prueba con otro título o autor, o explora más catálogos en la mini-app, en Libros.",
                f"📚 I found no books for “{query}” in Gutenberg. Try another title or author, or browse more catalogues in the mini-app under Books."))
            return
        lines = [tr(locale, f"📚 Libros de «{query}»:", f"📚 Books for “{query}”:")]
        for book in books:
            authors = ", ".join(book.get("authors", [])[:2])
            lines.append(f"• {book.get('title', '')}" + (f" — {authors}" if authors else ""))
        lines.append(tr(locale, "Para descargarlos y leerlos, abre la mini-app en Libros.",
                        "To download and read them, open the mini-app under Books."))
        chat.text(chat_id, "\n".join(lines))
        return
    # Questions about Michiflin itself belong to the versioned help catalog
    # (injected into the local model, extractive without it), never to a web
    # search that could invent features.  Explicit web searches and URLs
    # keep their existing routes below.
    if not first_url(stripped) and not SEARCH.match(stripped):
        _knowledge, _is_help = help_catalog.knowledge_for(stripped, locale)
        if _is_help:
            return local_reply(chat_id, stripped, locale, history, research=False, scope=scope)
    if answer_inline.is_continue(stripped) or FOLLOW_MORE.match(stripped) or FOLLOW_SUMMARY.match(stripped):
        sender = (chat.sender() or "").strip().lower()
        prior_turns = local_ai.history(chat_id, sender, scope) if local_privacy else (history or [])
        has_reply = any(isinstance(turn, list) and len(turn) == 2 and turn[0] == "assistant" for turn in (prior_turns or []))
        if local_privacy and has_reply and local_ai.last_reply_was_web(prior_turns):
            chat.text(chat_id, tr(locale, "🔎 Para ampliar los extractos web, pregunta por un aspecto concreto y volveré a buscar fuentes.",
                                  "🔎 To expand the web excerpts, ask about a specific aspect and I will search for sources again."))
        elif local_privacy and has_reply:
            return local_reply(chat_id, stripped, locale, history, research=False, scope=scope)
        elif local_privacy and answer_inline.is_explicit_continue(stripped):
            chat.text(chat_id, tr(locale, "No tengo el contexto reciente. Recuérdame el tema o copia el último fragmento para seguir.",
                                  "I do not have the recent context. Remind me of the topic or paste the last part to continue."))
        elif answer_inline.is_continue(stripped) or FOLLOW_MORE.match(stripped):
            chat.text(chat_id, more(chat_id, locale))
        else:
            chat.text(chat_id, summary(chat_id, locale))
        return
    follow_city = FOLLOW_CITY.match(stripped)
    if follow_city and item.last_kind == "weather":
        city = follow_city.group(1).strip(" ?.,")
        item.last_query = tr(locale, f"clima en {city}", f"weather in {city}")
        chat.text(chat_id, tools.weather_text(city, locale))
        return
    if THANKS.match(stripped):
        chat.text(chat_id, tr(locale, "😺 ¡A la orden!", "😺 You're welcome!"))
        return
    url = first_url(stripped)
    if url:
        rest = stripped.replace(url, "").strip()
        if rest and SUMMARY_URL.search(rest):
            summarize_url(chat_id, url, rest, locale)
        else:
            web.route(chat_id, url, locale)
        return
    if images.is_image_request(stripped):
        # The model-free agent must not silently spend a shared image balance
        # or provider quota. Image generation is an explicit, separate choice.
        chat.text(chat_id, tr(locale,
            "🎨 Este modo no genera imágenes automáticamente. Abre Imágenes y elige una fuente; algunas pueden consumir cuota o saldo.",
            "🎨 This mode does not generate images automatically. Open Images and choose a source; some may use quota or balance."))
        return
    match = TRANSLATE.match(stripped)
    if match:
        language, text = (match.group(1), match.group(2)) if match.group(1) else (match.group(4), match.group(3))
        chat.text(chat_id, extras.translate_text(f"{language} {text}", locale))
        return
    match = UNITS.match(stripped)
    if match and len(stripped) < 80:
        converted = extras.convert_text(f"{match.group(1)} a {match.group(2)}", locale)
        if converted.startswith("📏"):
            chat.text(chat_id, converted)
            return
    match = CLOCK.match(stripped)
    if match:
        chat.text(chat_id, extras.time_text(match.group(1) or match.group(2), locale))
        return
    if tools.looks_like_math(stripped):
        chat.text(chat_id, tools.calc_text(stripped, locale))
        return
    match = WEATHER.search(stripped)
    if match and len(stripped) < 120:
        if local_ai._PRIVATE_QUERY.search(stripped):  # never send secret-shaped text to a search engine
            chat.text(chat_id, local_ai.display(local_ai.Result("private_query"), locale))
            return
        item.last_query, item.last_kind, item.last_results = stripped, "weather", []
        chat.text(chat_id, tools.weather_text(match.group(3).strip(" ?.,"), locale))
        return
    match = CONVERT.search(stripped)
    if match and len(stripped) < 120 and "CUP" in (CURRENCY[match.group(2).lower()], CURRENCY[match.group(3).lower()]):
        amount = match.group(1).replace(",", ".")
        chat.text(chat_id, tools.rate_text(f"{amount} {CURRENCY[match.group(2).lower()]} {CURRENCY[match.group(3).lower()]}", locale))
        return
    if RATE.search(stripped) and len(stripped) < 120 and (re_cuba(stripped) or not _FOREIGN_RATE.search(stripped)):
        chat.text(chat_id, tools.rate_text("", locale))
        return
    match = NEWS.match(stripped)
    if match and len(stripped) < 100:
        if local_ai._PRIVATE_QUERY.search(stripped):  # never send secret-shaped text to a search engine
            chat.text(chat_id, local_ai.display(local_ai.Result("private_query"), locale))
            return
        chat.text(chat_id, tools.news_text(match.group(3), locale))
        return
    match = VIDEO_SEARCH.match(stripped) or YOUTUBE_SEARCH.match(stripped)
    if match and len(stripped) < 160:
        if local_ai._PRIVATE_QUERY.search(stripped):  # never send secret-shaped text to a search engine
            chat.text(chat_id, local_ai.display(local_ai.Result("private_query"), locale))
            return
        query = next(group for group in match.groups() if group)
        chat.text(chat_id, video_reply(chat_id, query.strip(" ?.,"), locale))
        return
    match = SEARCH.match(stripped)
    if match:
        if local_privacy:
            return local_reply(chat_id, stripped, locale, history, research=True, scope=scope)
        elif local_ai._PRIVATE_QUERY.search(stripped):
            chat.text(chat_id, local_ai.display(local_ai.Result("private_query"), locale))
        else:
            chat.text(chat_id, _search_reply(chat_id, match.group(2), locale))
        return
    match = DEFINITION.match(stripped)
    if match and not CURRENT.search(stripped) and not ((local_privacy and _PERSONAL_CONTEXT.search(match.group(2))) or local_ai._PRIVATE_QUERY.search(stripped)):
        # Addressed/personal questions are conversation, not encyclopedia
        # definitions: do not silently send them to an external lookup.
        wiki_result = tools.wiki_summary(match.group(2), locale)
        if wiki_result and answer._about(wiki_result[0], stripped):
            title, extract, page_url = wiki_result
            item = memory(chat_id)
            item.last_query, item.last_kind, item.last_results = stripped, "wiki", []
            chat.text(chat_id, f"📚 {title}\n\n{extract}\n\n{links.command('v', page_url)} · {names.cmd(locale, 'more')}")
            return
    if local_privacy:
        # In a failed Actions test, only the explicit search command above may
        # send free text to a search engine; ordinary chat and code fail closed.
        research = (bool(CURRENT.search(stripped)) and bool(_CURRENT_QUESTION.match(stripped))
                    and not _CODE_TASK.search(stripped) and not _PRIVATE_CURRENT.search(stripped)
                    and not local_ai._PRIVATE_QUERY.search(stripped) and not local_ai.test_unavailable())
        return local_reply(chat_id, stripped, locale, history, research=research, scope=scope)
    elif local_ai._PRIVATE_QUERY.search(stripped):
        # Without a local model the fallback would send the whole message to
        # a search engine; secret-shaped text fails closed instead.
        chat.text(chat_id, local_ai.display(local_ai.Result("private_query"), locale))
    else:
        chat.text(chat_id, reply(chat_id, stripped, locale))


def local_reply(chat_id: int, text: str, locale: str, history: list[Any] | None, *, research: bool, scope: str = "") -> local_ai.Result:
    """A bounded local answer; source lookups use only the user's current question."""
    progress.phase("🔎 Buscando fuentes…" if research else "⏳ Preparando consulta de IA local…",
                   "🔎 Searching sources…" if research else "⏳ Preparing local AI request…")
    sender = (chat.sender() or "").strip().lower()
    # Only process-owned, per-sender history enters the local model. Client
    # history may contain arbitrary old page text and cannot be authenticated.
    supplied = local_ai.history(chat_id, sender, scope)
    result = local_ai.complete(
        text, locale, supplied, research=research, sender=sender,
        anchor=local_ai.anchor(chat_id, sender, scope) if answer_inline.is_continue(text) else None,
        on_wait=lambda: progress.phase("⏳ Esperando tu turno de IA local…", "⏳ Waiting for your local AI turn…"),
        on_start=lambda: progress.phase("💬 Pensando localmente…", "💬 Thinking locally…"),
    )
    if result.status == "ok":
        # Do not store untrusted web text in the model's conversational history.
        remembered = local_ai.WEB_MARKER_ES if result.method == "web" else result.text
        local_ai.remember(chat_id, sender, text, remembered, scope)
    elif research:
        # A follow-up to a failed search must not silently continue an older,
        # unrelated model answer. Do not retain a possibly private query here.
        local_ai.remember(chat_id, sender, "", local_ai.WEB_MARKER_ES, scope)
    chat.text(chat_id, local_ai.display(result, locale))
    return result


_FOREIGN_RATE = re.compile(
    r"\b(m[eé]xico|mxn|colombia|cop|argentina|ars|venezuela|bol[ií]var(?:es)?|ves|per[uú]|pen|"
    r"chile|clp|brasil|brl|dominicana|dop|uruguay|uyu|paraguay|pyg|guatemala|gtq|honduras|hnl|"
    r"costa\s+rica|crc|panam[aá]|ecuador|bolivia|bob|libra|gbp|yen|jpy|yuan|cny|franco|chf|rublo|rub|bce|fed)\b",
    re.I,
)


def re_cuba(text: str) -> bool:
    return bool(re.search(r"\b(cuba|cup|mlc|zelle|informal|el ?toque|hoy)\b", text, re.I))


def summarize_url(chat_id: int, url: str, instruction: str, locale: str) -> None:
    from . import reader

    try:
        page = reader.load(url)
    except Exception as exc:
        chat.text(chat_id, web.url_error(exc, locale))
        return
    progress.phase("📄 Resumiendo la página…", "📄 Summarizing the page…")
    points = answer.summarize(answer.page_text(page), 7)
    if not points:
        chat.text(chat_id, tr(locale, "⚠️ La página no tiene texto suficiente para resumir.", "⚠️ The page has too little text to summarize.")
                  + f"\n{links.command('v', page.url)}")
        return
    body = "\n".join(f"- {compact(point, 400)}" for point in points)
    if re.search(r"tradu|translat", instruction, re.I):
        match = re.search(r"\b(?:al?|en|to|into)\s+(\w+)\s*$", instruction, re.I)
        target = (extras.language_code(match.group(1)) if match else "") or ("en" if locale == "en" else "es")
        translated, _source = extras.translate(body, target)
        body = translated or body
    chat.text(chat_id, f"📄 {compact(page.title, 120)}\n\n{body}\n\n{links.command('v', page.url)}")


def _read_bounded(path: Any, limit: int) -> bytes:
    """Read at most limit+1 bytes; never load an unbounded attachment."""
    if not path:
        return b""
    try:
        with open(path, "rb") as handle:
            return handle.read(limit + 1)
    except OSError:
        return b""


def handle_attachment(chat_id: int, message: Any, caption: str, locale: str) -> None:
    """Voice notes are transcribed, images analyzed, documents previewed or analyzed."""
    name = str(getattr(message, "file_name", "") or "")
    mime = str(getattr(message, "file_mime", "") or "")
    viewtype = str(getattr(getattr(message, "view_type", ""), "value", getattr(message, "view_type", "")))
    suffix = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    path = getattr(message, "file", None)
    if viewtype in {"Voice", "Audio"} or suffix in documents.AUDIO_SUFFIXES or mime.startswith("audio/"):
        data = _read_bounded(path, 25 * 1024 * 1024)
        if not data or len(data) > 25 * 1024 * 1024:
            chat.text(chat_id, tr(locale, "⚠️ No pude leer el audio (máx. 25 MB).", "⚠️ Could not read the audio (max 25 MB)."))
            return
        from . import usage

        if state.acting_as() and not usage.attempts_allowed(state.request_sender()):
            chat.text(chat_id, "⚠️ " + usage.limit_text("attempt", locale))
            return
        progress.phase("🎤 Transcribiendo el audio…", "🎤 Transcribing the audio…")
        transcript = ai.transcribe(data, name or "voice.ogg", mime or "audio/ogg")
        if not transcript:
            chat.text(chat_id, tr(locale, "⚠️ No pude transcribir el audio.", "⚠️ Could not transcribe the audio."))
            return
        if caption:
            chat.text(chat_id, f"🎤 «{compact(transcript, 3000)}»\n\n" + ask(chat_id, f"{caption}\n\n{transcript}", locale))
            return
        if viewtype == "Voice":
            spoken_locale = locale
            chat.text(chat_id, f"🎤 «{compact(transcript, 600)}»")
            handle(chat_id, transcript, spoken_locale)
            return
        chat.text(chat_id, f"🎤 {compact(transcript, 3800)}")
        return
    if viewtype in {"Image", "Gif"} or suffix in documents.IMAGE_SUFFIXES or mime.startswith("image/"):
        data = _read_bounded(path, 25 * 1024 * 1024)
        if not data or len(data) > 25 * 1024 * 1024:
            chat.text(chat_id, tr(locale, "⚠️ La imagen aún no está disponible.", "⚠️ The image is not available yet."))
            return
        question = caption or tr(locale, "Describe la imagen brevemente y transcribe cualquier texto visible.", "Briefly describe the image and transcribe any visible text.")
        messages = [{"role": "system", "content": system_prompt(locale)}, {"role": "user", "content": question}]
        compressed = images.compress(data, 1600, 85)
        if not compressed:
            chat.text(chat_id, tr(locale, "⚠️ No pude procesar esa imagen.", "⚠️ I could not process that image."))
            return
        result = ai.complete(messages, "vision", images=[("image/jpeg", compressed)])
        chat.text(chat_id, f"{result.text}\n\n— {result.signature()}" if result.ok else ai.describe_error(result.error, locale, result))
        return
    progress.phase("📑 Leyendo el documento…", "📑 Reading the document…")
    try:
        document = documents.extract(message)
    except documents.DocumentError as exc:
        chat.text(chat_id, documents.error_text(exc, locale))
        return
    item = memory(chat_id)
    item.document, item.document_at = document, time.time()
    if caption:
        chat.text(chat_id, ask(chat_id, caption, locale, role="long"))
        return
    chat.text(chat_id, documents.preview(document, locale) + "\n\n" + tr(locale, "💬 Pregúntame sobre este documento durante 30 min.", "💬 Ask me about this document for 30 min."))


def today() -> str:
    return local_today()
