import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User, UserDevice
from app.schemas import (
    ChallengeResponse,
    CreateDeviceRequest,
    DeviceSummary,
    GenericOkResponse,
    VerifyChallengeRequest,
)
from app.security import ApiError, generate_challenge_code, get_current_user

router = APIRouter(prefix="/api/v1/dispositivos", tags=["Dispositivos & Validación"])


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _get_owned_device(db: Session, user_id: str, device_id: str) -> UserDevice:
    device = db.scalar(
        select(UserDevice).where(UserDevice.id == device_id, UserDevice.user_id == user_id)
    )
    if device is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "ERROR_DISPOSITIVO_NO_ENCONTRADO", "Dispositivo no encontrado.")
    return device


@router.post("", response_model=DeviceSummary, status_code=status.HTTP_201_CREATED)
def create_device(
    payload: CreateDeviceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mac_hash = payload.mac_hash.strip().lower()
    exists = db.scalar(
        select(UserDevice).where(UserDevice.user_id == current_user.id, UserDevice.mac_hash == mac_hash)
    )
    if exists is not None:
        raise ApiError(status.HTTP_409_CONFLICT, "ERROR_DISPOSITIVO_DUPLICADO", "Ya registraste ese dispositivo.")

    device = UserDevice(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        alias=payload.alias.strip(),
        mac_hash=mac_hash,
        battery_level=payload.battery_level,
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    return DeviceSummary(
        id=device.id,
        alias=device.alias,
        mac_hash=device.mac_hash,
        is_verified=device.is_verified,
        battery_level=device.battery_level,
        is_official_tag=device.is_official_tag,
    )


@router.delete("/{device_id}", response_model=GenericOkResponse)
def delete_device(
    device_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = _get_owned_device(db, current_user.id, device_id)
    db.delete(device)
    db.commit()
    return GenericOkResponse(mensaje="Dispositivo eliminado.")


@router.post("/{device_id}/challenge", response_model=ChallengeResponse)
def start_challenge(
    device_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    device = _get_owned_device(db, current_user.id, device_id)
    code = generate_challenge_code()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.challenge_code_expire_minutes)
    device.challenge_code = code
    device.challenge_expires_at = expires_at
    db.commit()
    return ChallengeResponse(device_id=device.id, challenge_code=code, expires_at=expires_at)


@router.post("/{device_id}/verify", response_model=GenericOkResponse)
def verify_challenge(
    device_id: str,
    payload: VerifyChallengeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = _get_owned_device(db, current_user.id, device_id)
    now = datetime.now(timezone.utc)

    if not device.challenge_code or device.challenge_expires_at is None:
        raise ApiError(
            status.HTTP_400_BAD_REQUEST,
            "ERROR_DESAFIO_NO_INICIADO",
            "Primero genera un código de verificación.",
        )

    if _as_utc(device.challenge_expires_at) <= now:
        raise ApiError(
            status.HTTP_400_BAD_REQUEST,
            "ERROR_DESAFIO_EXPIRADO",
            "El código temporal expiró. Genera uno nuevo.",
        )

    if payload.observed_device_name.strip().upper() != device.challenge_code.upper():
        raise ApiError(
            status.HTTP_400_BAD_REQUEST,
            "ERROR_DESAFIO_INVALIDO",
            "El nombre Bluetooth detectado no coincide con el código temporal.",
        )

    device.is_verified = True
    device.challenge_code = None
    device.challenge_expires_at = None
    db.commit()
    return GenericOkResponse(mensaje="Propiedad del dispositivo verificada correctamente.")
