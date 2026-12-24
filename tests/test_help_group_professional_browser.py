import pytest
from tests.test_webxdc_browser import browser_fixture, screenshot_if_requested
from tests.test_help_group import group
from michiflin import state

@pytest.mark.parametrize('engine,width',[('chromium',320),('webkit',390),('chromium',1280)])
def test_real_group_reply_edit_pin_search_draft_and_layout(group,engine,width):
    group('owner@x.org','join',alias='Alex')
    group('reader@x.org','join',alias='Sam')
    first=group('owner@x.org','send',text='¿Cómo organizo mis descargas?')['messages'][0]
    group('reader@x.org','send',text='En la sección Descargas puedes ver tus archivos.',reply_to=first['id'])
    for member in state.data['help_group']['members'].values():member['last_sent']=0
    def handler(request):
        assert request['op']=='community'
        return group('owner@x.org',**request.get('args',{}))
    with browser_fixture('es',{'width':width,'height':844},engine=engine,delivery_handler=handler) as (page,errors):
        page.evaluate('''() => {
          const original=bridge.call.bind(bridge);
          bridge.call=async(op,args,opts)=>{
            if(op!=='community')return original(op,args,opts);
            const r=await fetch('/api/delivery',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,args})});
            const value=await r.json();if(value.error)throw Error(value.error);return value.data;
          };go('community');
        }''')
        page.locator('.hg-message').first.wait_for()
        assert page.locator('.hg-message').count()==2
        assert page.locator('.hg-quote').inner_text().startswith('Alex')
        page.get_by_role('textbox',name='Mensaje',exact=True).fill('Borrador conservado')
        page.locator('.hg-message').first.get_by_role('button',name='Acciones del mensaje').click()
        page.get_by_role('button',name='Editar mensaje').click()  # label carries the minutes left
        page.get_by_role('textbox',name='Mensaje',exact=True).fill('Pregunta corregida')
        page.get_by_role('button',name='Enviar',exact=True).click()
        page.wait_for_function("document.querySelector('.hg-bubble p').textContent==='Pregunta corregida'")
        assert page.get_by_role('textbox',name='Mensaje',exact=True).input_value()=='Borrador conservado'
        page.locator('.hg-message').last.get_by_role('button',name='Acciones del mensaje').click()
        page.get_by_role('button',name='Responder',exact=True).click()
        assert 'Sam' in page.locator('.hg-compose-context').inner_text()
        page.get_by_role('textbox',name='Mensaje',exact=True).fill('Gracias, ya lo encontré.')
        page.get_by_role('button',name='Enviar',exact=True).click()
        page.wait_for_function("document.querySelectorAll('.hg-message').length===3")
        assert page.locator('.hg-message').last.locator('.hg-quote').inner_text().startswith('Sam')
        page.locator('.hg-message').first.get_by_role('button',name='Acciones del mensaje').click()
        page.get_by_role('button',name='Fijar mensaje',exact=True).click()
        page.locator('.hg-pinned:visible').wait_for()
        assert 'Pregunta corregida' in page.locator('.hg-pinned').inner_text()
        page.get_by_role('button',name='Buscar mensajes',exact=True).click()
        page.get_by_role('searchbox',name='Buscar en la conversación',exact=True).fill('Gracias')
        assert page.locator('.hg-message').count()==1
        page.get_by_role('button',name='Cerrar búsqueda',exact=True).click()
        assert page.locator('.hg-message').count()==3
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert page.locator('.hg-header').evaluate('(el)=>el.scrollWidth<=el.clientWidth')
        assert page.locator('.hg-compose').evaluate('(el)=>el.scrollWidth<=el.clientWidth')
        screenshot_if_requested(page, f'group-pro-{engine}-{width}')
        assert errors==[]

