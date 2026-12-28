"""Analizador completo para capturas v0.2 de Nexo Antena (con GPS real y agregación 60 s)."""

from __future__ import annotations

import collections
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.services.geo import haversine_meters


def percentile(vals: list[float], pct: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = (len(s) - 1) * pct
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (idx - lo), 1)


def main() -> None:
    csv_path = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else Path(__file__).parent / "field_data_weekend" / "nexo_field_weekend.csv"
    )

    rows = []
    bad_rows = 0
    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            try:
                ts = int(r["timestamp_ms"])
                mac = r["mac_hash"].strip().lower()
                is_rand = r["is_random_mac"].strip().lower() == "true"
                rssi = int(r["median_rssi"])
                samples = int(r["samples"])
                lat = float(r["lat"]) if r["lat"].strip() else None
                lon = float(r["lon"]) if r["lon"].strip() else None
                prec = float(r["precision_gps"]) if r["precision_gps"].strip() else None
                bat = int(r["battery"]) if r.get("battery", "").strip() else None
                if not mac or not (-120 <= rssi <= 0):
                    bad_rows += 1
                    continue
                rows.append(
                    {
                        "ts": ts,
                        "mac": mac,
                        "is_rand": is_rand,
                        "rssi": rssi,
                        "samples": samples,
                        "lat": lat,
                        "lon": lon,
                        "prec": prec,
                        "bat": bat,
                    }
                )
            except (KeyError, ValueError, TypeError):
                bad_rows += 1

    if not rows:
        raise SystemExit("No se encontraron filas válidas en el CSV.")

    ts_min = min(r["ts"] for r in rows)
    ts_max = max(r["ts"] for r in rows)
    duration_h = (ts_max - ts_min) / 3_600_000.0
    total_raw_packets = sum(r["samples"] for r in rows)
    compression_pct = 100.0 * (1.0 - len(rows) / max(1, total_raw_packets))

    with_gps = [r for r in rows if r["lat"] is not None and r["lon"] is not None]
    gps_good_20 = [r for r in with_gps if r["prec"] is not None and r["prec"] <= 20.0]
    gps_good_15 = [r for r in with_gps if r["prec"] is not None and r["prec"] <= 15.0]
    gps_good_10 = [r for r in with_gps if r["prec"] is not None and r["prec"] <= 10.0]
    prec_vals = [r["prec"] for r in with_gps if r["prec"] is not None]
    rssi_vals = [float(r["rssi"]) for r in rows]

    # Análisis por día local y por hora local
    by_day = collections.Counter()
    by_hour = collections.Counter()
    for r in rows:
        dt = datetime.fromtimestamp(r["ts"] / 1000.0, tz=timezone.utc).astimezone()
        by_day[dt.strftime("%Y-%m-%d")] += 1
        by_hour[dt.strftime("%H")] += 1

    # Análisis por mac_hash: estables vs rotativas, permanencia, desplazamiento ("balizas fijas" vs móviles)
    by_mac: dict[str, list[dict]] = collections.defaultdict(list)
    for r in rows:
        by_mac[r["mac"]].append(r)

    unique_macs = len(by_mac)
    rand_macs = sum(1 for rs in by_mac.values() if rs[-1]["is_rand"])
    stable_macs = unique_macs - rand_macs

    seen_multi_window = sum(1 for rs in by_mac.values() if len(rs) >= 2)
    seen_over_1h = 0
    seen_over_12h = 0
    fixed_beacons = 0
    moving_devices = 0
    max_move_m_list = []

    for mac, rs in by_mac.items():
        span_h = (max(x["ts"] for x in rs) - min(x["ts"] for x in rs)) / 3_600_000.0
        if span_h >= 1.0:
            seen_over_1h += 1
        if span_h >= 12.0:
            seen_over_12h += 1

        gps_pts = [(x["lat"], x["lon"]) for x in rs if x["lat"] is not None and x["lon"] is not None and (x["prec"] or 999) <= 25.0]
        if len(gps_pts) >= 2:
            lat0, lon0 = gps_pts[0]
            max_d = max(haversine_meters(lat0, lon0, la, lo) for la, lo in gps_pts[1:])
            max_move_m_list.append(max_d)
            if span_h >= 6.0 and max_d <= 60.0:
                fixed_beacons += 1
            elif max_d >= 100.0:
                moving_devices += 1

    # Cobertura geográfica real (celdas ~550 m)
    grid_step = 0.005
    grid_cells = collections.Counter()
    for r in gps_good_20:
        grid_cells[(int(round(r["lat"] / grid_step)), int(round(r["lon"] / grid_step)))] += 1

    alta = sum(1 for c in grid_cells.values() if c >= 120)
    media = sum(1 for c in grid_cells.values() if 30 <= c < 120)
    fria = sum(1 for c in grid_cells.values() if c < 30)

    # Bounding box aproximado (solo para saber si fue ciudad/corredor real)
    if gps_good_20:
        lats = [r["lat"] for r in gps_good_20]
        lons = [r["lon"] for r in gps_good_20]
        span_ns_km = haversine_meters(min(lats), lons[0], max(lats), lons[0]) / 1000.0
        span_ew_km = haversine_meters(lats[0], min(lons), lats[0], max(lons)) / 1000.0
    else:
        span_ns_km = span_ew_km = 0.0

    # Top 10 dispositivos más vistos (anonimizados)
    top_macs = []
    for mac, rs in sorted(by_mac.items(), key=lambda kv: -len(kv[1]))[:10]:
        span_h = round((max(x["ts"] for x in rs) - min(x["ts"] for x in rs)) / 3_600_000.0, 1)
        gps_pts = [(x["lat"], x["lon"]) for x in rs if x["lat"] is not None and x["lon"] is not None and (x["prec"] or 999) <= 25.0]
        max_d = 0.0
        if len(gps_pts) >= 2:
            max_d = max(haversine_meters(gps_pts[0][0], gps_pts[0][1], la, lo) for la, lo in gps_pts[1:])
        top_macs.append(
            {
                "mac_hash": mac,
                "ventanas": len(rs),
                "paquetes_crudos": sum(x["samples"] for x in rs),
                "estable": not rs[-1]["is_rand"],
                "span_horas": span_h,
                "desplazamiento_max_m": round(max_d, 1),
                "rssi_mediana": percentile([float(x["rssi"]) for x in rs], 0.5),
            }
        )

    bat_reads = sum(1 for r in rows if r["bat"] is not None)
    size_kb = round(csv_path.stat().st_size / 1024.0, 1)
    start_str = datetime.fromtimestamp(ts_min / 1000.0, tz=timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    end_str = datetime.fromtimestamp(ts_max / 1000.0, tz=timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")

    # Proyección mensual para 1, 100 y 250 antenas con datos REALES de tu teléfono
    days_actual = max(0.5, duration_h / 24.0)
    rows_per_day = len(rows) / days_actual
    bytes_per_day = csv_path.stat().st_size / days_actual

    report = {
        "archivo": csv_path.name,
        "tamano_kb": size_kb,
        "inicio_local": start_str,
        "fin_local": end_str,
        "duracion_horas": round(duration_h, 1),
        "dias_aprox": round(days_actual, 2),
        "resumenes_validos": len(rows),
        "filas_corruptas": bad_rows,
        "paquetes_crudos_agregados": total_raw_packets,
        "compresion_en_telefono_pct": round(compression_pct, 2),
        "gps": {
            "con_gps": len(with_gps),
            "pct_con_gps": round(100.0 * len(with_gps) / len(rows), 1),
            "gps_le_20m": len(gps_good_20),
            "pct_le_20m": round(100.0 * len(gps_good_20) / len(rows), 1),
            "gps_le_15m": len(gps_good_15),
            "gps_le_10m": len(gps_good_10),
            "precision_p10_m": percentile(prec_vals, 0.10),
            "precision_mediana_m": percentile(prec_vals, 0.50),
            "precision_p90_m": percentile(prec_vals, 0.90),
            "extension_norte_sur_km": round(span_ns_km, 2),
            "extension_este_oeste_km": round(span_ew_km, 2),
        },
        "rssi": {
            "min": int(min(rssi_vals)),
            "p10": percentile(rssi_vals, 0.10),
            "mediana": percentile(rssi_vals, 0.50),
            "p90": percentile(rssi_vals, 0.90),
            "max": int(max(rssi_vals)),
        },
        "dispositivos": {
            "unicos": unique_macs,
            "mac_estable": stable_macs,
            "pct_estable": round(100.0 * stable_macs / max(1, unique_macs), 1),
            "mac_rotativa": rand_macs,
            "pct_rotativa": round(100.0 * rand_macs / max(1, unique_macs), 1),
            "vistos_2_o_mas_ventanas": seen_multi_window,
            "vistos_lapso_ge_1h": seen_over_1h,
            "vistos_lapso_ge_12h": seen_over_12h,
            "posibles_balizas_fijas_6h_60m": fixed_beacons,
            "dispositivos_moviles_ge_100m": moving_devices,
            "lecturas_bateria_gatt": bat_reads,
        },
        "cobertura_celdas_550m": {
            "total": len(grid_cells),
            "alta": alta,
            "media": media,
            "fria": fria,
        },
        "resumenes_por_dia": dict(sorted(by_day.items())),
        "resumenes_por_hora": {f"{h:02d}": by_hour.get(f"{h:02d}", 0) for h in range(24)},
        "proyeccion_real_30d": {
            "resumenes_por_antena_dia": round(rows_per_day, 1),
            "kb_por_antena_dia": round(bytes_per_day / 1024.0, 1),
            "mb_por_antena_mes": round((bytes_per_day * 30) / (1024.0 * 1024.0), 2),
            "gb_100_antenas_mes": round((bytes_per_day * 30 * 100) / (1024.0 ** 3), 2),
            "gb_250_antenas_mes": round((bytes_per_day * 30 * 250) / (1024.0 ** 3), 2),
            "gb_1000_antenas_mes": round((bytes_per_day * 30 * 1000) / (1024.0 ** 3), 2),
        },
        "top_10_dispositivos": top_macs,
    }

    out = Path(__file__).parent / "reporte_fin_de_semana_v02.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
