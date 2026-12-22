"""Books go host -> mail/chat, with stable exportable names. No live network/account."""
from pathlib import Path
from unittest import mock

import pytest

from michiflin import chat, config, files, mail_profiles, miniapp, queue, state, usage, web
from tests.test_filekit_delivery import LocalDeliveryTests


class BookChatDeliveryTests(LocalDeliveryTests):
    def info(self, data, ext='pdf'):
        return files.FileInfo('https://example.org/a','https://example.org/a',
                              'a2b4c6d8e0123456789.'+ext,ext,files.KINDS[ext][0],ext,len(data),False)

    def test_opaque_provider_name_is_replaced_before_job_registration(self):
        with mock.patch.object(state,'setting',side_effect=lambda key: False if key=='auto_send' else {'part_mb':1,'batch':4,'delay':0,'daily_cap_mb':100,'part_format':'7z','audio_format':'mp3'}.get(key,0)):
            job,error=queue.enqueue_file(11,self.info(b'%PDF-original'),'es',book_title='El libro de José',book_format='pdf')
        assert not error
        assert job['name']=='El libro de José.pdf'
        assert job['title']==job['name']
        assert job['send_requested'] and job['part_format']=='raw' and job['book_download']

    def test_small_book_keeps_readable_name(self):
        data=b'%PDF-original'
        job,error=queue.enqueue_file(11,self.info(data),'es',book_title='Mi libro',book_format='pdf')
        assert not error
        source=Path(self.tmp.name)/'source';source.write_bytes(data)
        parts=queue._split(source,job)
        assert [p.name for p in parts]==['Mi libro.pdf']
        assert parts[0].read_bytes()==data

    def test_multipart_preserves_same_base_and_exact_bytes_for_external_join(self):
        data=b'%PDF-1.7\n'+bytes(range(256))*10000
        title='Un título largo con acentos y números 2026 que debe conservarse'
        job,error=queue.enqueue_file(11,self.info(data),'es',book_title=title,book_format='pdf')
        assert not error
        job['part_mb']=1
        source=Path(self.tmp.name)/'source';source.write_bytes(data)
        parts=queue._split(source,job)
        assert [p.name for p in parts]==[f'{title}.pdf.{i:03d}' for i in range(1,4)]
        exported=Path(self.tmp.name)/'external';exported.mkdir()
        # Simulate saving the attachment with its advertised filename, not the internal blob path.
        for part in parts:(exported/part.name).write_bytes(part.read_bytes())
        assert b''.join(p.read_bytes() for p in sorted(exported.iterdir()))==data
        assert job['part_format']=='raw'
        job.update(parts=3,size=len(data),sha='0'*64)
        assert 'conservando sus nombres' in queue._caption(job,0)

    def test_host_prepares_and_sends_named_parts_even_when_auto_send_is_off(self):
        data=b'%PDF-1.7\n'+b'x'*(2*1024*1024)
        job,error=queue.enqueue_file(11,self.info(data),'es',book_title='Novela para exportar',book_format='pdf')
        assert not error
        job['part_mb']=1
        original_setting=state.setting
        def setting(key):
            return False if key=='auto_send' else original_setting(key)
        def download(url,target,*args,**kwargs):
            target.write_bytes(data)
        with mock.patch.object(files,'download',side_effect=download), mock.patch.object(state,'setting',side_effect=setting):
            queue._prepare(job)
        assert job['status']=='sending'
        assert job['name']=='Novela para exportar.pdf'
        calls=[]
        def send(chat_id,text,**kwargs):
            assert chat_id==11
            assert kwargs['filename']==Path(kwargs['file']).name
            assert kwargs['before_handoff']()
            calls.append((kwargs['filename'],Path(kwargs['file']).read_bytes()))
            return 100+len(calls)
        with mock.patch.object(queue,'_verified_target',return_value=True), mock.patch.object(queue,'_blocked',return_value=False), \
             mock.patch.object(chat,'send',side_effect=send), mock.patch.object(chat,'wait_delivery',return_value='delivered'), \
             mock.patch.object(mail_profiles,'part_limit_bytes',return_value=None), mock.patch.object(usage,'sent_today',return_value=0), \
             mock.patch.object(state,'record_sent'), mock.patch.object(queue,'_notify'):
            while job['todo']:
                queue._send_one(job)
        assert [name for name,_ in calls]==[f'Novela para exportar.pdf.{i:03d}' for i in range(1,4)]
        assert b''.join(data for _,data in calls)==data
        assert job['status']=='done'

    def test_book_and_generic_download_are_not_deduplicated_into_opaque_job(self):
        info=self.info(b'%PDF-test')
        generic,_=queue.enqueue_file(11,info,'es')
        book,_=queue.enqueue_file(11,info,'es',book_title='Libro humano',book_format='pdf')
        assert generic['id']!=book['id']
        assert book['name']=='Libro humano.pdf'


