"""Web search, news and reader improvements tested with synthetic responses; no network or paid calls."""
from __future__ import annotations

import copy
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from michiflin import miniapp, net, reader, tools, web


class McpResponse:
    def __init__(self, status=200, value=None, *, sse=True, headers=None, raw_bytes=None):
        self.status_code = status
        self.headers = {'Content-Type': 'text/event-stream' if sse else 'application/json', **(headers or {})}
        if raw_bytes is not None:
            self.body = raw_bytes
        else:
            self.body = (('event: message\ndata: ' if sse else '') + json.dumps(value or {}) + ('\n\n' if sse else '')).encode()
        self.content = self.body
        self.closed = False

    def iter_content(self, _size):
        yield self.body

    def close(self):
        self.closed = True


class RssResponse:
    def __init__(self, status=200, xml_text='', headers=None):
        self.status_code = status
        self.headers = {'Content-Type': 'application/rss+xml; charset=utf-8', **(headers or {})}
        self.body = xml_text.encode('utf-8')
        self.content = self.body
        self.closed = False

    def iter_content(self, _size):
        yield self.body

    def close(self):
        self.closed = True


class YouMcpSession:
    def __init__(self, *, call_status=200, result=None, init_status=200):
        self.calls = []
        self.call_status, self.init_status = call_status, init_status
        self.result = result if result is not None else {'structuredContent': {'results': {'web': [
            {'url': 'https://fixture.example/you', 'title': 'You fallback result', 'description': 'Summary'}]}}}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        pass

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        req = kwargs['json']
        if req['method'] == 'initialize':
            return McpResponse(self.init_status, {'jsonrpc': '2.0', 'id': 1, 'result': {}}, headers={'Mcp-Session-Id': 'test-session'})
        if req['method'] == 'notifications/initialized':
            return McpResponse(202)
        return McpResponse(self.call_status, {'jsonrpc': '2.0', 'id': 2, 'result': self.result})


def _exa_payload(entries: list[tuple[str, str, str, str]]) -> dict:
    blocks = [
        f"Title: {title}\nURL: {url}\nPublished: {pub}\nAuthor: N/A\nHighlights:\n{snippet}"
        for title, url, pub, snippet in entries
    ]
    return {'jsonrpc': '2.0', 'id': 1, 'result': {'content': [{'type': 'text', 'text': '\n---\n'.join(blocks)}]}}


def _bing_rss(items: list[tuple[str, str, str]]) -> str:
    body = ''.join(
        f'<item><title>{t}</title><link>{u}</link><description>{d}</description></item>'
        for t, u, d in items
    )
    return f'<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>{body}</channel></rss>'


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    monkeypatch.setattr(tools, '_cache', {})
    monkeypatch.setattr(tools, '_search_paused_until', 0.0)
    monkeypatch.setattr(tools.state, 'usage_today', lambda _key: 0)
    monkeypatch.setattr(tools.state, 'cooldown_until', lambda _key: 0)
    monkeypatch.setattr(tools.state, 'cooldown_reason', lambda _key: '')
    monkeypatch.setattr(tools.state, 'record_usage', Mock())
    monkeypatch.setattr(tools.state, 'set_cooldown', Mock())
    monkeypatch.setattr(tools, 'DDGS_ENGINES', {'text': {'duckduckgo': object(), 'brave': object()}})
    tools.clear_search_status()
    yield
    tools.clear_search_status()


