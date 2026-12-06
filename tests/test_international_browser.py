"""Exercise the candidate UI as owner and ordinary user on mobile/desktop."""
from pathlib import Path
import pytest
from tests.test_webxdc_browser import browser_fixture

@pytest.mark.parametrize('admin,width',[(True,390),(False,320),(True,1280)])
def test_home_settings_history_and_empty_shelf(admin,width):
    init='window.__fixtureAdmin = '+str(admin).lower()+';'
    with browser_fixture('es',{'width':width,'height':844},init_script=init) as (page,errors):
        assert page.locator('#view .home-community-compact').count()==1
        assert page.locator('#view input[type="search"]').count()==0
        assert page.locator('#view').get_by_text('Cómo funciona',exact=True).count()==0
        assert page.locator('#view').get_by_text('Tasas',exact=True).count()==0
        page.evaluate('go("settings")')
        page.wait_for_timeout(150)
        assert page.locator('#view').get_by_text('Kill switch',exact=False).count()==0
        page.evaluate('go("changelog")')
        page.wait_for_timeout(200)
        assert page.locator('.cl-release').count()>2
        assert page.locator('.cl-details[open]').count()==0
        assert page.locator('.cl-release').first.bounding_box()['height']<230
        assert 'administración' not in page.locator('#view').inner_text().lower()
        page.locator('.cl-details summary').first.click()
        page.evaluate('go("books", {tab:"saved"})')
        page.wait_for_function('window.BookShelf !== undefined')
        page.wait_for_timeout(350)
        text=page.locator('#view').inner_text()
        assert 'No hay libros' in text
        assert 'La copia' not in text
        assert page.locator('#view input[placeholder="Buscar"]').count()==1
        page.locator('#view input[type="file"]').set_input_files({
            'name':'Libro de prueba.txt','mimeType':'text/plain','buffer':('Texto de prueba. '*80).encode()})
        page.wait_for_function("document.querySelectorAll('.bookcase .book-card').length===1")
        assert page.locator('.bookcase').evaluate("n=>getComputedStyle(n).display")=='grid'
        folder=Path('/home/user/renovacion-pruebas');folder.mkdir(exist_ok=True)
        page.screenshot(path=str(folder/f'biblioteca-{width}-{admin}.png'))
        if admin:
            page.evaluate('go("admin")')
            page.wait_for_timeout(250)
            assert page.locator('#view').inner_text().strip()
        folder=Path('/home/user/renovacion-pruebas');folder.mkdir(exist_ok=True)
        page.evaluate('go("home")');page.wait_for_timeout(900)
        page.screenshot(path=str(folder/f'home-{width}-{admin}.png'))
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert errors==[]


def test_community_summary_bell_outside_room_and_feedback_route():
    with browser_fixture('es',{'width':390,'height':844}) as (page,errors):
        page.evaluate('''() => {
          const original = bridge.call.bind(bridge);
          window.testRoomSeq=10;
          bridge.call=(op,args,options)=>op==='community' && args.do==='summary'
            ? Promise.resolve({subscribed:true,rooms:[{id:'general',seq:window.testRoomSeq}]}) : original(op,args,options);
          store.set('community.joined',true);
          store.set('community.summary',{general:9});
        }''')
        page.evaluate('checkCommunitySummary()')
        page.wait_for_function("store.get('notices',[]).some(n=>n.category==='community'&&n.unread)")
        assert page.locator('#notifications-toggle .notification-count').inner_text()=='1'
        page.evaluate('checkCommunitySummary()')
        assert page.evaluate("store.get('notices',[]).filter(n=>n.category==='community').length")==1
        page.evaluate('go("feedback")')
        page.wait_for_function("VIEWS.feedback && !VIEWS.feedback.__lazyScripts")
        page.wait_for_timeout(200)
        assert page.evaluate('current.view')=='feedback'
        assert page.locator('#view .comm-rooms').count()==0
        assert errors==[]
