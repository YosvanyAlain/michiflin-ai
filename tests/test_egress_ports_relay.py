"""Egress port policy and loopback relay token (synthetic, local fixtures)."""
from __future__ import annotations

import base64
import http.server
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import requests

from michiflin import config, egress, net


@pytest.fixture()
def public_dns(monkeypatch):
    monkeypatch.setattr(net.socket, "getaddrinfo",
                        lambda host, port, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port or 0))])


def test_validate_public_url_enforces_port_policy(public_dns, monkeypatch):
    assert net.validate_public_url("https://example.com/path")
    assert net.validate_public_url("http://example.com:80/path")
    with pytest.raises(ValueError, match="port_not_allowed"):
        net.validate_public_url("https://example.com:8443/path")
    with pytest.raises(ValueError, match="port_not_allowed"):
        net.validate_public_url("http://example.com:8080/path")
    # Operator-granted exception and legacy any-port opt-in both work.
    monkeypatch.setattr(config, "EGRESS_ALLOWED_PORTS", frozenset({80, 443, 8443}))
    assert net.validate_public_url("https://example.com:8443/path")
    monkeypatch.setattr(config, "EGRESS_ALLOWED_PORTS", None)
    assert net.validate_public_url("http://example.com:8080/path")


def test_invalid_egress_ports_refuse_to_start():
    env = {**os.environ, "EGRESS_ALLOWED_PORTS": "80,banana"}
    result = subprocess.run([sys.executable, "-c", "import michiflin.config"],
                            capture_output=True, text=True, env=env, timeout=30,
                            cwd=Path(__file__).resolve().parents[1])
    assert result.returncode != 0
    assert "EGRESS_ALLOWED_PORTS" in result.stderr


def _gateway_roundtrip(tmp_path, payload: bytes, monkeypatch) -> tuple[bytes, list]:
    calls = []

    def fake_connect(host, port, upstream=None):
        calls.append((host, port))
        raise egress.EgressError("connect")

    monkeypatch.setattr(egress, "_connect", fake_connect)
    path = tmp_path / "gate.sock"
    with egress.Gateway(path, allow_http=True):
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client.settimeout(5)
        client.connect(str(path))
        client.sendall(payload)
        response = client.recv(1024)
        client.close()
    return response, calls


def test_gateway_connect_port_policy(tmp_path, monkeypatch):
    response, calls = _gateway_roundtrip(
        tmp_path, b"CONNECT fixture.example:8443 HTTP/1.1\r\nHost: fixture.example:8443\r\n\r\n", monkeypatch)
    assert response.startswith(b"HTTP/1.1 403")
    assert calls == []  # rejected before any DNS or connection attempt
    _response, calls = _gateway_roundtrip(
        tmp_path, b"CONNECT fixture.example:443 HTTP/1.1\r\nHost: fixture.example:443\r\n\r\n", monkeypatch)
    assert calls == [("fixture.example", 443)]


def test_gateway_plain_http_port_policy(tmp_path, monkeypatch):
    response, calls = _gateway_roundtrip(
        tmp_path, b"GET http://fixture.example:8080/ HTTP/1.1\r\nHost: fixture.example:8080\r\n\r\n", monkeypatch)
    assert response.startswith(b"HTTP/1.1 403")
    assert calls == []
    _response, calls = _gateway_roundtrip(
        tmp_path, b"GET http://fixture.example/ HTTP/1.1\r\nHost: fixture.example\r\n\r\n", monkeypatch)
    assert calls == [("fixture.example", 80)]


class _Fixture(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"fixture-ok"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


@pytest.fixture()
def origin(monkeypatch):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Fixture)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    # The vetted-address connection is replaced by the local fixture; the
    # gateway/relay logic under test is unchanged.
    monkeypatch.setattr(egress, "_connect",
                        lambda host, port, upstream=None: socket.create_connection(server.server_address, timeout=5))
    yield server
    server.shutdown()
    server.server_close()


def test_relay_requires_token_and_url_carries_it(origin):
    with egress.EgressProxy() as proxy:
        assert "@127.0.0.1:" in proxy.url
        token = urlsplit(proxy.url).password
        assert token and len(token) >= 24
        assert proxy.playwright_proxy["password"] == token
        assert proxy.playwright_proxy["username"] == "michiflin"
        ok = requests.get("http://fixture.example/", proxies={"http": proxy.url}, timeout=5)
        assert ok.status_code == 200 and ok.content == b"fixture-ok"
        port = urlsplit(proxy.url).port
        for bad in (f"http://127.0.0.1:{port}", f"http://michiflin:wrong-token@127.0.0.1:{port}"):
            rejected = requests.get("http://fixture.example/", proxies={"http": bad}, timeout=5)
            assert rejected.status_code == 407
            assert rejected.content != b"fixture-ok"


def test_relay_407_challenge_can_be_answered_on_same_connection(origin):
    with egress.EgressProxy() as proxy:
        port = urlsplit(proxy.url).port
        token = urlsplit(proxy.url).password
        client = socket.create_connection(("127.0.0.1", port), timeout=5)
        try:
            client.sendall(b"CONNECT fixture.example:443 HTTP/1.1\r\nHost: fixture.example:443\r\n\r\n")
            challenge = b""
            while b"\r\n\r\n" not in challenge:
                challenge += client.recv(1024)
            assert challenge.startswith(b"HTTP/1.1 407")
            assert b"Proxy-Authenticate" in challenge
            credential = base64.b64encode(f"michiflin:{token}".encode())
            client.sendall(b"CONNECT fixture.example:443 HTTP/1.1\r\nHost: fixture.example:443\r\n"
                           b"Proxy-Authorization: Basic " + credential + b"\r\n\r\n")
            established = b""
            while b"\r\n\r\n" not in established:
                established += client.recv(1024)
            assert established.startswith(b"HTTP/1.1 200")
        finally:
            client.close()


def test_relay_auth_can_be_disabled_by_operator(origin, monkeypatch):
    monkeypatch.setattr(config, "EGRESS_RELAY_AUTH", False)
    with egress.EgressProxy() as proxy:
        assert "@" not in proxy.url
        ok = requests.get("http://fixture.example/", proxies={"http": proxy.url}, timeout=5)
        assert ok.status_code == 200