def test_standard_search_uses_independent_exa_and_bing_without_touching_youcom(monkeypatch):
    exa_calls, bing_calls = [], []

    def fake_post(url, **kwargs):
        exa_calls.append((url, kwargs))
        return McpResponse(200, _exa_payload([
            ('Synthetic Exa Article', 'https://fixture.example/exa', '2026-12-05T10:00:00Z', 'Fresh synthetic highlight text here.'),
            ('Duplicate URL', 'https://www.fixture.example/shared/', 'N/A', 'First synthetic summary line.'),
        ]))

    def fake_get(url, **kwargs):
        bing_calls.append((url, kwargs))
        return RssResponse(200, _bing_rss([
            ('Duplicate Bing', 'https://fixture.example/shared', 'Duplicate should be removed'),
            ('Synthetic Bing Article', 'https://fixture.example/bing', 'Official RSS description'),
        ]))

    monkeypatch.setattr(tools.requests, 'post', fake_post)
    monkeypatch.setattr(tools.requests, 'get', fake_get)
    monkeypatch.setattr(tools.requests, 'Session', lambda: pytest.fail('must not touch You.com MCP when Exa/Bing succeed'))
    monkeypatch.setattr(tools, 'DDGS', lambda **_kwargs: pytest.fail('must not call DDGS'))

    result = miniapp.op_search(1, {'q': 'synthetic query', 'engine': 'web'}, 'es')
    urls = [row['url'] for row in result['results']]
    assert urls == [
        'https://fixture.example/exa',
        'https://www.fixture.example/shared/',
        'https://fixture.example/bing',
    ]
    assert result['results'][0]['source'] == 'Exa'
    assert result['results'][0]['date'] == '2026-12-05'
    assert result['results'][2]['source'] == 'Bing'
    assert tools.search_status() == 'ok'
    assert exa_calls[0][0] == 'https://mcp.exa.ai/mcp'
    assert not exa_calls[0][1]['allow_redirects'] and exa_calls[0][1]['stream']
    assert not any(k.lower() == 'authorization' for k in exa_calls[0][1]['headers'])
    assert bing_calls[0][0] == 'https://www.bing.com/search'
    assert not bing_calls[0][1]['allow_redirects'] and bing_calls[0][1]['stream']
    tools.state.record_usage.assert_not_called()
    # Cached hit does not hit the network again.
    assert len(tools.search('synthetic query', 'es', 20)) == 3
    assert len(exa_calls) == 1 and len(bing_calls) == 1


def test_exa_429_cools_down_only_exa_while_bing_serves_cleanly(monkeypatch):
    monkeypatch.setattr(tools.requests, 'post', lambda *_a, **_kw: McpResponse(429, headers={'Retry-After': '180'}))
    monkeypatch.setattr(tools.requests, 'get', lambda *_a, **_kw: RssResponse(200, _bing_rss([
        ('Bing Saved It', 'https://fixture.example/ok', 'Works despite Exa limit'),
    ])))
    monkeypatch.setattr(tools.requests, 'Session', lambda: pytest.fail('must not need You.com fallback'))
    reply = miniapp.op_search(1, {'q': 'synthetic query', 'engine': 'web'}, 'es')
    assert len(reply['results']) == 1 and reply['results'][0]['source'] == 'Bing'
    assert not tools.search_limited() and tools.search_status() == 'ok'
    tools.state.set_cooldown.assert_called_once_with('exa:free-mcp', 180, 'limited')


def test_you_free_mcp_is_last_resort_and_parses_sse_with_trailing_notification(monkeypatch):
    monkeypatch.setattr(tools, '_exa_search', lambda *_a: ([], 'unavailable'))
    monkeypatch.setattr(tools, '_bing_rss_search', lambda *_a: ([], 'unavailable'))

    class TrailingNotifSession(YouMcpSession):
        def post(self, url, **kwargs):
            req = kwargs['json']
            if req['method'] == 'tools/call':
                raw = (
                    'event: message\ndata: ' + json.dumps({'jsonrpc': '2.0', 'id': 2, 'result': self.result}) + '\n\n'
                    'event: message\ndata: ' + json.dumps({'jsonrpc': '2.0', 'method': 'notifications/message', 'params': {'data': 'done'}}) + '\n\n'
                ).encode()
                return McpResponse(200, raw_bytes=raw)
            return super().post(url, **kwargs)

    monkeypatch.setattr(tools.requests, 'Session', lambda: TrailingNotifSession())
    hits = tools.search('fallback query', 'en', 5)
    assert len(hits) == 1 and hits[0].source == 'You.com' and tools.search_status() == 'ok'
    tools.state.record_usage.assert_called_once_with('you:free-mcp', True)


