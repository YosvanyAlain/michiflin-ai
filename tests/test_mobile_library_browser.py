"""Mobile-first browser checks with synthetic mail and public catalogue fixtures."""
import pytest
from tests.test_webxdc_browser import browser_fixture


@pytest.mark.parametrize('engine,width', [('chromium', 320), ('webkit', 390)])
def test_direct_home_without_logos_and_scroll_is_discoverable(engine, width):
    with browser_fixture('es', {'width': width, 'height': 844}, engine=engine) as (page, errors):
        page.wait_for_function('cache.at > 0 && viewReady()')
        assert page.locator('#splash, .intro-overlay, .mascot, .home-brand-mark').count() == 0
        cue = page.locator('#scroll-discovery')
        assert cue.is_hidden()  # compact Home fits without a scroll cue
        page.evaluate("() => {VIEWS.fixture_scroll={title:()=> 'Scroll fixture',render(main){const x=h('div',{},'Synthetic long content');x.style.height='1800px';x.style.flexShrink='0';main.append(x)}};go('fixture_scroll')}")
        cue.wait_for(state='visible')
        before = page.locator('#view').evaluate('node=>node.scrollTop')
        cue.click()
        page.wait_for_function('document.querySelector("#view").scrollTop > ' + str(before))
        page.evaluate('()=>{const v=document.querySelector("#view");v.scrollTop=v.scrollHeight}')
        cue.wait_for(state='hidden')
        assert errors == []


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
def test_nested_disclosure_arrows_follow_only_own_state(engine):
    with browser_fixture('en', {'width': 390, 'height': 844}, engine=engine) as (page, errors):
        page.wait_for_function('cache.at > 0')
        page.evaluate('''() => {
          const inner=h('details',{id:'inner'},h('summary',{},'Inner',icon('down','caret')),h('p',{},'More'));
          const outer=h('details',{id:'outer',open:true},h('summary',{},'Outer',icon('down','caret')),inner);
          document.querySelector('#view').replaceChildren(outer);
        }''')
        assert page.locator('#inner > summary > .caret').evaluate('n=>getComputedStyle(n).transform') == 'none'
        page.locator('#inner > summary').click()
        page.wait_for_function("getComputedStyle(document.querySelector('#inner > summary > .caret')).transform !== 'none'")
        assert errors == []


def test_pending_sheet_is_bounded_and_diagnostics_are_folded():
    with browser_fixture('es', {'width': 320, 'height': 844}) as (page, errors):
        page.wait_for_function('cache.at > 0 && !syncing')
        page.evaluate('''()=>{window.__delay=60000;for(let i=0;i<16;i++)bridge.request('health',{i});pendingSheet()}''')
        assert page.locator('.pending-compact-row').count() == 6
        assert not page.locator('.pending-diagnostics').evaluate('n=>n.open')
        page.get_by_role('button', name='Mostrar más solicitudes', exact=True).click()
        assert page.locator('.pending-compact-row').count() == 12
        assert page.locator('.pending-compact-list').evaluate('n=>n.clientHeight <= innerHeight*.54')
        assert errors == []


def test_image_results_stay_near_prompt_and_models_have_real_marks():
    with browser_fixture('es', {'width': 320, 'height': 844}) as (page, errors):
        page.wait_for_function('cache.at > 0')
        page.evaluate('''()=>{cache.models.images=[{key:'cf:flux-1-schnell',label:'FLUX.1 schnell',used:0,daily:10}];go('images')}''')
        picker = page.locator('.image-model-picker')
        assert not picker.evaluate('n=>n.open')
        assert page.locator('.gallery').bounding_box()['y'] < 740
        picker.locator(':scope > summary').click()
        page.locator('.image-provider > summary').click()
        page.locator('.image-family > summary').click()
        assert page.locator('.image-family .model-choice .brand-official img').count() == 1
        assert page.locator('.image-provider > summary .brand-official img').count() == 1
        assert page.locator('#view').evaluate('n=>n.scrollWidth<=n.clientWidth+1')
        assert errors == []


