import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import ActiveAlert, DeviceLocation, User, UserDevice
from app.schemas import AreaConfianza, BusquedaRequest, BusquedaResponse, RutaPoint
from app.security import ApiError, get_current_user
from app.services.points import add_points_entry, get_balance

router = APIRouter(prefix="/api/v1/busqueda", tags=["Búsqueda & Hallazgo"])


@router.post("", response_model=BusquedaResponse)
def buscar_dispositivo(
    payload: BusquedaRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    mac_hash = payload.mac_hash.strip().lower()
    costo = settings.search_cost_points

    owned_device = db.scalar(
        select(UserDevice).where(UserDevice.user_id == current_user.id, UserDevice.mac_hash == mac_hash)
    )
    if owned_device is None:
        raise ApiError(
            status.HTTP_403_FORBIDDEN,
            "ERROR_DISPOSITIVO_NO_REGISTRADO",
            "Solo puedes buscar dispositivos registrados en tu cuenta.",
        )
    if not owned_device.is_verified:
        raise ApiError(
            status.HTTP_403_FORBIDDEN,
            "ERROR_DISPOSITIVO_NO_VERIFICADO",
            "Debes verificar la propiedad de tu dispositivo antes de buscarlo.",
        )

    balance = get_balance(db, current_user.id)
    if balance < costo:
        raise ApiError(
            status.HTTP_402_PAYMENT_REQUIRED,
            "ERROR_SALDO_INSUFICIENTE",
            "No tienes suficientes Puntos para realizar la búsqueda.",
        )

    search_ref = str(uuid.uuid4())
    add_points_entry(db, current_user.id, -costo, reason="BUSQUEDA_DISPOSITIVO", reference_id=search_ref)

    locations = list(
        db.scalars(
            select(DeviceLocation)
            .where(DeviceLocation.mac_hash == mac_hash)
            .order_by(DeviceLocation.observed_at.desc())
            .limit(settings.max_fifo_locations_per_mac)
        )
    )

    if not locations:
        reembolso = settings.search_refund_no_results
        add_points_entry(db, current_user.id, reembolso, reason="REEMBOLSO_SIN_RESULTADOS", reference_id=search_ref)

        db.add(
            ActiveAlert(
                id=str(uuid.uuid4()),
                user_id=current_user.id,
                device_id=owned_device.id,
                mac_hash=mac_hash,
                expires_at=datetime.now(timezone.utc) + timedelta(days=settings.active_alert_days),
                is_active=True,
            )
        )
        db.commit()
        return BusquedaResponse(
            encontrado=False,
            costo_puntos=costo - reembolso,
            reembolso_puntos=reembolso,
            alerta_activa_dias=settings.active_alert_days,
            mensaje="Sin registros recientes. Se reembolsaron 90 Puntos y se activó Alerta Activa por 10 días.",
        )

    # Devolver ruta cronológica (más antiguo -> más reciente)
    ordered = list(reversed(locations))
    latest = ordered[-1]
    ruta = [
        RutaPoint(lat=loc.lat, lon=loc.lon, timestamp=int(loc.observed_at.timestamp()))
        for loc in ordered
    ]

    db.commit()
    return BusquedaResponse(
        encontrado=True,
        costo_puntos=costo,
        area_confianza=AreaConfianza(
            lat_centroide=latest.lat,
            lon_centroide=latest.lon,
            radio_metros=latest.confidence_radius_m,
        ),
        ruta_historica=ruta,
        mensaje="Alta probabilidad dentro del Área de Confianza.",
    )