def test_all_providers_rate_limited_pauses_future_searches(monkeypatch):
    monkeypatch.setattr(tools.requests, 'post', lambda *_a, **_kw: McpResponse(429))
    monkeypatch.setattr(tools.requests, 'get', lambda *_a, **_kw: RssResponse(429))
    session = YouMcpSession(call_status=429)
    monkeypatch.setattr(tools.requests, 'Session', lambda: session)
    with pytest.raises(miniapp.AppError, match='limita las solicitudes'):
        miniapp.op_search(1, {'q': 'synthetic query', 'engine': 'web'}, 'es')
    with pytest.raises(miniapp.AppError, match='limita las solicitudes'):
        miniapp.op_search(1, {'q': 'another query', 'engine': 'web'}, 'es')
    assert len(session.calls) == 3 and tools.search_limited()


def test_highlight_and_content_text_shape_are_supported_on_you_mcp(monkeypatch):
    monkeypatch.setattr(tools, '_exa_search', lambda *_a: ([], 'unavailable'))
    monkeypatch.setattr(tools, '_bing_rss_search', lambda *_a: ([], 'unavailable'))
    body = {'results': {'web': [{'url': 'https://fixture.example/a', 'title': 'A',
        'contents': {'highlights': ['A short summary']}}]}}
    monkeypatch.setattr(tools.requests, 'Session', lambda: YouMcpSession(result={'content': [{'type': 'text', 'text': json.dumps(body)}]}))
    result = tools.search('query', 'en', 5)
    assert result[0].snippet == 'A short summary' and tools.search_status() == 'ok'


def test_no_results_and_fuzzy_unrelated_encyclopedia_are_not_provider_errors(monkeypatch):
    monkeypatch.setattr(tools.requests, 'post', lambda *_a, **_kw: McpResponse(200, _exa_payload([
        ('Unrelated', 'https://en.wikipedia.org/wiki/Other', 'N/A', 'Other topic'),
    ])))
    monkeypatch.setattr(tools.requests, 'get', lambda *_a, **_kw: RssResponse(200, _bing_rss([])))
    monkeypatch.setattr(tools.requests, 'Session', lambda: pytest.fail('must not call You.com when Exa/Bing reported empty'))
    reply = miniapp.op_search(1, {'q': 'synthetic query', 'engine': 'web'}, 'es')
    assert reply['results'] == [] and tools.search_status() == 'empty'


def test_mcp_error_details_are_not_disclosed(monkeypatch):
    monkeypatch.setattr(tools.requests, 'post', lambda *_a, **_kw: McpResponse(200, {
        'jsonrpc': '2.0', 'id': 1, 'result': {'isError': True, 'content': [{'text': 'sensitive-token-value synthetic error'}]},
    }))
    monkeypatch.setattr(tools.requests, 'get', lambda *_a, **_kw: RssResponse(503))
    monkeypatch.setattr(tools.requests, 'Session', lambda: YouMcpSession(result={'isError': True, 'content': [{'text': 'sensitive-token-value-2'}]}))
    with pytest.raises(miniapp.AppError) as problem:
        miniapp.op_search(1, {'q': 'synthetic query', 'engine': 'web'}, 'es')
    assert 'no respondió' in str(problem.value) and 'sensitive-token-value' not in str(problem.value)
    assert tools.search_status() == 'unavailable'


def test_explicit_daily_quota_sets_six_hour_cooldown(monkeypatch):
    monkeypatch.setattr(tools, '_exa_search', lambda *_a: ([], 'limited'))
    monkeypatch.setattr(tools, '_bing_rss_search', lambda *_a: ([], 'limited'))
    session = YouMcpSession(result={'isError': True, 'content': [{'text': 'HTTP 429 daily limit exceeded'}]})
    monkeypatch.setattr(tools.requests, 'Session', lambda: session)
    assert tools.search('quota probe', 'en') == []
    assert tools.search_status() == 'limited'
    tools.state.set_cooldown.assert_called_once_with(tools._FREE_SEARCH_USAGE, 21600, 'quota')


