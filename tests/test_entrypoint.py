import ast
import os
from pathlib import Path
import subprocess
import sys

from application import create_app


def test_vercel_entrypoint():
    root = Path(__file__).resolve().parents[1]
    module = ast.parse((root / 'wsgi.py').read_text())
    assert any(isinstance(node, ast.Assign)
               and any(isinstance(target, ast.Name) and target.id == 'app'
                       for target in node.targets) for node in module.body)

    env = {k: v for k, v in os.environ.items()
           if not k.startswith('MONGODB_') and not k.startswith('LAB_')}
    env.pop('PULSEOPS_REQUIRE_RECORDS', None)
    env.update(VERCEL='1', FLASK_ENV='development')
    subprocess.run([sys.executable, '-c', '''
from wsgi import app
assert not app.debug
client = app.test_client()
assert client.get('/').status_code == 200
assert client.get('/health/live').status_code == 200
assert client.get('/health/ready').status_code == 503
assert client.get('/users').status_code == 503
assert client.post('/user').status_code == 503
'''], cwd=root, env=env, check=True, timeout=15)


def test_hosted_access():
    from conftest import MockConfig
    from mongoengine import disconnect

    class HostedMock(MockConfig):
        HOSTED = True
        LAB_API_TOKEN = 'test-only'

    try:
        client = create_app(HostedMock).test_client()
        assert client.get('/health/live').status_code == 200
        assert client.get('/health/ready').status_code == 200
        assert client.get('/users').status_code == 401
        assert client.get(
            '/users', headers={'Authorization': 'Bearer wrong'}
        ).status_code == 401
        assert client.get('/user/lookup').status_code == 401
        assert client.post('/user').status_code == 401
        headers = {'Authorization': 'Bearer test-only'}
        assert client.get('/users', headers=headers).status_code == 200
    finally:
        disconnect()


def test_dns_failure_is_isolated_and_retryable(monkeypatch):
    from conftest import MockConfig
    from mongoengine import disconnect
    from pymongo.errors import ConfigurationError
    import application

    class HostedMock(MockConfig):
        HOSTED = True
        LAB_API_TOKEN = 'test-only'

    connect = application.create_connections

    def offline(config):
        raise ConfigurationError('SRV lookup failed for hidden.example.net')

    monkeypatch.setattr(application, 'create_connections', offline)
    client = create_app(HostedMock).test_client()
    headers = {'Authorization': 'Bearer test-only'}
    assert client.get('/').status_code == 200
    assert client.get('/health/live').status_code == 200

    ready_down = client.get('/health/ready')
    assert ready_down.status_code == 503
    assert ready_down.json == {'status': 'unavailable'}
    assert b'hidden.example.net' not in ready_down.data

    assert client.get('/users', headers=headers).status_code == 503
    assert client.get('/').status_code == 200
    monkeypatch.setattr(application, 'create_connections', connect)
    try:
        assert client.get('/health/ready').status_code == 200
        assert client.get('/users', headers=headers).status_code == 200
    finally:
        disconnect()


def test_preview_ignores_hosted_credentials():
    env = dict(os.environ, VERCEL='1', VERCEL_ENV='preview',
               MONGODB_URI='invalid', LAB_API_TOKEN='synthetic')
    subprocess.run([sys.executable, '-c', """
from wsgi import app
assert app.config['MONGODB_SETTINGS'] is None
assert app.config['LAB_API_TOKEN'] is None
client = app.test_client()
assert client.get('/health/live').status_code == 200
assert client.get('/health/ready').status_code == 503
assert client.post('/user').status_code == 503
"""], env=env, check=True, timeout=15)


def test_hosted_record_methods():
    from conftest import MockConfig

    class Hosted(MockConfig):
        HOSTED = True
        LAB_API_TOKEN = 'test-only'

    client = create_app(Hosted).test_client()
    headers = {'Authorization': 'Bearer test-only'}
    assert client.get('/user', headers=headers).status_code == 405
    assert client.post('/user/lookup', headers=headers).status_code == 405
    assert client.get('/user/lookup', headers=headers).status_code == 400
    assert client.get('/user/lookup').status_code == 401


def test_probe_contract_during_loss(client, monkeypatch):
    import application
    from pymongo.errors import ServerSelectionTimeoutError

    original = application.get_connection

    def unavailable():
        raise ServerSelectionTimeoutError("sensitive.example.test")

    for connection, code, status in [(original, 200, "ready"),
                                     (unavailable, 503, "unavailable"),
                                     (original, 200, "ready")]:
        monkeypatch.setattr(application, "get_connection", connection)
        live = client.get("/health/live")
        assert live.status_code == 200 and live.json == {"status": "ok"}
        ready = client.get("/health/ready")
        assert ready.status_code == code and ready.json == {"status": status}
        assert live.cache_control.no_store and ready.cache_control.no_store
