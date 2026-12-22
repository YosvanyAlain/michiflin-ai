"""Synthetic capacity/restore tests: never use real state or network credentials."""
from __future__ import annotations

import copy
import json
from unittest.mock import Mock

import pytest
import requests

import backup_generations as generations
import state_backup as backup

ANCHOR = 'a' * 40
PRIMARY = {'id': 7, 'body': backup.RELEASE_WRITER_FENCE + backup.RELEASE_MARKER,
           'tag_name': backup.RELEASE_TAG, 'target_commitish': ANCHOR, 'draft': False}


def generation(number=1, identity=8):
    meta = {'schema': 1, 'generation': number, 'anchor': ANCHOR, 'primary_release_id': PRIMARY['id']}
    return {'id': identity, 'tag_name': generations.TAG_PREFIX + f'{number:06d}',
            'target_commitish': ANCHOR, 'draft': True,
            'body': PRIMARY['body'] + generations.BODY_MARKER + json.dumps(meta)}


def response(value):
    return Mock(json=Mock(return_value=value), raise_for_status=Mock())


@pytest.fixture(autouse=True)
def policy(monkeypatch):
    monkeypatch.setenv('STATE_BACKUP_GENERATIONS', '1')
    monkeypatch.setenv('STATE_BACKUP_FENCE_REQUIRED', '1')
    monkeypatch.setattr(backup, '_get_ref', Mock(return_value=ANCHOR))
    # Any unconfigured network method is an error, not an accidental real call.
    for method in ['get', 'post', 'patch', 'delete']:
        monkeypatch.setattr(requests, method, Mock(side_effect=AssertionError('unexpected network method')))


def test_primary_with_room_is_reused_without_mutation(monkeypatch):
    monkeypatch.setattr(requests, 'get', Mock(return_value=response([PRIMARY])))
    monkeypatch.setattr(backup, '_assets', Mock(return_value=[{}] * 899))
    assert generations.write_release('synthetic', 'owner/private', PRIMARY) == PRIMARY
    requests.post.assert_not_called()
    requests.delete.assert_not_called()


def test_all_assets_including_pending_count_towards_capacity(monkeypatch):
    new = generation()
    get = Mock(side_effect=[response([PRIMARY]), response(new)])
    monkeypatch.setattr(requests, 'get', get)
    monkeypatch.setattr(requests, 'post', post := Mock(return_value=response(new)))
    monkeypatch.setattr(backup, '_assets', Mock(return_value=[{'state': 'starter'}] * 1000))
    original = copy.deepcopy(PRIMARY)
    assert generations.write_release('synthetic', 'owner/private', PRIMARY) == new
    assert post.call_args.kwargs['json']['draft'] is True
    assert post.call_args.kwargs['json']['target_commitish'] == ANCHOR
    assert post.call_args.args[0] == 'https://api.github.com/repos/owner/private/releases'
    assert PRIMARY == original
    requests.patch.assert_not_called()
    requests.delete.assert_not_called()


def test_existing_draft_generation_with_room_is_used(monkeypatch):
    current = generation()
    monkeypatch.setattr(requests, 'get', Mock(return_value=response([current, PRIMARY])))
    monkeypatch.setattr(backup, '_assets', assets := Mock(return_value=[{}] * 5))
    assert generations.write_release('synthetic', 'owner/private', PRIMARY) == current
    assets.assert_called_once_with('synthetic', 'owner/private', current['id'])
    requests.post.assert_not_called()


def test_rollover_from_full_generation_uses_next_number(monkeypatch):
    current, new = generation(3, 10), generation(4, 11)
    monkeypatch.setattr(requests, 'get', Mock(side_effect=[response([PRIMARY, current]), response(new)]))
    monkeypatch.setattr(requests, 'post', Mock(return_value=response(new)))
    monkeypatch.setattr(backup, '_assets', Mock(return_value=[{}] * 900))
    assert generations.write_release('synthetic', 'owner/private', PRIMARY) == new
    assert requests.post.call_args.kwargs['json']['tag_name'].endswith('000004')
    requests.delete.assert_not_called()


