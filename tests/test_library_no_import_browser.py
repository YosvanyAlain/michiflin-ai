"""No device picker/import path; search and historical originals remain available."""
import pytest
from tests.test_webxdc_browser import browser_fixture

@pytest.mark.parametrize('engine',['chromium','webkit'])
@pytest.mark.parametrize('locale',['es','en'])
def test_library_has_no_file_picker_and_search_survives(engine,locale):
    with browser_fixture(locale,{'width':390,'height':844},engine=engine) as (page,errors):
        page.evaluate("go('books')")
        page.locator('#view input[type=search]').wait_for()
        assert page.locator('#view input[type=file],#view .book-file-input').count()==0
        assert page.evaluate("typeof BookShelf.importFile==='undefined'")
        page.wait_for_timeout(100)
        assert page.get_by_role('heading',name='Mi biblioteca' if locale=='es' else 'My library',exact=True).is_hidden()
        assert page.locator('#view input[type=search]').is_visible()
        assert errors==[]
