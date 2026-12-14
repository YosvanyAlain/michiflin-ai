import pytest
from tests.test_webxdc_browser import browser_fixture

@pytest.mark.parametrize('locale',['es','en'])
def test_admin_limits_and_warp_controls(locale):
    with browser_fixture(locale,{'width':390,'height':844},init_script='window.__fixtureAdmin=true;') as (page,errors):
        page.evaluate('''()=>{
          go('admin'); const box=document.createElement('div');document.body.appendChild(box);
          box.appendChild(transferLimitsSection(box,{transfer_limits:{settings:{user_download_mb:0,user_upload_mb:0,admin_download_mb:0,admin_upload_mb:0,transfer_disk_percent:50}},network_status:{warp_verified:true}}));
          window.limitCall=null;adminOp=async(_box,args)=>{window.limitCall=args;};
        }''')
        card=page.locator('[data-testid=transfer-limits]')
        assert card.locator('input').count()==5
        assert 'WARP:' in card.inner_text()
        card.locator('input').nth(0).fill('3072')
        card.get_by_role('button',name='Guardar límites' if locale=='es' else 'Save limits').click()
        assert page.evaluate('limitCall.values.user_download_mb')==3072
        card.get_by_role('button',name='Comprobar WARP' if locale=='es' else 'Check WARP').click()
        assert page.evaluate('limitCall.do')=='network_check'
        assert errors==[]