def test_library_download_persists_and_exports_without_internal_reader():
    with browser_fixture('es', {'width': 390, 'height': 844}) as (page, errors):
        page.wait_for_function('cache.at > 0')
        page.evaluate('''()=>{const original=bridge.call.bind(bridge);bridge.call=async(op,args)=>{
          if(op!=='books')return original(op,args);
          if(args.do==='search')return {books:[{id:'fixture:1',source:'Fixture',title:'Un libro completo',authors:['Autor'],url:'https://example.org/book',downloads:[{format:'txt',url:'https://example.org/book.txt'}]}],more:false};
          if(args.do==='original_start') {const blob=new Blob(['Primera página.\\n\\nContenido completo del libro.'],{type:'text/plain'});
            return {transfer:'fixture',format:'txt',size:blob.size,index:0,count:1,sha256:await FileKitCrypto.hashBlob(blob),data:await blobToBase64(blob)};}
          return {};
        };go('books',{q:'libro'})}''')
        page.get_by_role('heading', name='Un libro completo', exact=True).wait_for(state='visible')
        page.get_by_role('button', name='Descargar', exact=True).click()
        page.get_by_role('button', name='Guardado', exact=True).wait_for(state='visible')
        assert page.evaluate('(async()=> (await BookShelf.all()).length)()') == 1
        assert page.get_by_role('button', name='Abrir', exact=True).count() == 0
        page.locator('[data-key=saved]').click()
        page.evaluate("() => { window.exportSheet=async(blob,name)=>{window.__fixtureExport={name,text:await blob.text()}}; }")
        page.locator('.book-options > summary').click()
        page.get_by_role('button', name='Exportar original', exact=True).click()
        page.wait_for_function('window.__fixtureExport')
        assert page.evaluate('window.__fixtureExport.text').startswith('Primera página.')
        assert page.locator('.book-reading').count() == 0
        page.reload()
        page.wait_for_function('cache.at > 0')
        page.evaluate("go('books',{tab:'saved'})")
        page.locator('.book-options > summary').click()
        page.get_by_role('button', name='Exportar original', exact=True).wait_for(state='visible')
        assert page.locator('.book-card').count() == 1
        assert errors == []


def test_local_utilities_never_send_text_to_server():
    with browser_fixture('es', {'width': 390, 'height': 844}) as (page, errors):
        page.wait_for_function('cache.at > 0 && !syncing')
        page.evaluate("go('tools')")
        before = page.evaluate('window.__sentUpdates.length')
        page.locator('.utility-tile').filter(has_text='Formatear JSON').click()
        row = page.locator('.utility-workspace')
        row.locator('textarea').fill('{"private":"device only"}')
        row.get_by_role('button', name='Usar herramienta', exact=True).click()
        assert 'device only' in row.locator('pre').inner_text()
        assert page.evaluate('window.__sentUpdates.length') == before
        assert errors == []


def test_api_presets_and_donation_have_separate_explicit_consent():
    with browser_fixture('es', {'width': 390, 'height': 844}) as (page, errors):
        page.wait_for_function('cache.at > 0')
        page.evaluate('''()=>{const original=bridge.call.bind(bridge);window.__donationCalls=[];bridge.call=async(op,args)=>{
          if(op!=='personal_ai')return original(op,args);
          window.__donationCalls.push(args);
          return {providers:[{id:'personal-test',name:'Mi proveedor',base:'https://example.org/v1',kind:'openai',models:[],daily:20,attempts:0}]};
        };go('personal_ai')}''')
        page.locator('select').first.select_option('groq')
        assert page.locator('input[type=url]').input_value() == 'https://api.groq.com/openai/v1'
        assert not page.locator('.personal-advanced').evaluate('n=>n.open')
        page.get_by_role('button', name='Aportar API · opcional', exact=True).click()
        submit = page.get_by_role('button', name='Donar voluntariamente', exact=True)
        assert submit.is_disabled()
        assert not any(call.get('do') == 'donate' for call in page.evaluate('window.__donationCalls'))
        page.locator('.sheet input[type=checkbox]').check()
        assert submit.is_enabled()
        assert errors == []


def test_base64_local_tool_preserves_long_unicode_input_without_truncation():
    with browser_fixture('es', {'width': 390, 'height': 844}) as (page, errors):
        page.wait_for_function('cache.at > 0 && !syncing')
        page.evaluate("go('tools')")
        page.locator('.utility-tile').filter(has_text='Base64').last.click()
        box = page.locator('.utility-workspace')
        value = 'ñMichi🐈' * 5500
        before = page.evaluate('window.__sentUpdates.length')
        box.locator('textarea').fill(value)
        box.get_by_role('button', name='Usar herramienta', exact=True).click()
        decoded = box.locator('pre').evaluate("node=>new TextDecoder().decode(Uint8Array.from(atob(node.textContent),c=>c.charCodeAt(0)))")
        assert decoded == value
        assert page.evaluate('window.__sentUpdates.length') == before
        assert errors == []
