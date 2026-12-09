"""An unavailable RPC is not evidence that the outgoing message disappeared."""
from types import SimpleNamespace
from unittest import mock
from michiflin import chat, miniapp


def test_temporary_rpc_error_does_not_trigger_missing_or_resend():
    rpc=SimpleNamespace(get_message=mock.Mock(side_effect=[RuntimeError('temporary unavailable'),SimpleNamespace(state=26)]))
    with mock.patch.object(chat,'_bot',SimpleNamespace(rpc=rpc)), mock.patch.object(chat,'time') as clock:
        clock.monotonic.side_effect=[0,1,2]
        assert chat.wait_delivery(89,timeout=30)=='delivered'
    assert rpc.get_message.call_count==2
    clock.sleep.assert_called_once()


def test_continued_unavailability_times_out_without_claiming_missing():
    with mock.patch.object(chat,'state_of',return_value=None), mock.patch.object(chat,'time') as clock:
        clock.monotonic.side_effect=[0,1,31]
        assert chat.wait_delivery(89,timeout=30)=='timeout'


def test_known_failed_and_missing_states_are_still_recognized():
    for state,expected in [(24,'failed'),(0,'missing'),(28,'delivered')]:
        with mock.patch.object(chat,'state_of',return_value=state):
            assert chat.wait_delivery(89,timeout=30)==expected


def test_ready_download_progress_does_not_exceed_actual_file_size():
    job={'id':'1','title':'Audio.m4a','kind':'audio','status':'sending','hold':True,'size':2300000,'progress':2400000}
    result=miniapp.job_view(job,'es')
    assert result['done']==result['size']==2300000
    assert job['progress']==2400000  # presentation only, no altered recovery bytes
