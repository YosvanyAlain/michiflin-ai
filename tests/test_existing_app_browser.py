"""End-to-end checks of the updated library UI and its isolated backend."""
from __future__ import annotations


import pytest
import requests

from michiflin import book_legacy, book_library, miniapp
from tests.test_webxdc_browser import browser_fixture


@pytest.fixture(autouse=True)
def isolate_book_runtime(monkeypatch):
    monkeypatch.setattr(book_library, '_cache', {})
    monkeypatch.setattr(book_library, '_source_pause', {})
    monkeypatch.setattr(book_library, '_source_pause_reason', {})
    monkeypatch.setattr(book_legacy, '_sessions', {})


def _handler(request):
    # In production the authenticated dispatcher injects this scope, never the client.
    return miniapp.op_books(7, {**request['args'], '_book_scope': 'a' * 64}, request.get('lang', 'es'))


BRIDGE = '''() => {const original=bridge.call.bind(bridge);window.libraryRequests=[];
  bridge.call=async(op,args)=>{
    if(op!=='books')return original(op,args);
    window.libraryRequests.push(args);
    const response=await fetch('/api/delivery',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({op,args,lang:'es'})});const result=await response.json();
    if(result.error)throw new Error(result.error);return result.data;
  };
}'''


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
def test_existing_ui_paginates_without_losing_a_failed_source(monkeypatch, engine):
    calls = []
    def fake(source, query, number, language, diagnostics, locale):
        calls.append((source, number))
        if source == 'google' and number == 1 and calls.count(('google', 1)) == 1:
            raise requests.Timeout()
        return [{'id': f'{source}:{number}', 'source': source, 'title': f'{source} {number}', 'authors': [],
                 'url': 'https://example.org/record',
                 'downloads': [{'format': 'txt', 'url': f'https://example.org/{source}{number}.txt'}]}], number == 1
    monkeypatch.setattr(book_library, '_search', fake)
    with browser_fixture('es', {'width': 390, 'height': 844}, engine=engine, delivery_handler=_handler) as (page, errors):
        page.evaluate(BRIDGE)
        page.evaluate("store.set('books.source','all');go('books');")
        page.get_by_role('searchbox').fill('fixture')
        page.locator('form button[type=submit]').click()
        page.get_by_role('heading', name='gutenberg 1', exact=True).wait_for()
        # A good page of results stands alone: no technical source dump.
        assert page.get_by_role('status').filter(has_text='resultados').filter(has_text='google').count()==0
        more = page.get_by_role('button', name='Más libros', exact=True)
        more.click()
        page.get_by_role('heading', name='google 1', exact=True).wait_for()
        page.get_by_role('heading', name='gutenberg 2', exact=True).wait_for()
        assert page.evaluate('window.libraryRequests.map(request=>request.page)') == [1, 2]
        more.click()
        page.get_by_role('heading', name='google 2', exact=True).wait_for()
        assert page.locator('.book-card').count() >= len(book_library.COMBINED_SOURCES) - 1 and not more.is_visible()
        assert calls.count(('google', 1)) == 2 and calls.count(('wikisource', 1)) == 1
        assert errors == []
