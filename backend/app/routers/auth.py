import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import RefreshToken, User
from app.schemas import (
    GenericOkResponse,
    LoginRequest,
    MfaSetupResponse,
    MfaVerifyRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
)
from app.security import (
    ApiError,
    create_access_token,
    generate_refresh_token,
    generate_totp_secret,
    get_current_user,
    get_totp_uri,
    hash_password,
    hash_token,
    verify_password,
    verify_totp_code,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Auth & Seguridad"])


def _issue_tokens(db: Session, user_id: str) -> TokenResponse:
    settings = get_settings()
    access = create_access_token(user_id)
    raw_refresh = generate_refresh_token()
    db.add(
        RefreshToken(
            id=str(uuid.uuid4()),
            user_id=user_id,
            token_hash=hash_token(raw_refresh),
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.jwt_refresh_expire_days),
        )
    )
    db.commit()
    return TokenResponse(access_token=access, refresh_token=raw_refresh, user_id=user_id)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    nickname = payload.nickname.strip()

    if db.scalar(select(User).where(User.email == email)) is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "ERROR_EMAIL_EN_USO", "El correo ya está registrado.")
    if db.scalar(select(User).where(User.nickname == nickname)) is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "ERROR_NICKNAME_EN_USO", "El nickname ya está en uso.")

    user = User(
        id=str(uuid.uuid4()),
        email=email,
        nickname=nickname,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()
    return _issue_tokens(db, user.id)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    now = datetime.now(timezone.utc)
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))

    if user is None:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "ERROR_CREDENCIALES", "Correo o contraseña incorrectos.")

    locked_until = _as_utc(user.locked_until)
    if locked_until is not None and locked_until > now:
        raise ApiError(
            status.HTTP_423_LOCKED,
            "ERROR_CUENTA_BLOQUEADA",
            f"Cuenta bloqueada temporalmente. Intenta de nuevo en unos minutos.",
        )

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.max_failed_login_attempts:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
            user.failed_login_attempts = 0
            db.commit()
            raise ApiError(
                status.HTTP_423_LOCKED,
                "ERROR_CUENTA_BLOQUEADA",
                f"Demasiados intentos fallidos. Cuenta bloqueada por {settings.lockout_minutes} minutos.",
            )
        db.commit()
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "ERROR_CREDENCIALES", "Correo o contraseña incorrectos.")

    if user.mfa_enabled:
        if not payload.mfa_code or not user.mfa_secret or not verify_totp_code(user.mfa_secret, payload.mfa_code):
            raise ApiError(status.HTTP_401_UNAUTHORIZED, "ERROR_MFA_INVALIDO", "Código MFA requerido o inválido.")

    user.failed_login_attempts = 0
    user.locked_until = None
    return _issue_tokens(db, user.id)


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    token_row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(payload.refresh_token))
    )
    if token_row is None or token_row.revoked or _as_utc(token_row.expires_at) <= now:
        raise ApiError(status.HTTP_401_UNAUTHORIZED, "ERROR_REFRESH_INVALIDO", "Refresh token inválido o expirado.")

    token_row.revoked = True
    return _issue_tokens(db, token_row.user_id)


@router.post("/mfa/setup", response_model=MfaSetupResponse)
def mfa_setup(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    secret = generate_totp_secret()
    current_user.mfa_secret = secret
    current_user.mfa_enabled = False
    db.commit()
    return MfaSetupResponse(secret=secret, otpauth_uri=get_totp_uri(secret, current_user.email))


@router.post("/mfa/verify", response_model=GenericOkResponse)
def mfa_verify(
    payload: MfaVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.mfa_secret or not verify_totp_code(current_user.mfa_secret, payload.code):
        raise ApiError(status.HTTP_400_BAD_REQUEST, "ERROR_MFA_INVALIDO", "El código MFA no coincide.")

    current_user.mfa_enabled = True
    db.commit()
    return GenericOkResponse(mensaje="Autenticación multi-factor activada.")
