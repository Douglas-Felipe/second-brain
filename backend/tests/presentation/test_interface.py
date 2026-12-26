import pytest


@pytest.fixture
def page(make_client, queue, settings, tmp_path):
    (tmp_path / "index.html").write_text("<h1>Segundo cérebro</h1>", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app-1a2b.js").write_text("1")
    return make_client(queue, settings=settings.model_copy(update={"static_dir": tmp_path}))


def test_interface_has_security_and_cache_headers(page):
    index = page.get("/")
    assert "Segundo cérebro" in index.text
    assert "default-src 'self'" in index.headers["content-security-policy"]
    assert index.headers["cache-control"] == "no-cache"
    assert "immutable" in page.get("/assets/app-1a2b.js").headers["cache-control"]


def test_interface_does_not_hide_api_routes(page):
    assert page.get("/api/entries").json()["total"] == 0
    assert page.get("/api/nao-existe").status_code == 404
    assert page.get("/healthz").json() == {"status": "ok"}
