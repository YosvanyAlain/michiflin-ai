"""Generated photos are chat attachments, not WebXDC base64/gallery records."""
from pathlib import Path
from unittest import mock

import pytest

from michiflin import chat, config, images, miniapp, state
from tests.test_webxdc_browser import browser_fixture


@pytest.mark.parametrize('locale',['es','en'])
def test_host_sends_generated_bytes_and_returns_only_receipt(monkeypatch,tmp_path,locale):
    raw=b'\x89PNG\r\n\x1a\nsynthetic original image bytes'
    monkeypatch.setattr(config,'TEMP_ROOT',tmp_path)
    generate=mock.Mock(return_value=images.ImageResult(data=raw,source='Synthetic'))
    monkeypatch.setattr(images,'generate',generate)
    monkeypatch.setattr(miniapp,'models_view',lambda:{'images':[]})
    paths=[]
    def send(chat_id,text,**kwargs):
        assert chat_id==77 and 'Synthetic' in text
        path=Path(kwargs['file']);paths.append(path)
        assert path.read_bytes()==raw
        assert kwargs['filename']=='Un paisaje.png' and kwargs['viewtype']=='Image'
        return 9001
    monkeypatch.setattr(chat,'send',send)
    result=miniapp.op_image(77,{'prompt':'Un paisaje','model':'synthetic:model'},locale)
    generate.assert_called_once_with('Un paisaje','synthetic:model')
    assert result=={'sent':True,'message_id':9001,'source':'Synthetic','model':'synthetic:model','models':{'images':[]}}
    assert not any(p.exists() for p in paths)
    assert not list(tmp_path.iterdir())
    assert not any(key in result for key in ('b64','data','image','preview','mime'))


def test_refused_chat_send_is_not_reported_as_success(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'TEMP_ROOT',tmp_path)
    monkeypatch.setattr(images,'generate',lambda *a:images.ImageResult(data=b'\xff\xd8\xffsynthetic',source='Test'))
    monkeypatch.setattr(chat,'send',lambda *a,**k:0)
    with pytest.raises(miniapp.AppError,match='enviar la imagen'):
        miniapp.op_image(7,{'prompt':'A scene'},'es')
    assert not list(tmp_path.iterdir())


def test_generation_failure_never_sends_an_attachment(monkeypatch):
    monkeypatch.setattr(images,'generate',lambda *a:images.ImageResult(error='busy'))
    send=mock.Mock();monkeypatch.setattr(chat,'send',send)
    with pytest.raises(miniapp.AppError):miniapp.op_image(7,{'prompt':'A scene'},'en')
    send.assert_not_called()


def test_interrupted_generation_never_sends_an_attachment(monkeypatch):
    monkeypatch.setattr(images,'generate',lambda *a:images.ImageResult(data=b'synthetic'))
    monkeypatch.setattr(state,'check_work_allowed',mock.Mock(side_effect=RuntimeError('interrupted')))
    send=mock.Mock();monkeypatch.setattr(chat,'send',send)
    with pytest.raises(RuntimeError,match='interrupted'):miniapp.op_image(7,{'prompt':'A scene'},'en')
    send.assert_not_called()


@pytest.mark.parametrize('engine,locale',[('chromium','es'),('webkit','en')])
def test_image_ui_generates_receipts_without_gallery_storage_or_base64(engine,locale):
    init='''window.photoDatabases=[];
      const originalOpen=IDBFactory.prototype.open;
      IDBFactory.prototype.open=function(name,...args){photoDatabases.push(name);return originalOpen.call(this,name,...args);};'''
    with browser_fixture(locale,{'width':390,'height':844},engine=engine,init_script=init) as (page,errors):
        page.wait_for_function('cache.at>0')
        page.evaluate("go('images')")
        page.locator('#view textarea').fill('A landscape')
        page.get_by_role('button',name='Generar' if locale=='es' else 'Generate',exact=True).click()
        text='Imagen enviada al chat de DeltaChat.' if locale=='es' else 'Image sent to your DeltaChat chat.'
        page.get_by_text(text,exact=True).wait_for()
        assert page.locator('.gallery,.thumb,.viewer,.chat-image-button').count()==0
        assert page.locator('#view img[src^="data:image/"]').count()==0
        assert page.evaluate("typeof media==='undefined' && !photoDatabases.includes('michiflin')")
        assert page.evaluate("window.__sentUpdates.filter(x=>x.payload?.op==='image').length")==1
        assert not page.evaluate("JSON.stringify(store.get('img.delivery',{})).includes('b64')")
        page.reload();page.wait_for_function('cache.at>0');page.evaluate("go('images')")
        page.get_by_text(text,exact=True).wait_for()
        assert page.evaluate("window.__sentUpdates.filter(x=>x.payload?.op==='image').length")==0
        assert page.locator('.gallery,.thumb').count()==0
        assert errors==[]


def test_legacy_blob_response_is_not_saved_or_claimed_as_delivered():
    with browser_fixture('es',{'width':390,'height':844}) as (page,errors):
        page.evaluate("go('images')")
        page.evaluate("bridge.handlers.image({b64:'old-binary',source:'Legacy'},'',{prompt:'old'},'old-result')")
        page.locator('.image-failure').get_by_text('No se confirmó el envío',exact=False).wait_for()
        assert page.evaluate("store.get('img.delivery',null)") is None
        assert page.evaluate("typeof media==='undefined'")
        assert errors==[]
