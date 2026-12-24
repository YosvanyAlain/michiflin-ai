import pytest
from tests.test_help_group import group
from tests.test_webxdc_browser import browser_fixture, screenshot_if_requested
from tests.group_contrast import CONTRAST

OPEN = '''()=>{
 const original=bridge.call.bind(bridge);bridge.call=async(op,args,opts)=>{
 if(op!=='community')return original(op,args,opts);
 const v=await(await fetch('/api/delivery',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,args})})).json();
 if(v.error)throw Error(v.error);return v.data;};go('community');
}'''

@pytest.mark.parametrize('engine,width,theme',[('chromium',320,'light'),('webkit',390,'dark'),('chromium',1280,'dark')])
def test_full_names_curated_palette_and_filtered_navigation(group,engine,width,theme):
    name='María Fernanda Rodríguez de la Concepción López'[:48]
    group('owner@x.org','join',alias='Alex',color='#ffffee')
    group('reader@x.org','join',alias=name,color='#000011')
    first=group('reader@x.org','send',text='Mensaje original de referencia')['messages'][0]
    group('owner@x.org','send',text='Respuesta visible',reply_to=first['id'])
    group('owner@x.org','pin',id=first['id'])
    with browser_fixture('es',{'width':width,'height':844},engine=engine,delivery_handler=lambda r:group('owner@x.org',**r['args'])) as (page,errors):
        page.evaluate("theme=>{prefs.theme=theme;applyLook()}",theme)
        page.evaluate(OPEN)
        page.locator('.hg-quote').wait_for()
        author=page.locator('.hg-message:not(.is-mine) .hg-author')
        assert author.inner_text()==name
        assert author.evaluate('e=>e.scrollWidth<=e.clientWidth+1 && e.scrollHeight<=e.clientHeight+1')
        for a in page.locator('.hg-message .hg-author').all():assert a.evaluate(CONTRAST)>=4.5
        toggle=page.get_by_role('button',name='Buscar mensajes',exact=True)
        search=page.get_by_role('searchbox',name='Buscar en la conversación',exact=True)
        # A repaint can eat the first click or close the tools again;
        # the visible searchbox is the truth, retry the toggle for it.
        for _ in range(4):
            if search.is_visible():break
            toggle.click();page.wait_for_timeout(250)
        page.wait_for_timeout(2000)
        assert search.is_visible(),page.evaluate(
            "()=>{const t=document.querySelector('.hg-tools');const i=t&&t.querySelector('input');"
            "const r=i&&i.getBoundingClientRect();const top=r&&document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);"
            "return JSON.stringify({toolsHidden:t&&t.hidden,toolsDisplay:t&&getComputedStyle(t).display,"
            "input:!!i,rect:r&&[r.x,r.y,r.width,r.height],display:i&&getComputedStyle(i).display,"
            "visibility:i&&getComputedStyle(i).visibility,disabled:i&&i.disabled,readOnly:i&&i.readOnly,"
            "active:document.activeElement===i,top:top&&(top.className||top.tagName),"
            "shellInert:document.querySelector('.hg-pro')?.inert,"
            "expanded:document.querySelector('.hg-header [aria-expanded]')?.getAttribute('aria-expanded')})}")
        # Type like a person: fill() never becomes actionable on this
        # input in Actions although it is visible and focused.
        search.click();page.keyboard.type('Respuesta visible')
        page.wait_for_function("document.querySelectorAll('.hg-message').length===1")
        page.locator('.hg-quote').click()
        assert page.locator('.hg-message').count()==2
        assert page.locator('.hg-highlight').get_attribute('data-id')==first['id']
        # Jumping to the quoted message closes the search; reopen it.
        for _ in range(4):
            if search.is_visible():break
            toggle.click();page.wait_for_timeout(250)
        assert search.is_visible()
        search.click();page.keyboard.type('Respuesta visible')
        page.wait_for_function("document.querySelectorAll('.hg-message').length===1")
        page.locator('.hg-pin-target').click()
        # Jumping to the pinned message also closes and clears the search;
        # input_value() on the hidden searchbox would wait forever.
        assert not search.is_visible()
        assert page.locator('.hg-message').count()==2
        for _ in range(4):
            if search.is_visible():break
            toggle.click();page.wait_for_timeout(250)
        assert search.is_visible() and search.input_value()==''
        page.get_by_role('button',name='Mi perfil',exact=True).click()
        # Curated palette plus the member's current custom colour.
        assert page.locator('.hg-color-swatch').count()==13
        assert page.locator('.hg-editor-preview').is_visible()
        page.get_by_role('button',name='Color Rosa',exact=True).click()
        page.get_by_role('button',name='Guardar cambios',exact=True).click()
        page.wait_for_function("document.querySelector('#sheet').hidden")
        assert group('owner@x.org')['me']['color']=='rose'
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        screenshot_if_requested(page, f'group-{engine}-{width}-{theme}')
        assert errors==[]


def test_real_touch_swipe_and_vertical_cancel(group):
    group('owner@x.org','join',alias='Alex');group('reader@x.org','join',alias='Sam')
    group('reader@x.org','send',text='Desliza este mensaje para responder')
    with browser_fixture('es',{'width':390,'height':844},touch=True,delivery_handler=lambda r:group('owner@x.org',**r['args'])) as (page,errors):
        page.evaluate(OPEN);message=page.locator('.hg-message:not(.is-mine) p');message.wait_for()
        rect=message.bounding_box();x=rect['x']+15;y=rect['y']+rect['height']/2
        cdp=page.context.new_cdp_session(page)
        def gesture(dx,dy,cancel=False):
            cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y,'id':0}]})
            for step in (.2,.4,.6,.8,1):cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':x+dx*step,'y':y+dy*step,'id':0}]})
            cdp.send('Input.dispatchTouchEvent',{'type':'touchCancel' if cancel else 'touchEnd','touchPoints':[]})
        gesture(8,65)
        assert not page.locator('.hg-compose-context').is_visible()
        gesture(70,0,True)
        assert not page.locator('.hg-compose-context').is_visible()
        gesture(75,1)
        page.locator('.hg-compose-context:visible').wait_for()
        assert 'Sam' in page.locator('.hg-compose-context').inner_text()
        assert page.get_by_role('textbox',name='Mensaje',exact=True).evaluate('e=>e===document.activeElement')
        assert errors==[]
