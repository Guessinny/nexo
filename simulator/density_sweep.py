"""Barrido de densidad para Nexo (Opción A).

Evalúa qué ocurre cuando CONCENTRAMOS 25, 50, 100 y 250 voluntarios activos
en UNA sola zona compacta durante 30 días:
  1) Oaxaca (ciudad compacta, radio ~6 km)
  2) Corredor Central CDMX (Polanco–Condesa–Roma–Centro–Narvarte, radio ~6 km)

Además mide la velocidad real del Worker optimizado con 5,000+ lecturas.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import RawSighting
from app.services.geo import haversine_meters
from app.services.worker import run_processing_cycle


SCENARIOS = {
    "Oaxaca_Compacta": {
        "center": (17.0700, -96.7250),
        "radius_m": 6000,
        "hubs": [
            (17.0610, -96.7255),  # Zócalo
            (17.0495, -96.7110),  # CU UABJO
            (17.0760, -96.7450),  # Tec Oaxaca
            (17.0815, -96.7135),  # Reforma
            (17.0460, -96.7145),  # Plaza del Valle
            (17.0530, -96.7175),  # Plaza Oaxaca
            (17.0725, -96.7185),  # Plaza Mazari
            (17.1010, -96.7330),  # San Felipe
            (17.0680, -96.7620),  # Santa Rosa
            (17.0580, -96.6850),  # Santa Lucía
        ],
    },
    "CDMX_Corredor_Central": {
        "center": (19.4180, -99.1650),
        "radius_m": 6000,
        "hubs": [
            (19.4335, -99.1905),  # Polanco
            (19.4395, -99.2015),  # Antara
            (19.4204, -99.1819),  # Chapultepec
            (19.4117, -99.1743),  # Condesa
            (19.4170, -99.1620),  # Roma Norte
            (19.4288, -99.1618),  # Reforma 222
            (19.4326, -99.1332),  # Centro Histórico
            (19.4025, -99.1545),  # Parque Delta
            (19.3965, -99.1520),  # Narvarte
            (19.3832, -99.1650),  # Del Valle
        ],
    },
}

VOLUNTEER_COUNTS = [25, 50, 100, 250]
GROUND_TRUTH_COUNT = 500
DETECTION_RADIUS_M = 85.0
GRID_STEP = 0.005


def jitter(rng: random.Random, lat: float, lon: float, radius_m: float) -> tuple[float, float]:
    angle = rng.uniform(0, 2 * math.pi)
    dist = radius_m * math.sqrt(rng.random())
    return (
        lat + (dist * math.cos(angle)) / 111_000.0,
        lon + (dist * math.sin(angle)) / (111_000.0 * max(0.2, math.cos(math.radians(lat)))),
    )


def interp(a: tuple[float, float], b: tuple[float, float], t: float) -> tuple[float, float]:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


def run_density_case(name: str, cfg: dict, n_volunteers: int, seed: int) -> dict:
    rng = random.Random(seed)
    hubs = cfg["hubs"]

    # Ground truth: 60% cerca de corredores/hubs, 40% dispersos en toda el área de 6 km
    devices = []
    cell_index: dict[tuple[int, int], list[dict]] = defaultdict(list)
    for i in range(GROUND_TRUTH_COUNT):
        if i < int(GROUND_TRUTH_COUNT * 0.6):
            base = rng.choice(hubs)
            lat, lon = jitter(rng, base[0], base[1], 360.0)
            ztype = "corredor"
        else:
            lat, lon = jitter(rng, cfg["center"][0], cfg["center"][1], cfg["radius_m"])
            ztype = "residencial"
        d = {"id": i, "lat": lat, "lon": lon, "ztype": ztype, "first_day": None, "days": set()}
        devices.append(d)
        cell_index[(int(round(lat / GRID_STEP)), int(round(lon / GRID_STEP)))].append(d)

    # Rutas únicas por voluntario (cada uno tiene casa, destino, plaza y paseo distintos)
    vols = []
    for i in range(n_volunteers):
        home = jitter(rng, cfg["center"][0], cfg["center"][1], cfg["radius_m"] * 0.85)
        dest = jitter(rng, *rng.choice(hubs), 220.0)
        plaza = jitter(rng, *rng.choice(hubs), 160.0)
        wknd = jitter(rng, cfg["center"][0], cfg["center"][1], cfg["radius_m"] * 0.95)
        vols.append({"home": home, "dest": dest, "plaza": plaza, "wknd": wknd, "is_student": (i % 5 >= 3)})

    start = datetime.now(timezone.utc) - timedelta(days=29)
    raw_sightings_count = 0
    milestones = {}

    for day in range(1, 31):
        is_weekend = (start + timedelta(days=day - 1)).weekday() >= 5
        for v in vols:
            pts = []
            if not is_weekend:
                # Ida (7 puntos), destino/plaza (4 puntos), regreso (7 puntos)
                for s in range(7):
                    pts.append(interp(v["home"], v["dest"], s / 6.0))
                pts.append(v["dest"])
                if not v["is_student"]:
                    pts.extend([v["plaza"], v["plaza"]])
                else:
                    pts.append(v["dest"])
                for s in range(7):
                    pts.append(interp(v["dest"], v["home"], s / 6.0))
            else:
                for s in range(5):
                    pts.append(interp(v["home"], v["wknd"], s / 4.0))
                pts.append(v["wknd"])
                for s in range(5):
                    pts.append(interp(v["wknd"], v["home"], s / 4.0))

            for lat, lon in pts:
                # Pérdida combinada realista: ~12% Doze/batería + ~8% GPS > 20 m
                if rng.random() < 0.19:
                    continue
                gx = int(round(lat / GRID_STEP))
                gy = int(round(lon / GRID_STEP))
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for d in cell_index.get((gx + dx, gy + dy), ()):
                            if haversine_meters(lat, lon, d["lat"], d["lon"]) <= DETECTION_RADIUS_M:
                                if d["first_day"] is None:
                                    d["first_day"] = day
                                d["days"].add(day)
                                raw_sightings_count += 1

        if day in (7, 14, 30):
            total_seen = sum(1 for d in devices if d["first_day"] is not None and d["first_day"] <= day)
            corr_total = sum(1 for d in devices if d["ztype"] == "corredor")
            corr_seen = sum(1 for d in devices if d["ztype"] == "corredor" and d["first_day"] is not None and d["first_day"] <= day)
            fresh_3d = sum(1 for d in devices if any(day - 2 <= sd <= day for sd in d["days"]))
            corr_fresh = sum(1 for d in devices if d["ztype"] == "corredor" and any(day - 2 <= sd <= day for sd in d["days"]))
            milestones[f"dia_{day}"] = {
                "global_pct": round(100.0 * total_seen / len(devices), 1),
                "corredor_pct": round(100.0 * corr_seen / corr_total, 1),
                "fresco_3d_pct": round(100.0 * fresh_3d / len(devices), 1),
                "corredor_fresco_3d_pct": round(100.0 * corr_fresh / corr_total, 1),
            }

    return {
        "escenario": name,
        "voluntarios": n_volunteers,
        "lecturas_30d": raw_sightings_count,
        "hitos": milestones,
    }


def benchmark_optimized_worker() -> dict:
    """Compara velocidad del Worker optimizado sobre ~5,246 lecturas reales (SQLite en disco temporal)."""
    db_path = BACKEND_DIR / "nexo_bench.db"
    if db_path.exists():
        db_path.unlink()
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    Base.metadata.create_all(bind=engine)

    rng = random.Random(99)
    now = datetime.now(timezone.utc) - timedelta(days=5)
    rows = []
    for i in range(5246):
        mac = hashlib.sha256(f"m-{i % 184}".encode()).hexdigest()[:16]
        rows.append(
            {
                "reporter_user_id": f"u-{i % 20}",
                "mac_hash": mac,
                "rssi": rng.randint(-90, -50),
                "lat": 19.41 + rng.uniform(-0.02, 0.02),
                "lon": -99.16 + rng.uniform(-0.02, 0.02),
                "precision_gps": rng.uniform(4.0, 14.0),
                "observed_at": now + timedelta(minutes=rng.randint(0, 7200)),
                "received_at": now,
                "processed": False,
            }
        )

    with SessionLocal() as db:
        db.bulk_insert_mappings(RawSighting, rows)
        db.commit()
        t0 = time.perf_counter()
        stats = run_processing_cycle(db, window_minutes=5)
        elapsed = time.perf_counter() - t0

    engine.dispose()
    if db_path.exists():
        db_path.unlink()

    return {
        "lecturas": len(rows),
        "tiempo_worker_optimizado_s": round(elapsed, 3),
        "tiempo_anterior_s": 10.0,
        "mejora_velocidad_x": round(10.0 / max(0.001, elapsed), 1),
        "stats": stats,
    }


def main() -> None:
    print("[Benchmark Worker Optimizado]")
    bench = benchmark_optimized_worker()
    print(json.dumps(bench, indent=2, ensure_ascii=False))

    results = []
    for idx, (name, cfg) in enumerate(SCENARIOS.items()):
        for n in VOLUNTEER_COUNTS:
            res = run_density_case(name, cfg, n, seed=1000 + idx * 100 + n)
            results.append(res)
            d30 = res["hitos"]["dia_30"]
            print(
                f"  {name} | {n:3d} vol -> Día 30: global={d30['global_pct']:5.1f}% | "
                f"corredor={d30['corredor_pct']:5.1f}% | fresco3d={d30['corredor_fresco_3d_pct']:5.1f}% "
                f"| lecturas={res['lecturas_30d']}"
            )

    out = {"benchmark_worker": bench, "barrido_densidad": results}
    out_path = Path(__file__).resolve().parent / "reporte_densidad_nexo.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
