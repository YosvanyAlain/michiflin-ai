import pytest
from tests.test_webxdc_browser import browser_fixture

@pytest.mark.parametrize('engine',['chromium','webkit'])
@pytest.mark.parametrize('width',[320,390,1280])
def test_compact_admin_and_all_routes_have_one_page_axis(engine,width):
    with browser_fixture('es',{'width':width,'height':844},engine=engine,init_script='window.__fixtureAdmin=true;') as (page,errors):
        page.emulate_media(reduced_motion='reduce')
        routes=page.evaluate('Object.keys(VIEWS)')
        for route in routes:
            page.evaluate('(route)=>go(route)',route)
            page.wait_for_timeout(35)
            sizes=page.locator('#view').evaluate('(e)=>({width:e.clientWidth,scroll:e.scrollWidth,x:e.scrollLeft})')
            assert sizes['scroll']<=sizes['width']+1,(route,width,sizes)
            page.locator('#view').evaluate('(e)=>{e.scrollLeft=100;e.scrollTop=150;}')
            assert page.locator('#view').evaluate('(e)=>e.scrollLeft')==0,(route,width)
        page.evaluate('''()=>{
          go('admin');const box=document.createElement('div');document.querySelector('#view').replaceChildren(box);
          drawAdmin(box,{private_mode:false,users:Array.from({length:77},(_,i)=>({address:`person-${i}@very-long-example-domain.test`,active:true,admin:i===0})),attempts:[],blocked:[],logs:[],log_entries:[],alerts:true});
        }''')
        directory=page.locator('.admin-directory').first
        assert directory.locator('.admin-person-grid > .list-row').count()==6
        directory.get_by_role('button',name='Siguiente').click()
        assert 'person-6@' in directory.inner_text()
        directory.get_by_role('searchbox').fill('person-76@')
        assert directory.locator('.admin-person-grid > .list-row').count()==1
        assert 'person-76@' in directory.inner_text()
        page.screenshot(path=f'/home/user/.michiflin-agent/admin-redesign/admin-{engine}-{width}.png',full_page=True)
        assert errors==[]


def test_usage_directory_is_bounded_and_admin_refresh_keeps_position():
    with browser_fixture('en',{'width':390,'height':844},init_script='window.__fixtureAdmin=true;') as (page,errors):
        page.evaluate('''()=>{
          go('admin');let box=document.querySelector('#view');
          const data={people:Array.from({length:80},(_,i)=>({address:`member-${i}@example.org`,bytes:i*1000,requests:i})),limited:[],days:7};
          box.replaceChildren(usageSection(box,data,false,false));
        }''')
        assert page.locator('.admin-person-grid > .share').count()==6
        page.locator('.admin-directory').get_by_role('button',name='Next').click()
        assert page.locator('.admin-person-grid > .share').count()==6
        assert errors==[]


def test_admin_action_preserves_scroll_and_collapsed_sections():
    with browser_fixture('es',{'width':390,'height':844},init_script='window.__fixtureAdmin=true;') as (page,errors):
        result=page.evaluate('''async()=>{
          go('admin');const view=document.querySelector('#view'),box=document.createElement('div');view.replaceChildren(box);
          const data={private_mode:false,users:Array.from({length:20},(_,i)=>({address:`member-${i}@example.org`,active:true})),attempts:[],blocked:[],logs:[],log_entries:[],alerts:true};
          drawAdmin(box,data);box.querySelector('details').open=false;view.scrollTop=100;
          const before=view.scrollTop,call=bridge.call;bridge.call=async()=>data;
          try{await adminOp(box,{});}finally{bridge.call=call;}
          return {before,after:view.scrollTop,open:box.querySelector('details').open};
        }''')
        assert result['before']==result['after']
        assert result['open'] is False
        assert errors==[]
