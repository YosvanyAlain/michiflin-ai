"""CI matrix covers all current test files without stale explicit paths."""
import re

import pytest
from tools import validation_suites as suites


def test_every_test_file_is_assigned_exactly_once():
    groups=suites.partition()
    actual=[item for group in groups.values() for item in group]
    expected={path.relative_to(suites.ROOT).as_posix() for path in (suites.ROOT/'tests').rglob('test_*.py')}
    assert set(actual)==expected
    assert len(actual)==len(set(actual))
    assert all(groups.values())
    assert tuple(groups)==suites.SUITES


def test_new_test_files_enter_the_matrix_without_editing_workflow(tmp_path):
    folder=tmp_path/'tests';folder.mkdir()
    (folder/'test_new_feature.py').write_text('def test_new(): pass\n')
    (folder/'test_new_browser.py').write_text('from tests.test_webxdc_browser import browser_fixture\n')
    (folder/'nested').mkdir()
    (folder/'nested'/'test_nested.py').write_text('def test_nested(): pass\n')
    result=suites.partition(tmp_path)
    assert set(result['logic'])=={'tests/test_new_feature.py','tests/nested/test_nested.py'}
    assert result['browser']==['tests/test_new_browser.py']
    assert 'tests/test_retired.py' not in [p for group in result.values() for p in group]


def test_runner_invokes_only_the_selected_suite(monkeypatch):
    calls=[]
    monkeypatch.setattr(suites.subprocess,'call',lambda args,**kwargs:calls.append((args,kwargs)) or 0)
    assert suites.main(['mobile'])==0
    assert calls[0][0][1:5]==['-m','pytest','-q','--tb=short']
    assert calls[0][0][5:]==suites.partition()['mobile']
    assert calls[0][1]['cwd']==suites.ROOT


def test_unknown_suite_is_rejected_before_launch(monkeypatch):
    monkeypatch.setattr(suites.subprocess,'call',lambda *_args,**_kwargs:pytest.fail('must not execute'))
    with pytest.raises(SystemExit) as error:suites.main(['not-a-suite'])
    assert error.value.code==2


def test_workflow_keeps_all_matrix_suites_and_references_existing_python_paths():
    text=(suites.ROOT/'.github/workflows/tests.yml').read_text()
    assert 'suite: [logic, browser, notifications, mobile, filekit]' in text
    assert 'python tools/validation_suites.py "${{ matrix.suite }}"' in text
    for path in re.findall(r'(?:tests|tools)/[A-Za-z0-9_./-]+\.py',text):
        assert (suites.ROOT/path).is_file(),path
    # Validation remains independent from the serialized production account.
    assert 'python bot.py' not in text
    assert 'cancel-in-progress: false' in text
