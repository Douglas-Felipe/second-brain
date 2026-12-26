import base64
import hashlib
import hmac
import json
import os
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from second_brain.config import Settings
from second_brain.models import LoginAttempt

MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)
SESSION_SECONDS = 30 * 24 * 3600

_hasher = PasswordHasher()


def encode_password(password: str) -> str:
    """Hash em base64, porque o `$` do formato original é expandido em arquivos .env."""
    return base64.b64encode(_hasher.hash(password).encode()).decode()


def _matches(password: str, encoded_hash: str) -> bool:
    try:
        return _hasher.verify(base64.b64decode(encoded_hash).decode(), password)
    except (VerificationError, InvalidHashError, ValueError):
        return False


def session_key(settings: Settings) -> str:
    """Trocar a senha ou o segredo encerra as sessões abertas."""
    password_hash = settings.app_password_hash
    return ":".join(
        secret.get_secret_value() if secret else ""
        for secret in (settings.session_secret, password_hash)
    )


def client_ip(request: Request) -> str:
    """Nunca usa X-Forwarded-For, que o visitante pode forjar."""
    if "AWS_LAMBDA_FUNCTION_NAME" not in os.environ:
        return request.client.host if request.client else "unknown"
    try:
        # O Lambda Web Adapter repassa aqui o contexto montado pela AWS.
        context = json.loads(request.headers["x-amzn-request-context"])
        return str(context["http"]["sourceIp"])
    except (KeyError, TypeError, ValueError):
        return "unknown"


def pseudonym(value: str, settings: Settings) -> str:
    key = session_key(settings).encode()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def log_in(request: Request, session: Session, password: str, settings: Settings) -> None:
    if settings.demo_mode:
        raise HTTPException(403, "A demonstração é somente leitura.")
    ip_hash = pseudonym(client_ip(request), settings)
    from_ip = LoginAttempt.ip_hash == ip_hash
    recent = select(func.count()).where(from_ip, LoginAttempt.created_at > func.now() - WINDOW)
    if (session.scalar(recent) or 0) >= MAX_FAILURES:
        raise HTTPException(429, "Muitas tentativas. Espere 15 minutos e tente de novo.")
    # Registra antes de conferir, para que tentativas simultâneas também contem.
    session.add(LoginAttempt(ip_hash=ip_hash))
    session.commit()
    password_hash = settings.app_password_hash
    if password_hash is None or not _matches(password, password_hash.get_secret_value()):
        raise HTTPException(401, "Senha incorreta.")
    session.execute(delete(LoginAttempt).where(from_ip))
    session.commit()
    request.session["authenticated"] = True


def require_access(request: Request) -> None:
    """Protege todas as rotas do diário."""
    settings: Settings = request.app.state.settings
    if settings.demo_mode:
        if request.method != "GET" and request.url.path != "/api/ask":
            raise HTTPException(403, "A demonstração é somente leitura.")
    elif not request.session.get("authenticated"):
        raise HTTPException(401, "Entre para continuar.")
