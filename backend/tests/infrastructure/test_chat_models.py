import pytest
from conftest import REQUIRED_ENV

from second_brain.infrastructure.ai import chat_models
from second_brain.shared.config import load_settings


@pytest.fixture(autouse=True)
def database_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/x")
    for name, value in REQUIRED_ENV.items():
        monkeypatch.setenv(name, value)


@pytest.fixture
def vertex_settings(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "vertex_meta:muse-ember-1.1")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "meu-projeto")
    monkeypatch.setenv("LLM_EFFORT", "low")
    monkeypatch.setattr(chat_models, "google_token", lambda settings: "token-falso")
    return load_settings()


def test_vertex_model_uses_stateless_responses_api(vertex_settings):
    model = chat_models.build_chat_model(vertex_settings.llm_model, vertex_settings)
    payload = model._get_request_payload("oi")
    assert model.openai_api_base == (
        "https://aiplatform.googleapis.com/v1/projects/meu-projeto"
        "/locations/global/publishers/meta/v1"
    )
    assert payload["model"] == "muse-ember-1.1"
    assert payload["store"] is False
    assert payload["reasoning"] == {"effort": "low"}
    assert payload["include"] == ["reasoning.encrypted_content"]
    assert "input" in payload
    assert "temperature" not in payload
    assert (model.request_timeout, model.max_retries) == (30, 1)


@pytest.mark.parametrize(
    ("spec", "variable", "class_name", "timeout"),
    [
        (
            "anthropic:claude-sonnet-5-6",
            "ANTHROPIC_API_KEY",
            "ChatAnthropic",
            "default_request_timeout",
        ),
        ("openai:any-model", "OPENAI_API_KEY", "ChatOpenAI", "request_timeout"),
        ("google_genai:any-model", "GOOGLE_API_KEY", "ChatGoogleGenerativeAI", "timeout"),
    ],
)
def test_other_providers_only_need_configuration(monkeypatch, spec, variable, class_name, timeout):
    monkeypatch.setenv("LLM_MODEL", spec)
    monkeypatch.setenv(variable, "chave-de-teste")
    model = chat_models.build_chat_model(spec, load_settings())
    assert type(model).__name__ == class_name
    assert (getattr(model, timeout), model.max_retries) == (30, 1)


def test_google_token_is_refreshed_only_when_invalid(monkeypatch, vertex_settings):
    monkeypatch.undo()

    class FakeCredentials:
        valid = False
        token = "antigo"
        refreshes = 0

        def refresh(self, request):
            self.refreshes += 1
            self.valid, self.token = True, f"novo-{self.refreshes}"

    credentials = FakeCredentials()
    monkeypatch.setattr(chat_models, "_google_credentials", lambda settings: credentials)
    assert chat_models.google_token(vertex_settings) == "novo-1"
    assert chat_models.google_token(vertex_settings) == "novo-1"
    credentials.valid = False
    assert chat_models.google_token(vertex_settings) == "novo-2"
