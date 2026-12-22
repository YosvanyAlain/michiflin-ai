import copy
import pytest
from tests.test_webxdc_browser import browser_fixture

@pytest.mark.parametrize('width,engine',[(320,'chromium'),(390,'webkit'),(1280,'chromium')])
def test_single_help_group_join_profile_send_and_members(width,engine):
    with browser_fixture('es',{'width':width,'height':844},engine=engine) as (page,errors):
        page.evaluate('''() => {
          window.groupFixture={joined:false,default_name:'Nombre Delta Chat',admin:false,seq:0,colors:['teal','rose'],members:[],messages:[],me:null};
          const original=bridge.call.bind(bridge);window.groupCalls=[];
          bridge.call=async(op,args,options)=>{
            if(op!=='community')return original(op,args,options);
            groupCalls.push(args);
            const g=groupFixture;
            if(args.do==='join'||args.do==='set_profile'){
              g.joined=true;g.me={uid:'one',alias:args.alias,color:args.color,avatar:args.new_avatar?'f'.repeat(24):'1234567890abcdef12345678',active:true,joined_at:1};g.members=[g.me];
            }
            if(args.do==='send'){g.seq++;g.messages.push({id:'m1',uid:'one',seq:g.seq,text:args.text,author:{...g.me},at:1});}
            if(args.do==='leave')g.joined=false;
            return JSON.parse(JSON.stringify(g));
          };go('community');
        }''')
        page.get_by_role('button',name='Unirme',exact=True).wait_for()
        assert page.get_by_role('textbox',name='Nombre',exact=True).input_value()=='Nombre Delta Chat'
        assert page.locator('.comm-rooms').count()==0
        page.get_by_role('button',name='Unirme',exact=True).click()
        page.get_by_role('textbox',name='Mensaje',exact=True).fill('Hola <script>sin HTML</script>')
        page.get_by_role('button',name='Enviar',exact=True).click()
        page.locator('.hg-bubble p').wait_for()
        assert page.locator('.hg-bubble p').inner_text()=='Hola <script>sin HTML</script>'
        assert page.locator('.hg-avatar svg rect').count()>0
        page.get_by_role('button',name='Mi perfil',exact=True).click()
        page.get_by_role('textbox',name='Nombre',exact=True).fill('Nombre nuevo')
        page.get_by_role('combobox',name='Color',exact=True).select_option('rose')
        page.get_by_role('button',name='Guardar',exact=True).click()
        page.get_by_role('button',name='Miembros',exact=True).click()
        page.wait_for_function("document.querySelector('.hg-member b')?.textContent==='Nombre nuevo'")
        assert page.locator('.hg-member b').inner_text()=='Nombre nuevo'
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert errors==[]