@pytest.mark.parametrize('width',[320,390,1280])
def test_history_compact_versions_and_storage_excluded_forever(width):
    with browser_fixture('es',{'width':width,'height':844}) as (page,errors):
        page.evaluate("go('changelog')")
        page.locator('.cl-versions-strip').wait_for()
        page.locator('.cl-versions-strip').evaluate("async e=>{await Promise.all(e.getAnimations({subtree:true}).map(a=>a.finished.catch(()=>{})));}")
        pills=page.locator('.cl-ver-pill')
        assert pills.count()==2
        assert page.locator('.cl-versions-strip').evaluate("e=>{const p=[...e.querySelectorAll('.cl-ver-pill')];return Math.abs(p[0].getBoundingClientRect().y-p[1].getBoundingClientRect().y)<2;}")
        assert page.locator('.cl-versions-strip').bounding_box()['height']<48
        result=page.evaluate('''()=>publicChangelogReleases([{scope:'miniapp',audience:'public',headline:{es:'Mejoras'},items:[{audience:'public',es:'Implementación de S3'},{audience:'public',en:'toDus storage update'},{audience:'public',es:'Grupo de Ayuda renovado'}]}])''')
        assert len(result[0]['items'])==1
        assert result[0]['items'][0]['es']=='Grupo de Ayuda renovado'
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert errors==[]

def test_premium_composer_search_jump_and_touch_targets(group):
    group('owner@x.org','join',alias='Alex')
    group('reader@x.org','join',alias='Sam')
    for i in range(14):
        who='owner@x.org' if i%2==0 else 'reader@x.org'
        group(who,'send',text=f'Mensaje {i} sobre descargas y libros para practicar con calma.')
        for member in state.data['help_group']['members'].values():member['last_sent']=0
    def handler(request):
        assert request['op']=='community'
        return group('owner@x.org',**request.get('args',{}))
    with browser_fixture('es',{'width':390,'height':844},delivery_handler=handler) as (page,errors):
        page.evaluate('''() => {
          const original=bridge.call.bind(bridge);
          bridge.call=async(op,args,opts)=>{
            if(op!=='community')return original(op,args,opts);
            const r=await fetch('/api/delivery',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,args})});
            const value=await r.json();if(value.error)throw Error(value.error);return value.data;
          };go('community');
        }''')
        page.locator('.hg-message').first.wait_for()
        # Every primary control is a real 44px touch target.
        for name in ('Buscar mensajes','Miembros','Mi perfil','Opciones','Adjuntar','Enviar'):
            box=page.get_by_role('button',name=name,exact=True).bounding_box()
            assert box['width']>=44 and box['height']>=44, (name,box)
        box=page.locator('.hg-message').last.get_by_role('button',name='Acciones del mensaje').bounding_box()
        assert box['width']>=44 and box['height']>=44, box
        # Counter and draft state are always visible, not only near the cap.
        assert page.locator('.hg-counter').inner_text()=='0 / 2000'
        page.get_by_role('textbox',name='Mensaje',exact=True).fill('Borrador premium')
        assert page.locator('.hg-counter').inner_text()=='16 / 2000'
        assert page.locator('.hg-compose-status').inner_text()=='Borrador guardado'
        page.get_by_role('textbox',name='Mensaje',exact=True).fill('')
        # Search announces its count and highlights the needle in place.
        page.get_by_role('button',name='Buscar mensajes',exact=True).click()
        assert page.get_by_role('button',name='Buscar mensajes',exact=True).get_attribute('aria-expanded')=='true'
        page.get_by_role('searchbox',name='Buscar en la conversación',exact=True).fill('descargas')
        assert '14 resultados' in page.locator('.hg-search-count').inner_text()
        assert page.locator('.hg-mark').first.inner_text()=='descargas'
        page.get_by_role('button',name='Cerrar búsqueda',exact=True).click()
        assert page.locator('.hg-message').count()==14
        # Reading history offers jump-to-latest; a new message is counted
        # and divided instead of yanking the view to the bottom.
        page.evaluate("()=>{const l=document.querySelector('.hg-messages');l.scrollTop=0;l.dispatchEvent(new Event('scroll'))}")
        page.locator('.hg-jump:visible').wait_for()
        assert 'Ir al final' in page.locator('.hg-jump').inner_text()
        group('reader@x.org','send',text='Llegué mientras leías el historial.')
        page.get_by_role('button',name='Opciones',exact=True).click()
        page.get_by_role('button',name='Actualizar conversación',exact=True).click()
        page.wait_for_function("document.querySelector('.hg-jump')?.textContent.includes('1 mensaje nuevo')")
        assert page.locator('.hg-new-divider').count()==1
        page.locator('.hg-jump').click()
        page.wait_for_function("!document.querySelector('.hg-new-divider')")
        assert errors==[]
