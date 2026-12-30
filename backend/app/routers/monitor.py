from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import ActiveAlert, DeviceLocation, PointsLedger, RawSighting, RefreshToken, User, UserDevice
from app.security import ApiError, hash_password
from app.services.worker import purge_old_raw_sightings, run_processing_cycle

router = APIRouter(prefix="/api/v1/monitor", tags=["Monitor & Cobertura"])


def verify_monitor_key(x_monitor_key: str | None = Header(default=None)) -> None:
    """En desarrollo local MONITOR_API_KEY está vacío (libre). En producción exige header X-Monitor-Key."""
    expected = get_settings().monitor_api_key.strip()
    if expected and x_monitor_key != expected:
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            "ERROR_MONITOR_UNAUTHORIZED",
            "Se requiere X-Monitor-Key válida para acceder al Monitor.",
        )


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@router.get("/metrics", dependencies=[Depends(verify_monitor_key)])
def get_monitor_metrics(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)

    total_usuarios = int(db.scalar(select(func.count(User.id))) or 0)
    antenas_activas = int(db.scalar(select(func.count(User.id)).where(User.antenna_active.is_(True))) or 0)
    mfa_usuarios = int(db.scalar(select(func.count(User.id)).where(User.mfa_enabled.is_(True))) or 0)

    dispositivos_registrados = int(db.scalar(select(func.count(UserDevice.id))) or 0)
    dispositivos_verificados = int(
        db.scalar(select(func.count(UserDevice.id)).where(UserDevice.is_verified.is_(True))) or 0
    )

    alertas_activas = int(
        db.scalar(
            select(func.count(ActiveAlert.id)).where(
                ActiveAlert.is_active.is_(True),
                ActiveAlert.expires_at > now,
            )
        )
        or 0
    )

    puntos_circulacion = int(db.scalar(select(func.coalesce(func.sum(PointsLedger.delta), 0))) or 0)
    transacciones_puntos = int(db.scalar(select(func.count(PointsLedger.id))) or 0)

    raw_total = int(db.scalar(select(func.count(RawSighting.id))) or 0)
    raw_pendientes = int(
        db.scalar(select(func.count(RawSighting.id)).where(RawSighting.processed.is_(False))) or 0
    )
    raw_procesadas = raw_total - raw_pendientes
    raw_macs_unicas = int(db.scalar(select(func.count(func.distinct(RawSighting.mac_hash)))) or 0)
    antenas_con_envios = int(db.scalar(select(func.count(func.distinct(RawSighting.reporter_user_id)))) or 0)

    depuradas_total = int(db.scalar(select(func.count(DeviceLocation.id))) or 0)
    depuradas_macs_unicas = int(db.scalar(select(func.count(func.distinct(DeviceLocation.mac_hash)))) or 0)

    # Serie temporal de las últimas 12 horas (por observed_at para reflejar simulaciones históricas)
    cutoff_12h = now - timedelta(hours=12)
    recent_raw = list(
        db.scalars(
            select(RawSighting.observed_at).where(RawSighting.observed_at >= cutoff_12h)
        )
    )
    buckets: dict[str, int] = {}
    for hours_ago in range(11, -1, -1):
        slot = (now - timedelta(hours=hours_ago)).strftime("%H:00")
        buckets[slot] = 0
    for ts in recent_raw:
        slot = _as_utc(ts).strftime("%H:00")
        if slot in buckets:
            buckets[slot] += 1

    # Serie histórica diaria de los últimos 30 días (agregada en SQL)
    cutoff_30d = now - timedelta(days=30)
    day_expr = func.date(RawSighting.observed_at)
    daily_rows = db.execute(
        select(day_expr.label("dia"), func.count(RawSighting.id).label("cnt"))
        .where(RawSighting.observed_at >= cutoff_30d)
        .group_by(day_expr)
        .order_by(day_expr.asc())
    ).all()
    daily_map = {str(r.dia): int(r.cnt) for r in daily_rows}
    ingestas_por_dia = []
    for days_ago in range(29, -1, -1):
        d_str = (now - timedelta(days=days_ago)).strftime("%Y-%m-%d")
        ingestas_por_dia.append({"dia": d_str[5:], "cantidad": daily_map.get(d_str, 0)})

    # Últimos usuarios registrados (sin exponer email ni credenciales)
    latest_users = list(
        db.scalars(select(User).order_by(User.created_at.desc()).limit(6))
    )

    # Distribución de versiones instaladas entre usuarios activos
    version_rows = db.execute(
        select(User.app_version, func.count(User.id))
        .where(User.antenna_active.is_(True))
        .group_by(User.app_version)
    ).all()
    versiones_app = sorted(
        [
            {"version": (v or "≤ 0.4 / sin dato"), "usuarios": int(c)}
            for v, c in version_rows
        ],
        key=lambda x: (-x["usuarios"], x["version"]),
    )

    # Ranking Top 10 de voluntarios por impacto real (puntos por antena, zonas cubiertas y MACs únicas)
    settings = get_settings()
    step = settings.coverage_grid_degrees
    pts_rows = db.execute(
        select(PointsLedger.user_id, func.coalesce(func.sum(PointsLedger.delta), 0))
        .where(PointsLedger.reason == "CONTRIBUCION_ANTENA")
        .group_by(PointsLedger.user_id)
    ).all()
    pts_antena_map = {uid: int(total) for uid, total in pts_rows}

    mac_rows = db.execute(
        select(RawSighting.reporter_user_id, func.count(func.distinct(RawSighting.mac_hash)))
        .group_by(RawSighting.reporter_user_id)
    ).all()
    macs_map = {uid: int(cnt) for uid, cnt in mac_rows}

    zone_rows = db.execute(
        select(
            RawSighting.reporter_user_id,
            func.round(RawSighting.lat / step),
            func.round(RawSighting.lon / step),
        )
        .group_by(
            RawSighting.reporter_user_id,
            func.round(RawSighting.lat / step),
            func.round(RawSighting.lon / step),
        )
    ).all()
    zonas_map: dict[str, int] = defaultdict(int)
    for uid, _gx, _gy in zone_rows:
        zonas_map[uid] += 1

    all_users = list(db.scalars(select(User)))
    ranking_entries = [
        {
            "nickname": u.nickname,
            "puntos_antena": pts_antena_map.get(u.id, 0),
            "zonas_cubiertas": zonas_map.get(u.id, 0),
            "macs_unicas": macs_map.get(u.id, 0),
            "registros_antena": u.registros_antena,
            "app_version": u.app_version or "≤ 0.4",
            "antena_activa": u.antenna_active,
        }
        for u in all_users
    ]
    ranking_entries.sort(
        key=lambda x: (
            -x["puntos_antena"],
            -x["zonas_cubiertas"],
            -x["macs_unicas"],
            -x["registros_antena"],
            x["nickname"].lower(),
        )
    )
    ranking_top10 = [
        {"posicion": idx + 1, **entry}
        for idx, entry in enumerate(ranking_entries[:10])
    ]

    return {
        "status": "OK",
        "timestamp": now.isoformat(),
        "usuarios": {
            "total": total_usuarios,
            "antenas_activas": antenas_activas,
            "antenas_inactivas": max(0, total_usuarios - antenas_activas),
            "antenas_con_envios": antenas_con_envios,
            "mfa_activos": mfa_usuarios,
        },
        "dispositivos": {
            "registrados": dispositivos_registrados,
            "verificados": dispositivos_verificados,
            "pendientes_verificacion": max(0, dispositivos_registrados - dispositivos_verificados),
        },
        "bases": {
            "cruda_total": raw_total,
            "cruda_pendientes": raw_pendientes,
            "cruda_procesadas": raw_procesadas,
            "cruda_macs_unicas": raw_macs_unicas,
            "depurada_total": depuradas_total,
            "depurada_macs_unicas": depuradas_macs_unicas,
            "alertas_activas": alertas_activas,
        },
        "economia": {
            "puntos_en_circulacion": puntos_circulacion,
            "transacciones": transacciones_puntos,
        },
        "ingestas_por_hora": [
            {"hora": h, "cantidad": c} for h, c in buckets.items()
        ],
        "ingestas_por_dia": ingestas_por_dia,
        "versiones_app": versiones_app,
        "ranking_top10": ranking_top10,
        "actividad_reciente": [
            {
                "nickname": u.nickname,
                "antena_activa": u.antenna_active,
                "mfa": u.mfa_enabled,
                "app_version": u.app_version or "≤ 0.4",
                "registros_antena": u.registros_antena,
                "creado": _as_utc(u.created_at).isoformat(),
            }
            for u in latest_users
        ],
    }


