"""Interface audit: synthetic bridge only; no production or destructive actions."""
import re
import pytest
from tests.test_webxdc_browser import browser_fixture


@pytest.mark.parametrize('locale,engine,width', [('es','chromium',320),('en','webkit',390),('es','chromium',1280)])
@pytest.mark.parametrize('admin',[False,True])
def test_help_all_copy_and_every_destination(locale,engine,width,admin):
    with browser_fixture(locale, {'width':width,'height':844}, engine=engine,
                         init_script=f'window.__fixtureAdmin={str(admin).lower()};') as (page,errors):
        page.evaluate("go('help')")
        # textContent also sees collapsed details: inner_text alone missed stale copy.
        copy=page.locator('#view').text_content()
        assert '#General' not in copy and '64 KB' not in copy
        if not admin:
            assert not re.search(r'\bLive\b',copy)
        search=page.locator('.help-search')
        search.fill('zzzz_no_such_topic')
        assert page.locator('.help-list details:visible').count()==0
        search.fill('')
        count=page.locator('.help-card-action button').count()
        for i in range(count):
            page.evaluate("go('help')")
            button=page.locator('.help-card-action button').nth(i)
            button.evaluate("el=>{el.closest('details').open=true}")
            button.click()
            page.wait_for_timeout(90)
            assert page.evaluate('current.view in VIEWS')
            assert page.locator('[data-ui-recovery]').count()==0
            assert page.evaluate("current.view !== 'help'")
        page.evaluate("go('apps')")
        if not admin:
            assert not re.search(r'\bLive\b',page.locator('#view').text_content())
            page.evaluate("go('admin')")
            assert page.evaluate('current.view')=='settings'
        page.evaluate('openOnboarding(true)')
        page.locator('.tour-dots').wait_for(state='visible')
        assert page.locator('.tour-dots').get_attribute('role')=='group'
        page.locator('.tour-dot').nth(2).click()
        assert page.locator('.tour-dot[aria-current="step"]').count()==1
        assert errors==[]


@pytest.mark.parametrize('admin',[False,True])
def test_main_and_secondary_routes_have_no_recovery_or_mobile_overflow(admin):
    with browser_fixture('es',{'width':320,'height':844},
                         init_script=f'window.__fixtureAdmin={str(admin).lower()};') as (page,errors):
        routes=['home','ai','personal_ai','chat','images','web','youtube','music','apps','rates','weather','news','translate','tools','downloads','settings','health','notes','links','estado','help','changelog','books','feedback']
        if admin: routes.append('admin')
        for route in routes:
            page.evaluate("(route)=>go(route,route==='chat'?{space:'agent'}:{})",route)
            page.wait_for_timeout(100)
            assert page.locator('[data-ui-recovery]').count()==0,route
            if not admin:
                assert not re.search(r'\bLive\b',page.locator('#view').text_content()),route
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),route
        assert errors==[]


@pytest.mark.parametrize('admin',[False,True])
def test_every_app_tile_and_settings_category_is_navigable(admin):
    with browser_fixture('es',{'width':320,'height':844},
                         init_script=f'window.__fixtureAdmin={str(admin).lower()};') as (page,errors):
        page.evaluate("go('apps')")
        count=page.locator('.tiles button').count()
        for i in range(count):
            page.evaluate("go('apps')")
            page.locator('.tiles button').nth(i).click()
            page.wait_for_timeout(100)
            assert page.evaluate("current.view !== 'apps'")
            assert page.locator('[data-ui-recovery]').count()==0
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
        page.evaluate("go('settings')")
        count=page.locator('[data-setting-section]').count()
        for i in range(count):
            page.evaluate("go('settings')")
            page.locator('[data-setting-section]').nth(i).click()
            assert page.locator('#view h2').count()>0
            assert page.locator('[data-ui-recovery]').count()==0
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
        assert errors==[]


@pytest.mark.parametrize('locale,engine,width',[('es','chromium',320),('en','webkit',390),('es','chromium',1280)])
@pytest.mark.parametrize('admin',[False,True])
def test_keyboard_navigation_current_section_and_back(locale,engine,width,admin):
    with browser_fixture(locale,{'width':width,'height':844},engine=engine,
                         init_script=f'window.__fixtureAdmin={str(admin).lower()};') as (page,errors):
        for tab in ['home','ai','web','apps','downloads']:
            target=page.locator(f'.tab[data-tab="{tab}"]:visible').first
            target.focus()
            page.keyboard.press('Enter')
            assert page.evaluate('current.view')==tab
            assert target.get_attribute('aria-current')=='page'
            assert page.locator('.tab.on:visible').count()==1
        settings=page.locator('.tab[data-tab="settings"]:visible').first if width>=1000 else page.locator('#gear')
        settings.focus();page.keyboard.press('Enter')
        assert page.evaluate('current.view')=='settings'
        assert settings.get_attribute('aria-current')=='page'
        page.locator('[data-setting-section="groups"]').click()
        page.get_by_role('button',name='Grupo de Ayuda' if locale=='es' else 'Help Group',exact=True).click()
        page.wait_for_timeout(200)
        assert page.evaluate('current.view')=='community'
        page.locator('#back').focus();page.keyboard.press('Enter')
        assert page.evaluate('current.view')=='settings'
        assert page.evaluate('current.params.section')=='groups'
        assert page.locator('[data-ui-recovery]').count()==0
        assert errors==[]


@pytest.mark.parametrize('locale',['es','en'])
def test_rate_converter_amount_has_an_accessible_name(locale):
    with browser_fixture(locale,{'width':320,'height':844}) as (page,errors):
        page.evaluate("go('rates')")
        field=page.get_by_role('spinbutton',name='Cantidad para convertir' if locale=='es' else 'Amount to convert',exact=True)
        assert field.count()==1
        assert errors==[]
