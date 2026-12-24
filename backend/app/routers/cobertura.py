from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import RawSighting
from app.services.geo import haversine_meters

router = APIRouter(prefix="/api/v1/cobertura", tags=["Cobertura de Red"])


@router.get("/probabilidad")
def get_coverage_probability(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
    radio_metros: float = Query(1000.0, ge=100.0, le=5000.0),
    db: Session = Depends(get_db),
):
    """Estima la probabilidad de hallazgo en una zona según densidad de antenas y reportes."""
    settings = get_settings()
    delta_deg = (radio_metros / 111_000.0) * 1.25
    candidates = list(
        db.scalars(
            select(RawSighting).where(
                RawSighting.lat.between(lat - delta_deg, lat + delta_deg),
                RawSighting.lon.between(lon - delta_deg, lon + delta_deg),
            ).limit(5000)
        )
    )

    antenas: set[str] = set()
    macs: set[str] = set()
    reportes = 0
    for row in candidates:
        if haversine_meters(lat, lon, row.lat, row.lon) <= radio_metros:
            reportes += 1
            antenas.add(row.reporter_user_id)
            macs.add(row.mac_hash)

    # Heurística simple de MVP (se calibrará con datos reales del piloto)
    score = min(98, int(round((reportes * 2.5) + (len(antenas) * 12))))
    if score >= 70:
        clasificacion = "alta"
    elif score >= 35:
        clasificacion = "media"
    else:
        clasificacion = "zona_fria"

    return {
        "status": "OK",
        "lat": lat,
        "lon": lon,
        "radio_metros": radio_metros,
        "reportes_cercanos": reportes,
        "antenas_activas_zona": len(antenas),
        "dispositivos_detectados": len(macs),
        "probabilidad_hallazgo_pct": score,
        "clasificacion": clasificacion,
        "multiplicador_incentivo": 2 if clasificacion == "zona_fria" else 1,
        "grid_degrees": settings.coverage_grid_degrees,
    }