def test_local_you_quota_fails_before_network(monkeypatch):
    monkeypatch.setattr(tools.state, 'usage_today', lambda key: tools._FREE_SEARCH_DAILY if key == 'you:free-mcp' else 0)
    monkeypatch.setattr(tools.requests, 'Session', lambda: pytest.fail('quota exhausted'))
    hits, status = tools._you_free_search('synthetic', 'en', 5)
    assert hits == [] and status == 'limited'


def test_status_is_thread_local_and_cached_success_resets_previous_error():
    barrier = threading.Barrier(2)

    def run(status):
        tools._search_local.status = status
        barrier.wait(timeout=5)
        return tools.search_status()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(run, ['empty', 'unavailable'])) == ['empty', 'unavailable']
    tools._search_local.status = 'unavailable'
    tools._cache['s:en:3:cached'] = (time.monotonic(), [tools.Result('Cached', 'https://fixture.example/a')])
    assert tools.search('cached', 'en', 3)[0].title == 'Cached'
    assert tools.search_status() == 'ok'


def test_advanced_rate_limit_never_falls_back_and_never_pauses_standard(monkeypatch):
    class Limited:
        ok, status_code = False, 429

    monkeypatch.setattr(tools.config, 'YDC_API_KEY', 'synthetic-key')
    monkeypatch.setattr(tools.requests, 'get', lambda *_a, **_kw: Limited())
    monkeypatch.setattr(tools.requests, 'post', lambda *_a, **_kw: pytest.fail('must not switch provider'))
    monkeypatch.setattr(tools.requests, 'Session', lambda: pytest.fail('must not switch provider'))
    with pytest.raises(miniapp.AppError, match='limita las solicitudes'):
        miniapp.op_search(1, {'q': 'synthetic query', 'engine': 'web', 'mode': 'advanced'}, 'es')
    # Standard search pause must NOT be triggered by an advanced You.com 429.
    assert not tools.search_limited()
    assert tools.search_status() == 'limited'
    tools.state.set_cooldown.assert_called_once_with('you:search', 21600, 'limited')


def test_advanced_missing_key_does_not_silently_use_free_provider(monkeypatch):
    monkeypatch.setattr(tools.config, 'YDC_API_KEY', '')
    monkeypatch.setattr(tools.requests, 'post', lambda *_a, **_kw: pytest.fail('must not switch provider'))
    monkeypatch.setattr(tools.requests, 'Session', lambda: pytest.fail('must not switch provider'))
    with pytest.raises(miniapp.AppError, match='no respondió'):
        miniapp.op_search(1, {'q': 'synthetic query', 'engine': 'web', 'mode': 'advanced'}, 'es')


def test_queued_search_never_starts_after_challenge(monkeypatch):
    entered, release, second_started = threading.Event(), threading.Event(), threading.Event()
    attempts = []

    def challenge(query, _locale, _limit):
        attempts.append(query)
        entered.set()
        assert release.wait(timeout=5)
        tools._pause_search()
        return []

    monkeypatch.setattr(tools, '_free_search', challenge)

    def first():
        return tools.search('first', 'en'), tools.search_status()

    def second():
        second_started.set()
        return tools.search('second', 'en'), tools.search_status()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(first)
        assert entered.wait(timeout=5)
        b = pool.submit(second)
        assert second_started.wait(timeout=5)
        release.set()
        assert a.result(timeout=5) == ([], 'limited')
        assert b.result(timeout=5) == ([], 'limited')
    assert attempts == ['first']


def test_queued_search_has_bounded_wait_and_makes_no_late_request(monkeypatch):
    class BusyLock:
        def acquire(self, timeout):
            assert timeout == 5
            return False

        def release(self):
            pytest.fail('unacquired lock must not be released')

    monkeypatch.setattr(tools, '_search_request_lock', BusyLock())
    monkeypatch.setattr(tools.requests, 'post', lambda *_a, **_kw: pytest.fail('busy search must not contact provider'))
    with pytest.raises(miniapp.AppError, match='otra búsqueda en curso'):
        miniapp.op_search(1, {'q': 'synthetic query', 'engine': 'web'}, 'es')
    assert tools.search_status() == 'busy'