@pytest.mark.parametrize('field,value', [('body', 'untrusted'), ('target_commitish', 'b' * 40),
                                       ('id', True), ('draft', 'yes'), ('tag_name', generations.TAG_PREFIX + '000000')])
def test_invalid_generation_never_causes_fallback_or_write(monkeypatch, field, value):
    bad = generation(); bad[field] = value
    monkeypatch.setattr(requests, 'get', Mock(return_value=response([bad, PRIMARY])))
    with pytest.raises(ValueError):
        generations.write_release('synthetic', 'owner/private', PRIMARY)
    requests.post.assert_not_called()


def test_duplicate_generation_numbers_fail_closed(monkeypatch):
    monkeypatch.setattr(requests, 'get', Mock(return_value=response([generation(1, 8), generation(1, 9)])))
    with pytest.raises(ValueError, match='ambiguous'):
        generations.catalog('synthetic', 'owner/private', PRIMARY)


def test_other_draft_archives_are_ignored(monkeypatch):
    archive = {'id': 99, 'draft': True, 'tag_name': 'michiflin-incomplete-backup-archive-v1'}
    monkeypatch.setattr(requests, 'get', Mock(return_value=response([archive, PRIMARY])))
    assert generations.catalog('synthetic', 'owner/private', PRIMARY) == (ANCHOR, [])


def test_inaccessible_catalog_does_not_restore_primary_silently(monkeypatch):
    monkeypatch.setattr(requests, 'get', Mock(side_effect=requests.Timeout('synthetic')))
    monkeypatch.setattr(backup, '_assets', assets := Mock())
    with pytest.raises(requests.Timeout):
        generations.restoration_assets('synthetic', 'owner/private', PRIMARY)
    assets.assert_not_called()


def test_ambiguous_create_is_not_repeated_in_one_save(monkeypatch):
    monkeypatch.setattr(requests, 'get', Mock(return_value=response([PRIMARY])))
    monkeypatch.setattr(backup, '_assets', Mock(return_value=[{}] * 1000))
    monkeypatch.setattr(requests, 'post', post := Mock(side_effect=requests.Timeout('synthetic')))
    with pytest.raises(requests.Timeout):
        generations.write_release('synthetic', 'owner/private', PRIMARY)
    assert post.call_count == 1
    requests.delete.assert_not_called()


def test_missing_primary_fence_or_anchor_stops_generation_discovery(monkeypatch):
    with pytest.raises(ValueError):
        generations.catalog('synthetic', 'owner/private', {**PRIMARY, 'body': 'wrong'})
    monkeypatch.setattr(backup, '_get_ref', Mock(return_value=None))
    with pytest.raises(ValueError):
        generations.catalog('synthetic', 'owner/private', PRIMARY)


def test_restore_lists_primary_and_draft_generation_without_deletion(monkeypatch):
    current = generation()
    monkeypatch.setattr(requests, 'get', Mock(return_value=response([current, PRIMARY])))
    monkeypatch.setattr(backup, '_assets', Mock(side_effect=[[{'id': 20}], [{'id': 21}]]))
    assert generations.restoration_assets('synthetic', 'owner/private', PRIMARY) == [{'id': 20}, {'id': 21}]
    requests.delete.assert_not_called()


def test_duplicate_asset_ids_are_not_accepted(monkeypatch):
    monkeypatch.setattr(requests, 'get', Mock(return_value=response([generation(), PRIMARY])))
    monkeypatch.setattr(backup, '_assets', Mock(side_effect=[[{'id': 20}], [{'id': 20}]]))
    with pytest.raises(ValueError, match='ambiguous'):
        generations.restoration_assets('synthetic', 'owner/private', PRIMARY)


def test_generation_count_is_bounded(monkeypatch):
    monkeypatch.setattr(generations, 'MAX_GENERATIONS', 1)
    monkeypatch.setattr(requests, 'get', Mock(return_value=response([generation()])))
    monkeypatch.setattr(backup, '_assets', Mock(return_value=[{}] * 900))
    with pytest.raises(RuntimeError):
        generations.write_release('synthetic', 'owner/private', PRIMARY)
    requests.post.assert_not_called()


