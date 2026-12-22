from tests.group_contrast import CONTRAST
"""Two isolated browser clients sharing the real group handler (no canned snapshots)."""
from michiflin import __version__
from tests.test_help_group import group
from tests.test_webxdc_browser import browser_fixture


def test_two_clients_converse_reply_react_and_keep_identity(group):
    group('owner@x.org','join',alias='Alex Rivera',color='blue')
    group('reader@x.org','join',alias='Sam Torres',color='rose')
    def handler(request):
        return group(request['who'],**request['args'])
    connect='''()=>{
      const original=bridge.call.bind(bridge);bridge.call=async(op,args,opts)=>{
        if(op!=='community')return original(op,args,opts);
        const result=await(await fetch('/api/delivery',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,args,who:window.qaIdentity})})).json();
        if(result.error)throw Error(result.error);return result.data;
      };go('community');
    }'''
    with browser_fixture('es',{'width':390,'height':844},delivery_handler=handler) as (a,ae):
        context=a.context.browser.new_context(viewport={'width':390,'height':844},locale='es',bypass_csp=True)
        try:
            b=context.new_page();be=[];b.on('pageerror',lambda e:be.append(str(e)));b.add_init_script("window.__fixtureAdmin=true;localStorage.setItem('mf.tour_done','true');localStorage.setItem('mf.changelog.seen',JSON.stringify("+repr(__version__)+"));");b.goto(a.url);b.wait_for_function("cache.at>0 && !syncing && viewReady() && window.__michiflinStartupDone===true")
            a.evaluate("window.qaIdentity='owner@x.org'");b.evaluate("window.qaIdentity='reader@x.org'")
            for page in (a,b):
                page.evaluate(connect)
                page.get_by_role('textbox',name='Mensaje',exact=True).wait_for()
            a.get_by_role('textbox',name='Mensaje',exact=True).fill('Hola Sam, ¿puedes leerme?')
            a.get_by_role('button',name='Enviar',exact=True).click()
            b.get_by_text('Hola Sam, ¿puedes leerme?',exact=True).wait_for(timeout=20000)
            assert b.locator('.hg-author').inner_text()=='Alex Rivera'
            b.locator('.hg-message').first.get_by_role('button',name='Acciones del mensaje').click()
            b.get_by_role('button',name='Responder',exact=True).click()
            b.get_by_role('textbox',name='Mensaje',exact=True).fill('Sí, te leo desde mi propia cuenta.')
            b.get_by_role('button',name='Enviar',exact=True).click()
            a.get_by_text('Sí, te leo desde mi propia cuenta.',exact=True).wait_for(timeout=20000)
            assert a.locator('.hg-quote b').inner_text()=='Alex Rivera'
            assert a.locator('.hg-message:not(.is-mine) .hg-author').inner_text()=='Sam Torres'
            assert b.locator('.hg-message.is-mine .hg-author').inner_text()=='Sam Torres'
            a.locator('.hg-message:not(.is-mine)').get_by_role('button',name='Acciones del mensaje').click()
            a.get_by_role('button',name='Reaccionar con 👍',exact=True).click()
            b.locator('.hg-reaction').wait_for(timeout=20000)
            assert b.locator('.hg-reaction').inner_text().replace('\n','')=='👍1'
            assert a.locator('.hg-author[data-color="rose"]').evaluate(CONTRAST)>=4.5
            for page in (a,b):
                page.locator('.hg-messages').evaluate('e=>e.scrollTop=0')
            a.screenshot(path='/home/user/.michiflin-agent/group-conversation-owner.png',animations='disabled')
            b.screenshot(path='/home/user/.michiflin-agent/group-conversation-member.png',animations='disabled')
            assert ae==[] and be==[]
        finally:
            context.close()
