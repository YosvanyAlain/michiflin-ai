"""User-accepted agent behavior must not drift while pending work is added.

Updating this manifest is an explicit new-version decision, not an automatic
side effect of provider discovery or workflow changes. Hashes are regression
checks, not a security signature or a guarantee of response determinism.
"""
import ast
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROFILE = json.loads((ROOT / 'docs/stable-agents-profile.json').read_text())
MAINTENANCE = json.loads((ROOT / 'docs/stable-maintenance-profile.json').read_text())

DEPLOYED_RAW = (ROOT / 'docs/deployed-agents-profile.json').read_bytes()
DEPLOYED_PIN = '09915ea084b8564ca1fb2dd8dd83fbc65048209ffe755dff3ad6db0a1ca25885'
DEPLOYED = json.loads(DEPLOYED_RAW)


@pytest.mark.parametrize('path,expected', list(PROFILE['files'].items()))
def test_agent_files_match_baseline_or_explicit_authorized_maintenance(path, expected):
    assert hashlib.sha256(DEPLOYED_RAW).hexdigest() == DEPLOYED_PIN
    expected = DEPLOYED['files'].get(path, MAINTENANCE['files'].get(path, expected))
    assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == expected, (
        f'{path} changed from the user-accepted baseline; review and version the change explicitly')


@pytest.mark.parametrize('path,name,expected', [
    (path, name, digest) for path, functions in PROFILE['function_source_sha256'].items() for name, digest in functions.items()
])
def test_accepted_api_quota_and_routing_functions_are_unchanged(path, name, expected):
    source = (ROOT / path).read_text()
    tree = ast.parse(source)
    function = next(node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
    actual = hashlib.sha256(ast.get_source_segment(source, function).encode()).hexdigest()
    assert actual == expected, f'{path}:{name} changed; preserve the accepted behavior or explicitly version it'


def test_accepted_profile_remains_identifiable_and_reversible():
    assert PROFILE['source_revision'] == '5da5d2bb4e42f9bce3f6c37ac5f24a92860c4da0'
    assert PROFILE['name'] == 'agentes-estables-20261119'
    assert PROFILE['profile']['context_tokens'] == 6144
    assert PROFILE['profile']['LOCAL_GGUF_VARIANT'] == 'qwen35'
    assert PROFILE['profile']['LOCAL_AGENT_COORDINATOR'] == '1'


def test_maintenance_is_explicit_and_limited_to_two_authorized_agent_files():
    assert MAINTENANCE['base'] == PROFILE['name']
    assert set(MAINTENANCE['files']) == {'michiflin/local_ai.py', 'michiflin/smart_agent.py'}
    assert set(MAINTENANCE['changes']) == set(MAINTENANCE['files'])
    assert 'authorized' in MAINTENANCE['authorization']


def test_deployed_overlay_preserves_existing_production_without_replacing_history():
    assert hashlib.sha256(DEPLOYED_RAW).hexdigest() == DEPLOYED_PIN
    assert DEPLOYED['source_revision'] == '4637b1572bb149dc39c9ec410f00b249e4081563'
    assert set(DEPLOYED['files']) == {'michiflin/local_ai.py', 'michiflin/agent.py'}
    assert PROFILE['name'] == 'agentes-estables-20261119'
    assert MAINTENANCE['base'] == PROFILE['name']