def test_advanced_search_bypasses_free_mcp_cooldown(monkeypatch):
    monkeypatch.setattr(tools.state, 'cooldown_until', lambda _key: time.time() + 120)
    monkeypatch.setattr(tools.state, 'cooldown_reason', lambda _key: 'limited')
    monkeypatch.setattr(tools, 'search_limited', lambda: True)
    monkeypatch.setitem(miniapp.ENGINES, 'web+', lambda q, loc: [tools.Result('Adv', 'https://a.test', 'ok', 'a.test')])
    out = miniapp.op_search(1, {'q': 'cuba', 'engine': 'web', 'mode': 'advanced'}, 'es')
    assert len(out['results']) == 1 and out['results'][0]['title'] == 'Adv'


def test_bing_news_rss_extracts_direct_article_url_source_and_date(monkeypatch):
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<rss version="2.0" xmlns:News="https://www.bing.com/news/search?q=test">'
        '<channel><item>'
        '<title>Titular de prueba</title>'
        '<link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=https%3A%2F%2Fnews.example%2Fstory-1</link>'
        '<description>&lt;b&gt;Resumen&lt;/b&gt; claro de la noticia.</description>'
        '<pubDate>Sat, 05 Dec 2026 09:21:00 GMT</pubDate>'
        '<News:Source>Diario Ejemplo</News:Source>'
        '</item></channel></rss>'
    )
    monkeypatch.setattr(tools.requests, 'get', lambda *_a, **_kw: RssResponse(200, xml))
    items = tools.news_results('test', 'es', 5)
    assert len(items) == 1
    assert items[0].url == 'https://news.example/story-1'
    assert items[0].source == 'Diario Ejemplo'
    assert items[0].date == '2026-12-05'
    assert items[0].snippet == 'Resumen claro de la noticia.'


def test_normalize_url_and_reader_resilience():
    assert net.normalize_url('cubadebate.cu') == 'https://cubadebate.cu'
    assert net.normalize_url('www.example.org/a/b') == 'https://www.example.org/a/b'
    assert net.normalize_url('javascript:alert(1)') == 'javascript:alert(1)'
    assert net.normalize_url(
        'http://www.bing.com/news/apiclick.aspx?url=https%3A%2F%2Fexample.org%2Fpost'
    ) == 'https://example.org/post'
    assert net.normalize_url(
        'https://duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.example.org%2Fguide'
    ) == 'https://docs.example.org/guide'

    # Long real article mentioning CAPTCHA must NOT trigger false positive challenge.
    long_article = '<html><head><title>Web security</title></head><body><p>Checking your browser is explained below. ' + ('word ' * 1200) + '</p></body></html>'
    assert not reader._challenge_markup(long_article)
    # Short genuine interstitial MUST still trigger challenge.
    assert reader._challenge_markup('<html><head><title>Just a moment...</title></head><body>Checking your browser</body></html>')

    # Wrapper div with junk class around <article> must not erase main text.
    wrapped = '<html><head><title>Short</title></head><body><div class="banner-promo"><article><p>Contenido real importante de la noticia.</p></article></div></body></html>'
    parsed = reader.parse('https://example.org/news', wrapped)
    assert 'Contenido real importante' in parsed.text

    # RSS XML feed opens as readable titled entries.
    rss_xml = '<?xml version="1.0"?><rss version="2.0"><channel><title>Mi Feed</title><item><title>Nota 1</title><link>https://example.org/1</link><description>Detalle uno</description></item></channel></rss>'
    feed_page = reader.parse('https://example.org/rss.xml', rss_xml)
    assert feed_page.title == 'Mi Feed' and 'Nota 1' in feed_page.text

    # Clear actionable HTTP 403/404 messages.
    assert '403' in web.url_error(ValueError('http_403'), 'es')
    assert '404' in web.url_error(ValueError('http_404'), 'es')