@pytest.mark.parametrize('fmt',['pdf','epub','txt'])
def test_title_sanitization_preserves_extension_and_numbering_headroom(fmt):
    value=queue.book_filename('../Título / seguro\\ prueba\n'+'界'*150,fmt)
    assert '/' not in value and '\\' not in value and '\n' not in value
    assert value.endswith('.'+fmt) and len((value+'.001').encode())<255
    assert queue.book_filename('Nombre.'+fmt,fmt)=='Nombre.'+fmt
    assert queue.book_filename('CON',fmt)=='Libro CON.'+fmt


def test_action_passes_book_metadata_to_host_only(monkeypatch):
    receive=mock.Mock(return_value=None)
    monkeypatch.setattr(web,'enqueue_download',receive)
    monkeypatch.setattr(miniapp,'run_captured',lambda fn,locale: (fn() or {}))
    monkeypatch.setattr(miniapp,'jobs_view',lambda *a:[])
    result=miniapp.op_action(7,{'kind':'download','url':'https://example.org/hash.pdf','delivery':'chat','book_title':'Libro claro','book_format':'pdf','_book_build':'previous'},'es')  # legacy previous-build path
    receive.assert_called_once_with(7,'https://example.org/hash.pdf','es',book_title='Libro claro',book_format='pdf')
    assert result=={'jobs':[]}


@pytest.mark.parametrize('extra',[{'book_title':'X','book_format':[]},{'book_title':'','book_format':'pdf'},{'book_title':'X','book_format':'exe'}])
def test_malformed_book_metadata_is_rejected(extra):
    with pytest.raises(miniapp.AppError):
        miniapp.op_action(7,{'kind':'download','url':'https://example.org/a','_book_build':'previous',**extra},'es')


def test_web_enqueue_book_never_routes_to_media_or_returns_bytes(monkeypatch):
    info=files.FileInfo('https://example.org/id','https://example.org/id','abcd.pdf','pdf','application/pdf','pdf',123,False)
    monkeypatch.setattr(web.net,'validate_public_url',lambda u:u)
    monkeypatch.setattr(files,'probe',lambda u,**k:info)
    monkeypatch.setattr(web,'_is_media_host',lambda u:True)
    media=mock.Mock();monkeypatch.setattr(web,'enqueue_media',media)
    enqueue=mock.Mock(return_value=({'id':'7'},''));monkeypatch.setattr(queue,'enqueue_file',enqueue)
    monkeypatch.setattr(web,'_ack',mock.Mock())
    assert web.enqueue_download(7,info.url,'es',book_title='Un libro',book_format='pdf') is None
    enqueue.assert_called_once_with(7,info,'es',book_title='Un libro',book_format='pdf')
    media.assert_not_called()


def test_real_offline_delta_core_keeps_attachment_names_and_export_bytes(tmp_path):
    import shutil, sqlite3, subprocess, sys
    from deltachat2 import IOTransport, Rpc
    from deltachat2.types import MessageData, Viewtype
    executable=shutil.which('deltachat-rpc-server')
    if not executable:
        candidate=Path(sys.executable).parent/'deltachat-rpc-server'
        executable=str(candidate) if candidate.is_file() else None
    if not executable:pytest.skip('Delta Chat RPC server not installed')
    root=tmp_path/'profile'
    # No mail account or IO transport is configured/started; this stays offline.
    with IOTransport(str(root),rpc_executable=executable,stderr=subprocess.DEVNULL) as transport:
        rpc=Rpc(transport);account=rpc.add_account()
        rpc.set_config(account,'addr','offline-test@example.invalid')
    db=next(root.glob('*/dc.db'))
    with sqlite3.connect(db) as connection:
        connection.execute("INSERT OR REPLACE INTO config(keyname,value) VALUES('configured_addr','offline-test@example.invalid')")
        connection.execute("INSERT INTO removed_transports(addr,remove_timestamp) VALUES('retired-synthetic@example.invalid',1)")
    with IOTransport(str(root),rpc_executable=executable,stderr=subprocess.DEVNULL) as transport:
        rpc=Rpc(transport);chat_id=rpc.create_chat_by_contact_id(account,1)
    with sqlite3.connect(db) as connection:
        connection.execute("INSERT INTO msgs(chat_id,from_id,to_id,timestamp,state,type,txt,rfc724_mid) VALUES(?,1,1,1,10,10,'offline-seed','offline-seed@example.invalid')",(chat_id,))
    expected=[];exported=tmp_path/'exported';exported.mkdir()
    with IOTransport(str(root),rpc_executable=executable,stderr=subprocess.DEVNULL) as transport:
        rpc=Rpc(transport)
        for i in range(1,4):
            data=(f'Original bytes part {i}').encode();expected.append(data)
            source=tmp_path/f'internal-{i}-random-abcdef';source.write_bytes(data)
            name=f'El libro de José.pdf.{i:03d}'
            msg_id=rpc.send_msg(account,chat_id,MessageData(file=str(source),filename=name,viewtype=Viewtype.FILE))
            message=rpc.get_message(account,msg_id)
            assert message.file_name==name
            (exported/message.file_name).write_bytes(Path(message.file).read_bytes())
    assert b''.join(p.read_bytes() for p in sorted(exported.iterdir()))==b''.join(expected)
