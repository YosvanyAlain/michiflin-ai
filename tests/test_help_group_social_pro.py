"""Social layer: presence/status, typing, mentions, multi-pin, reactors.

Every field is additive: old clients ignore them, and the legacy single
``pinned`` field keeps pointing at the first pinned message.
"""
import time

import pytest

from tests.test_help_group import group  # noqa: F401  (fixture)
from michiflin import community_chat as c, help_group, state


def test_status_validated_and_presence_bucketed(group):
    me = group('a@x.org', 'join', alias='Ana', status='  Ayudando   hoy 🌱 ')['me']
    assert me['status'] == 'Ayudando hoy 🌱'
    assert me['last_seen'] % 60 == 0 and me['last_seen'] <= int(time.time())
    with pytest.raises(c.CommunityError):
        group('a@x.org', 'set_profile', status='x' * 61)
    with pytest.raises(c.CommunityError):
        group('a@x.org', 'set_profile', status='visita https://example.org')
    with pytest.raises(c.CommunityError):
        group('a@x.org', 'set_profile', status=['no'])
    # Omitting status keeps it; clearing it is explicit.
    assert group('a@x.org', 'set_profile', alias='Ana María')['me']['status'] == 'Ayudando hoy 🌱'
    assert group('a@x.org', 'set_profile', status='')['me']['status'] == ''


def test_presence_heartbeat_never_bumps_seq_and_rides_unchanged_sync(group):
    group('a@x.org', 'join', alias='Ana')
    first = group('b@x.org', 'join', alias='Bea')
    member = state.data['help_group']['members'][first['me']['uid']]
    member['last_seen'] = int(time.time()) - 3600
    seq = state.data['help_group']['seq']
    unchanged = group('b@x.org', 'sync', since_seq=seq)
    assert unchanged['unchanged'] and 'messages' not in unchanged
    assert state.data['help_group']['seq'] == seq  # heartbeat is not a mutation
    presence = {p['uid']: p['last_seen'] for p in unchanged['presence']}
    assert presence[first['me']['uid']] > int(time.time()) - 120
    # A summary poll from outside the group must not fake presence.
    member['last_seen'] = int(time.time()) - 3600
    group('b@x.org', 'summary')
    assert member['last_seen'] < int(time.time()) - 3500


def test_typing_is_ephemeral_scoped_and_cleared_on_send(group):
    group('a@x.org', 'join', alias='Ana')
    bea = group('b@x.org', 'join', alias='Bea')['me']
    with pytest.raises(c.CommunityError):
        group('outsider@x.org', 'typing')
    assert group('b@x.org', 'typing')['typing'] == []  # never shown to oneself
    assert group('a@x.org', 'sync')['typing'] == [bea['uid']]
    group('b@x.org', 'typing', stop=True)
    assert group('a@x.org', 'sync')['typing'] == []
    group('b@x.org', 'typing')
    group('b@x.org', 'send', text='Ya lo escribí')
    assert group('a@x.org', 'sync')['typing'] == []
    # Expired typing disappears without any write.
    help_group._typing[bea['uid']] = time.time() - 1
    assert group('a@x.org', 'sync')['typing'] == []
    assert bea['uid'] not in help_group._typing


def test_mentions_validated_with_server_alias_snapshot(group):
    ana = group('a@x.org', 'join', alias='Ana')['me']
    bea = group('b@x.org', 'join', alias='Bea')['me']
    msg = group('a@x.org', 'send', text='Hola @Bea y @Fantasma',
                mentions=[bea['uid'], bea['uid'], ana['uid'], 'missing', 42])['messages'][0]
    assert msg['mentions'] == [{'uid': bea['uid'], 'alias': 'Bea'}]
    # Renaming later does not rewrite the snapshot the client highlights.
    group('b@x.org', 'set_profile', alias='Beatriz')
    assert group('a@x.org')['messages'][0]['mentions'][0]['alias'] == 'Bea'
    # Editing can drop mentions; a non-list is rejected, not stored.
    edited = group('a@x.org', 'edit', id=msg['id'], text='Hola a todos', mentions=[])
    assert edited['messages'][0]['mentions'] == []
    with pytest.raises(c.CommunityError):
        group('a@x.org', 'send', text='x', mentions='bea')
    with pytest.raises(c.CommunityError):
        group('a@x.org', 'send', text='x', mentions=[bea['uid']] * 11)


