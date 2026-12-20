"""Synthetic public HTML; no API keys, network or mail."""
from datetime import datetime
import time
from unittest import mock
import pytest
from michiflin import config, published_rates as public, state, tools


def markup(values=None, stamp='3 de diciembre de 2026 a las 07:49 a. m.'):
    values = values or {'USD':'970.00','EUR':'1020.00','CAD':'622.92','MXN':'52.50','ZELLE':'991.09','CLA':'932.15'}
    rows=''.join(f'<tr><td>1&nbsp;{c}<span>Nombre</span></td><td></td><td>{v}&nbsp;CUP<span>-1.81</span></td></tr>' for c,v in values.items())
    return f'<h2>Mercado informal</h2><table>{rows}</table><p>{stamp}</p>'


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setitem(state.data,'eltoque_public_table',None)
    monkeypatch.setattr(state,'save',lambda:None)
    monkeypatch.setattr(state,'check_work_allowed',lambda:None)
    monkeypatch.setattr(public,'_next_attempt',0.0)


def test_parse_exact_six_informal_units_and_publication_time():
    checked=datetime(2026,12,3,9,tzinfo=config.LOCAL_ZONE).timestamp()
    result=public.parse(markup(),checked)
    assert result['rates']['CAD']==622.92 and result['rates']['ZELLE']==991.09
    assert set(result['rates'])==set(public.CODES)
    assert result['at']==datetime(2026,12,3,7,49,tzinfo=config.LOCAL_ZONE).timestamp()
    assert result['at']!=result['checked_at']
    assert result['market']=='informal' and 'MLC' not in result['rates']


@pytest.mark.parametrize('html',[
    markup().replace('622.92','-622.92'),
    markup().replace('622.92','NaN'),
    markup().replace('1&nbsp;CAD','1&nbsp;BTC'),
    markup().replace('1&nbsp;CAD','1&nbsp;USD'),
    markup().replace('CUP','USD'),
    markup().replace('3 de diciembre de 2026 a las 07:49 a. m.','sin fecha'),
    '<h1>Just a moment</h1>',
])
def test_rejects_incomplete_ambiguous_or_unpublished_values(html):
    with pytest.raises(ValueError):public.parse(html)


def test_future_publication_is_not_accepted():
    with pytest.raises(ValueError):public.parse(markup(),1000)


def test_shared_refresh_is_anonymous_bounded_throttled_and_saved(monkeypatch):
    response=mock.Mock(status_code=200)
    response.iter_content.return_value=[markup().encode()]
    fetch=mock.Mock(return_value=response)
    monkeypatch.setattr(public.net,'fetch',fetch)
    first=public.refresh();second=public.refresh()
    assert first['rates']==second['rates']
    fetch.assert_called_once()
    assert fetch.call_args.kwargs['anonymous'] is True
    assert fetch.call_args.kwargs['retry_blocked'] is False
    assert fetch.call_args.kwargs['follow_redirects'] is False
    response.close.assert_called_once()
    assert public.saved()['at']==first['at']


def test_failure_keeps_previous_timestamp_and_marks_saved(monkeypatch):
    old=public.parse(markup())
    monkeypatch.setitem(state.data,'eltoque_public_table',old)
    response=mock.Mock(status_code=403)
    monkeypatch.setattr(public.net,'fetch',mock.Mock(return_value=response))
    result=public.refresh()
    assert result['rates']==old['rates'] and result['at']==old['at']
    assert result['stale'] and result['error']=='unavailable'
    response.close.assert_called_once()


def test_api_denial_never_triggers_public_table_as_bypass(monkeypatch):
    def deny():raise tools.RateError('authorization')
    monkeypatch.setattr(tools,'current_rates',deny)
    monkeypatch.setattr(tools.rate_store,'latest',lambda:None)
    fetch=mock.Mock(side_effect=AssertionError('unexpected public request'))
    monkeypatch.setattr(public,'refresh',fetch)
    with pytest.raises(tools.RateError):tools.rates_snapshot()
    fetch.assert_not_called()
