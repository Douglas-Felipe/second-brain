import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from conftest import PASSWORD
from fastapi.testclient import TestClient
from routes import api_requests
from sqlalchemy import text

from second_brain.application.access import WINDOW
from second_brain.presentation.http.dependencies import client_ip

PUBLIC = {"/api/login", "/api/logout", "/api/session"}


@pytest.fixture
def anonymous(client):
    return TestClient(client.app, base_url="https://testserver")


def login(client, password=PASSWORD):
    return client.post("/api/login", json={"password": password})


def test_every_api_route_requires_session(client, anonymous):
    requests = api_requests(client.app, skip=PUBLIC)
    assert len(requests) >= 8
    for method, path in requests:
        assert anonymous.request(method, path).status_code == 401, f"{method} {path}"


def test_login_and_logout(anonymous):
    assert anonymous.get("/api/session").json() == {"authenticated": False, "demo": False}
    assert login(anonymous).status_code == 204
    assert anonymous.get("/api/session").json() == {"authenticated": True, "demo": False}
    assert anonymous.get("/api/entries").status_code == 200
    anonymous.post("/api/logout")
    assert anonymous.get("/api/entries").status_code == 401


def test_cookie_flags(anonymous):
    cookie = login(anonymous).headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=strict" in cookie


def test_wrong_password(anonymous):
    response = login(anonymous, "errada")
    assert response.status_code == 401
    assert response.json()["message"] == "Senha incorreta."


def test_sixth_attempt_is_blocked_even_with_right_password(anonymous):
    for _ in range(5):
        assert login(anonymous, "errada").status_code == 401
    response = login(anonymous)
    assert response.status_code == 429
    assert "15 minutos" in response.json()["message"]


def test_simultaneous_attempts_are_counted_one_at_a_time(unit_of_work):
    with ThreadPoolExecutor(1) as pool, unit_of_work() as second:
        # Conecta antes, para que a espera medida seja só a da trava.
        second.usage.totals_since(datetime.now(UTC))
        with unit_of_work() as first:
            first.login_attempts.lock_and_count_recent("ip", WINDOW)
            count = pool.submit(second.login_attempts.lock_and_count_recent, "ip", WINDOW)
            with pytest.raises(TimeoutError):
                count.result(timeout=0.5)
            first.login_attempts.add("ip")
        assert count.result(timeout=5) == 1


def test_block_expires(anonymous, session_factory):
    for _ in range(5):
        login(anonymous, "errada")
    with session_factory.begin() as session:
        session.execute(
            text("UPDATE login_attempts SET created_at = created_at - :age"),
            {"age": timedelta(minutes=15)},
        )
    assert login(anonymous).status_code == 204


def test_success_clears_previous_failures(anonymous):
    for _ in range(4):
        login(anonymous, "errada")
    assert login(anonymous).status_code == 204
    for _ in range(4):
        assert login(anonymous, "errada").status_code == 401


def test_ip_is_not_stored_in_clear(anonymous, session_factory):
    login(anonymous, "errada")
    with session_factory() as session:
        assert session.scalar(text("SELECT ip_hash FROM login_attempts")) != "testclient"


@pytest.mark.parametrize("change", ["session_secret", "app_password_hash"])
def test_changed_secret_invalidates_sessions(client, make_client, queue, settings, change):
    from pydantic import SecretStr

    changed = settings.model_copy(update={change: SecretStr("outro-segredo-com-mais-de-32-letras")})
    other = make_client(queue, settings=changed, login=False)
    other.cookies = client.cookies
    assert other.get("/api/entries").status_code == 401


class FakeRequest:
    def __init__(self, headers):
        self.headers = headers
        self.client = type("Client", (), {"host": "10.0.0.1"})


def test_client_ip_ignores_forged_headers(monkeypatch):
    context = json.dumps({"http": {"sourceIp": "203.0.113.7"}})
    headers = {"x-forwarded-for": "1.1.1.1", "x-amzn-request-context": context}
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    assert client_ip(FakeRequest(headers)) == "10.0.0.1"
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "api")
    assert client_ip(FakeRequest(headers)) == "203.0.113.7"
    assert client_ip(FakeRequest({"x-forwarded-for": "1.1.1.1"})) == "unknown"


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
    ],
)
def test_ipv6_addresses_of_one_network_count_as_one_visitor(monkeypatch, address, expected):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "api")
    context = json.dumps({"http": {"sourceIp": address}})
    assert client_ip(FakeRequest({"x-amzn-request-context": context})) == expected
