"""Concurrent lazy callers must wait for execution, not script-tag insertion."""
import pytest
from tests.test_webxdc_browser import browser_fixture


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
def test_concurrent_lazy_script_callers_share_completion(engine):
    with browser_fixture('es', {'width': 390, 'height': 844}, engine=engine) as (page, errors):
        page.route('**/synthetic-lazy.js', lambda route: route.fulfill(
            status=200, content_type='application/javascript',
            body='window.__syntheticLazyExecuted = true;'))
        pending = page.evaluate('''() => {
          window.__lazyOrder = [];
          const a = ensureScript('synthetic-lazy.js');
          const b = ensureScript('synthetic-lazy.js');
          a.then(() => __lazyOrder.push(!!window.__syntheticLazyExecuted));
          b.then(() => __lazyOrder.push(!!window.__syntheticLazyExecuted));
          return {shared:a === b, count:document.querySelectorAll('script[data-lazy-src="synthetic-lazy.js"]').length};
        }''')
        assert pending == {'shared': True, 'count': 1}
        page.wait_for_function('window.__lazyOrder.length === 2')
        assert page.evaluate('__lazyOrder') == [True, True]
        assert errors == []
