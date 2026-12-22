"""Requested UI behavior, using synthetic data and an emulated WebXDC host.

These tests do not prove a native Delta Chat/ArcaneChat export or email delivery.
"""
from __future__ import annotations

import pytest

from tests.test_webxdc_browser import browser_fixture, install_live_frame_fixture


@pytest.mark.parametrize('engine,width', [('chromium', 280), ('webkit', 320), ('chromium', 390)])
def test_countdown_navigation_freshness_color_and_combined_status(engine, width):
    with browser_fixture('es', {'width': width, 'height': 740}, engine=engine, touch=True) as (page, errors):
        page.emulate_media(reduced_motion='reduce')
        card = page.locator('.home-banner-slot .home-countdown')
        assert card.locator('[data-restart-countdown]').count() == 1
        assert page.locator('.home-status').count() == 0
        assert 'en cola' in card.locator('.home-countdown-queue[data-active]').inner_text()
        assert 'Actualizado hace' in card.locator('.home-countdown-updated').inner_text()
        page.evaluate('''() => {
          const c=healthClock(); healthObservation={server:100,restart:3700,
            start:{mono:c.mono-20000,wall:c.wall-20000},end:c}; paintCountdown(document.querySelector('.home-countdown'));
        }''')
        page.wait_for_function("document.querySelector('[data-countdown-freshness]').textContent.includes('lenta')")
        label = card.locator('[data-restart-countdown]').inner_text()
        assert 'aprox.' in label.lower() and label.count(':') == 2 and '–' not in label
        assert card.evaluate('n=>n.scrollWidth<=n.clientWidth+1')
        # A focused card is not rebuilt by the carousel, but status still moves.
        page.locator('.home-countdown-action').focus()
        page.evaluate("setJobs([{id:77,status:'running',title:'Fixture'}], false);cache.at=now()-90;bus.emit('hello')")
        page.wait_for_function("document.querySelector('.home-countdown-queue').textContent.includes('1 en cola')")
        assert page.locator('.home-countdown-updated [data-since]').get_attribute('data-since') == str(page.evaluate('cache.at'))
        before = page.evaluate('restartEstimate().seconds')
        page.evaluate("goTab('ai');goTab('home')")
        assert page.evaluate('restartEstimate().seconds') <= before
        assert 'aprox.' in page.locator('.home-countdown [data-restart-countdown]').inner_text().lower()
        page.evaluate('''() => { const c=healthClock(); healthObservation={server:100,restart:3700,
          start:{mono:c.mono-122000,wall:c.wall-122000}, end:{mono:c.mono-121000,wall:c.wall-121000}};
          paintCountdown(document.querySelector('.home-countdown')); }''')
        assert 'Datos antiguos' in page.locator('[data-countdown-freshness]').inner_text()
        page.evaluate('''() => { const c=healthClock();healthObservation={server:100,restart:200,
          start:{mono:c.mono-1000,wall:c.wall-1000},end:c};paintCountdown(document.querySelector('.home-countdown')); }''')
        assert page.locator('.home-countdown').get_attribute('data-urgency') == 'critical'
        page.locator('.home-countdown-queue[data-active]').click()
        assert page.evaluate('current.view') == 'downloads'
        assert errors == []


def install_book_fixture(page):
    page.evaluate('''() => {
      const original=bridge.call.bind(bridge);bridge.call=async(op,args)=>{
        if(op!=='books')return original(op,args);
        if(args.do==='search')return {books:[{id:'fixture:1',source:'Fixture',title:'Un libro',authors:['Autor'],
          url:'https://example.invalid/book',downloads:[{format:'txt',url:'https://example.invalid/book.txt',token:'v1.fixture.txt'}]}],more:false};
        if(args.do==='original_start') {const blob=new Blob(['Contenido íntegro de prueba'],{type:'text/plain'});
          return {transfer:'fixture',format:'txt',size:blob.size,index:0,count:1,sha256:await FileKitCrypto.hashBlob(blob),data:await blobToBase64(blob)};}
        return {};
      };go('books',{q:'libro'});
    }''')








@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
def test_device_export_uses_host_chooser_without_claiming_saved(engine):
    with browser_fixture('es', {'width': 390, 'height': 740}, engine=engine) as (page, errors):
        page.evaluate('''() => {
          Object.defineProperty(navigator,'canShare',{configurable:true,value:()=>false});
          window.__exportDrafts=[];
          window.webxdc.sendToChat=async draft=>{window.__exportDrafts.push(draft)};
          exportSheet(new Blob(['original'],{type:'text/plain'}),'ejemplo.txt');
        }''')
        page.get_by_role('button', name='Guardar fuera o compartir', exact=False).click()
        page.wait_for_function('window.__exportDrafts.length === 1')
        assert page.evaluate('window.__exportDrafts[0].file.name') == 'ejemplo.txt'
        assert page.evaluate('window.__exportDrafts[0].file.blob.size') == 8
        assert 'guardado' not in page.locator('#toasts').inner_text().lower()
        # A cancelled chooser must not open a second base64 draft.
        page.evaluate('''() => {window.__exportDrafts=[];window.webxdc.sendToChat=async d=>{
          window.__exportDrafts.push(d);throw new DOMException('cancelled','AbortError');};
          exportSheet(new Blob(['x']),'x.txt');}''')
        page.get_by_role('button', name='Guardar fuera o compartir', exact=False).click()
        page.wait_for_function('window.__exportDrafts.length === 1')
        page.wait_for_timeout(100)
        assert page.evaluate('window.__exportDrafts.length') == 1
        assert errors == []


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
def test_live_is_compact_with_accessible_privacy_and_no_device_link(engine):
    with browser_fixture('es', {'width': 320, 'height': 740}, engine=engine) as (page, errors):
        install_live_frame_fixture(page)
        assert page.locator('.live-brief').is_visible()
        # The default mode can restore saved cookies, so disclose that before
        # starting even though the option panel remains collapsed.
        assert page.locator('.live-mode-note').is_visible()
        assert 'Sesión guardable en el servidor' in page.locator('.live-mode-note').inner_text()
        assert not page.locator('.live-privacy').evaluate('el=>el.open')
        assert not page.locator('.live-session-options').evaluate('el=>el.open')
        assert page.locator('.live-device-link').count() == 0
        assert page.get_by_role('link', name='Abrir dirección inicial en el navegador del dispositivo').count() == 0
        page.locator('.live-privacy > summary').click()
        assert page.get_by_text('Chromium en el servidor; cookies solo si las permites.', exact=False).is_visible()
        page.locator('.live-session-options > summary').click()
        assert page.get_by_role('button', name='Olvidar sesión', exact=False).count() == 1
        page.get_by_role('button', name='Iniciar').click()
        page.wait_for_function('window.liveWeb.ready')
        assert page.locator('.live-extra-controls').is_visible()
        assert not page.locator('.live-extra-controls').evaluate('el=>el.open')
        page.locator('.live-extra-controls > summary').click()
        assert page.get_by_role('button', name='Guardar sesión', exact=False).count() == 1
        assert errors == []
