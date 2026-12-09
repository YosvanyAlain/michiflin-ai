from tests.group_contrast import CONTRAST
import base64
import io
import pytest
from PIL import Image
from tests.test_help_group import group
from tests.test_webxdc_browser import browser_fixture
from michiflin import state


@pytest.mark.parametrize('engine,width',[('chromium',320),('webkit',390),('chromium',1280)])
def test_premium_avatar_roles_reactions_poll_and_photo(group,engine,width):
    group('owner@x.org','join',alias='Alex',color='blue',avatar_style='portrait',avatar_seed='014578abcdef234567890123')
    group('reader@x.org','join',alias='Sam',color='rose',avatar_style='orbit',avatar_seed='cab456789012345678901234')
    group('owner@x.org','send',text='Bienvenidos. Compartamos ideas y soluciones.')
    image=io.BytesIO();Image.new('RGB',(320,180),'#568e9b').save(image,format='PNG')
    group('reader@x.org','send',attachment={'name':'foto.png','mime':'image/png','data':base64.b64encode(image.getvalue()).decode()})
    for p in state.data['help_group']['members'].values():p['last_sent']=0
    group('reader@x.org','send',poll={'question':'¿Qué guía te gustaría ver primero?','options':['Primeros pasos','Organizar archivos','Consejos de uso']})
    for p in state.data['help_group']['members'].values():p['last_sent']=0
    def handler(request):
        return group('owner@x.org',**request['args'])
    with browser_fixture('es',{'width':width,'height':844},engine=engine,delivery_handler=handler) as (page,errors):
        page.evaluate('''()=>{
          const original=bridge.call.bind(bridge);bridge.call=async(op,args,opts)=>{
            if(op!=='community')return original(op,args,opts);
            const data=await(await fetch('/api/delivery',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,args})})).json();
            if(data.error)throw Error(data.error);return data.data;
          };go('community');
        }''')
        page.locator('.hg-poll').wait_for()
        for color,expected in [('blue','rgb(51, 123, 196)'),('rose','rgb(196, 82, 123)')]:
            author=page.locator(f'.hg-author[data-color="{color}"]').first
            assert author.evaluate(CONTRAST)>=4.5
            avatar=page.locator(f'.hg-message:not(.is-grouped) .hg-avatar[data-color="{color}"]')
            assert avatar.evaluate('e=>e.getBoundingClientRect().width>=30 && e.getBoundingClientRect().height>=30 && getComputedStyle(e).visibility==="visible"')
            assert avatar.locator('svg').evaluate('e=>e.getBoundingClientRect().width>=30 && e.getBoundingClientRect().height>=30')
        assert page.locator('.hg-message.is-mine .hg-author').inner_text()=='Alex' 
        assert page.locator('.hg-role-admin').inner_text()=='Administrador'
        assert page.locator('.hg-avatar-monogram svg').first.locator('text').count()==1
        page.locator('.hg-message').first.get_by_role('button',name='Acciones del mensaje').click()
        page.get_by_role('button',name='Reaccionar con 👍',exact=True).click()
        page.locator('.hg-reaction.is-mine').wait_for()
        assert page.locator('.hg-reaction.is-mine').inner_text().replace('\n','')=='👍1'
        page.locator('.hg-poll-option').nth(1).click()
        page.locator('.hg-poll-option.is-voted').wait_for()
        assert '100%' in page.locator('.hg-poll-option.is-voted').inner_text()
        page.get_by_role('button',name='foto.jpg',exact=True).click()
        page.locator('.hg-attachment img').wait_for()
        assert page.locator('.hg-attachment img').evaluate('e=>e.complete && e.naturalWidth===320')
        page.get_by_role('button',name='Mi perfil',exact=True).click()
        assert page.locator('.hg-avatar-choice').count()==0
        assert page.get_by_text('Vista previa del nombre y las iniciales. El contraste se ajusta para facilitar la lectura.',exact=True).is_visible()
        page.wait_for_function("document.querySelector('.hg-avatar-preview').getBoundingClientRect().width>=71")
        page.get_by_role('textbox',name='Nombre',exact=True).fill('Alex Rivera')
        assert page.locator('.hg-avatar-preview svg text').text_content()=='AR'
        page.screenshot(path=f'/home/user/.michiflin-agent/group-simple-avatar-{engine}-{width}.png')
        page.get_by_role('button',name='Guardar',exact=True).click()
        page.get_by_role('button',name='Adjuntar',exact=True).click()
        page.get_by_role('button',name='Encuesta',exact=True).click()
        page.get_by_role('textbox',name='Pregunta',exact=True).fill('¿Cuándo compartimos la guía?')
        page.get_by_role('textbox',name='Opciones, una por línea',exact=True).fill('Hoy\nMañana')
        page.get_by_role('button',name='Crear encuesta',exact=True).click()
        page.wait_for_function("document.querySelectorAll('.hg-poll').length===2")
        page.wait_for_function("document.querySelector('#sheet').hidden")
        page.locator('.hg-messages').evaluate('e=>e.scrollTop=0')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert page.locator('.hg-compose').evaluate('e=>e.scrollWidth<=e.clientWidth')
        assert errors==[]
        page.screenshot(path=f'/home/user/.michiflin-agent/group-premium-{engine}-{width}.png')
