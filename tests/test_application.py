import re

import pytest


@pytest.fixture
def record():
    # Deterministic checksum fixture for the disposable in-memory database.
    digits = list(range(1, 10))
    for length in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(length + 1, 1, -1)))
        digits.append(total * 10 % 11 % 10)
    return dict(first_name="Synthetic", last_name="Fixture",
                cpf=f"123.456.789-{digits[9]}{digits[10]}",
                email="fixture@example.test", birth_date="2000-02-29")


class TestApplication:
    def test_get_users(self, client):
        assert client.get('/users').json == []

    def test_get_user(self, client, record):
        created = client.post('/user', json=record)
        assert created.status_code == 201
        uid = created.json["id"]
        assert re.fullmatch("[a-f0-9]{32}", uid)
        found = client.get('/user/lookup', headers={"X-Record-ID": uid})
        assert found.status_code == 200
        assert found.json == {"id": uid}
        assert client.get('/users').json == [found.json]
        assert "no-store" in found.headers["Cache-Control"]

    def test_owner_isolation(self, client, record, caplog):
        key = client.post('/user', json=record).json["id"]
        other = {"Authorization": "Bearer test-second", "X-Record-ID": key}
        assert client.get('/users', headers=other).json == []
        denied = client.get('/user/lookup', headers=other)
        assert denied.status_code == 404
        second = client.post('/user', json=record, headers=other)
        assert second.status_code == 201
        assert len(client.get('/users').json) == 1
        for private in [key, *record.values(), "test-only", "test-second"]:
            assert private not in denied.get_data(as_text=True) + caplog.text

    def test_duplicate(self, client, record):
        assert client.post('/user', json=record).status_code == 201
        assert client.post('/user', json=record).status_code == 409
        assert len(client.get('/users').json) == 1

    def test_missing(self, client, record):
        headers = {"X-Record-ID": "0" * 32}
        assert client.get('/user/lookup', headers=headers).status_code == 404
        assert client.get('/user/lookup').status_code == 400

    @pytest.mark.parametrize("changes", [
        {"first_name": " "}, {"last_name": None}, {"email": "invalid"},
        {"birth_date": "2001-02-29"}, {"birth_date": "20000229"},
        {"cpf": "000.000.000-00"}, {"cpf": "123.456.789-00"},
        {"cpf": "123.456.789-09extra"}, {"extra": "unexpected"},
    ])
    def test_invalid(self, client, record, changes):
        assert client.post('/user', json=record | changes).status_code == 400
        assert client.get('/users').json == []

    @pytest.mark.parametrize("body", ["{", "[]", "null", "{}"])
    def test_bad_body(self, client, body):
        response = client.post('/user', data=body,
                               content_type='application/json')
        assert response.status_code == 400

    def test_route_table(self, client, record):
        rules = {r.rule: r.methods - {"HEAD", "OPTIONS"}
                 for r in client.application.url_map.iter_rules()
                 if r.endpoint != 'static'}
        assert rules == {
            "/": {"GET"}, "/health/live": {"GET"}, "/health/ready": {"GET"},
            "/users": {"GET"}, "/user": {"POST"},
            "/user/lookup": {"GET"},
            "/status": {"GET"}, "/api/v1/public/status": {"GET"},
            "/demo": {"GET"},
        }
        path = '/user/lookup'
        for method, url in [('GET', '/user'), ('POST', path), ('PATCH', path),
                            ('DELETE', path), ('POST', '/users')]:
            assert client.open(url, method=method).status_code == 405
