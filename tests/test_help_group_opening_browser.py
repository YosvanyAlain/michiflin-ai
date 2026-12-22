import pytest
from tests.test_webxdc_browser import browser_fixture, screenshot_if_requested

MOCK="""({joined:true,me:{uid:'me',alias:'Ana Pérez',avatar:'123456789012345678901234',color:'blue',active:true},members:[{uid:'me',alias:'Ana Pérez',avatar:'123456789012345678901234',color:'blue',active:true}],messages:[],seq:1,colors:['blue','teal'],admin:false})"""

@pytest.mark.parametrize('engine,width',[('chromium',320),('webkit',390)])
def test_opening_is_clear_during_script_and_network_load(engine,width):
    with browser_fixture('es',{'width':width,'height':844},engine=engine) as (page,errors):
        scripts=[]
        page.route('**/views/community.js',lambda route:scripts.append(route))
        page.evaluate('''()=>{const original=bridge.call.bind(bridge);window.groupRequests=0;bridge.call=(op,args,options)=>{if(op==='community'&&args.do==='sync'){groupRequests++;return new Promise(resolve=>window.finishGroupLoading=resolve);}return original(op,args,options);};go('community');}''')
        page.locator('.hg-opening-status').wait_for()
        assert page.locator('.hg-skeleton-message').count()==3
        assert 'Cargando mensajes del grupo' in page.locator('.hg-opening-status').inner_text()
        assert page.locator('.hg-compose').count()==0
        assert page.locator('.hg-opening').evaluate("e=>Math.abs(e.getBoundingClientRect().bottom-e.querySelector('.hg-footer').getBoundingClientRect().bottom)<3")
        page.locator('script[src="views/community.js"]').wait_for(state='attached')
        assert len(scripts)==1
        scripts[0].continue_()
        page.wait_for_function('typeof window.finishGroupLoading==="function"')
        assert page.locator('.hg-opening').get_attribute('aria-busy')=='true'
        assert page.evaluate('groupRequests')==1
        screenshot_if_requested(page, f'group-opening-{engine}-{width}')
        page.evaluate('window.finishGroupLoading('+MOCK+')')
        page.locator('.hg-compose').wait_for()
        assert page.locator('.help-group').get_attribute('aria-busy')=='false'
        assert page.locator('.hg-skeleton-message').count()==0
        page.get_by_role('button',name='Mi perfil',exact=True).click()
        assert page.locator('.hg-avatar-preview svg text').text_content()=='AP'
        assert page.locator('.hg-avatar-preview svg').locator('path,circle,ellipse,linearGradient').count()==0
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert errors==[]


def test_opening_error_has_explicit_retry_without_an_empty_chat():
    with browser_fixture('es',{'width':390,'height':844}) as (page,errors):
        page.evaluate('''()=>{const original=bridge.call.bind(bridge);window.groupRequests=0;bridge.call=(op,args,options)=>{if(op==='community'&&args.do==='sync'){groupRequests++;if(groupRequests===1)return Promise.reject(Error('No llegó la respuesta.'));return new Promise(resolve=>window.finishGroupLoading=resolve);}return original(op,args,options);};go('community');}''')
        page.get_by_role('button',name='Reintentar',exact=True).wait_for()
        assert 'No se pudo abrir' in page.locator('.hg-header').inner_text()
        assert page.locator('.hg-compose').count()==0
        page.get_by_role('button',name='Reintentar',exact=True).click()
        page.locator('.hg-opening-status').wait_for()
        assert page.evaluate('groupRequests')==2
        page.evaluate('window.finishGroupLoading('+MOCK+')')
        page.locator('.hg-compose').wait_for()
        assert errors==[]


def test_slow_opening_explains_wait_and_late_reply_cannot_reopen_chat():
    with browser_fixture('es',{'width':390,'height':844}) as (page,errors):
        page.evaluate('''()=>{const original=bridge.call.bind(bridge);window.groupRequests=0;bridge.call=(op,args,opts)=>{if(op==='community'&&args.do==='sync'){groupRequests++;return new Promise(resolve=>window.finishGroupLoading=resolve);}return original(op,args,opts);};go('community');}''')
        page.locator('.hg-opening-status').wait_for()
        page.get_by_text('La respuesta está tardando un poco…',exact=True).wait_for(timeout=10000)
        assert page.evaluate('groupRequests')==1
        assert page.locator('.hg-compose').count()==0
        page.evaluate("go('home')")
        page.evaluate('window.finishGroupLoading('+MOCK+')')
        page.wait_for_timeout(150)
        assert page.evaluate('current.view')=='home'
        assert page.locator('.help-group').count()==0
        assert errors==[]
