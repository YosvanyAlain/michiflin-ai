"""Home cards keep identity, casing and layout during routine data/bridge updates."""
import pytest
from tests.test_webxdc_browser import browser_fixture


@pytest.mark.parametrize('engine,width',[('chromium',280),('chromium',390),('webkit',390),('chromium',1280)])
def test_repeated_updates_do_not_rebuild_or_animate_the_countdown(engine,width):
    with browser_fixture('es',{'width':width,'height':844},engine=engine) as (page,errors):
        page.wait_for_function('cache.at>0&&!syncing')
        page.locator('#splash').wait_for(state='detached')
        page.evaluate('''()=>{
          go('home');window.savedCountdown=document.querySelector('.home-countdown');
          window.savedCounter=savedCountdown.querySelector('[data-restart-countdown]');
          window.homeListeners=bus.local.length;
          window.mutations=0;
          new MutationObserver(m=>{mutations+=m.filter(x=>x.type==='childList').length;})
            .observe(document.querySelector('.home-banner-slot'),{childList:true});
        }''')
        page.wait_for_timeout(250)
        before=page.locator('.home-carousel').bounding_box()
        page.evaluate("for(let i=0;i<25;i++)for(const event of ['bridge','hello','jobs','rates','weather_home','notices'])bus.emit(event)")
        page.wait_for_timeout(1300)
        assert page.evaluate("savedCountdown===document.querySelector('.home-countdown') && savedCounter===document.querySelector('[data-restart-countdown]')")
        assert page.evaluate('mutations')==0
        assert page.evaluate('bus.local.length')==page.evaluate('homeListeners')
        assert page.locator('.home-countdown').evaluate("e=>getComputedStyle(e).animationName")=='none'
        after=page.locator('.home-carousel').bounding_box()
        assert abs(after['height']-before['height'])<=1
        assert abs(after['y']-before['y'])<=1
        assert errors==[]


@pytest.mark.parametrize('engine',['chromium','webkit'])
def test_unknown_text_has_one_casing_and_valid_sample_is_not_lost(engine):
    with browser_fixture('es',{'width':390,'height':844},engine=engine) as (page,errors):
        page.wait_for_function('cache.at>0&&!syncing')
        page.evaluate("go('home');healthObservation=null;paintCountdown(document.querySelector('.home-countdown'))")
        label=page.locator('.home-countdown [data-restart-countdown]')
        assert label.inner_text()=='desconocido'
        assert page.locator('.home-countdown-value').evaluate("e=>getComputedStyle(e,'::first-letter').textTransform")=='none'
        page.evaluate("for(let i=0;i<10;i++)bus.emit('bridge')")
        page.wait_for_timeout(1200)
        assert label.inner_text()=='desconocido'
        value=page.evaluate('''()=>{
          const c=healthClock();observeHealth({now:100,restart:3700},c);
          paintCountdown(document.querySelector('.home-countdown'));
          const first=restartLabel();observeHealth(null,healthClock());
          return {first,second:restartLabel()};
        }''')
        assert ':' in value['first'] and ':' in value['second']
        assert errors==[]


@pytest.mark.parametrize('engine',['chromium','webkit'])
def test_slide_changes_reuse_countdown_and_repeated_rate_events_keep_rate_card(engine):
    with browser_fixture('es',{'width':390,'height':844},engine=engine) as (page,errors):
        page.wait_for_function('cache.at>0&&!syncing')
        page.evaluate("go('home');window.originalCountdown=document.querySelector('.home-countdown')")
        page.locator('.home-banner-dot').nth(1).click()
        page.evaluate("window.rateCard=document.querySelector('.home-banner-slot>.rate-banner')")
        page.evaluate("for(let i=0;i<10;i++)bus.emit('rates')")
        page.wait_for_timeout(100)
        assert page.evaluate("rateCard===document.querySelector('.home-banner-slot>.rate-banner')")
        page.locator('.home-banner-dot').nth(0).click()
        assert page.evaluate("originalCountdown===document.querySelector('.home-countdown')")
        assert page.locator('.home-banner-slot .home-countdown').count()==1
        assert errors==[]
