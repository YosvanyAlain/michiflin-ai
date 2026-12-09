"""Welcome countdown and offline page-edge navigation with synthetic fixtures.

These tests use the simulated WebXDC bridge, not a real account or mail delivery.
"""
from __future__ import annotations

import re

import pytest

from tests.test_webxdc_browser import browser_fixture




def point_on_area(page, selector, side, *, inside=False):
    point = page.evaluate("""({selector,side,inside}) => {
      const view = document.querySelector('#view').getBoundingClientRect();
      const area = document.querySelector(selector).getBoundingClientRect();
      const top = Math.max(view.top, area.top), bottom = Math.min(view.bottom, area.bottom);
      if (bottom - top < 30) throw Error('reading area is not visible');
      const x = inside ? (side === 'left' ? area.left + 10 : side === 'right' ? area.right - 10 : (area.left + area.right) / 2)
                       : (side === 'left' ? view.left + 8 : side === 'right' ? view.right - 8 : (view.left + view.right) / 2);
      return {x, y: (top + bottom) / 2};
    }""", {'selector': selector, 'side': side, 'inside': inside})
    return point['x'], point['y']


def tap_edge(page, selector, side, *, inside=False):
    x, y = point_on_area(page, selector, side, inside=inside)
    page.touchscreen.tap(x, y)




@pytest.mark.parametrize('engine,locale,width', [
    ('chromium', 'es', 280), ('webkit', 'es', 320), ('chromium', 'en', 320), ('webkit', 'en', 390),
])
def test_countdown_is_the_only_first_card_and_refreshes_honestly(engine, locale, width):
    with browser_fixture(locale, {'width': width, 'height': 640}, engine=engine, touch=True) as (page, errors):
        page.emulate_media(reduced_motion='reduce')
        card = page.locator('.home-banner-slot .home-countdown')
        value = card.locator('[data-restart-countdown]')
        assert card.count() == value.count() == 1
        assert page.locator('.home-status [data-restart-countdown], .home-status .home-countdown').count() == 0
        assert card.locator('.hero-action, h2, p').count() == 0
        assert card.locator('.home-countdown-label').text_content().strip() == ('Reinicio en' if locale == 'es' else 'Restart in')
        assert ('aprox.' if locale == 'es' else 'approx.') in value.inner_text().lower()
        first = value.inner_text()
        page.wait_for_function("first => document.querySelector('.home-countdown [data-restart-countdown]').textContent !== first", arg=first, timeout=5000)
        page.evaluate('healthObservation = null')
        page.wait_for_function("() => !document.querySelector('.home-countdown [data-restart-countdown]').textContent.includes(':')", timeout=5000)
        assert value.inner_text().lower() == ('desconocido' if locale == 'es' else 'unknown')
        before = page.evaluate("__sentUpdates.filter(u=>u.payload?.op==='hello').length")
        card.locator('.home-countdown-action').tap()
        page.wait_for_function("before => __sentUpdates.filter(u=>u.payload?.op==='hello').length === before+1", arg=before)
        page.wait_for_function("() => document.querySelector('.home-countdown [data-restart-countdown]').textContent.includes(':')", timeout=5000)
        # Large latency is still one explicitly approximate time, accompanied
        # by an uncertainty warning; it must fit without clipping.
        page.evaluate("""() => {
          const c=healthClock();
          healthObservation={server:100,restart:3700,start:{mono:c.mono-60000,wall:c.wall-60000},end:c};
        }""")
        page.wait_for_function("() => document.querySelector('[data-countdown-freshness]').textContent.includes('" + ('lenta' if locale == 'es' else 'Slow') + "')", timeout=5000)
        assert '–' not in value.inner_text().lower() and value.inner_text().count(':') == 2
        assert card.evaluate('el=>el.scrollWidth <= el.clientWidth + 1')
        assert value.evaluate("el=>el.getBoundingClientRect().bottom <= el.closest('.home-countdown').getBoundingClientRect().bottom+1")
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
        page.locator('.home-banner-controls button').nth(1).tap()
        assert page.locator('.home-banner-slot [data-restart-countdown]').count() == 0
        assert page.locator('.home-status [data-restart-countdown]').count() == 0
        page.locator('.home-banner-controls button').first.tap()
        assert page.locator('.home-banner-slot [data-restart-countdown]').count() == 1
        assert errors == []
