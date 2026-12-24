"""Social layer in a real browser against the real group handler."""
import pytest

from tests.test_help_group import group
from tests.test_webxdc_browser import browser_fixture, screenshot_if_requested
from michiflin import state


@pytest.mark.parametrize('width', [320, 390])
def test_presence_mentions_filters_multipin_and_profile(group, width):
    alex = group('owner@x.org', 'join', alias='Alex', status='Cuidando el grupo')['me']
    sam = group('reader@x.org', 'join', alias='Sam', status='Ayudando hoy')['me']
    first = group('owner@x.org', 'send', text='Normas del grupo: respeto y ayuda mutua.')['messages'][0]
    for member in state.data['help_group']['members'].values():
        member['last_sent'] = 0
    mention = group('reader@x.org', 'send', text='@Alex ¿puedes fijar las normas?',
                    mentions=[alex['uid']])['messages'][-1]
    group('owner@x.org', 'pin', id=first['id'])
    group('owner@x.org', 'pin', id=mention['id'])
    group('reader@x.org', 'react', id=first['id'], emoji='❤️')

    def handler(request):
        assert request['op'] == 'community'
        return group('owner@x.org', **request.get('args', {}))

    with browser_fixture('es', {'width': width, 'height': 844}, delivery_handler=handler) as (page, errors):
        page.evaluate('''() => {
          const original=bridge.call.bind(bridge);
          bridge.call=async(op,args,opts)=>{
            if(op!=='community')return original(op,args,opts);
            const r=await fetch('/api/delivery',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,args})});
            const value=await r.json();if(value.error)throw Error(value.error);return value.data;
          };go('community');
        }''')
        page.locator('.hg-message').first.wait_for()
        # Presence in the header and the mentioned-you treatment.
        assert 'en línea' in page.locator('.hg-subtitle').inner_text()
        assert page.locator('.hg-message.is-mentioned .hg-mention').inner_text() == '@Alex'
        assert 'Te mencionó' in page.locator('.hg-message.is-mentioned').inner_text()
        assert 'Sam' in page.locator('.hg-reaction').first.get_attribute('aria-label')
        # Multi-pin bar opens the pinned list instead of a single jump.
        assert '2 mensajes fijados' in page.locator('.hg-pinned').inner_text()
        page.locator('.hg-pin-target').click()
        assert page.locator('.hg-pin-row').count() == 2
        page.locator('#sheet .sheet-head button').click()
        page.wait_for_function("document.querySelector('#sheet').hidden")
        # Mention autocomplete inserts the member and the send carries it.
        box = page.get_by_role('textbox', name='Mensaje', exact=True)
        box.fill('Gracias @S')
        page.locator('.hg-mention-option').first.click()
        assert box.input_value() == 'Gracias @Sam '
        box.fill('Gracias @Sam por avisar')
        for member in state.data['help_group']['members'].values():
            member['last_sent'] = 0
        page.get_by_role('button', name='Enviar', exact=True).click()
        page.wait_for_function("document.querySelectorAll('.hg-message').length===3")
        assert page.locator('.hg-message').last.locator('.hg-mention').inner_text() == '@Sam'
        # Filters: mentions of me only, then back to everything.
        page.get_by_role('button', name='Buscar mensajes', exact=True).click()
        page.locator('.hg-filter-chip[data-filter="mentions"]').click()
        assert page.locator('.hg-message').count() == 1
        assert '1 resultado' in page.locator('.hg-search-count').inner_text()
        page.locator('.hg-filter-chip[data-filter="all"]').click()
        page.get_by_role('button', name='Cerrar búsqueda', exact=True).click()
        assert page.locator('.hg-message').count() == 3
        # Members are sorted with presence/status; the profile sheet is rich.
        page.get_by_role('button', name='Miembros', exact=True).click()
        assert 'Ayudando hoy' in page.locator('.hg-member-list').inner_text()
        page.get_by_role('button', name='Ver perfil de Sam', exact=True).click()
        assert page.locator('.hg-profile-stats').inner_text().count('Mensajes') == 1
        assert 'Miembro desde' in page.locator('#sheet').inner_text()
        page.locator('#sheet .sheet-head button').click()
        page.wait_for_function("document.querySelector('#sheet').hidden")
        # Own status is editable from the profile editor.
        page.get_by_role('button', name='Mi perfil', exact=True).click()
        page.get_by_role('textbox', name='Estado', exact=True).fill('En sesión de ayuda')
        page.get_by_role('button', name='Guardar cambios', exact=True).click()
        page.wait_for_function("document.querySelector('#sheet').hidden")
        assert group('owner@x.org')['me']['status'] == 'En sesión de ayuda'
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        screenshot_if_requested(page, f'group-social-pro-{width}')
        assert errors == []


def test_first_entry_autojoins_with_delta_name_and_editor_is_premium(group):
    group('owner@x.org', 'join', alias='Alex')
    group('owner@x.org', 'send', text='Bienvenidos al grupo.')

    def handler(request):
        assert request['op'] == 'community'
        # display_name comes from the Delta Chat contact, as in production.
        from michiflin import community_chat as c
        return c.handle_community('nuevo@x.org', request.get('args', {}),
                                  display_name='Yosvany Alain')

    with browser_fixture('es', {'width': 390, 'height': 844}, delivery_handler=handler) as (page, errors):
        page.evaluate('''() => {
          const original=bridge.call.bind(bridge);
          bridge.call=async(op,args,opts)=>{
            if(op!=='community')return original(op,args,opts);
            const r=await fetch('/api/delivery',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,args})});
            const value=await r.json();if(value.error)throw Error(value.error);return value.data;
          };go('community');
        }''')
        # No alias form: the composer appears and the alias is the Delta name.
        page.get_by_role('textbox', name='Mensaje', exact=True).wait_for()
        assert page.locator('.hg-profile').count() == 0
        from michiflin import state as _state
        aliases = [m['alias'] for m in _state.data['help_group']['members'].values()]
        assert 'Yosvany Alain' in aliases
        # Editor: live preview, curated palette, cancel discards, save keeps.
        page.get_by_role('button', name='Mi perfil', exact=True).click()
        assert page.locator('.hg-editor-preview').is_visible()
        assert page.locator('.hg-color-swatch').count() == 12
        page.get_by_role('textbox', name='Nombre', exact=True).fill('Yosvany')
        assert 'Yosvany' in page.locator('.hg-preview-name').inner_text()
        page.get_by_role('button', name='Color Rosa', exact=True).click()
        page.get_by_role('button', name='Cancelar', exact=True).click()
        page.wait_for_function("document.querySelector('#sheet').hidden")
        assert 'Yosvany Alain' in [m['alias'] for m in _state.data['help_group']['members'].values()]
        page.get_by_role('button', name='Mi perfil', exact=True).click()
        page.get_by_role('textbox', name='Nombre', exact=True).fill('Yosvany')
        page.get_by_role('button', name='Guardar cambios', exact=True).click()
        page.wait_for_function("document.querySelector('#sheet').hidden")
        assert 'Yosvany' in [m['alias'] for m in _state.data['help_group']['members'].values()]
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        screenshot_if_requested(page, 'group-first-entry-editor')
        assert errors == []
