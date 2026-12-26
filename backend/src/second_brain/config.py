from functools import lru_cache
from typing import Literal, Self
from zoneinfo import ZoneInfo

from pydantic import SecretStr, ValidationError, field_validator, model_validator
from pydantic_core import PydanticCustomError
from pydantic_settings import BaseSettings, SettingsConfigDict

# Variável que cada provedor de LLM exige.
PROVIDER_VARIABLES = {
    "vertex_meta": "google_cloud_project",
    "anthropic": "anthropic_api_key",
    "openai": "openai_api_key",
    "google_genai": "google_api_key",
}


class ConfigError(Exception):
    """Configuração inválida. A mensagem nunca contém valores."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, hide_input_in_errors=True)

    database_url: SecretStr
    app_timezone: ZoneInfo = ZoneInfo("America/Sao_Paulo")
    llm_model: str
    llm_effort: Literal["minimal", "low", "medium", "high", "xhigh", "max"] = "low"
    google_cloud_project: str | None = None
    google_credentials_json: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    google_api_key: SecretStr | None = None

    @field_validator("llm_model")
    @classmethod
    def _known_provider(cls, value: str) -> str:
        provider, _, name = value.partition(":")
        if provider not in PROVIDER_VARIABLES or not name:
            raise PydanticCustomError("llm_model", "use o formato provedor:modelo")
        return value

    @model_validator(mode="after")
    def _provider_is_configured(self) -> Self:
        required = PROVIDER_VARIABLES[self.llm_model.partition(":")[0]]
        if getattr(self, required) is None:
            raise PydanticCustomError(
                "missing_variable", "{variable} é obrigatória", {"variable": required.upper()}
            )
        return self


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as error:
        problems = [
            ": ".join([*(str(part).upper() for part in item["loc"]), item["msg"]])
            for item in error.errors(include_input=False, include_context=False)
        ]
    raise ConfigError("Configuração inválida. " + "; ".join(problems)) from None


@lru_cache
def get_settings() -> Settings:
    return load_settings()