def test_instant_view_strips_html_comments_splits_portal_cards_and_reads_metadata(monkeypatch):
    monkeypatch.setattr(reader.state, 'setting', lambda key: {'reader_images': 'low', 'reader_links': 'web', 'reader_kb': 120}[key])
    monkeypatch.setattr(reader, '_tiny_image', lambda _url: 'data:image/jpeg;base64,/9j/4AAQ')
    markup = (
        '<html><head>'
        '<title>Portada de prueba</title>'
        '<meta name="description" content="Resumen editorial completo para la portada de noticias.">'
        '<meta property="og:site_name" content="Diario Test">'
        '<meta name="author" content="Ana Pérez">'
        '<meta property="article:published_time" content="2026-12-05T14:30:00Z">'
        '<meta property="og:image" content="https://example.org/cover.jpg">'
        '</head><body>'
        '<!-- CRITEO ADBLOCKER -->'
        '<!-- The Main Wrapper === HEADER === -->'
        '<main>'
        '<a href="/nota-1"><h2>Primera gran noticia</h2><h3>Subtítulo de contexto</h3><p>Por Redacción</p></a>'
        '<a href="/nota-2"><h2>Segunda noticia clave</h2><p>Otro detalle breve</p></a>'
        '</main>'
        '</body></html>'
    )
    page = reader.parse('https://example.org/', markup)
    ap = reader.app_page(page, 1)
    assert 'CRITEO' not in ap['html'] and 'Main Wrapper' not in ap['html']
    assert ap['html'].count('data-card="1"') == 2
    assert ap['site'] == 'Diario Test'
    assert ap['author'] == 'Ana Pérez'
    assert ap['published'] == '2026-12-05'
    assert ap['images_mode'] == 'low'
    assert ap['hero'].startswith('data:image/jpeg;base64,')
    assert ap['read_minutes'] >= 1


def test_op_read_visual_encodes_webp_or_jpeg_and_respects_site_pause(monkeypatch):
    import io
    from PIL import Image
    from michiflin import browser

    buf = io.BytesIO()
    Image.new('RGB', (780, 1200), (40, 110, 200)).save(buf, format='JPEG')
    raw_seg = buf.getvalue()

    monkeypatch.setattr(net, 'validate_public_url', lambda u: u)
    monkeypatch.setattr(reader, '_site_pauses', {})
    monkeypatch.setattr(browser, 'available', lambda: True)
    monkeypatch.setattr(browser, 'capture', lambda u, dev, lvl: (u, 'Demo', [raw_seg, raw_seg], 2400))

    out = miniapp.op_read_visual(1, {'url': 'example.org/demo', 'device': 'mobile'}, 'es')
    assert out['url'] == 'https://example.org/demo'
    assert out['segments'] == 2 and not out['truncated']
    assert out['images'][0].startswith(('data:image/webp;base64,', 'data:image/jpeg;base64,'))

    reader._pause_site('https://example.org/demo')
    with pytest.raises(miniapp.AppError, match='Espera'):
        miniapp.op_read_visual(1, {'url': 'https://example.org/demo'}, 'es')


def test_health_silences_model_churn_but_keeps_api_key_alerts(monkeypatch):
    from unittest import mock
    from michiflin import state
    original = copy.deepcopy(state.data)
    state.data['apps'] = {'101': {'chat': 10, 'addr': 'owner@example.org'}}
    monkeypatch.setattr(miniapp.config, 'OWNER_ADDRESS', 'owner@example.org')
    pushed = mock.Mock()
    monkeypatch.setattr(miniapp, 'push', pushed)
    try:
        miniapp._on_health('warn', 'OpenRouter: Foo ya no es gratis o fue retirado.', 'OpenRouter: Foo is no longer free or was retired.')
        assert pushed.call_args.args[1] == 'models_stale' and pushed.call_args.args[3] == ''
        pushed.reset_mock()
        miniapp._on_health('bad', 'Groq rechazó su clave API.', 'Groq rejected its API key.')
        assert pushed.call_args.args[1] == 'notice' and 'Groq' in pushed.call_args.args[3]
    finally:
        state.data.clear()
        state.data.update(original)
