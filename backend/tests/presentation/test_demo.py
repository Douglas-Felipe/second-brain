import pytest
from fakes import scripted
from routes import api_requests

LIMITS = {"demo_mode": True, "demo_daily_per_visitor": 2, "demo_daily_total": 3}


@pytest.fixture
def demo(make_client, queue, settings, add_entry):
    add_entry("Diário fictício")
    return make_client(
        queue,
        settings=settings.model_copy(update=LIMITS),
        chat_model=scripted("Olá."),
        login=False,
    )


@pytest.fixture
def visit(demo, monkeypatch):
    def visit(ip):
        monkeypatch.setattr(
            "second_brain.presentation.http.routes.ask.client_ip", lambda request: ip
        )
        return demo.post("/api/ask", json={"question": "oi"}).text

    return visit


def test_demo_reads_without_login(demo):
    assert demo.get("/api/session").json() == {"authenticated": False, "demo": True}
    assert demo.get("/api/entries").json()["total"] == 1


def test_demo_rejects_every_write(demo):
    requests = api_requests(demo.app, skip={"/api/ask", "/api/login", "/api/logout"})
    writes = [(method, path) for method, path in requests if method != "GET"]
    assert len(writes) >= 4
    for method, path in writes:
        assert demo.request(method, path).status_code == 403, f"{method} {path}"


def test_demo_has_no_login(demo):
    assert demo.post("/api/login", json={"password": "qualquer"}).status_code == 403


def test_demo_limits_per_visitor_and_total(visit):
    assert "event: done" in visit("a")
    assert "event: done" in visit("a")
    assert "demo_limit" in visit("a")
    assert "event: done" in visit("b")
    assert "demo_limit" in visit("c")


def test_demo_limit_keeps_reading_available(demo, visit):
    for _ in range(3):
        visit("a")
    assert demo.get("/api/entries").status_code == 200


def test_limits_do_not_apply_to_the_real_diary(client):
    for _ in range(4):
        assert "event: done" in client.post("/api/ask", json={"question": "oi"}).text