def test_save_uploads_to_selected_draft_and_still_verifies_ciphertext(monkeypatch):
    monkeypatch.delenv('STATE_BACKUP_NAMESPACE', raising=False)
    monkeypatch.setattr(backup, '_assert_private', Mock())
    monkeypatch.setattr(backup, 'archive', Mock(return_value=b'synthetic complete archive'))
    monkeypatch.setattr(backup, '_ensure_release', Mock(return_value=PRIMARY))
    monkeypatch.setattr(generations, 'write_release', Mock(return_value=generation()))
    uploaded = {}
    def upload(url, **kwargs):
        assert url == 'https://uploads.github.com/repos/owner/private/releases/8/assets'
        uploaded['bytes'] = kwargs['data']
        return response({'id': 123})
    def rename(url, **kwargs):
        return response({'id': 123, 'name': kwargs['json']['name'], 'state': 'uploaded'})
    monkeypatch.setattr(requests, 'post', Mock(side_effect=upload))
    monkeypatch.setattr(requests, 'patch', Mock(side_effect=rename))
    monkeypatch.setattr(backup, '_download_asset', lambda *args: uploaded['bytes'])
    monkeypatch.setattr(backup, '_verify_plaintext', verify := Mock())
    monkeypatch.setattr(backup, '_mark_ready', Mock())
    backup._save_release('synthetic', 'owner/private', 'synthetic passphrase', rotate=False)
    verify.assert_called_once_with(b'synthetic complete archive')
    requests.delete.assert_not_called()


def _snapshot(identity, stamp):
    return {'id': identity, 'name': backup.CLEAN_OWNER_ASSET_PREFIX + stamp + f'-{identity:016x}.bin',
            'state': 'uploaded', 'created_at': stamp[:4] + '-' + stamp[4:6] + '-' + stamp[6:8] + 'T00:00:00Z'}


@pytest.mark.parametrize('corrupt_newest', [False, True])
def test_restore_uses_newest_across_generations_and_never_falls_back_from_bad_clean_snapshot(monkeypatch, tmp_path, corrupt_newest):
    monkeypatch.setenv('STATE_BACKUP_NAMESPACE', backup.CLEAN_OWNER_NAMESPACE)
    monkeypatch.setenv('STATE_BACKUP_STORAGE', 'releases')
    monkeypatch.setattr(backup, 'configuration', lambda: ('synthetic', 'owner/private', 'passphrase'))
    monkeypatch.setattr(backup, 'config_dir', lambda: tmp_path / 'absent-state')
    monkeypatch.setattr(backup, '_release', Mock(return_value=PRIMARY))
    old, newest = _snapshot(20, '20260101T000000Z'), _snapshot(21, '20260102T000000Z')
    monkeypatch.setattr(generations, 'restoration_assets', Mock(return_value=[newest, old]))
    monkeypatch.setattr(backup, '_download_asset', download := Mock(return_value=b'encrypted'))
    monkeypatch.setattr(backup, 'decrypt_backup', lambda *_args: b'synthetic current state')
    monkeypatch.setattr(backup, '_verify_plaintext', Mock())
    monkeypatch.setattr(backup, '_verify_clean_origin', Mock(side_effect=ValueError('synthetic corruption') if corrupt_newest else None))
    monkeypatch.setattr(backup, '_install_restored', install := Mock())
    if corrupt_newest:
        with pytest.raises(RuntimeError, match='newest clean snapshot is invalid'):
            backup.restore()
        install.assert_not_called()
    else:
        backup.restore()
        install.assert_called_once()
    download.assert_called_once_with('synthetic', 'owner/private', 21)


@pytest.mark.parametrize('value,expected', [('0', False), ('1', True)])
def test_feature_policy_is_explicit(monkeypatch, value, expected):
    monkeypatch.setenv('STATE_BACKUP_GENERATIONS', value)
    assert generations.enabled() is expected


def test_invalid_policy_fails_closed(monkeypatch):
    monkeypatch.setenv('STATE_BACKUP_GENERATIONS', 'maybe')
    with pytest.raises(ValueError):
        generations.enabled()
