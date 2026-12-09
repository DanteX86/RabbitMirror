"""Session-signing configuration for local and deployed RabbitMirror."""

import secrets

import pytest

from rabbitmirror.web.app import _local_signing_key, app


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
def test_direct_loopback_launch_uses_a_fresh_key(host):
    first = _local_signing_key(host, None)
    assert first
    assert first != _local_signing_key(host, None)


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.0.2.1"])
def test_direct_non_loopback_launch_requires_a_key(host):
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        _local_signing_key(host, None)


def test_direct_launch_preserves_explicit_key():
    key = secrets.token_urlsafe(32)
    assert _local_signing_key("0.0.0.0", key) == key


def test_wsgi_requires_an_explicit_key(monkeypatch):
    monkeypatch.setitem(app.config, "SECRET_KEY", None)
    client = app.test_client()
    response = client.get("/")
    assert response.status_code == 503
    assert b"SECRET_KEY" in response.data

    monkeypatch.setitem(app.config, "SECRET_KEY", secrets.token_urlsafe(32))
    assert client.get("/").status_code == 200
