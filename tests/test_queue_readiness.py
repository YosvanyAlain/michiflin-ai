"""Read-only opening audit must not hide dormant or unknown-state work."""
from michiflin import queue, state


def test_all_nonterminal_jobs_are_counted_without_access_filter(monkeypatch):
    jobs = {'1': {'status': 'queued', 'hold': True}, '2': {'status': 'ready'},
            '3': {'status': 'future_state'}, '4': {'status': 'done'},
            '5': {'status': 'failed'}, '6': {'status': 'cancelled'}}
    monkeypatch.setattr(queue, 'jobs', lambda: jobs)
    monkeypatch.setattr(queue.access, 'job_allowed', lambda _job: False)
    monkeypatch.setattr(state, 'flag', lambda _key: False)
    assert queue.active_count() == 0
    assert queue.readiness_snapshot() == {'nonterminal_total': 3, 'held_nonterminal': 1,
        'by_status': {'queued': 1, 'ready': 1, 'future_state': 1}, 'queue_paused': False,
        'dead_letter_nonterminal': 0}
    assert jobs['1']['hold'] is True
    assert len(jobs) == 6


def test_admin_snapshot_exposes_read_only_audit(monkeypatch):
    import copy
    from michiflin import admin
    monkeypatch.setattr(state, 'data', copy.deepcopy(state.data))
    expected = {'nonterminal_total': 0, 'held_nonterminal': 0, 'by_status': {}, 'queue_paused': False}
    monkeypatch.setattr(queue, 'readiness_snapshot', lambda: expected)
    assert admin.snapshot()['queue_readiness'] == expected
