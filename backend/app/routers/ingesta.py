from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import RawSighting, User
from app.schemas import IngestaRequest, IngestaResponse
from app.security import ApiError, get_current_user
from app.services.points import add_points_entry

router = APIRouter(prefix="/api/v1/ingesta", tags=["Ingesta (Antena Móvil)"])


@router.post("", response_model=IngestaResponse)
def ingest_sightings(
    payload: IngestaRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.antenna_active:
        raise ApiError(
            status.HTTP_403_FORBIDDEN,
            "ERROR_ANTENA_INACTIVA",
            "Activa tu Antena Móvil antes de enviar lecturas.",
        )

    if payload.app_version and payload.app_version.strip():
        current_user.app_version = payload.app_version.strip()[:32]

    settings = get_settings()
    aceptados = 0
    descartados = 0
    rows: list[RawSighting] = []

    for item in payload.dispositivos:
        # Filtro básico de calidad/antifraude en borde de ingesta.
        if item.precision_gps > settings.max_gps_precision_meters or (item.lat == 0.0 and item.lon == 0.0):
            descartados += 1
            continue

        observed_at = datetime.fromtimestamp(item.timestamp, tz=timezone.utc)
        rows.append(
            RawSighting(
                reporter_user_id=current_user.id,
                mac_hash=item.mac_hash.strip().lower(),
                rssi=item.rssi,
                lat=item.lat,
                lon=item.lon,
                precision_gps=item.precision_gps,
                observed_at=observed_at,
                processed=False,
            )
        )
        aceptados += 1

    if rows:
        db.add_all(rows)
        current_user.registros_antena += aceptados

    raw_points = (payload.session_minutes / 30.0) + (aceptados * settings.points_per_new_record)
    puntos_ganados = int(round(raw_points))
    if puntos_ganados > 0:
        add_points_entry(db, current_user.id, puntos_ganados, reason="CONTRIBUCION_ANTENA")

    db.commit()
    return IngestaResponse(
        aceptados=aceptados,
        descartados=descartados,
        puntos_ganados=puntos_ganados,
        mensaje="Datos procesados y puntos acreditados.",
    )
