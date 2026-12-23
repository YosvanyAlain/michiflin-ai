"""Local-only lighter package: preserve host tools and file delivery, remove device engines."""
from pathlib import Path
import pytest
from michiflin import miniapp, filekit_archive
from tests.test_webxdc_browser import browser_fixture, screenshot_if_requested
ROOT=Path(__file__).resolve().parents[1]


def test_no_removed_engines_in_current_package():
    assert all(not any(token in name for token in ('vendor/books','vendor/7zip','book-original','book-epub','filekit-worker','filekit-store','filekit-join','mp4.js')) for name in miniapp.APP_FILES)
    assert (filekit_archive.APP/'filekit-worker.js').is_file()
    assert (filekit_archive.APP/'vendor/7zip/sevenzip-wasm.wasm').is_file()
    assert 'reading_copy' not in (ROOT/'michiflin/book_library.py').read_text()


@pytest.mark.parametrize('locale',['es','en'])
def test_catalogue_delivers_files_without_reader_or_device_storage(locale):
    with browser_fixture(locale,{'width':390,'height':844}) as (page,errors):
        page.evaluate('''()=>{
          const original=bridge.call.bind(bridge);window.liteRequests=[];
          cache.delivery={...(cache.delivery||{}),link:true};
          bridge.call=async(op,args,opts)=>{
            liteRequests.push({op,args});
            if(op==='books')return {books:[{id:'test-book',title:'Public sample',authors:['Test Author'],source:'gutenberg',downloads:[{format:'pdf',url:'https://example.org/sample.pdf',token:'v1.fixture.pdf'},{format:'epub',url:'https://example.org/sample.epub',token:'v1.fixture.epub'}]}],more:false};
            if(op==='action')return {jobs:[],message:'Queued'};
            return original(op,args,opts);
          };go('books');
        }''')
        page.get_by_role('searchbox').fill('sample')
        page.locator('form button[type=submit]').click()
        page.get_by_role('heading',name='Public sample').wait_for()
        assert page.locator('.book-reader,.book-tabs').count()==0
        page.get_by_role('combobox',name='Formato de descarga' if locale=='es' else 'Download format').select_option('1')
        page.get_by_role('button',name='Recibir archivo' if locale=='es' else 'Receive file',exact=True).click()
        page.wait_for_function("liteRequests.some(x=>x.op==='action')")
        first=page.evaluate("liteRequests.find(x=>x.op==='action').args")
        assert first['url']=='https://example.org/sample.epub' and first['delivery']=='chat'
        assert first['book_title']=='Public sample' and first['book_format']=='epub'
        assert first['book_token']=='v1.fixture.epub'
        assert page.evaluate('(async()=> (await BookShelf.all()).length)()')==0
        page.get_by_role('button',name='Subir a s3' if locale=='es' else 'Upload to s3',exact=True).click()
        page.wait_for_function("liteRequests.filter(x=>x.op==='action').length===2")
        assert page.evaluate("liteRequests.filter(x=>x.op==='action')[1].args.delivery")=='link'
        assert not page.evaluate("liteRequests.some(x=>x.op==='books' && x.args.do!=='search')")
        screenshot_if_requested(page, f'library-{locale}')
        assert errors==[]


def test_host_workspace_has_no_device_mode_or_join_worker():
    with browser_fixture('es',{'width':390,'height':844}) as (page,errors):
        page.locator('.tab[data-tab=downloads]:visible').click()
        page.locator('[role=radio][data-key=kit]').click()
        page.locator('[data-testid=filekit]').wait_for()
        assert page.locator('[data-testid=filekit] [data-key=local],[data-testid=filekit-join]').count()==0
        assert page.evaluate("typeof FileKitStore==='undefined' && typeof FileKitJoin==='undefined'")
        assert errors==[]


@pytest.mark.parametrize('engine',['chromium','webkit'])
def test_saved_originals_survive_reload_and_export_without_parsing(engine):
    import hashlib
    payload=b'%PDF-1.7\nsynthetic original; must never be parsed or rendered\n'
    with browser_fixture('es',{'width':390,'height':844},engine=engine) as (page,errors):
        page.evaluate("go('books')")
        assert page.locator('input[type=file]').count() == 0
        page.evaluate("""async values => {
          const bytes=new Uint8Array(values).buffer;
          const sha=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('');
          const db=await new Promise((resolve,reject)=>{const r=indexedDB.open('michiflin-reading-library-v1',2);r.onsuccess=()=>resolve(r.result);r.onerror=reject;});
          await new Promise((resolve,reject)=>{const tx=db.transaction(['books','originals'],'readwrite');
            tx.objectStore('books').put({id:'legacy-fixture',title:'sample',authors:[],original_name:'sample.pdf',original_format:'pdf',original_sha256:sha,original_available:true});
            tx.objectStore('originals').put(bytes,'legacy-fixture');tx.oncomplete=resolve;tx.onerror=reject;});
          db.close();BookShelf.mount(document.getElementById('view'));
        }""",list(payload))
        page.wait_for_function("document.body.textContent.includes('1 archivos guardados.')")
        assert page.evaluate("(async()=> (await BookShelf.all())[0].original_sha256)()") == hashlib.sha256(payload).hexdigest()
        page.reload()
        page.evaluate("go('books')")
        page.get_by_role('heading',name='sample',exact=True).wait_for()
        page.evaluate('''()=>{window.exportedBook=null;exportSheet=async(blob,name)=>{exportedBook={name,bytes:[...new Uint8Array(await blob.arrayBuffer())]};};}''')
        page.get_by_role('button',name='Exportar archivo',exact=True).click()
        page.wait_for_function('exportedBook!==null')
        result=page.evaluate('exportedBook')
        assert result['name']=='sample.pdf' and bytes(result['bytes'])==payload
        assert page.locator('iframe.book-epub-frame,.book-reader,canvas').count()==0
        assert errors==[]


def test_v1_library_is_migrated_and_original_is_exported_exactly():
    with browser_fixture('en',{'width':390,'height':844}) as (page,errors):
        page.evaluate('''async()=>{
          await new Promise((resolve,reject)=>{const r=indexedDB.open('michiflin-reading-library-v1',1);
            r.onupgradeneeded=()=>r.result.createObjectStore('books',{keyPath:'id'});
            r.onsuccess=()=>{const db=r.result,tx=db.transaction('books','readwrite');
              tx.objectStore('books').put({id:'legacy',title:'Legacy',authors:[],original_format:'txt',original_name:'old.txt',original_bytes:new TextEncoder().encode('original text').buffer,text:'original text'});
              tx.oncomplete=()=>{db.close();resolve();};tx.onerror=reject;};r.onerror=reject;});
          go('books');
        }''')
        page.get_by_role('heading',name='Legacy',exact=True).wait_for()
        page.evaluate('''()=>{window.exported=null;exportSheet=async(blob,name)=>{exported={name,text:await blob.text()};};}''')
        page.get_by_role('button',name='Export file',exact=True).click()
        page.wait_for_function('exported!==null')
        assert page.evaluate('exported')=={'name':'old.txt','text':'original text'}
        assert not page.evaluate("(async()=>Object.hasOwn((await BookShelf.all())[0],'original_bytes'))()")
        assert errors==[]
