import hashlib
import secrets
import string
from datetime import datetime, timedelta, timezone

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User

_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user_id: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_access_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def get_totp_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name="Nexo")


def verify_totp_code(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code.strip(), valid_window=1)


def generate_challenge_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"NEXO-{suffix}"


class ApiError(HTTPException):
    """Error HTTP estandarizado según contrato de API Nexo."""

    def __init__(self, status_code: int, codigo: str, mensaje: str):
        super().__init__(
            status_code=status_code,
            detail={"status": "ERROR", "codigo": codigo, "mensaje": mensaje},
        )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "ERROR_TOKEN_REQUERIDO",
            "Se requiere un token JWT en el header Authorization: Bearer <token>.",
        )

    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "ERROR_TOKEN_EXPIRADO", "Token JWT expirado.") from exc
    except jwt.PyJWTError as exc:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "ERROR_TOKEN_INVALIDO", "Token JWT inválido.") from exc

    if payload.get("type") != "access":
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "ERROR_TOKEN_INVALIDO", "Tipo de token inválido.")

    user_id = payload.get("sub")
    user = db.get(User, user_id)
    if user is None:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "ERROR_USUARIO_NO_ENCONTRADO", "Usuario no encontrado.")
    return user