def test_multi_pin_keeps_legacy_field_and_caps(group):
    group('owner@x.org', 'join', alias='Admin')
    group('a@x.org', 'join', alias='Ana')
    ids = []
    for i in range(6):
        ids.append(group('a@x.org', 'send', text=f'Mensaje {i}')['messages'][-1]['id'])
        for m in state.data['help_group']['members'].values():
            m['last_sent'] = 0
    result = group('owner@x.org', 'pin', id=ids[0])
    assert result['pinned'] == ids[0] and result['pinned_ids'] == [ids[0]]
    result = group('owner@x.org', 'pin', id=ids[1])
    assert result['pinned'] == ids[0] and result['pinned_ids'] == ids[:2]
    for mid in ids[2:5]:
        result = group('owner@x.org', 'pin', id=mid)
    assert result['pinned_ids'] == ids[:5]
    with pytest.raises(c.CommunityError):
        group('owner@x.org', 'pin', id=ids[5])
    # Unpinning the legacy head promotes the next one for old clients.
    result = group('owner@x.org', 'pin', id=ids[0])
    assert result['pinned'] == ids[1] and result['pinned_ids'] == ids[1:5]
    # Deleting a pinned message cleans both fields.
    result = group('a@x.org', 'delete', id=ids[1])
    assert ids[1] not in result['pinned_ids'] and result['pinned'] == ids[2]


def test_legacy_single_pin_migrates(group):
    group('owner@x.org', 'join', alias='Admin')
    msg = group('owner@x.org', 'send', text='Fijado antiguo')['messages'][0]
    root = state.data['help_group']
    root.pop('pinned_ids', None)
    root['pinned'] = msg['id']
    result = group('owner@x.org')
    assert result['pinned'] == msg['id'] and result['pinned_ids'] == [msg['id']]


def test_reactors_and_read_by_only_for_author(group):
    group('a@x.org', 'join', alias='Ana')
    group('b@x.org', 'join', alias='Bea')
    msg = group('a@x.org', 'send', text='Hola')['messages'][0]
    group('b@x.org', 'react', id=msg['id'], emoji='👍')
    group('b@x.org', 'read', seq=msg['seq'])
    mine = group('a@x.org')['messages'][0]
    assert mine['reactions'] == [{'emoji': '👍', 'count': 1, 'mine': False, 'by': ['Bea']}]
    assert mine['read_by'] == ['Bea'] and mine['read_count'] == 1
    theirs = group('b@x.org')['messages'][0]
    assert 'read_by' not in theirs  # readers are not broadcast to everyone


def test_capabilities_advertised_and_typing_is_not_a_mutation(group):
    from michiflin import miniapp
    assert group('a@x.org', 'join')['capabilities'] == {
        'presence': True, 'typing': True, 'mentions': True,
        'multi_pin': True, 'status': True, 'reactors': True}
    assert not miniapp._is_mutation('community', {'do': 'typing'})
    assert miniapp._is_mutation('community', {'do': 'send'})


def test_first_join_takes_delta_chat_name_without_asking(group):
    # No alias supplied: the Delta Chat display name becomes the alias.
    result = c.handle_community('nuevo@x.org', {'do': 'sync'}, display_name='Yosvany Alain')
    assert not result['joined'] and result['me'] is None
    assert result['default_name'] == 'Yosvany Alain'
    joined = c.handle_community('nuevo@x.org', {'do': 'join'}, display_name='Yosvany Alain')
    assert joined['joined'] and joined['me']['alias'] == 'Yosvany Alain'


def test_delta_name_never_leaks_address_or_blocks_entry(group):
    for display in ('alguien@example.org', 'https://example.org/x', '', '   '):
        who = f"user{abs(hash(display)) % 99999}@x.org"
        result = c.handle_community(who, {'do': 'sync'}, display_name=display)
        assert result['default_name'] == ''
        joined = c.handle_community(who, {'do': 'join'}, display_name=display)
        assert joined['me']['alias'] == 'Miembro'
        assert '@' not in str(joined)
    long_name = 'Nombre Muy Largo ' * 8
    joined = c.handle_community('largo@x.org', {'do': 'join'}, display_name=long_name)
    assert len(joined['me']['alias']) <= 48
