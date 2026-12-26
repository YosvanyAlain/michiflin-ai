"""Public book catalogues and downloadable file metadata.

Catalogue availability never implies download rights. No login, loan bypass,
API key, user file path or executable document content is accepted here.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import threading
import zipfile
from concurrent.futures import Future, ThreadPoolExecutor, wait
from datetime import timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote, unquote, urlencode, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException
from . import book_search, net, tools

SOURCES = {'gutenberg', 'openlibrary', 'archive', 'google', 'standard', 'wikisource', 'openalex', 'arxiv', 'doab', 'semanticscholar', 'web', 'all'}
# Ten catalogues with thousands to millions of records each: public-domain
# shelves (Gutenberg, Standard Ebooks, Wikisource), the big public
# collections (Open Library, Internet Archive, Google Books) and open-access
# academic indexes (DOAB, Semantic Scholar, OpenAlex, arXiv).
COMBINED_SOURCES = ('gutenberg', 'openlibrary', 'archive', 'doab', 'semanticscholar', 'google', 'standard', 'wikisource', 'openalex', 'arxiv')
MAX_DOCUMENT = 8_000_000
MAX_TEXT = 3_000_000
WEB_PAGE_SIZE = 12
WEB_RESULT_LIMIT = 48
_cache: dict[str, tuple[float, object]] = {}
_source_pause: dict[str, float] = {}
_source_pause_reason: dict[str, str] = {}
_cache_lock = threading.Lock()
_archive_gate = threading.BoundedSemaphore(4)
# Catalogue APIs get an honest client identity, not browser navigation
# headers: several (DOAB behind its WAF, Open Library, Archive) throttle or
# refuse spoofed browser traffic from shared egress, and ask API clients to
# identify themselves.
API_HEADERS = {'User-Agent': 'MichiflinAI/6.2 (+https://github.com/YosvanyAlain/michiflin-ai)',
               'Accept': 'application/json'}
_warm_lock = threading.Lock()
# Shared-egress catalogue APIs are rate-limited per IP/project; spacing
# search starts globally (not per user) keeps bursts under their limits.
_api_gate_lock = threading.Lock()
_api_last_start: dict[str, float] = {}
_API_SPACING = {'openlibrary.org': 0.4, 'archive.org': 0.4,
                'api.semanticscholar.org': 0.4, 'www.googleapis.com': 0.4,
                'directory.doabooks.org': 0.4}
_warmed = False
_gutenberg_lock = threading.Lock()

# A stalled catalogue must not hold every other provider's results until the
# app operation times out. These bounds are shared across all users, not one
# pool per click. A timed-out request may finish in the background; a later
# explicit click joins the same in-flight work instead of starting it again.
SOURCE_WAIT_SECONDS = 18.0
RESOLVE_BUDGET_SECONDS = 11.5
_source_pool = ThreadPoolExecutor(max_workers=12, thread_name_prefix='book-source')
_source_slots = threading.BoundedSemaphore(12)  # no long backlog beyond the worker count
_source_inflight: dict[tuple, Future] = {}
_source_lock = threading.RLock()


def _resolve_bounded(fn, items: list, *, max_workers: int = 6, budget: float = RESOLVE_BUDGET_SECONDS) -> tuple[list, bool]:
    """Resolve catalogue items in parallel within a soft wall-clock budget.

    Slow Archive/metadata endpoints previously pushed the entire source past
    SOURCE_WAIT_SECONDS and returned zero books. Returning already-resolved
    items with timed_out=True keeps partial pages responsive and honest.
    """
    if not items:
        return [], False
    pool = ThreadPoolExecutor(max_workers=min(max_workers, len(items)), thread_name_prefix='book-meta')
    futures = [pool.submit(fn, item) for item in items]
    done, not_done = wait(futures, timeout=budget)
    results = []
    timed_out = bool(not_done)
    for future in not_done:
        future.cancel()
    for future in futures:
        if future in done:
            try:
                results.append(future.result())
            except Exception:
                timed_out = True
    pool.shutdown(wait=False, cancel_futures=True)
    return results, timed_out


def _openalex_abstract(inverted: object) -> str:
    if not isinstance(inverted, dict) or not inverted:
        return ''
    slots: dict[int, str] = {}
    for word, positions in list(inverted.items())[:250]:
        if isinstance(word, str) and isinstance(positions, list):
            for pos in positions[:20]:
                if isinstance(pos, int) and 0 <= pos < 160:
                    slots[pos] = word
    return ' '.join(slots[idx] for idx in sorted(slots))[:1200]


def _openalex_pdf_urls(row: dict) -> list[dict]:
    found: list[str] = []
    locations = []
    best = row.get('best_oa_location')
    if isinstance(best, dict):
        locations.append(best)
    primary = row.get('primary_location')
    if isinstance(primary, dict):
        locations.append(primary)
    for loc in (row.get('locations') or [])[:6]:
        if isinstance(loc, dict):
            locations.append(loc)
    for loc in locations:
        pdf = loc.get('pdf_url')
        if isinstance(pdf, str) and pdf.startswith('https://') and pdf not in found:
            try:
                _public_url(pdf)
                found.append(pdf)
            except BookError:
                pass
    oa = row.get('open_access')
    if not found and isinstance(oa, dict):
        oa_url = oa.get('oa_url')
        if isinstance(oa_url, str) and oa_url.startswith('https://') and '.pdf' in urlsplit(oa_url).path.lower():
            try:
                _public_url(oa_url)
                found.append(oa_url)
            except BookError:
                pass
    return [{'format': 'pdf', 'url': u} for u in found[:3]]


class BookError(ValueError):
    pass


def _public_url(url: str) -> None:
    try:
        if not isinstance(url, str) or len(url) > 2048:
            raise ValueError
        parsed = urlsplit(url)
        keys = {part.split('=', 1)[0].lower() for part in parsed.query.split('&') if part}
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None or parsed.password is not None
                or parsed.port not in (None, 443)
                or keys & {'api_key', 'access_token', 'password', 'token', 'signature', 'key', 'sig'}):
            raise ValueError
    except (TypeError, ValueError):
        raise BookError('public_https_required') from None


def _fetch(url: str, maximum: int = MAX_DOCUMENT, guard_archive: bool = False,
           anonymous: bool = False, headers: dict | None = None) -> tuple[bytes, str]:
    # For a reading copy, validate each redirect too. In particular, an
    # arbitrary web link may redirect to an Archive loan's OCR or EPUB file.
    # Do not let that route bypass the same public-item check as catalogue UI.
    checked: dict[tuple[str, str], str] = {}
    current = url
    for _ in range(10):
        _public_url(current)
        if guard_archive:
            current = (_guard_archive_url(current, checked, anonymous=True) if anonymous
                       else _guard_archive_url(current, checked))
            _public_url(current)
        options = {'follow_redirects': False} if guard_archive else {}
        if anonymous:
            options['anonymous'] = True
        if headers:
            options['headers'] = headers
        response = net.request('GET', current, stream=True, timeout=(10, 20), **options)
        try:
            target = response.headers.get('Location') if guard_archive and response.status_code in {301, 302, 303, 307, 308} else None
            if target:
                current = urljoin(current, target)
                continue
            response.raise_for_status()
            data = net.read_limited(response, maximum)
            content_type = response.headers.get('content-type', '').lower()
            parsed = urlsplit(current)
            if (guard_archive and parsed.hostname == 'standardebooks.org' and not parsed.query
                    and parsed.path.lower().endswith('.epub') and 'html' in content_type):
                # Standard Ebooks publicly serves a "download started" page
                # with an immediate meta refresh to this same file. Follow
                # only that exact documented-on-page link, not arbitrary HTML,
                # authentication flows, challenges or alternative hosts.
                soup = BeautifulSoup(data, 'html.parser')
                title = soup.title.get_text(' ', strip=True) if soup.title else ''
                refresh = soup.find('meta', attrs={'http-equiv': re.compile('^refresh$', re.I)})
                match = re.fullmatch(r'\s*0\s*;\s*url\s*=\s*(\S+)\s*', str(refresh.get('content', '')), re.I) if refresh else None
                target_url = urljoin(current, match[1]) if match and title.startswith('Your Download Has Started') else ''
                target = urlsplit(target_url)
                if (target.scheme == 'https' and target.hostname == parsed.hostname and target.path == parsed.path
                        and target.query == 'source=download' and not target.fragment):
                    current = target_url
                    continue
            return data, content_type
        finally:
            response.close()
    raise BookError('redirects')


def _fetch_api(url: str, *, anonymous: bool = False) -> bytes:
    """One bounded retry for transient catalogue failures.

    A 429/503 with a short or absent Retry-After and a single timeout are
    worth one retry after a short pause; a long Retry-After is honoured by
    the source pause instead of being waited out inside the search.
    """
    host = (urlsplit(url).hostname or '').lower()
    spacing = _API_SPACING.get(host, 0)
    if spacing and '/metadata/' not in urlsplit(url).path:
        with _api_gate_lock:
            wait_for = _api_last_start.get(host, 0) + spacing - time.monotonic()
            if wait_for > 0:
                time.sleep(wait_for)
            _api_last_start[host] = time.monotonic()
    for attempt in (0, 1):
        try:
            data, _ = _fetch(url, 3_000_000, anonymous=anonymous, headers=API_HEADERS)
            return data
        except Exception as exc:
            if attempt:
                raise
            response = getattr(exc, 'response', None)
            status = getattr(response, 'status_code', 0) if response is not None else 0
            if status in {429, 503}:
                retry = str(response.headers.get('Retry-After', '')).strip()
                if retry.isdigit() and int(retry) > 3:
                    raise
                time.sleep(1.2)
            elif isinstance(exc, requests.Timeout):
                time.sleep(0.6)
            else:
                raise
    raise BookError('source_unavailable')  # pragma: no cover


def _json(url: str, *, anonymous: bool = False) -> dict:
    data = _fetch_api(url, anonymous=anonymous)
    value = json.loads(data)
    if not isinstance(value, dict):
        raise BookError('catalogue_format')
    return value


def _json_list(url: str) -> list:
    data = _fetch_api(url)
    value = json.loads(data)
    if isinstance(value, dict):  # tolerate wrapped variants of the same feed
        value = value.get('items') or value.get('results') or []
    if not isinstance(value, list):
        raise BookError('catalogue_format')
    return value


_gutenberg_client = None


def _gutenberg(query: str, page: int, language: str) -> dict:
    global _gutenberg_client
    from pathlib import Path
    from . import config
    from .gutenberg_catalog import GutenbergClient
    if _gutenberg_client is None:
        with _gutenberg_lock:
            if _gutenberg_client is None:
                _gutenberg_client = GutenbergClient(Path(config.TEMP_ROOT) / 'public-book-catalog')
    return _gutenberg_client.get('https://gutendex.com/books/', {'search': query, 'page': page,
        'copyright': 'false', **({'languages': language} if language else {})})


def warm_up() -> None:
    """Download/index the Gutenberg catalogue before the first search.

    The feed fetch alone can take longer than the combined-search wait, so
    the first library search after every restart used to report Gutenberg
    as timed out even though the catalogue arrived seconds later.
    """
    global _warmed
    with _warm_lock:
        if _warmed:
            return
        _warmed = True
    try:
        _gutenberg('', 1, '')
    except Exception:
        pass  # the first real search retries through the normal path


def _row(source: str, identifier: str, title: str, authors: list, url: str, **extra) -> dict:
    return {'id': source + ':' + str(identifier), 'source': source, 'title': str(title)[:300],
            'authors': [str(author)[:160] for author in authors[:8]], 'url': url,
            'cover_url': '', 'downloads': [], 'access': 'catalogue', **extra}


def work_identity(book: dict) -> str:
    """Same-work key across catalogues ('' when metadata is too thin).

    The same classic arrives from Gutenberg, Archive, Open Library and
    Standard Ebooks at once; showing it four times wasted the page. Title
    terms keep volume numbers, so distinct volumes stay distinct."""
    title_terms = book_search.terms(str(book.get('title') or ''))
    authors = book.get('authors') if isinstance(book.get('authors'), list) else []
    surname = ''
    if authors:
        author_terms = book_search.terms(str(authors[0]))
        surname = author_terms[-1] if author_terms else ''
    if len(title_terms) >= 2 or (title_terms and len(title_terms[0]) >= 5 and surname):
        return 'work:' + ' '.join(title_terms) + '|' + surname
    return ''


def _clean_books(books: list) -> list:
    """Drop internal ranking and cap descriptions: results travel by email
    to low-quota mailboxes, so payload size is part of the design."""
    cleaned = []
    for book in books:
        row = {key: value for key, value in book.items() if key != '_rank'}
        if isinstance(row.get('description'), str):
            row['description'] = row['description'][:700]
        cleaned.append(row)
    return cleaned


def failure_code(exc: Exception) -> str:
    """Stable, non-sensitive reasons for UI diagnostics and safe retries."""
    response = getattr(exc, 'response', None)
    status = getattr(response, 'status_code', 0) if response is not None else 0
    if status:
        return {401: 'source_auth_required', 403: 'source_forbidden', 404: 'source_not_found',
                429: 'source_rate_limited'}.get(status, 'source_unavailable')
    if isinstance(exc, requests.Timeout):
        return 'network_timeout'
    if isinstance(exc, requests.RequestException):
        return 'network_unavailable'
    code = str(getattr(exc, 'code', '') or (str(exc) if isinstance(exc, BookError) else ''))
    allowed = {'invalid_query', 'network_timeout', 'network_unavailable', 'source_temporarily_unavailable', 'source_rate_limited', 'source_unavailable',
               'source_auth_required', 'source_forbidden', 'source_not_found', 'source_restricted',
               'catalogue_format', 'source_response_invalid', 'source_response_limit', 'public_https_required',
               'book_too_large', 'protected_book', 'epub_structure', 'pdf_unavailable_or_limit',
               'pdf_unreadable_pages', 'not_a_book_text', 'not_a_book_pdf', 'not_a_book_epub',
               'not_a_book_html', 'no_readable_text', 'unrecognized_format', 'format', 'identifier', 'redirects',
               'transfer_expired'}
    if code in allowed:
        return code
    if isinstance(exc, ValueError) and str(exc) == 'too_large':
        return 'book_too_large'
    if isinstance(exc, (zipfile.BadZipFile, KeyError, StopIteration, ET.ParseError, DefusedXmlException)):
        return 'epub_structure'
    if isinstance(exc, ValueError) and str(exc) == 'dns':
        return 'network_unavailable'
    if isinstance(exc, ValueError) and str(exc) in {'private_url', 'bad_url'}:
        return 'public_https_required'
    return 'source_unavailable'


def _paused_reason(source: str) -> str:
    with _cache_lock:
        if time.monotonic() < _source_pause.get(source, 0):
            return _source_pause_reason.get(source, 'source_temporarily_unavailable')
    return ''


def _pause_after_http(source: str, exc: Exception, statuses: frozenset[int] = frozenset({403, 429})) -> None:
    response = getattr(exc, 'response', None)
    if response is None or getattr(response, 'status_code', 0) not in statuses:
        return
    retry = str(response.headers.get('Retry-After', '300')).strip()
    if retry.isdigit():
        wait_seconds = int(retry) if len(retry) <= 10 else float('inf')
    else:
        try:
            until = parsedate_to_datetime(retry)
            if until.tzinfo is None:
                until = until.replace(tzinfo=timezone.utc)
            wait_seconds = until.timestamp() - time.time()
        except (TypeError, ValueError, OverflowError):
            wait_seconds = 300
    # Preserve long server-requested waits instead of silently reducing them.
    # Implausibly large values remain paused for this process's lifetime.
    delay = max(60, wait_seconds)
    deadline = float('inf') if delay > 366 * 86400 else time.monotonic() + delay
    with _cache_lock:
        if deadline >= _source_pause.get(source, 0):
            _source_pause[source] = deadline
            _source_pause_reason[source] = failure_code(exc)


def _submit_source(source: str, query: str, page: int, language: str, locale: str, refresh: bool) -> Future | None:
    """Bound and coalesce a provider page, including work still finishing after a timeout."""
    key = (source, query, page, language, locale)
    with _source_lock:
        previous = _source_inflight.get(key)
        if previous and not previous.done():
            return previous
        if previous:
            _source_inflight.pop(key, None)
        slots = _source_slots
        if not slots.acquire(blocking=False):
            return None
        try:
            future = _source_pool.submit(search, source, query, page, language, refresh=refresh, locale=locale)
        except BaseException:
            slots.release()
            raise
        _source_inflight[key] = future

        def release(completed: Future) -> None:
            # The work is already finished. Return capacity before waiting for
            # bookkeeping: another catalogue request may hold _source_lock
            # while submitting several sources and must not see false saturation.
            slots.release()
            with _source_lock:
                if _source_inflight.get(key) is completed:
                    _source_inflight.pop(key, None)

        future.add_done_callback(release)
        return future


def bounded_source_search(source: str, query: str, page: int, language: str, *, refresh: bool, locale: str) -> dict:
    """Wait a bounded time for one provider without launching automatic retries."""
    if source not in SOURCES or source == 'all':
        raise BookError('invalid_query')
    future = _submit_source(source, query, page, language, locale, refresh)
    if future is None:
        raise BookError('source_temporarily_unavailable')
    done, _ = wait([future], timeout=SOURCE_WAIT_SECONDS)
    if future not in done:
        raise requests.Timeout('catalogue wait deadline')
    return future.result()


def search(source: str, query: str, page: int = 1, language: str = '', *, refresh: bool = False,
           locale: str = 'es', source_pages: dict | None = None) -> dict:
    if (source not in SOURCES or not isinstance(query, str) or len(query) > 200 or type(page) is not int
            or not 1 <= page <= 100 or not isinstance(language, str)
            or language and not re.fullmatch(r'[A-Za-z]{2,3}(?:-[A-Za-z]{2})?', language)):
        raise BookError('invalid_query')
    if source_pages is not None:
        if (source != 'all' or type(source_pages) is not dict or set(source_pages) != set(COMBINED_SOURCES)
                or any(value is not None and (type(value) is not int or not 1 <= value <= 100)
                       for value in source_pages.values())):
            raise BookError('invalid_query')
    query, language = query.strip(), language.lower().split('-')[0]
    locale = locale if locale in {'es', 'en'} else 'es'
    cache_key = json.dumps([source, query, page, language, locale, source_pages], sort_keys=True)
    with _cache_lock:
        hit = _cache.get(cache_key)
    if not refresh and hit and time.monotonic() - hit[0] < (hit[2] if len(hit) > 2 else 600):
        return hit[1]
    if source == 'all':
        books, unavailable, errors, warnings = [], [], {}, {}
        requested = source_pages if source_pages is not None else {name: page for name in COMBINED_SOURCES}
        next_pages: dict[str, int | None] = {name: None for name in COMBINED_SOURCES}
        names = [name for name in COMBINED_SOURCES if requested[name] is not None]
        futures = {name: _submit_source(name, query, requested[name], language, locale, refresh) for name in names}
        done, _ = wait([future for future in futures.values() if future is not None], timeout=SOURCE_WAIT_SECONDS)
        for name in names:
            current_page, future = requested[name], futures[name]
            item, error = None, ''
            if future is None:
                error = 'source_temporarily_unavailable'
            elif future not in done:
                error = 'network_timeout'
            else:
                try:
                    item = future.result()
                except Exception as exc:
                    error = failure_code(exc)
            if item is None:
                unavailable.append(name)
                errors[name] = error
                next_pages[name] = current_page  # retry this source, not its next page
            else:
                # Every provider's complete page is included. Slicing each
                # to six silently lost results 7–20 on all later pages.
                books.extend(item['books'])
                warnings.update(item.get('warnings', {}))
                if 'metadata_incomplete' in item.get('warnings', {}).get(name, []):
                    next_pages[name] = current_page  # recover failed records on another explicit click
                elif item.get('more') and current_page < 100:
                    next_pages[name] = current_page + 1
        books.sort(key=lambda book: -int(book.get('_rank', 0)))
        seen, unique = {}, []
        for book in books:
            # Deduplicate the same Archive edition and the same work offered
            # by several catalogues; keep the best-ranked record and merge
            # the other copies' formats into it instead of repeating cards.
            identities = [work_identity(book)]
            if book.get('archive_id'):
                identities.append('archive:' + str(book['archive_id']))
            identities = [value for value in identities if value] or ['row:' + str(book.get('id'))]
            kept = next((seen[value] for value in identities if value in seen), None)
            if kept is None:
                kept = {**book, 'downloads': list(book.get('downloads') or [])}
                unique.append(kept)
            else:
                known = {(item.get('format'), item.get('url')) for item in kept['downloads']}
                for item in book.get('downloads') or []:
                    if (item.get('format'), item.get('url')) not in known and len(kept['downloads']) < 6:
                        kept['downloads'].append(item)
                        known.add((item.get('format'), item.get('url')))
            for value in identities:
                seen[value] = kept
        result = {'books': _clean_books(unique), 'page': page, 'more': any(value is not None for value in next_pages.values()),
                  'source_pages': next_pages, 'unavailable': unavailable, 'source_errors': errors, 'warnings': warnings}
    else:
        if reason := _paused_reason(source):
            raise BookError(reason)
        diagnostics: list[str] = []
        try:
            books, more = _search(source, query, page, language, diagnostics, locale)
        except Exception as exc:
            _pause_after_http(source, exc)
            raise
        books = [book for book in books if book.get('downloads')]
        books.sort(key=lambda book: -int(book.get('_rank', 0)))
        partial_page = 'metadata_incomplete' in diagnostics
        result = {'books': _clean_books(books), 'page': page, 'more': bool(partial_page or (more and page < 100)),
                  'retry_page': page if partial_page else None, 'unavailable': [], 'source_errors': {},
                  'warnings': {source: sorted(set(diagnostics))} if diagnostics else {}}
    # Cache a usable page even when some records could not be checked:
    # re-resolving dozens of Archive metadata calls on every click is what
    # earns the rate limits. A partial page gets a short TTL so a recovered
    # source is not hidden for long; explicit refresh bypasses the cache
    # and still respects provider pauses. Combined failures are not cached.
    # metadata_incomplete pages are retried on the next click by design, so
    # they are never cached; other warnings (unchecked editions) may be.
    if source != 'all' and 'metadata_incomplete' not in result['warnings'].get(source, []) and (result['books'] or not result['warnings']):
        ttl = 180 if result['warnings'] else 600
        with _cache_lock:
            _cache[cache_key] = (time.monotonic(), result, ttl)
            while len(_cache) > 64:
                _cache.pop(next(iter(_cache)))
    elif source == 'all' and not result['unavailable'] and not result['warnings']:
        with _cache_lock:
            _cache[cache_key] = (time.monotonic(), result, 600)
            while len(_cache) > 64:
                _cache.pop(next(iter(_cache)))
    return result


def _search(source: str, query: str, page: int, language: str, diagnostics: list[str] | None = None, locale: str = 'es') -> tuple[list, bool]:
    diagnostics = diagnostics if diagnostics is not None else []
    books = []
    if source == 'gutenberg':
        data = _gutenberg(query, page, language)
        if data.get('partial_results'):
            diagnostics.append('metadata_incomplete')
        if data.get('catalog_stale'):
            diagnostics.append('catalog_stale')
        for row in data.get('results', [])[:24]:
            if not isinstance(row, dict) or row.get('copyright') is not False or type(row.get('id')) is not int:
                continue
            formats = row.get('formats') if isinstance(row.get('formats'), dict) else {}
            downloads = [{'format': 'txt' if mime.startswith('text/plain') else 'epub', 'url': url}
                         for mime, url in list(formats.items())[:24]
                         if isinstance(mime, str) and mime.startswith(('text/plain', 'application/epub+zip'))
                         and isinstance(url, str) and url.startswith('https://')][:6]
            authors = [a.get('name', '') for a in row.get('authors', []) if isinstance(a, dict)]
            rank = book_search.relevance(query, row.get('title', ''), authors, row.get('subjects', []))
            rank += book_search.language_bonus(row.get('languages', []), locale)
            books.append(_row(source, str(row['id']), row.get('title', ''), authors,
                              f"https://www.gutenberg.org/ebooks/{row['id']}", downloads=downloads,
                              cover_url=formats.get('image/jpeg', '') if isinstance(formats.get('image/jpeg', ''), str) else '', access='public_domain_us',
                              languages=row.get('languages', []), _rank=max(0, rank)))
        return books, bool(data.get('next'))
    if source == 'openlibrary':
        # Open Library returns works, not a guarantee that the first Archive
        # edition is public. Ask for public works, then check each chosen item.
        key_terms = book_search.primary(query)
        expression = ('(' + ' '.join('"' + word + '"' for word in key_terms) + ')' if key_terms else '(subject:literature)') + ' AND ebook_access:public'
        params = {'q': expression, 'page': page, 'limit': 20, 'lang': language or locale,
                  'fields': 'key,title,author_name,first_publish_year,cover_i,ebook_access,ia,subject,language'}
        data = _json('https://openlibrary.org/search.json?' + urlencode(params))
        candidates = []
        for row in data.get('docs', [])[:20]:
            if not isinstance(row, dict) or row.get('ebook_access') != 'public':
                continue
            key = str(row.get('key', '')).rsplit('/', 1)[-1]
            if not re.fullmatch(r'OL\d+W', key):
                continue
            authors = row.get('author_name') if isinstance(row.get('author_name'), list) else []
            rank = book_search.relevance(query, row.get('title', ''), authors, row.get('subject', []))
            if rank < 0:
                continue
            rank += book_search.language_bonus(row.get('language', []), locale)
            identifiers = row.get('ia') if isinstance(row.get('ia'), list) else []
            identifiers = [str(item) for item in identifiers if re.fullmatch(r'[\w.-]{1,160}', str(item))]
            # Prefer a Gutenberg edition when the work lists one, but still
            # verify its current metadata and every file before offering it.
            identifiers.sort(key=lambda item: not item.lower().endswith('gut'))
            if not identifiers:
                continue
            cover = row.get('cover_i')
            item = _row(source, key, row.get('title', ''), authors, 'https://openlibrary.org/works/' + key,
                        cover_url=f'https://covers.openlibrary.org/b/id/{cover}-M.jpg' if type(cover) is int else '',
                        access='public_metadata_check', year=row.get('first_publish_year'), _rank=rank)
            candidates.append((item, identifiers[:2], len(identifiers) > 2))

        def resolve(candidate):
            item, identifiers, more_editions = candidate
            failed = False
            for identifier in identifiers:
                try:
                    downloads = archive_download(identifier, expected_title=item['title'], expected_authors=item['authors'])
                    if downloads:
                        return {**item, 'archive_id': identifier, 'downloads': downloads, 'title_checked': True}, failed, False
                except Exception as exc:
                    failed = True
                    if failure_code(exc) in {'source_rate_limited', 'source_forbidden', 'source_auth_required'}:
                        break
            return None, failed, more_editions and not failed

        candidates.sort(key=lambda candidate: -candidate[0]['_rank'])
        resolved, timed_out = _resolve_bounded(resolve, candidates[:12], max_workers=4)
        for item, failed, unchecked in resolved:
            if item:
                books.append(item)
            if failed:
                diagnostics.append('metadata_incomplete')
            if unchecked:
                diagnostics.append('editions_unchecked')
        if timed_out:
            diagnostics.append('metadata_incomplete')
        return books, page * 20 < int(data.get('numFound', data.get('num_found', 0)) or 0)
    if source == 'google':
        data = _json('https://www.googleapis.com/books/v1/volumes?' + urlencode({'q': query or 'public domain', 'filter': 'free-ebooks', 'projection': 'lite', 'maxResults': 40, 'startIndex': (page - 1) * 40}))
        for row in data.get('items', [])[:40]:
            volume, access = row.get('volumeInfo', {}), row.get('accessInfo', {})
            identifier = str(row.get('id', ''))
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', identifier):
                continue
            downloads = []
            for format in ['pdf', 'epub']:
                url = access.get(format, {}).get('downloadLink', '')
                if isinstance(url, str) and url.startswith('https://'):
                    downloads.append({'format': format, 'url': url})
            cover = str(volume.get('imageLinks', {}).get('thumbnail', '')).replace('http://', 'https://', 1)
            rank = book_search.relevance(query, volume.get('title', ''), volume.get('authors', []), volume.get('categories', []))
            if rank < 0:
                continue
            rank += book_search.language_bonus(volume.get('language', ''), locale)
            books.append(_row(source, identifier, volume.get('title', ''), volume.get('authors', []),
                              'https://books.google.com/books?id=' + identifier, cover_url=cover,
                              downloads=downloads, access=str(access.get('accessViewStatus', 'catalogue')),
                              description=str(volume.get('description', ''))[:3000], _rank=rank))
        return books, page * 40 < int(data.get('totalItems', 0))
    if source == 'archive':
        # Search relevant metadata, not full text with implicit ORs. The latter
        # returned CIA bulletins for "tutorial de python". Stable popularity
        # ordering gives Archive a deterministic provider page before filtering.
        key_terms = book_search.primary(query) or ['literature']
        clauses = [f'(title:("{word}") OR creator:("{word}") OR subject:("{word}"))' for word in key_terms]
        expression = 'mediatype:texts AND ' + ' AND '.join(clauses)
        params = [('q', expression), ('output', 'json'), ('rows', '30'), ('page', str(page)),
                  ('sort[]', 'downloads desc'), ('sort[]', 'identifier asc'), ('fl[]', 'identifier'), ('fl[]', 'title'),
                  ('fl[]', 'creator'), ('fl[]', 'subject'), ('fl[]', 'language'), ('fl[]', 'licenseurl')]
        data = _json('https://archive.org/advancedsearch.php?' + urlencode(params))
        response = data.get('response', {})
        for row in response.get('docs', [])[:30]:
            if not isinstance(row, dict):
                continue
            identifier = str(row.get('identifier', ''))
            if not re.fullmatch(r'[\w.-]{1,160}', identifier):
                continue
            author = row.get('creator', [])
            author = author if isinstance(author, list) else [author]
            rank = book_search.relevance(query, row.get('title', ''), author, row.get('subject', []))
            if rank < 0:
                continue
            rank += book_search.language_bonus(row.get('language', []), locale)
            books.append(_row(source, identifier, row.get('title', ''), author,
                              'https://archive.org/details/' + quote(identifier),
                              cover_url='https://archive.org/services/img/' + quote(identifier), access='check_provider',
                              archive_id=identifier, _rank=rank))
        # A catalogue id is not evidence of an available download. Resolve
        # bounded public metadata and omit loans/restricted/unsupported records.
        def resolve(book):
            try:
                downloads = archive_download(book['archive_id'])
                return ({**book, 'downloads': downloads} if downloads else None), False
            except Exception:
                return None, True
        books.sort(key=lambda book: -book['_rank'])
        resolved, timed_out = _resolve_bounded(resolve, books[:18], max_workers=4)
        if timed_out or any(failed for _, failed in resolved):
            diagnostics.append('metadata_incomplete')
        return [book for book, _ in resolved if book], page * 30 < int(response.get('numFound', 0) or 0)
    if source == 'standard':
        # The old /opds/all feed redirects to a members-only feed. The public
        # website provides its own search; use it without credentials or
        # attempting to get around the feed restriction.
        params = {'query': query, 'page': page, 'per-page': 24}
        html, _ = _fetch('https://standardebooks.org/ebooks?' + urlencode(params), 3_000_000)
        soup = BeautifulSoup(html, 'html.parser')
        listing = soup.select_one('ol.ebooks-list')
        if listing is None:
            if 'no ebooks matched your filters' in soup.get_text(' ', strip=True).casefold():
                return [], False
            raise BookError('catalogue_format')
        candidates = []
        for node in listing.select(':scope > li')[:24]:
            path = str(node.get('about') or '')
            parts = path.split('/')
            if (len(parts) < 4 or parts[:2] != ['', 'ebooks'] or
                    any(not re.fullmatch(r'[A-Za-z0-9._~-]+', part) or part in {'.', '..'} for part in parts[2:])):
                continue
            title_node = node.select_one('p:not(.author) [property="schema:name"]')
            title = title_node.get_text(' ', strip=True) if title_node else ''
            authors = [author.get_text(' ', strip=True) for author in node.select('p.author [property="schema:name"]')]
            rank = book_search.relevance(query, title, authors)
            if not title or rank < 0:
                continue
            url = 'https://standardebooks.org' + path
            image = node.select_one('img[src]')
            cover = urljoin(url, str(image.get('src', ''))) if image else ''
            if urlsplit(cover).hostname != 'standardebooks.org' or not cover.startswith('https://'):
                cover = ''
            candidates.append(_row(source, hashlib.sha256(url.encode()).hexdigest()[:24], title, authors, url,
                                   cover_url=cover, access='public_domain_us', _rank=rank))

        def resolve(book):
            try:
                details, _ = _fetch(book['url'], 3_000_000)
                page_soup = BeautifulSoup(details, 'html.parser')
                prefix = urlsplit(book['url']).path.rstrip('/') + '/downloads/'
                downloads = []
                for link in page_soup.select('a[href]'):
                    url = urljoin(book['url'], str(link.get('href') or ''))
                    parsed = urlsplit(url)
                    if (parsed.scheme == 'https' and parsed.hostname == 'standardebooks.org' and
                            parsed.path.startswith(prefix) and parsed.path.lower().endswith('.epub') and
                            not parsed.query and not parsed.fragment):
                        downloads.append({'format': 'epub', 'url': url})
                # Prefer the ordinary compatible EPUB, then other public editions.
                downloads.sort(key=lambda item: ('_advanced.epub' in item['url'] or '.kepub.epub' in item['url']))
                return ({**book, 'downloads': downloads[:3]} if downloads else None), False
            except Exception:
                return None, True

        resolved, timed_out = _resolve_bounded(resolve, candidates, max_workers=5)
        if timed_out or any(failed for _, failed in resolved):
            diagnostics.append('metadata_incomplete')
        nav = soup.select_one('nav.pagination')
        next_link = next((link for link in nav.select('a') if link.get_text(' ', strip=True).casefold() == 'next'), None) if nav else None
        return [book for book, _ in resolved if book], bool(next_link and next_link.get('href') and next_link.get('aria-disabled') != 'true')
    if source == 'openalex':
        flt = 'type:book|book-chapter,open_access.is_oa:true'
        if language in {'es', 'en', 'fr', 'pt'}:
            flt += f',language:{language}'
        params = {
            'search': query or 'literature',
            'filter': flt,
            'per-page': 25,
            'page': page,
            'select': 'id,title,authorships,publication_year,language,open_access,best_oa_location,primary_location,locations,abstract_inverted_index',
        }
        data = _json('https://api.openalex.org/works?' + urlencode(params))
        for row in (data.get('results') or [])[:25]:
            if not isinstance(row, dict):
                continue
            oid = str(row.get('id', '')).rsplit('/', 1)[-1]
            title = str(row.get('title') or '').strip()
            if not oid or not title:
                continue
            downloads = _openalex_pdf_urls(row)
            if not downloads:
                continue
            authors = [
                str(((a.get('author') or {}).get('display_name') or '')).strip()
                for a in (row.get('authorships') or [])[:8]
                if isinstance(a, dict) and ((a.get('author') or {}).get('display_name'))
            ]
            desc = _openalex_abstract(row.get('abstract_inverted_index'))
            rank = book_search.relevance(query, title, authors, extra=desc)
            if rank < 0:
                continue
            lang = str(row.get('language') or '').lower()[:5]
            rank += book_search.language_bonus([lang] if lang else [], locale)
            record_url = str(row.get('id') or '')
            if not record_url.startswith('https://'):
                record_url = 'https://openalex.org/' + quote(oid, safe='')
            books.append(_row(
                source, oid, title, authors, record_url,
                downloads=downloads, access='open_access',
                year=row.get('publication_year'),
                languages=[lang] if lang else [],
                description=desc, _rank=max(0, rank),
            ))
        total = int(((data.get('meta') or {}).get('count')) or 0)
        return books, page * 25 < total
    if source == 'arxiv':
        key_terms = book_search.primary(query)
        expr = ' AND '.join(f'all:{word}' for word in key_terms[:6]) if key_terms else 'all:introduction'
        params = {
            'search_query': expr,
            'start': (page - 1) * 20,
            'max_results': 20,
            'sortBy': 'relevance',
            'sortOrder': 'descending',
        }
        raw_xml, _ = _fetch('https://export.arxiv.org/api/query?' + urlencode(params), 2_000_000)
        root = ET.fromstring(raw_xml)
        ns = {'a': 'http://www.w3.org/2005/Atom', 'o': 'http://a9.com/-/spec/opensearch/1.1/'}
        for entry in root.findall('a:entry', ns)[:20]:
            entry_id = str(entry.findtext('a:id', '', ns) or '').strip()
            aid = entry_id.rsplit('/abs/', 1)[-1].strip() if '/abs/' in entry_id else ''
            if not aid or not re.fullmatch(r'[A-Za-z0-9._/-]{3,60}', aid) or '..' in aid:
                continue
            title = re.sub(r'\s+', ' ', str(entry.findtext('a:title', '', ns) or '')).strip()
            summary = re.sub(r'\s+', ' ', str(entry.findtext('a:summary', '', ns) or '')).strip()
            if not title:
                continue
            authors = [
                re.sub(r'\s+', ' ', str(node.text or '')).strip()
                for node in entry.findall('a:author/a:name', ns)[:8]
                if (node.text or '').strip()
            ]
            rank = book_search.relevance(query, title, authors, extra=summary)
            if rank < 0:
                continue
            published = str(entry.findtext('a:published', '', ns) or '')[:4]
            year = int(published) if published.isdigit() else None
            pdf_url = f'https://arxiv.org/pdf/{aid}.pdf'
            abs_url = f'https://arxiv.org/abs/{aid}'
            books.append(_row(
                source, aid.replace('/', '_'), title, authors, abs_url,
                downloads=[{'format': 'pdf', 'url': pdf_url}],
                access='open_access', year=year, languages=['en'],
                description=summary[:2000], _rank=max(0, rank),
            ))
        total_node = root.findtext('o:totalResults', '0', ns)
        total = int(total_node) if str(total_node).isdigit() else 0
        return books, page * 20 < total
    if source == 'wikisource':
        language = 'en' if (language or locale) == 'en' else 'es'
        params = {'action': 'query', 'generator': 'search', 'gsrsearch': query or 'libro', 'gsrnamespace': 0,
                  'gsrlimit': 20, 'gsroffset': (page - 1) * 20, 'prop': 'extracts', 'exintro': 1, 'explaintext': 1, 'format': 'json'}
        data = _json('https://' + language + '.wikisource.org/w/api.php?' + urlencode(params))
        rows = data.get('query', {}).get('pages', {})
        for row in rows.values():
            identifier = row.get('pageid')
            if type(identifier) is not int or identifier < 1:
                continue
            title = str(row.get('title', ''))
            if not title or '/' in title:
                continue  # chapter subpage, not the whole work
            url = 'https://' + language + '.wikisource.org/wiki/' + quote(title.replace(' ', '_'))
            rank = book_search.relevance(query, title, extra=row.get('extract', ''))
            if rank < 0:
                continue
            # WS Export (Wikimedia) generates a real EPUB of the work,
            # subpages included; an HTML reading page is not a book file.
            epub = ('https://ws-export-app.wmcloud.org/?' + urlencode(
                {'format': 'epub-3', 'lang': language, 'page': title.replace(' ', '_')}))
            books.append(_row(source, str(identifier), title, [], url, languages=[language],
                downloads=[{'format': 'epub', 'url': epub}], access='open_access',
                description=str(row.get('extract', ''))[:1500], _rank=rank))
        return books, bool(data.get('continue'))
    if source == 'doab':
        # DOAB indexes 100k+ peer-reviewed open-access books (many in
        # Spanish) and exposes a keyless DSpace REST search. Metadata is
        # CC0; a record only becomes a card with a confirmed public file.
        params = {'query': query or 'literature', 'limit': 12,
                  'offset': (page - 1) * 12, 'expand': 'metadata'}
        items = _json_list('https://directory.doabooks.org/rest/search?' + urlencode(params))
        candidates = []
        for item in items[:20]:
            if not isinstance(item, dict):
                continue
            metadata: dict[str, list[str]] = {}
            for field in item.get('metadata') or []:
                if isinstance(field, dict) and field.get('key') and field.get('value'):
                    metadata.setdefault(str(field['key']), []).append(str(field['value']))
            title = (metadata.get('dc.title') or [str(item.get('name') or '')])[0].strip()
            handle = str(item.get('handle') or '').strip()
            if not title or not re.fullmatch(r'[\w./-]{3,120}', handle):
                continue
            authors = (metadata.get('dc.contributor.author') or []) + \
                (metadata.get('dc.contributor.editor') or [])
            abstract = (metadata.get('dc.description.abstract') or [''])[0]
            subjects = metadata.get('dc.subject') or []
            rank = book_search.relevance(query, title, authors, subjects, extra=abstract)
            if rank < 0:
                continue
            languages = [value.lower().split('-')[0] for value in
                         metadata.get('dc.language.iso') or metadata.get('dc.language') or []]
            rank += book_search.language_bonus(languages, locale)
            year_text = (metadata.get('dc.date.issued') or [''])[0][:4]
            downloads = []
            for key, values in metadata.items():
                if 'download' not in key and key not in {'dc.identifier.uri', 'oapen.identifier.uri'}:
                    continue
                for value in values:
                    path = urlsplit(value).path.lower()
                    fmt = 'pdf' if path.endswith('.pdf') else 'epub' if path.endswith('.epub') else ''
                    if fmt and value.startswith('https://'):
                        try:
                            _public_url(value)
                        except BookError:
                            continue
                        if value not in [d['url'] for d in downloads]:
                            downloads.append({'format': fmt, 'url': value})
            record = 'https://directory.doabooks.org/handle/' + quote(handle, safe='/')
            candidates.append(_row(source, handle.replace('/', '_'), title, authors, record,
                                   downloads=downloads[:4], access='open_access',
                                   year=int(year_text) if year_text.isdigit() else None,
                                   languages=languages, description=abstract[:1500],
                                   _rank=max(0, rank)))

        def resolve(book):
            if book['downloads']:
                return book, False
            try:
                html, _ = _fetch(book['url'], 3_000_000)
                soup = BeautifulSoup(html, 'html.parser')
                found = []
                for link in soup.select('a[href]'):
                    url = urljoin(book['url'], str(link.get('href') or ''))
                    parsed = urlsplit(url)
                    path = parsed.path.lower()
                    fmt = 'pdf' if path.endswith('.pdf') else 'epub' if path.endswith('.epub') else ''
                    if not fmt or parsed.scheme != 'https':
                        continue
                    try:
                        _public_url(url)
                    except BookError:
                        continue
                    if url not in [d['url'] for d in found]:
                        found.append({'format': fmt, 'url': url})
                return ({**book, 'downloads': found[:4]} if found else None), False
            except Exception:
                return None, True

        resolved, timed_out = _resolve_bounded(resolve, candidates, max_workers=3)
        if timed_out or any(failed for _, failed in resolved):
            diagnostics.append('metadata_incomplete')
        return [book for book, _ in resolved if book], len(items) >= 12
    if source == 'semanticscholar':
        # Semantic Scholar's keyless graph API, restricted to books and book
        # sections with a public PDF: a huge enriched base without letting
        # ordinary journal papers flood the library.
        params = {'query': query or 'literature', 'offset': (page - 1) * 20, 'limit': 20,
                  'fields': 'title,authors,year,abstract,url,openAccessPdf,publicationTypes,fieldsOfStudy,venue',
                  'publicationTypes': 'Book,BookSection'}
        data = _json('https://api.semanticscholar.org/graph/v1/paper/search?'
                     + urlencode(params) + '&openAccessPdf')
        for row in (data.get('data') or [])[:20]:
            if not isinstance(row, dict):
                continue
            types = row.get('publicationTypes') or []
            if types and not ({'Book', 'BookSection'} & set(types)):
                continue
            title = str(row.get('title') or '').strip()
            pdf = row.get('openAccessPdf') if isinstance(row.get('openAccessPdf'), dict) else {}
            pdf_url = str(pdf.get('url') or '')
            identifier = str(row.get('paperId') or '')
            if not title or not re.fullmatch(r'[A-Za-z0-9]{8,64}', identifier):
                continue
            try:
                _public_url(pdf_url)
            except BookError:
                continue
            authors = [str(a.get('name') or '').strip() for a in row.get('authors') or []
                       if isinstance(a, dict) and str(a.get('name') or '').strip()]
            abstract = str(row.get('abstract') or '')
            subjects = [str(value) for value in row.get('fieldsOfStudy') or [] if value]
            rank = book_search.relevance(query, title, authors, subjects,
                                         extra=abstract + ' ' + str(row.get('venue') or ''))
            if rank < 0:
                continue
            record = str(row.get('url') or '')
            if not record.startswith('https://'):
                record = 'https://www.semanticscholar.org/paper/' + identifier
            books.append(_row(source, identifier, title, authors, record,
                              downloads=[{'format': 'pdf', 'url': pdf_url}],
                              access='open_access', year=row.get('year'),
                              description=abstract[:1500], _rank=max(0, rank)))
        total = int(data.get('total') or 0)
        return books, page * 20 < total
    if source == 'web':
        web_language = 'en' if (language or locale) == 'en' else 'es'
        search_query = query + (' free ebook' if web_language == 'en' else ' libro gratis')
        results = tools.search(search_query, web_language, limit=WEB_RESULT_LIMIT + 1)
        if not results:
            if tools.search_limited():
                raise BookError('source_rate_limited')
            # The shared search interface can return [] for either a genuine
            # empty query or transport/provider failure; do not invent which.
            diagnostics.append('search_empty_or_unavailable')
        candidates = []
        for item in results:
            url = str(item.url)
            try:
                _public_url(url)
            except BookError:
                continue
            rank = book_search.relevance(query, item.title, extra=str(item.snippet) + ' ' + urlsplit(url).path)
            if rank < 0:
                continue
            suffix = urlsplit(url).path.rsplit('.', 1)[-1].lower()
            format = suffix if suffix in {'txt', 'epub', 'pdf', 'html', 'htm'} else 'auto'
            candidates.append(_row(source, hashlib.sha256(url.encode()).hexdigest()[:24], item.title, [], url,
                                   downloads=[{'format': format, 'url': url}], description=item.snippet,
                                   access='verify_rights', verification='candidate', _rank=rank))
        candidates.sort(key=lambda book: -book['_rank'])
        total = min(len(candidates), WEB_RESULT_LIMIT)
        candidates = candidates[(page - 1) * WEB_PAGE_SIZE:min(page * WEB_PAGE_SIZE, WEB_RESULT_LIMIT)]

        def resolve(book):
            reference = _archive_reference(book['url'])
            host = (urlsplit(book['url']).hostname or '').lower()
            if not reference:
                # Never turn an unrecognised Archive file route into a way
                # around the loan/DRM metadata check.
                if host == 'archive.org' or host.endswith('.archive.org'):
                    return None, False
                return book, False
            identifier, filename = reference
            try:
                downloads = archive_download(identifier)
                if not downloads and filename:
                    downloads = archive_download(identifier, filename=filename)
                return ({**book, 'archive_id': identifier, 'downloads': downloads, 'metadata_checked': True} if downloads else None), False
            except Exception:
                return None, True

        with ThreadPoolExecutor(max_workers=3) as pool:
            resolved = list(pool.map(resolve, candidates))
        if any(failed for _, failed in resolved):
            diagnostics.append('metadata_incomplete')
        available = [book for book, _ in resolved if book]
        return available, page * WEB_PAGE_SIZE < total
    raise BookError('source')


def _file_family(name: str) -> str:
    """Normalize common derivative suffixes, not proof of bibliographic identity."""
    stem = book_search.fold(name.rsplit('/', 1)[-1])
    while True:
        shorter = re.sub(r'(?:\.(?:txt|epub|pdf)|[-_.](?:djvu|bw|text|ocr|images|noimages|advanced|kepub)(?:[-_]3)?)$', '', stem)
        if shorter == stem:
            break
        stem = shorter
    return re.sub(r'[^\w]+', '', stem)


def same_file_family(left: str, right: str) -> bool:
    """Conservatively recognize two variants in the same public file directory."""
    try:
        a, b = urlsplit(left), urlsplit(right)
        if (a.scheme != 'https' or b.scheme != 'https' or not a.hostname or a.hostname != b.hostname
                or a.port != b.port or a.username is not None or b.username is not None
                or a.password is not None or b.password is not None or a.query or b.query):
            return False
        first, second = unquote(a.path), unquote(b.path)
        if any(part in {'.', '..'} for path in (first, second) for part in path.split('/')):
            return False
        return first.rpartition('/')[0] == second.rpartition('/')[0] and bool(_file_family(first)) and _file_family(first) == _file_family(second)
    except (TypeError, ValueError, UnicodeError):
        return False


def _archive_reference(url: str) -> tuple[str, str] | None:
    """Identify public Archive catalogue/file routes, including official mirrors."""
    parsed = urlsplit(url)
    host = (parsed.hostname or '').lower().rstrip('.')
    if host != 'archive.org' and not host.endswith('.archive.org'):
        return None
    try:
        path = unquote(parsed.path, errors='strict')
    except (ValueError, UnicodeError):
        return None
    parts = path.lstrip('/').split('/')
    if len(parts) >= 2 and parts[0] in {'details', 'download'}:
        identifier, filename = parts[1], '/'.join(parts[2:]) if parts[0] == 'download' else ''
    elif (re.fullmatch(r'(?:ia|dn)[0-9]+(?:\.[a-z]{2})?\.archive\.org', host) and len(parts) >= 4
          and parts[0].isdigit() and parts[1] == 'items'):
        identifier, filename = parts[2], '/'.join(parts[3:])
    else:
        return None
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,160}', identifier) or identifier in {'.', '..'}:
        return None
    if filename and (any(part in {'', '.', '..'} for part in filename.split('/')) or '\\' in filename
                     or re.search(r'[\x00-\x1f\x7f]', filename)):
        return None
    return identifier, filename


def _archive_restricted(data: dict) -> bool:
    metadata = data.get('metadata', {})
    truthy = {'1', 'true', 'yes', 'on'}
    if not isinstance(metadata, dict):
        return True
    def flagged(value) -> bool:
        if isinstance(value, (list, tuple, set)):
            return any(flagged(item) for item in value)
        return value is True or (isinstance(value, (int, float)) and value == 1) or str(value).strip().lower() in truthy
    for key in ('access-restricted-item', 'is_restricted', 'is_dark', 'lending_enabled'):
        if any(flagged(container.get(key, '')) for container in (data, metadata)):
            return True
    collections = []
    for key in ('collection', 'collection_set', 'collection_added'):
        value = metadata.get(key, [])
        collections.extend(value if isinstance(value, list) else [value])
    if any(any(flag in str(value).lower() for flag in ('borrow', 'printdisabled', 'inlibrary', 'lending')) for value in collections):
        return True
    identifiers = metadata.get('external-identifier', [])
    identifiers = identifiers if isinstance(identifiers, list) else [identifiers]
    if any(re.search(r'(?i)\burn:(?:lcp|acs\d*):', str(value)) for value in identifiers):
        return True
    return False


def _archive_metadata(identifier: str, *, anonymous: bool = False) -> dict:
    with _archive_gate:
        # Open Library, Archive and web candidates share this endpoint. Once
        # it returns 429, stop queued metadata requests as well as refreshes;
        # an item-specific 403 does not imply a provider-wide embargo.
        if reason := _paused_reason('archive'):
            raise BookError(reason)
        try:
            url = 'https://archive.org/metadata/' + quote(identifier, safe='')
            return _json(url, anonymous=True) if anonymous else _json(url)
        except Exception as exc:
            _pause_after_http('archive', exc, frozenset({429}))
            raise


def _archive_file_private(file: dict) -> bool:
    raw = file.get('private', '')
    return raw is True or str(raw).strip().lower() in {'true', '1', 'yes', 'on'} or (
        isinstance(raw, list) and any(str(v).strip().lower() in {'true', '1', 'yes', 'on'} for v in raw))


def archive_download(identifier: str, *, filename: str | None = None, expected_title: str = '',
                     expected_authors: list | None = None, anonymous: bool = False) -> list[dict]:
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,160}', identifier) or identifier in {'.', '..'}:
        raise BookError('identifier')
    data = _archive_metadata(identifier, anonymous=anonymous)
    metadata = data.get('metadata', {})
    # A file list with missing item metadata is not enough to confirm that
    # this is a publicly readable text item. Fail closed on malformed data.
    if (_archive_restricted(data) or metadata.get('mediatype') != 'texts'
            or (metadata.get('identifier') and metadata['identifier'] != identifier)):
        return []
    if expected_title and not book_search.same_edition(expected_title, metadata.get('title'),
                                                       expected_authors or [], metadata.get('creator')):
        return []  # an Open Library work can contain an unrelated IA identifier
    candidates = []
    for file in data.get('files', [])[:1000]:
        if not isinstance(file, dict):
            continue
        name = str(file.get('name', ''))
        private = _archive_file_private(file)
        if (private or not name or '\\' in name or any(part in {'', '.', '..'} for part in name.split('/'))
                or re.search(r'[\x00-\x1f\x7f]', name) or (filename is None and '/' in name)):
            continue
        if filename is not None and name not in {filename, filename.replace('+', ' ')}:
            continue
        lower = name.lower()
        format = 'txt' if lower.endswith('.txt') else 'epub' if lower.endswith('.epub') else 'pdf' if lower.endswith('.pdf') else ''
        if not format or 'encrypt' in str(file.get('format', '')).lower():
            continue
        if format == 'txt' and re.search(r'(?:^|/)(?:readme|license|licence|changelog|faq)(?:[._ -]|$)', lower):
            continue
        size = str(file.get('size', ''))
        if size.isdigit() and (len(size) > 12 or int(size) > MAX_DOCUMENT):
            continue
        candidates.append({'format': format, 'url': 'https://archive.org/download/' + quote(identifier, safe='') + '/' + quote(name, safe='/')})
    if filename is None:
        candidates = [item for item in candidates if _file_family(unquote(urlsplit(item['url']).path))]
        roots = {_file_family(unquote(urlsplit(item['url']).path)) for item in candidates}
        title = book_search.fold(metadata.get('title', ''))
        collection_title = re.search(r'\b(?:ebooks|books|libros|coleccion|collection|recopilacion|compilation)\b', title)
        # A small collection can also contain unrelated books. Only select a
        # family when the item identifier or title identifies exactly one;
        # otherwise don't let the UI pick an arbitrary TXT as this record.
        if len(roots) > 1:
            if collection_title:
                return []
            expected = {_file_family(identifier + '.txt'), _file_family(title + '.txt')}
            matching = roots & expected
            if len(matching) != 1:
                return []
            selected = next(iter(matching))
            candidates = [item for item in candidates if _file_family(unquote(urlsplit(item['url']).path)) == selected]
    # If a malformed search link uses '+' for spaces, only repair it when the
    # provider's actual metadata names exactly one matching public file.
    if filename is not None and len(candidates) > 1:
        exact = [item for item in candidates if unquote(urlsplit(item['url']).path).endswith('/' + filename)]
        if len(exact) == 1:
            candidates = exact
        else:
            return []
    order = {'pdf': 0, 'epub': 1, 'txt': 2}
    ordered = sorted(candidates, key=lambda item: (order[item['format']], item['url']))
    # Always preserve the first file of each available format (PDF first, then EPUB & TXT)
    # before filling up to 6 entries so users can freely choose PDF, EPUB or TXT.
    picked: list[dict] = []
    seen_fmt: set[str] = set()
    seen_url: set[str] = set()
    for item in ordered:
        if item['format'] not in seen_fmt:
            picked.append(item)
            seen_fmt.add(item['format'])
            seen_url.add(item['url'])
    for item in ordered:
        if len(picked) >= 6:
            break
        if item['url'] not in seen_url:
            picked.append(item)
            seen_url.add(item['url'])
    return sorted(picked, key=lambda item: (order[item['format']], item['url']))


def guard_download_url(url: str, checked: dict[tuple[str, str], str] | None = None) -> str:
    """Anti-loan guard for the real download route, whatever the URL source.

    Every file download (catalogue token, legacy mini-app, generic chat
    link, persisted queue job) passes through here before bytes are
    fetched, and again on each redirect target. Archive files are only
    allowed when current metadata confirms a public, unrestricted text
    item with exactly that file; the canonical public URL is returned.
    Non-Archive URLs (Gutenberg, Standard Ebooks, arXiv, ...) pass
    unchanged. Metadata failures fail closed with a stable code instead
    of letting an unverifiable Archive file through.
    """
    try:
        return _guard_archive_url(url, {} if checked is None else checked)
    except BookError:
        raise
    except Exception as exc:
        raise BookError(failure_code(exc)) from None


def _guard_archive_url(url: str, checked: dict[tuple[str, str], str], *, anonymous: bool = False) -> str:
    parsed = urlsplit(url)
    host = (parsed.hostname or '').lower().rstrip('.')
    if host != 'archive.org' and not host.endswith('.archive.org'):
        return url
    # Reader/loan surfaces serve page images and OCR of restricted items
    # without naming a downloadable file, so no metadata check can clear
    # them. Public books are fetched through /download/ instead.
    if re.match(r'(?i)/(?:stream|embed|BookReader)/|/services/loans(?:/|$)', parsed.path):
        raise BookError('source_restricted')
    reference = _archive_reference(url)
    if not reference:
        if re.search(r'(?i)(?:/download/|/items/|\.(?:txt|epub|pdf)(?:$|/))', parsed.path):
            raise BookError('source_restricted')
        return url  # A catalogue page can only be saved as a labelled HTML page.
    identifier, filename = reference
    if not filename:
        return url
    key = (identifier, filename)
    if key not in checked:
        # Anti-loan semantics, not catalogue quality: any file the item
        # metadata lists as public (not private, not encrypted) on an
        # unrestricted item may download, book or not, any size. A loan
        # or restricted item, a private/encrypted file, or a file the
        # metadata does not name at all fails closed.
        data = _archive_metadata(identifier, anonymous=anonymous)
        metadata = data.get('metadata', {})
        if (not isinstance(metadata, dict) or not metadata or _archive_restricted(data)
                or (metadata.get('identifier') and metadata['identifier'] != identifier)):
            raise BookError('source_restricted')
        names = []
        for file in data.get('files', [])[:1000]:
            if not isinstance(file, dict):
                continue
            name = str(file.get('name', ''))
            if name not in {filename, filename.replace('+', ' ')}:
                continue
            if (_archive_file_private(file) or 'encrypt' in str(file.get('format', '')).lower()
                    or name.lower().endswith(('.lcp', '.acsm'))):
                raise BookError('source_restricted')
            names.append(name)
        if len(set(names)) != 1:
            raise BookError('source_restricted')
        canonical = ('https://archive.org/download/' + quote(identifier, safe='')
                     + '/' + quote(names[0], safe='/'))
        checked[key] = canonical
        checked[(identifier, names[0])] = canonical
    canonical = checked[key]
    actual = _archive_reference(canonical)
    return canonical if actual and actual[1] != filename else url
