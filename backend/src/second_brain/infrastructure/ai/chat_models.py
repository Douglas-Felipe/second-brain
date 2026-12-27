import json
from functools import lru_cache, partial

import google.auth
from google.auth.credentials import Credentials
from google.auth.transport.requests import Request
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from second_brain.shared.config import Settings

MAX_OUTPUT_TOKENS = 8192
# Espera máxima sem receber nada. Com uma nova tentativa, cabe nos 120 s do Lambda.
TIMEOUT_SECONDS = 30
MAX_RETRIES = 1
GOOGLE_SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]


@lru_cache
def _load_google_credentials(config: str | None) -> Credentials:
    if config is None:
        credentials, _ = google.auth.default(scopes=GOOGLE_SCOPES)
    else:
        credentials, _ = google.auth.load_credentials_from_dict(  # type: ignore[no-untyped-call]
            json.loads(config), scopes=GOOGLE_SCOPES
        )
    return credentials


def _google_credentials(settings: Settings) -> Credentials:
    secret = settings.google_credentials_json
    return _load_google_credentials(secret.get_secret_value() if secret else None)


def google_token(settings: Settings) -> str:
    credentials = _google_credentials(settings)
    if not credentials.valid:
        credentials.refresh(Request())  # type: ignore[no-untyped-call]
    return str(credentials.token)


def build_chat_model(spec: str, settings: Settings) -> BaseChatModel:
    provider, _, name = spec.partition(":")
    if provider == "vertex_meta":
        return _vertex_meta_model(name, settings)
    model: BaseChatModel = init_chat_model(
        spec, max_tokens=MAX_OUTPUT_TOKENS, timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES
    )
    return model


def _vertex_meta_model(name: str, settings: Settings) -> BaseChatModel:
    """O Vertex só oferece os modelos Muse pela Responses API, sem guardar estado."""
    return ChatOpenAI(
        model=name,
        base_url=(
            f"https://aiplatform.googleapis.com/v1/projects/{settings.google_cloud_project}"
            "/locations/global/publishers/meta/v1"
        ),
        api_key=partial(google_token, settings),
        use_responses_api=True,
        output_version="responses/v1",
        store=False,
        include=["reasoning.encrypted_content"],
        reasoning={"effort": settings.llm_effort},
        max_completion_tokens=MAX_OUTPUT_TOKENS,
        stream_usage=True,
        timeout=TIMEOUT_SECONDS,
        max_retries=MAX_RETRIES,
    )