@router.get("/cobertura", dependencies=[Depends(verify_monitor_key)])
def get_monitor_cobertura(db: Session = Depends(get_db)):
    settings = get_settings()
    step = settings.coverage_grid_degrees

    # Agregación directa en SQL para soportar cientos de miles de lecturas con baja memoria
    gx = func.round(RawSighting.lat / step)
    gy = func.round(RawSighting.lon / step)
    agg_rows = db.execute(
        select(
            gx.label("gx"),
            gy.label("gy"),
            func.count(RawSighting.id).label("cnt"),
            func.count(func.distinct(RawSighting.mac_hash)).label("macs"),
            func.count(func.distinct(RawSighting.reporter_user_id)).label("antenas"),
            func.avg(RawSighting.rssi).label("avg_rssi"),
            func.avg(RawSighting.lat).label("avg_lat"),
            func.avg(RawSighting.lon).label("avg_lon"),
        )
        .group_by(gx, gy)
        .limit(1500)
    ).all()

    zonas = []
    for r in agg_rows:
        cnt = int(r.cnt)
        nivel = "alta" if cnt >= 120 else ("media" if cnt >= 30 else "fria")
        zonas.append(
            {
                "lat": round(float(r.avg_lat), 6),
                "lon": round(float(r.avg_lon), 6),
                "reportes": cnt,
                "macs_unicas": int(r.macs),
                "antenas_unicas": int(r.antenas),
                "rssi_promedio": round(float(r.avg_rssi or 0.0), 1),
                "nivel": nivel,
            }
        )

    depuradas_rows = list(
        db.scalars(select(DeviceLocation).order_by(DeviceLocation.observed_at.desc()).limit(300))
    )
    ubicaciones = [
        {
            "mac_hash": loc.mac_hash,
            "mac_label": f"{loc.mac_hash[:6]}…{loc.mac_hash[-4:]}" if len(loc.mac_hash) > 10 else loc.mac_hash,
            "lat": round(loc.lat, 6),
            "lon": round(loc.lon, 6),
            "radio_metros": loc.confidence_radius_m,
            "muestras": loc.sample_count,
            "observed_at": _as_utc(loc.observed_at).isoformat(),
        }
        for loc in depuradas_rows
    ]

    return {
        "status": "OK",
        "grid_degrees": step,
        "zonas": zonas,
        "ubicaciones_depuradas": ubicaciones,
    }


