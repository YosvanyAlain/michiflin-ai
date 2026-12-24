"""Responsive notification bell. No live bot or provider is contacted."""
import pytest

from tests.test_webxdc_browser import browser_fixture


@pytest.mark.parametrize('engine,width,height', [('chromium', 1280, 800), ('webkit', 390, 844), ('chromium', 320, 568)])
def test_bell_general_notices_paint_clear_hide_and_bottom_badges(engine, width, height):
    with browser_fixture('es', {'width': width, 'height': height}, engine=engine) as (page, errors):
        page.evaluate("""() => {notice('Aviso general de prueba');
          notice('Resultado de otra sección','info',{category:'web',target:{view:'results',params:{q:'pendiente',engine:'web'}}});}""")
        page.wait_for_timeout(150)
        assert page.evaluate("store.get('notices',[]).every(n=>n.unread)")
        assert page.locator('#notifications-toggle .notification-count').inner_text() == '2'
        assert page.locator('.tab[data-tab="home"]:visible .tab-badge').is_hidden()
        assert page.locator('#notifications-toggle .notification-count').inner_text() == '2'
        assert page.locator('#view .notice').count() == 0
        page.locator('#notifications-toggle').click()
        page.wait_for_timeout(350)
        page.locator('.notice-center-row').filter(has_text='Aviso general de prueba').scroll_into_view_if_needed()
        page.wait_for_function("!store.get('notices',[]).find(n=>!n.target).unread")
        assert page.evaluate("store.get('notices',[]).find(n=>n.target).unread")
        panel = page.locator('#sheet .sheet-panel').bounding_box()
        assert panel['x'] >= 0 and panel['x'] + panel['width'] <= width + 1
        assert panel['y'] >= 0 and panel['y'] + panel['height'] <= height + 1
        row = page.locator('.notice-center-row').filter(has_text='Resultado de otra sección')
        row.get_by_role('button', name='Ocultar', exact=True).click()
        assert row.count() == 0
        assert page.locator('.tab[data-tab="web"]:visible .tab-badge').is_hidden()
        page.get_by_role('button', name='Ocultas', exact=True).click()
        row = page.locator('.notice-center-row').filter(has_text='Resultado de otra sección')
        row.get_by_role('button', name='Mostrar', exact=True).click()
        assert page.locator('#notifications-toggle .notification-count').inner_text() == '1'
        page.get_by_role('button', name='Eliminar todas', exact=True).click()
        page.locator('#sheet').get_by_role('button', name='Eliminar', exact=True).click()
        page.wait_for_function("store.get('notices',[]).length===0")
        assert page.locator('#notifications-toggle .notification-count').is_hidden()
        assert errors == []


def test_bell_not_read_while_closed_or_only_fleetingly_painted():
    with browser_fixture('es', {'width': 390, 'height': 600}) as (page, errors):
        page.evaluate("""() => {notice('Aviso fugaz');notificationCenter();closeSheet();}""")
        page.wait_for_timeout(350)
        assert page.evaluate("store.get('notices',[])[0].unread")
        page.locator('#notifications-toggle').click()
        page.wait_for_function("!store.get('notices',[])[0].unread")
        assert errors == []


def test_bell_offscreen_notices_remain_unread_until_scrolled():
    with browser_fixture('es', {'width': 390, 'height': 600}) as (page, errors):
        page.evaluate("""() => {for(let i=0;i<15;i++) notice('Texto de aviso '+i+' '+ 'contenido '.repeat(10));}""")
        page.locator('#notifications-toggle').click()
        page.wait_for_timeout(300)
        assert page.evaluate("store.get('notices',[]).find(n=>n.text.startsWith('Texto de aviso 0 ')).unread")
        page.locator('.notice-center-row').filter(has_text='Texto de aviso 0 ').scroll_into_view_if_needed()
        page.wait_for_function("!store.get('notices',[]).find(n=>n.text.startsWith('Texto de aviso 0 ')).unread")
        assert errors == []


def test_update_notice_strip_coexists_with_bell_without_duplicating():
    """Compact update strip on home; the bell only counts real notices."""
    with browser_fixture('es', {'width': 390, 'height': 844}) as (page, errors):
        page.evaluate("""() => {
          cache.update_notice = {id: 'international-v19', target_release: 'international-v19',
            cutoff: Math.floor(Date.now() / 1000) + 3 * 86400, action: '/app',
            available: true, current_instance: false, phase: 'before'};
          store.del('updateNotice.dismissed');
          bus.emit('update_notice'); goTab('home');
        }""")
        strip = page.locator('.update-notice')
        strip.wait_for(state='visible')
        assert 'dejará de conectar' in strip.inner_text()
        box = strip.bounding_box()
        assert box['height'] <= 72, box  # one compact row, no title/paragraph
        assert strip.locator('b, p').count() == 0
        # The strip is not a bell notice: no badge, nothing stored.
        assert page.locator('#notifications-toggle .notification-count').is_hidden()
        assert page.evaluate("store.get('notices', []).length") == 0
        # A real notice still badges the bell while the strip is up.
        page.evaluate("notice('Resultado listo', 'ok', {category: 'web', target: {view: 'results', params: {q: 'x', engine: 'web'}}})")
        page.wait_for_function("document.querySelector('#notifications-toggle .notification-count').textContent === '1'")
        page.locator('#notifications-toggle').click()
        page.wait_for_timeout(350)
        sheet_text = page.locator('#sheet').inner_text()
        assert 'Resultado listo' in sheet_text
        assert 'dejará de conectar' not in sheet_text  # no duplicate in the bell
        page.keyboard.press('Escape')
        page.wait_for_timeout(250)
        # Dismissing the strip leaves the bell count untouched.
        strip.locator('.update-notice-dismiss').click()
        assert page.locator('.update-notice').count() == 0
        assert page.locator('#notifications-toggle .notification-count').inner_text() == '1'
        assert errors == []
