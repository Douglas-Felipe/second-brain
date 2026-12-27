from decimal import Decimal
from functools import lru_cache
from typing import Any, Literal, Self
from zoneinfo import ZoneInfo

from pydantic import (
    DirectoryPath,
    Field,
    SecretStr,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError
from pydantic_settings import BaseSettings, SettingsConfigDict

# Variável que cada provedor exige.
LLM_PROVIDERS = {
    "vertex_meta": "google_cloud_project",
    "anthropic": "anthropic_api_key",
    "openai": "openai_api_key",
    "google_genai": "google_api_key",
}
EMBEDDING_PROVIDERS = {"deepinfra": "deepinfra_api_key", "voyage": "voyage_api_key"}


class ConfigError(Exception):
    """Configuração inválida. A mensagem nunca contém valores."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, hide_input_in_errors=True)

    app_role: Literal["api", "worker"] = "api"
    database_url: SecretStr
    queue_url: str | None = None
    backup_destination: str | None = None
    static_dir: DirectoryPath | None = None
    app_timezone: ZoneInfo = ZoneInfo("America/Sao_Paulo")
    llm_model: str
    llm_effort: Literal["minimal", "low", "medium", "high", "xhigh", "max"] = "minimal"
    google_cloud_project: str | None = None
    google_credentials_json: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    google_api_key: SecretStr | None = None
    embedding_model: str = "deepinfra:Qwen/Qwen3-Embedding-8B"
    deepinfra_api_key: SecretStr | None = None
    voyage_api_key: SecretStr | None = None
    monthly_ai_limit_usd: Decimal = Field(gt=0)
    app_password_hash: SecretStr | None = None
    session_secret: SecretStr | None = Field(default=None, min_length=32)
    demo_mode: bool = False
    demo_daily_per_visitor: int = Field(default=5, ge=0)
    demo_daily_total: int = Field(default=100, ge=0)

    @field_validator("llm_model", "embedding_model")
    @classmethod
    def _known_provider(cls, value: str, info: ValidationInfo) -> str:
        known = LLM_PROVIDERS if info.field_name == "llm_model" else EMBEDDING_PROVIDERS
        provider, _, name = value.partition(":")
        if provider not in known or not name:
            raise PydanticCustomError("model", "use o formato provedor:modelo")
        return value

    @model_validator(mode="after")
    def _required_variables_are_set(self) -> Self:
        variables = [
            LLM_PROVIDERS[self.llm_model.partition(":")[0]],
            EMBEDDING_PROVIDERS[self.embedding_model.partition(":")[0]],
        ]
        if self.app_role == "api":
            variables.append("session_secret")
            if not self.demo_mode:
                variables.append("app_password_hash")
        for required in variables:
            if getattr(self, required) is None:
                raise PydanticCustomError(
                    "missing_variable", "{variable} é obrigatória", {"variable": required.upper()}
                )
        return self

    @property
    def session_key(self) -> str:
        """Trocar a senha ou o segredo encerra as sessões abertas."""
        return ":".join(
            secret.get_secret_value() if secret else ""
            for secret in (self.session_secret, self.app_password_hash)
        )


def load_settings(**overrides: Any) -> Settings:
    try:
        return Settings(**overrides)
    except ValidationError as error:
        problems = [
            ": ".join([*(str(part).upper() for part in item["loc"]), item["msg"]])
            for item in error.errors(include_input=False, include_context=False)
        ]
    raise ConfigError("Configuração inválida. " + "; ".join(problems)) from None


@lru_cache
def get_settings() -> Settings:
    return load_settings()