@router.post("/procesar", dependencies=[Depends(verify_monitor_key)])
def trigger_worker_processing(window_minutes: int = 5, db: Session = Depends(get_db)):
    stats = run_processing_cycle(db, window_minutes=window_minutes)
    stats["purgados_ttl"] = purge_old_raw_sightings(db)
    return stats


@router.get("/ruta/{mac_query}", dependencies=[Depends(verify_monitor_key)])
def get_device_route(mac_query: str, db: Session = Depends(get_db)):
    """Devuelve la ruta cronológica (hasta 10 pts FIFO) para un mac_hash completo o prefijo."""
    q = mac_query.strip().lower()
    if len(q) < 4:
        raise ApiError(status.HTTP_400_BAD_REQUEST, "ERROR_QUERY_CORTA", "Ingresa al menos 4 caracteres del mac_hash.")

    target_mac = db.scalar(
        select(DeviceLocation.mac_hash)
        .where(DeviceLocation.mac_hash.like(f"{q}%"))
        .order_by(DeviceLocation.observed_at.desc())
        .limit(1)
    )
    if not target_mac:
        raise ApiError(status.HTTP_404_NOT_FOUND, "ERROR_MAC_NO_ENCONTRADA", "No se encontró ese mac_hash en DB Principal.")

    locs = list(
        db.scalars(
            select(DeviceLocation)
            .where(DeviceLocation.mac_hash == target_mac)
            .order_by(DeviceLocation.observed_at.asc(), DeviceLocation.id.asc())
        )
    )
    return {
        "status": "OK",
        "mac_hash": target_mac,
        "puntos": [
            {
                "lat": round(loc.lat, 6),
                "lon": round(loc.lon, 6),
                "radio_metros": loc.confidence_radius_m,
                "muestras": loc.sample_count,
                "observed_at": _as_utc(loc.observed_at).isoformat(),
            }
            for loc in locs
        ],
    }


class MonitorResetPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/reset-password", dependencies=[Depends(verify_monitor_key)])
def monitor_reset_password(payload: MonitorResetPasswordRequest, db: Session = Depends(get_db)):
    """Restablece la contraseña de un usuario (solo piloto/soporte, exige X-Monitor-Key)."""
    email_norm = payload.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email_norm))
    if user is None:
        raise ApiError(
            status.HTTP_404_NOT_FOUND,
            "ERROR_USUARIO_NO_ENCONTRADO",
            "No existe un usuario con ese correo.",
        )

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False))
        .values(revoked=True)
    )
    db.commit()
    return {
        "status": "OK",
        "nickname": user.nickname,
        "mensaje": f"Contraseña actualizada para {user.nickname} y sesiones previas cerradas.",
    }
