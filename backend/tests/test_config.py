import pytest

from second_brain.config import ConfigError, load_settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/x")
    monkeypatch.setenv("DEEPINFRA_API_KEY", "chave-de-teste")
    monkeypatch.setenv("MONTHLY_AI_LIMIT_USD", "10")
    monkeypatch.setenv("APP_PASSWORD_HASH", "hash")
    monkeypatch.setenv("SESSION_SECRET", "s" * 32)
    for name in (
        "GOOGLE_CLOUD_PROJECT",
        "GOOGLE_CREDENTIALS_JSON",
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "GOOGLE_API_KEY",
        "LLM_EFFORT",
    ):
        monkeypatch.delenv(name, raising=False)


def test_invalid_model_names_variable_without_value(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "segredo-colado-aqui")
    with pytest.raises(ConfigError) as error:
        load_settings()
    assert "LLM_MODEL" in str(error.value)
    assert "segredo-colado-aqui" not in str(error.value)
    assert error.value.__cause__ is None and error.value.__suppress_context__


def test_vertex_model_requires_project(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "vertex_meta:muse-ember-1.1")
    with pytest.raises(ConfigError, match="GOOGLE_CLOUD_PROJECT"):
        load_settings()


@pytest.mark.parametrize(
    ("model", "variable"),
    [
        ("anthropic:claude-sonnet-5-6", "ANTHROPIC_API_KEY"),
        ("openai:any-model", "OPENAI_API_KEY"),
        ("google_genai:any-model", "GOOGLE_API_KEY"),
    ],
)
def test_provider_requires_its_key(monkeypatch, model, variable):
    monkeypatch.setenv("LLM_MODEL", model)
    with pytest.raises(ConfigError, match=variable):
        load_settings()
    monkeypatch.setenv(variable, "chave-de-teste")
    assert load_settings().llm_model == model


def test_secrets_are_hidden_in_repr(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai:any-model")
    monkeypatch.setenv("OPENAI_API_KEY", "chave-de-teste")
    assert "chave-de-teste" not in repr(load_settings())


@pytest.mark.parametrize("limit", [None, "0", "-1", "dez"])
def test_monthly_limit_is_required_and_positive(monkeypatch, limit):
    monkeypatch.setenv("LLM_MODEL", "openai:any-model")
    monkeypatch.setenv("OPENAI_API_KEY", "chave-de-teste")
    monkeypatch.delenv("MONTHLY_AI_LIMIT_USD")
    if limit:
        monkeypatch.setenv("MONTHLY_AI_LIMIT_USD", limit)
    with pytest.raises(ConfigError, match="MONTHLY_AI_LIMIT_USD"):
        load_settings()


def test_embedding_provider_requires_its_key(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai:any-model")
    monkeypatch.setenv("OPENAI_API_KEY", "chave-de-teste")
    monkeypatch.setenv("EMBEDDING_MODEL", "voyage:voyage-4")
    with pytest.raises(ConfigError, match="VOYAGE_API_KEY"):
        load_settings()


@pytest.mark.parametrize("variable", ["APP_PASSWORD_HASH", "SESSION_SECRET"])
def test_login_variables_are_required(monkeypatch, variable):
    monkeypatch.setenv("LLM_MODEL", "openai:any-model")
    monkeypatch.setenv("OPENAI_API_KEY", "chave-de-teste")
    monkeypatch.delenv(variable)
    with pytest.raises(ConfigError, match=variable):
        load_settings()
    monkeypatch.setenv("APP_ROLE", "worker")
    load_settings()


def test_demo_does_not_need_a_password(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai:any-model")
    monkeypatch.setenv("OPENAI_API_KEY", "chave-de-teste")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.delenv("APP_PASSWORD_HASH")
    assert load_settings().demo_mode


def test_short_session_secret_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai:any-model")
    monkeypatch.setenv("OPENAI_API_KEY", "chave-de-teste")
    monkeypatch.setenv("SESSION_SECRET", "curto")
    with pytest.raises(ConfigError, match="SESSION_SECRET") as error:
        load_settings()
    assert "curto" not in str(error.value)
