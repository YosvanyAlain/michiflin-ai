"""elTOQUE is reachable in Apps without restoring the retired Home banner."""
import pytest
from tests.test_webxdc_browser import browser_fixture


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
@pytest.mark.parametrize('admin', [True, False])
def test_eltoque_apps_current_rates_refresh_and_history(engine, admin):
    locale = 'es' if admin else 'en'
    with browser_fixture(locale, {'width': 320, 'height': 740}, engine=engine,
                         init_script='window.__fixtureAdmin=' + str(admin).lower() + ';') as (page, errors):
        assert page.locator('.home-banner-dot').count() == 3
        assert page.evaluate("__sentUpdates.filter(x=>x.payload?.op==='rates').length") == 0
        page.locator('.tab[data-tab="apps"]:visible').click()
        page.locator('.tile-rates').click()
        page.locator('.rate-grid .rate').first.wait_for()
        assert page.locator('.rate-grid .rate').count() == 2
        assert page.evaluate('current.view') == 'rates'
        assert page.locator('.convert-row input').is_disabled()
        button = page.get_by_role('button', name=page.evaluate("t('refresh')"), exact=True)
        button.click()
        page.wait_for_function("__sentUpdates.filter(x=>x.payload?.op==='rates'&&!x.payload.args.history).length===2")
        page.get_by_role('button', name=page.evaluate("t('history_load')"), exact=True).click()
        page.locator('.rate-chart .chart-day').first.wait_for()
        assert page.locator('.chart-day').count() == 7
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert errors == []


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
def test_saved_rates_on_failure_never_become_fresh_or_enable_conversion(engine):
    with browser_fixture('es', {'width': 390, 'height': 844}, engine=engine) as (page, errors):
        page.evaluate('''() => {
          store.set('rates',{rates:{USD:390},at:now()-10000,stale:true,derived_allowed:true,refresh_seconds:300});
          const original=bridge.request.bind(bridge);
          bridge.request=(op,...args)=>op==='rates'
            ? {id:'synthetic-failed-rate',promise:Promise.reject(new Error('Synthetic unavailable'))}
            : original(op,...args);
          go('rates');
        }''')
        page.locator('.rate-status.stale').wait_for()
        assert page.locator('.rate b').inner_text() == '390'
        assert page.locator('.convert-row input').is_disabled()
        assert page.locator('.convert-out').inner_text() == ''
        assert page.evaluate("store.get('rates').stale")
        assert errors == []


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
def test_original_values_crypto_labels_and_unknown_units_are_preserved(engine):
    with browser_fixture('es', {'width': 320, 'height': 740}, engine=engine) as (page, errors):
        page.evaluate('''() => {
          const original=bridge.request.bind(bridge);
          bridge.request=(op,...args)=>op==='rates' ? {id:'synthetic-rates',promise:Promise.resolve({
            rates:{USD:390,BTC:818.14,BNB:450},at:now(),stale:false,derived_allowed:true,
            refresh_seconds:300,source:'Synthetic rates fixture'})} : original(op,...args);
          go('rates');
        }''')
        page.locator('.rate-grid .rate').first.wait_for()
        assert page.locator('.rate-grid').get_by_text('1 USD en BTC', exact=True).count() == 1
        assert page.locator('.rate-grid').get_by_text('BNB · unidad por confirmar', exact=True).count() == 1
        assert page.evaluate("store.get('rates').rates.BTC") == 818.14
        assert page.locator('.convert-row input').is_enabled()
        assert page.locator('.convert-row option[value="BNB"]').count() == 0
        assert page.locator('.convert-out').inner_text()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert errors == []


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
def test_invalid_saved_timestamps_are_stale_and_refresh_on_entry(engine):
    with browser_fixture('es', {'width': 320, 'height': 740}, engine=engine) as (page, errors):
        assert page.evaluate('''() => [null, 0, 'invalid', now()+3600].every(at =>
          rateDataStale({rates:{USD:855}, at, derived_allowed:true}))''')
        assert page.evaluate('''() => !rateDataStale({rates:{USD:390},at:now(),refresh_seconds:300})''')
        page.evaluate('''() => {
          store.set('rates',{rates:{USD:855},derived_allowed:true});
          go('rates');
        }''')
        page.wait_for_function("store.get('rates').rates.USD===390")
        assert page.locator('.convert-row input').is_disabled()
        assert errors == []


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
def test_late_rate_response_never_replaces_newer_offline_snapshot(engine):
    with browser_fixture('es', {'width': 390, 'height': 844}, engine=engine) as (page, errors):
        page.evaluate('''() => {
          store.set('rates',{rates:{USD:400},at:now(),stale:false});
          const older=now()-120;
          bridge.request=()=>({id:'late-test',promise:Promise.resolve({rates:{USD:390},at:older,stale:false})});
          window.__lateRefresh=refreshSharedRates();
        }''')
        page.evaluate('window.__lateRefresh')
        assert page.evaluate("store.get('rates').rates.USD") == 400
        page.evaluate('''() => {
          bridge.request=()=>({id:'offline-test',promise:Promise.reject(new Error('Offline'))});
          window.__offlineRefresh=refreshSharedRates().catch(()=>{});
        }''')
        page.evaluate('window.__offlineRefresh')
        assert page.evaluate("store.get('rates').rates.USD") == 400
        assert page.evaluate("store.get('rates').stale")
        assert errors == []


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
def test_unverified_mlc_is_not_restored_from_old_offline_cache(engine):
    with browser_fixture('es', {'width':390,'height':844}, engine=engine) as (page,errors):
        page.evaluate("""() => {
          store.set('rates',{rates:{USD:970,ECU:1020,MLC:18.6},at:now()-86400,stale:true,derived_allowed:true});
          bridge.request=()=>({id:'offline-mlc',promise:Promise.reject(new Error('Offline'))});
          go('home');
        }""")
        page.locator('.home-banner-dot').nth(1).click()
        assert 'MLC' not in page.locator('.rate-banner-values').inner_text()
        assert page.evaluate("store.get('rates').rates.MLC") == 18.6  # preserve raw evidence
        page.evaluate("go('rates')")
        page.locator('[data-mlc-unverified]').wait_for()
        assert page.locator('.rate-grid .rate').count()==2
        assert page.locator('.rate-grid').get_by_text('1 MLC',exact=True).count()==0
        assert page.locator('.convert-row option[value=MLC]').count()==0
        assert errors==[]
