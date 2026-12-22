import re
import pytest
from tests.test_webxdc_browser import browser_fixture

@pytest.mark.parametrize('locale',['es','en'])
@pytest.mark.parametrize('engine',['chromium','webkit'])
def test_member_simple_web_no_live_references_and_direct_reader(locale,engine):
    with browser_fixture(locale,{'width':390,'height':844},engine=engine,init_script='window.__fixtureAdmin=false;') as (page,errors):
        for route in ['web','youtube','help','changelog','rates','music','settings']:
            page.evaluate('(route)=>go(route)',route);page.wait_for_timeout(60)
            assert not re.search(r'\bLive\b',page.locator('#view').inner_text()),route
            assert page.locator('[data-ui-recovery]').count()==0,route
        page.evaluate("go('web')")
        assert page.locator('.web-mode-switch').count()==0
        page.evaluate("chooseWebAddressMode('https://example.org/article')")
        assert page.evaluate('current.view')=='reader'
        assert page.locator('.reader-mode-switch').count()==0
        page.evaluate("go('live_web',{url:'https://example.org'})")
        assert page.evaluate('current.view')=='web'
        assert page.locator('.live-workspace').count()==0
        assert errors==[]


def test_admin_retains_live_controls():
    with browser_fixture('es',{'width':390,'height':844}) as (page,errors):
        page.evaluate("go('web')")
        assert page.locator('.web-mode-switch').count()==1
        assert page.evaluate("liveAddressAllowed('https://example.org')") is True
        assert errors==[]


def test_member_tour_has_no_live_entry():
    with browser_fixture('es',{'width':390,'height':844},init_script='window.__fixtureAdmin=false;') as (page,errors):
        page.evaluate('openOnboarding(true)')
        page.locator('.tour-dot').first.wait_for(state='visible')
        page.locator('.tour-dot').nth(2).click()
        assert 'Live' not in page.locator('.quick-tour').inner_text()
        assert errors==[]
