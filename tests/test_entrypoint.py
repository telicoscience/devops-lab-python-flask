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
           if not k.startswith('MONGODB_') and k != 'LAB_API_TOKEN'}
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
    from config import MockConfig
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
        assert client.get('/user/example').status_code == 401
        assert client.post('/user').status_code == 401
        headers = {'Authorization': 'Bearer test-only'}
        assert client.get('/users', headers=headers).status_code == 200
    finally:
        disconnect()


def test_dns_failure_is_isolated_and_retryable(monkeypatch):
    from config import MockConfig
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
