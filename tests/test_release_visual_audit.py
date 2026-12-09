"""Offline whole-miniapp layout audit; never connects to a live provider."""
from pathlib import Path
import pytest
from tests.test_webxdc_browser import browser_fixture

@pytest.mark.parametrize('locale,width,theme,admin', [('es',320,'light',False),('en',390,'dark',False),('es',1280,'light',True)])
def test_primary_screens_fit_and_keyboard_focus_is_preserved(locale,width,theme,admin):
    folder=Path('/home/user/.michiflin-agent/final-audit/screens');folder.mkdir(parents=True,exist_ok=True)
    with browser_fixture(locale,{'width':width,'height':844},init_script='window.__fixtureAdmin='+str(admin).lower()+';') as (page,errors):
        page.evaluate('theme=>{prefs.theme=theme;applyLook()}',theme)
        for view in ['home','ai','personal_ai','images','web','youtube','music','apps','rates','weather','news','translate','tools','downloads','books','settings','health','notes','links','changelog','help']+(['admin'] if admin else []):
            page.evaluate('v=>go(v)',view)
            page.wait_for_timeout(220)
            assert page.locator('#view').inner_text().strip(),view
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),view
            assert page.locator('#view').evaluate('e=>e.scrollWidth<=e.clientWidth+1'),(view,page.locator('#view').evaluate('e=>[...e.querySelectorAll("*")].filter(n=>n.getBoundingClientRect().right>e.getBoundingClientRect().right+1).slice(0,10).map(n=>[n.tagName,n.className,n.getBoundingClientRect().width,n.textContent.slice(0,100)])'))
            page.screenshot(path=str(folder/f'{locale}-{width}-{theme}-{view}.png'),animations='disabled')
        page.evaluate("go('home')")
        target=page.locator('.tab[data-tab=home]:visible');target.click()
        assert target.evaluate("e=>getComputedStyle(e).outlineStyle==='none'")
        page.keyboard.press('Tab')
        assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle!=='none'")
        assert errors==[]
