from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import DeviceLocation, RawSighting
from app.services.geo import GeoSample, haversine_meters, weighted_centroid


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _filter_spatial_outliers(rows: list[RawSighting], max_dist_m: float) -> tuple[list[RawSighting], int]:
    """Descarta lecturas atípicas muy lejanas respecto al centro mediano de la misma ventana."""
    if len(rows) < 3:
        return rows, 0

    lats = sorted(r.lat for r in rows)
    lons = sorted(r.lon for r in rows)
    med_lat = lats[len(lats) // 2]
    med_lon = lons[len(lons) // 2]

    kept = [r for r in rows if haversine_meters(med_lat, med_lon, r.lat, r.lon) <= max_dist_m]
    # Si todas se dispersaron demasiado, conservar únicamente la de RSSI más fuerte
    if not kept:
        best = max(rows, key=lambda r: r.rssi)
        return [best], len(rows) - 1
    return kept, len(rows) - len(kept)


def run_processing_cycle(db: Session, window_minutes: int = 5) -> dict:
    """Worker optimizado:
    - Agrupa lecturas pendientes por (mac_hash, ventana)
    - Filtra ruido GPS/RSSI y outliers espaciales por ventana
    - Mantiene caché en memoria del último punto y cola FIFO por mac_hash (evita N+1 queries)
    - Inserta y marca procesados por lotes
    """
    settings = get_settings()
    pending_rows = list(
        db.scalars(
            select(RawSighting)
            .where(RawSighting.processed.is_(False))
            .order_by(RawSighting.mac_hash.asc(), RawSighting.observed_at.asc())
        )
    )

    if not pending_rows:
        return {
            "status": "OK",
            "leidos": 0,
            "ventanas": 0,
            "insertados": 0,
            "omitidos_duplicado": 0,
            "eliminados_fifo": 0,
            "descartados_ruido": 0,
            "outliers_descartados": 0,
            "macs_afectadas": 0,
        }

    window_seconds = max(60, window_minutes * 60)
    groups: dict[tuple[str, int], list[RawSighting]] = defaultdict(list)
    descartados_ruido = 0
    processed_ids: list[int] = []

    for row in pending_rows:
        processed_ids.append(row.id)
        if (
            row.precision_gps > settings.max_gps_precision_meters
            or (row.lat == 0.0 and row.lon == 0.0)
            or row.rssi < -120
            or row.rssi > 0
        ):
            descartados_ruido += 1
            continue

        epoch = int(_as_utc(row.observed_at).timestamp())
        bucket = epoch // window_seconds
        groups[(row.mac_hash, bucket)].append(row)

    # Precargar en memoria el historial existente de los mac_hash afectados (1 sola consulta!)
    target_macs = sorted({mac for mac, _ in groups.keys()})
    history_by_mac: dict[str, list[tuple[int | None, float, float, datetime]]] = defaultdict(list)

    if target_macs:
        chunk_size = 500
        for i in range(0, len(target_macs), chunk_size):
            chunk = target_macs[i : i + chunk_size]
            existing_rows = db.execute(
                select(
                    DeviceLocation.id,
                    DeviceLocation.mac_hash,
                    DeviceLocation.lat,
                    DeviceLocation.lon,
                    DeviceLocation.observed_at,
                )
                .where(DeviceLocation.mac_hash.in_(chunk))
                .order_by(DeviceLocation.mac_hash.asc(), DeviceLocation.observed_at.asc(), DeviceLocation.id.asc())
            ).all()
            for loc_id, mac_h, lat, lon, obs in existing_rows:
                history_by_mac[mac_h].append((loc_id, lat, lon, _as_utc(obs)))

    new_locations: list[dict] = []
    ids_to_delete: list[int] = []
    insertados = 0
    omitidos_duplicado = 0
    eliminados_fifo = 0
    outliers_descartados = 0
    macs_afectadas: set[str] = set()
    max_fifo = settings.max_fifo_locations_per_mac

    for (mac_hash, _bucket), rows in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        clean_rows, out_cnt = _filter_spatial_outliers(rows, settings.max_window_outlier_distance_meters)
        outliers_descartados += out_cnt

        samples = [
            GeoSample(lat=r.lat, lon=r.lon, rssi=r.rssi, precision_gps=r.precision_gps)
            for r in clean_rows
        ]
        lat_c, lon_c, radius_m = weighted_centroid(
            samples,
            tx_power_1m=settings.rssi_tx_power_1m,
            path_loss_n=settings.rssi_path_loss_exponent,
        )
        observed_at = max(_as_utc(r.observed_at) for r in clean_rows)

        hist = history_by_mac[mac_hash]
        if hist:
            _prev_id, prev_lat, prev_lon, _prev_obs = hist[-1]
            if haversine_meters(prev_lat, prev_lon, lat_c, lon_c) < settings.min_spatial_uniqueness_meters:
                omitidos_duplicado += 1
                continue

        new_locations.append(
            {
                "mac_hash": mac_hash,
                "lat": lat_c,
                "lon": lon_c,
                "confidence_radius_m": radius_m,
                "sample_count": len(samples),
                "observed_at": observed_at,
            }
        )
        hist.append((None, lat_c, lon_c, observed_at))
        insertados += 1
        macs_afectadas.add(mac_hash)

    # Recorte FIFO en memoria: solo conservamos las últimas max_fifo ubicaciones por MAC.
    # Las filas antiguas con id != None se borran en lote; las nuevas sobrantes ni siquiera se insertan.
    final_inserts: list[dict] = []
    # Reorganizar inserciones finales agrupando por mac_hash para recorte exacto
    new_by_mac: dict[str, list[dict]] = defaultdict(list)
    for item in new_locations:
        new_by_mac[item["mac_hash"]].append(item)

    for mac_hash, items in new_by_mac.items():
        hist = history_by_mac[mac_hash]
        if len(hist) <= max_fifo:
            final_inserts.extend(items)
            continue

        drop_count = len(hist) - max_fifo
        eliminados_fifo += drop_count
        keep_new_needed = min(len(items), max_fifo)
        # Borrar ids antiguos que ya estaban en BD
        existing_in_hist = [h[0] for h in hist if h[0] is not None]
        keep_existing = max_fifo - keep_new_needed
        if keep_existing == 0:
            ids_to_delete.extend(existing_in_hist)
        elif len(existing_in_hist) > keep_existing:
            ids_to_delete.extend(existing_in_hist[:-keep_existing])
        final_inserts.extend(items[-keep_new_needed:])

    if final_inserts:
        db.bulk_insert_mappings(DeviceLocation, final_inserts)
    if ids_to_delete:
        for i in range(0, len(ids_to_delete), 500):
            db.execute(delete(DeviceLocation).where(DeviceLocation.id.in_(ids_to_delete[i : i + 500])))

    # Marcar raw_sightings como procesados en lotes (SQLite tiene límite de parámetros por query)
    for i in range(0, len(processed_ids), 500):
        db.execute(
            update(RawSighting)
            .where(RawSighting.id.in_(processed_ids[i : i + 500]))
            .values(processed=True)
        )

    db.commit()
    return {
        "status": "OK",
        "leidos": len(pending_rows),
        "ventanas": len(groups),
        "insertados": insertados,
        "omitidos_duplicado": omitidos_duplicado,
        "eliminados_fifo": eliminados_fifo,
        "descartados_ruido": descartados_ruido,
        "outliers_descartados": outliers_descartados,
        "macs_afectadas": len(macs_afectadas),
    }


def purge_old_raw_sightings(db: Session, retention_days: int | None = None) -> int:
    """Elimina registros crudos más antiguos que retention_days (TTL 30 días).
    En PostgreSQL particionado se usa drop_old_raw_partitions() de init_postgis.sql.
    """
    days = retention_days if retention_days is not None else get_settings().raw_retention_days
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    result = db.execute(delete(RawSighting).where(RawSighting.observed_at < cutoff))
    db.commit()
    return int(result.rowcount or 0)
