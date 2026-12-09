"""Compact optional actions, tested as synthetic admin and member."""
import pytest
from tests.test_webxdc_browser import browser_fixture

@pytest.mark.parametrize('admin',[True,False])
def test_link_action_preserves_quality_and_uses_no_extra_tab(admin):
    with browser_fixture('es',{'width':390,'height':844},init_script='window.__fixtureAdmin='+str(admin).lower()+';') as (page,errors):
        initial_tabs=page.locator('.tab').count()
        page.evaluate('''() => {
          cache.delivery={link:true};window.deliveryCalls=[];
          const original=bridge.call.bind(bridge);
          bridge.call=(op,args,opts)=>{
            if(op==='action'){window.deliveryCalls.push(args);return Promise.resolve({jobs:[]});}
            return original(op,args,opts);
          };
          qualitySheet('audio','https://example.test/track');
        }''')
        assert page.locator('#sheet .delivery-link').count()==1
        page.locator('#sheet .delivery-link').click()
        page.wait_for_function('window.deliveryCalls.length===1')
        args=page.evaluate('window.deliveryCalls[0]')
        assert args['delivery']=='link' and args['kind']=='audio'
        assert args['quality']>0 and args['audio_format'] in ['m4a','mp3','opus']
        assert page.locator('.tab').count()==initial_tabs
        assert errors==[]

@pytest.mark.parametrize('admin',[True,False])
def test_copy_open_result_and_capability_gate(admin):
    with browser_fixture('es',{'width':320,'height':844},init_script='window.__fixtureAdmin='+str(admin).lower()+';') as (page,errors):
        page.evaluate('cache.delivery={link:false}; go("downloads")')
        page.wait_for_timeout(250)
        assert page.locator('#view .delivery-link').count()==0
        page.evaluate('''() => {
          cache.delivery={link:true};go('downloads');
          const job={id:'123',title:'sample.bin',kind:'file',status:'done',hold:false,size:123,done:123,parts:0,
            delivered:0,created:0,error:'',warning:'',result_link:'https://files.example.test/sample?signature=synthetic'};
          document.querySelector('#view').appendChild(jobCard(job));
          window.deliveryCopied='';window.copyText=value=>{window.deliveryCopied=value;};
        }''')
        assert page.locator('#view .delivery-link').count()==1
        card=page.locator('[data-job-id="123"]')
        assert card.get_by_role('link',name='Abrir').get_attribute('href').startswith('https://files.example.test/')
        card.get_by_role('button',name='Copiar',exact=True).click()
        assert page.evaluate('window.deliveryCopied').startswith('https://files.example.test/')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert errors==[]

@pytest.mark.parametrize('locale',['es','en'])
def test_known_capacity_rejection_is_held_without_false_complete_progress(locale):
    from michiflin import miniapp
    data=miniapp.job_view({'id':'123','title':'original.bin','kind':'file','status':'queued','hold':True,
        'size':511036,'progress':511036,'delivery_method':'link','delivery_phase':'rejected',
        'delivery_progress':0,'error':'delivery_capacity'},locale)
    with browser_fixture(locale,{'width':320,'height':844}) as (page,errors):
        page.evaluate('''job=>{go('downloads');document.querySelector('#view').appendChild(jobCard(job));window.capacityQueueCalls=[];
          const original=bridge.call.bind(bridge);bridge.call=(op,args,opts)=>{if(op==='queue'){capacityQueueCalls.push(args);return Promise.resolve({jobs:[]});}return original(op,args,opts);};}''',data)
        card=page.locator('[data-job-id="123"]')
        assert '507' in card.inner_text()
        assert card.get_by_role('link',name='Abrir' if locale=='es' else 'Open',exact=True).count()==0
        assert page.evaluate('capacityQueueCalls.length')==0
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert errors==[]
