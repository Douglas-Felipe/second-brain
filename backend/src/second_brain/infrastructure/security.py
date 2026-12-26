import base64
import hashlib
import hmac

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()


def encode_password(password: str) -> str:
    """Hash em base64, porque o `$` do formato original é expandido em arquivos .env."""
    return base64.b64encode(_hasher.hash(password).encode()).decode()


def matches_password(password: str, encoded_hash: str) -> bool:
    try:
        return _hasher.verify(base64.b64decode(encoded_hash).decode(), password)
    except (VerificationError, InvalidHashError, ValueError):
        return False


def pseudonym(value: str, key: str) -> str:
    return hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()
