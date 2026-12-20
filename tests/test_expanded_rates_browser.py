"""Six informal currencies remain separate from API crypto and bank quotes."""
import pytest
from tests.test_webxdc_browser import browser_fixture, screenshot_if_requested


@pytest.mark.parametrize('engine,width,admin',[('chromium',320,False),('webkit',390,False),('chromium',1280,True),('webkit',390,True)])
def test_six_published_quotes_grouping_conversion_and_offline(engine,width,admin):
    with browser_fixture('es',{'width':width,'height':844},engine=engine,init_script='window.__fixtureAdmin='+str(admin).lower()+';') as (page,errors):
        page.wait_for_function('cache.at>0&&!syncing')
        page.evaluate('''() => {
          const data={rates:{USD:970,ECU:1020,MLC:18.6,BTC:845.77,TRX:418.59},at:now(),stale:false,
            derived_allowed:true,refresh_seconds:300,source:'elTOQUE API',
            published_table:{rates:{USD:970,EUR:1020,CAD:622.92,MXN:52.50,ZELLE:991.09,CLA:932.15},
              at:now()-60,market:'informal',source:'elTOQUE · tabla publicada',stale:false}};
          store.set('rates',data);rateDerivedApproved=true;
          bridge.request=()=>({id:'offline-six',promise:Promise.reject(new Error('Offline'))});
          go('home');
        }''')
        page.locator('.home-banner-dot').nth(1).click()
        assert page.locator('.rate-banner .rate-pill').count()==6
        assert page.locator('.rate-banner .rate-code').all_inner_texts()==['USD','EUR','CAD','MXN','ZELLE','CLA']
        assert 'TRX' not in page.locator('.rate-banner').inner_text()
        assert page.locator('.rate-banner .rate-num').evaluate_all("nodes=>nodes.every(e=>e.scrollWidth<=e.clientWidth+1 && e.getBoundingClientRect().height<=parseFloat(getComputedStyle(e).lineHeight)*1.1)")
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        screenshot_if_requested(page,f'expanded-six-{engine}-{width}-{admin}')
        page.evaluate("go('rates')")
        fiat=page.locator('.rates-market').filter(has=page.locator('h3').get_by_text('Divisas · mercado informal',exact=True))
        assert fiat.locator('.rate').count()==6
        assert fiat.get_by_text('Saldo Zelle',exact=True).is_visible()
        assert fiat.get_by_text('Tarjeta Clásica',exact=True).is_visible()
        assert page.locator('.rates-market').count()==2
        assert page.locator('.rate-grid').get_by_text('1 EUR',exact=True).count()==1
        assert page.locator('.rate-grid').get_by_text('1 MLC',exact=True).count()==0
        page.locator('.convert-row select').select_option('CAD')
        assert not page.locator('.convert-row input').is_disabled()
        page.locator('.convert-row input').fill('1')
        assert '622,92' in page.locator('.convert-out').inner_text()
        before=page.evaluate("store.get('rates').published_table.at")
        page.evaluate('refreshSharedRates().catch(()=>{})')
        page.wait_for_function("store.get('rates').published_table.stale===true")
        assert page.evaluate("store.get('rates').published_table.at")==before
        assert page.locator('.convert-row input').is_disabled()
        page.evaluate("go('home')")
        page.locator('.home-banner-dot').nth(1).click()
        assert page.locator('.rate-banner.is-stale').is_visible()
        assert page.locator('.rate-banner .rate-pill').count()==6
        assert not page.locator('[data-ui-recovery]').count()
        assert errors==[]


def test_independent_source_timestamps_do_not_regress():
    with browser_fixture('es',{'width':390,'height':844}) as (page,errors):
        assert page.evaluate('''() => {
          const table=at=>({rates:{USD:1,EUR:2,CAD:3,MXN:4,ZELLE:5,CLA:6},market:'informal',at});
          const old={rates:{USD:900},at:now()-20,published_table:table(now()-30)};
          const incoming={rates:{USD:970},at:now(),published_table:table(now()-60)};
          const merged=mergeRateEnvelope(old,incoming);
          const later=mergeRateEnvelope(merged,{rates:{USD:800},at:now()-100,published_table:table(now()-10)});
          return merged.rates.USD===970 && merged.published_table.at===old.published_table.at &&
            later.rates.USD===970 && later.published_table.at>merged.published_table.at;
        }''')
        assert errors==[]
