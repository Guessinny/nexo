from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User
from app.schemas import AntennaToggleRequest, AntennaToggleResponse, DeviceSummary, UsuarioResponse
from app.security import get_current_user
from app.services.points import add_points_entry, get_balance

router = APIRouter(prefix="/api/v1/usuario", tags=["Usuario & Antena"])


@router.get("", response_model=UsuarioResponse)
def get_usuario(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    balance = get_balance(db, current_user.id)
    dispositivos = [
        DeviceSummary(
            id=d.id,
            alias=d.alias,
            mac_hash=d.mac_hash,
            is_verified=d.is_verified,
            battery_level=d.battery_level,
            is_official_tag=d.is_official_tag,
        )
        for d in current_user.devices
    ]
    return UsuarioResponse(
        user_id=current_user.id,
        nickname=current_user.nickname,
        antenna_active=current_user.antenna_active,
        mfa_enabled=current_user.mfa_enabled,
        puntos_actuales=balance,
        registros_antena=current_user.registros_antena,
        dispositivos_propios=dispositivos,
    )


@router.patch("/antena", response_model=AntennaToggleResponse)
def toggle_antena(
    payload: AntennaToggleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    current_user.antenna_active = payload.active
    bono = 0

    if payload.active and not current_user.welcome_bonus_claimed:
        bono = settings.welcome_bonus_points
        current_user.welcome_bonus_claimed = True
        add_points_entry(db, current_user.id, bono, reason="BONO_BIENVENIDA_ANTENA")

    db.commit()
    return AntennaToggleResponse(
        antenna_active=current_user.antenna_active,
        bono_bienvenida_otorgado=bono,
        puntos_actuales=get_balance(db, current_user.id),
    )
