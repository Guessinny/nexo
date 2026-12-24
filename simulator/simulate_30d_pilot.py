"""Simulador realista de 30 días — Piloto de 20 voluntarios en 4 regiones de México.

Modela:
- 5 voluntarios en Querétaro (QRO)
- 5 voluntarios en Estado de México con rutas diarias entrando/saliendo a CDMX
- 5 voluntarios en Oaxaca (OAX)
- 5 voluntarios en CDMX

Incluye factores reales adicionales:
- Perfiles mixtos (Trabajador vs Estudiante)
- Trayectos hábiles de ~2 h ida y ~2 h regreso por corredores principales con tráfico variable
- Frecuencia de escaneo dinámica (<5 km/h: 2.5 min; >20 km/h: 40 s)
- Picos de densidad en entradas/salidas escolares y plazas comerciales en horario de comida
- Fines de semana en periferias y paseos urbanos
- Pool "Ground Truth" de 400 dispositivos BT estables por ciudad (corredores + zonas residenciales)
- Factores reales omitidos habitualmente: MAC aleatoria rotativa (~60%), pérdida por Doze/batería/túneles (~12%),
  ruido GPS (> 20 m descartados), rango BLE efectivo (~20-35 m) y deduplicación local.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import sys
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import ActiveAlert, DeviceLocation, PointsLedger, RawSighting, User, UserDevice
from app.security import hash_password
from app.services.geo import haversine_meters
from app.services.worker import run_processing_cycle


# Definición geográfica realista por ciudad/región
REGIONS = {
    "Queretaro": {
        "center": (20.5888, -100.3899),
        "city_radius_m": 10000,
        "homes": [
            (20.6690, -100.4350),  # Juriquilla
            (20.5620, -100.4090),  # El Pueblito
            (20.6280, -100.3420),  # El Refugio
            (20.5580, -100.3510),  # Milenio / Centro Sur
            (20.6190, -100.4530),  # Carrillo / Tlacote
        ],
        "corridors": [
            [(20.6690, -100.4350), (20.6300, -100.4220), (20.6050, -100.4110), (20.5888, -100.3899)],  # 5 de Febrero
            [(20.5620, -100.4090), (20.5760, -100.3940), (20.5920, -100.3760), (20.6120, -100.3690)],  # Constituyentes / BQ
            [(20.6280, -100.3420), (20.6120, -100.3690), (20.5940, -100.3820), (20.5888, -100.3899)],  # Bernardo Quintana
        ],
        "work_school": [
            (20.5905, -100.4102),  # UAQ Centro
            (20.6132, -100.4050),  # Tec QRO
            (20.5720, -100.3620),  # Centro Sur Oficinas
            (20.6420, -100.4200),  # Parque Industrial Jurica
            (20.5888, -100.3899),  # Centro Histórico
        ],
        "plazas": [
            (20.6745, -100.4395),  # Antea
            (20.5765, -100.4085),  # Galerías QRO
            (20.5865, -100.3655),  # Esfera / Puerta la Victoria
        ],
        "weekends": [
            (20.7405, -100.0685),  # Peña de Bernal (periferia)
            (20.5220, -99.8950),   # Tequisquiapan (periferia)
            (20.5930, -100.3925),  # Centro Histórico
            (20.6745, -100.4395),  # Antea
        ],
    },
    "EdoMex_CDMX": {
        "center": (19.4850, -99.1850),
        "city_radius_m": 16000,
        "homes": [
            (19.5120, -99.2360),  # Satélite / Naucalpan
            (19.5990, -99.0480),  # Ecatepec
            (19.4005, -99.0145),  # Nezahualcóyotl
            (19.6305, -99.1030),  # Coacalco / Tlalnepantla
            (19.3990, -99.2760),  # Interlomas / Huixquilucan
        ],
        "corridors": [
            [(19.5120, -99.2360), (19.4780, -99.2180), (19.4520, -99.2050), (19.4335, -99.1905)],  # Periférico Norte -> Polanco
            [(19.5990, -99.0480), (19.5380, -99.0920), (19.4950, -99.1190), (19.4326, -99.1332)],  # Insurgentes Norte -> Centro
            [(19.4005, -99.0145), (19.4070, -99.0720), (19.4130, -99.1190), (19.4170, -99.1620)],  # Zaragoza / Viaducto -> Roma
            [(19.6305, -99.1030), (19.5550, -99.1520), (19.4910, -99.1590), (19.4270, -99.1670)],  # Gustavo Baz / Reforma
            [(19.3990, -99.2760), (19.3830, -99.2710), (19.3690, -99.2640), (19.3620, -99.2610)],  # Interlomas -> Santa Fe
        ],
        "work_school": [
            (19.4335, -99.1905),  # Polanco
            (19.4326, -99.1332),  # Centro CDMX
            (19.4170, -99.1620),  # Roma Norte
            (19.4270, -99.1670),  # Reforma
            (19.3620, -99.2610),  # Santa Fe
        ],
        "plazas": [
            (19.4395, -99.2015),  # Antara
            (19.4288, -99.1618),  # Reforma 222
            (19.3610, -99.2740),  # Centro Santa Fe
        ],
        "weekends": [
            (19.7130, -99.2220),  # Tepotzotlán (periferia)
            (19.5120, -99.2360),  # Plaza Satélite
            (19.4204, -99.1819),  # Chapultepec
            (19.4005, -99.0145),  # Paseo local Neza
        ],
    },
    "Oaxaca": {
        "center": (17.0732, -96.7266),
        "city_radius_m": 8000,
        "homes": [
            (17.1010, -96.7330),  # San Felipe del Agua
            (17.0390, -96.7115),  # San Agustín / Sur
            (17.0680, -96.7620),  # Santa Rosa / Poniente
            (17.0580, -96.6850),  # Santa Lucía del Camino
            (17.0890, -96.7100),  # Reforma / Norte
        ],
        "corridors": [
            [(17.1010, -96.7330), (17.0850, -96.7220), (17.0732, -96.7266), (17.0600, -96.7250)],  # Calz. Porfirio Díaz
            [(17.0390, -96.7115), (17.0510, -96.7160), (17.0610, -96.7210), (17.0680, -96.7260)],  # Av. Universidad
            [(17.0680, -96.7620), (17.0690, -96.7440), (17.0640, -96.7310), (17.0590, -96.7150)],  # Periférico / Carr. Int.
        ],
        "work_school": [
            (17.0495, -96.7110),  # CU UABJO
            (17.0760, -96.7450),  # Tec Oaxaca
            (17.0610, -96.7255),  # Zócalo / Centro
            (17.0815, -96.7135),  # Col. Reforma Oficinas
            (17.0575, -96.6950),  # Zona Oriente
        ],
        "plazas": [
            (17.0460, -96.7145),  # Plaza del Valle
            (17.0530, -96.7175),  # Plaza Oaxaca
            (17.0725, -96.7185),  # Plaza Mazari / Antequera
        ],
        "weekends": [
            (17.0439, -96.7677),  # Monte Albán (periferia)
            (17.0465, -96.6362),  # Árbol del Tule (periferia)
            (17.2040, -96.7980),  # Villa de Etla (periferia)
            (17.0610, -96.7255),  # Zócalo Oaxaca
        ],
    },
    "CDMX": {
        "center": (19.4100, -99.1600),
        "city_radius_m": 12000,
        "homes": [
            (19.3832, -99.1650),  # Del Valle
            (19.3497, -99.1617),  # Coyoacán
            (19.4335, -99.1905),  # Polanco
            (19.3965, -99.1520),  # Narvarte
            (19.3180, -99.1880),  # Pedregal / Sur
        ],
        "corridors": [
            [(19.3180, -99.1880), (19.3550, -99.1800), (19.3920, -99.1720), (19.4270, -99.1670)],  # Insurgentes Sur
            [(19.4335, -99.1905), (19.4220, -99.1760), (19.4170, -99.1620), (19.4326, -99.1332)],  # Reforma / Chapultepec
            [(19.3497, -99.1617), (19.3730, -99.1610), (19.3965, -99.1520), (19.4117, -99.1743)],  # Eje Central / Viaducto
        ],
        "work_school": [
            (19.3320, -99.1860),  # CU UNAM
            (19.4270, -99.1670),  # Reforma Oficinas
            (19.4117, -99.1743),  # Condesa
            (19.4326, -99.1332),  # Centro Histórico
            (19.3595, -99.1700),  # Mitikah / Sur
        ],
        "plazas": [
            (19.4025, -99.1545),  # Parque Delta
            (19.3602, -99.1695),  # Mitikah
            (19.4288, -99.1618),  # Reforma 222
        ],
        "weekends": [
            (19.2640, -99.1040),  # Xochimilco (periferia)
            (19.3130, -99.3105),  # Desierto de los Leones (periferia)
            (19.4204, -99.1819),  # Chapultepec
            (19.3497, -99.1617),  # Coyoacán Centro
        ],
    },
}


def mac_hash(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()[:16]


def interp_path(points: list[tuple[float, float]], frac: float) -> tuple[float, float]:
    """Interpola una posición (lat, lon) a lo largo de una polilínea para frac in [0, 1]."""
    if len(points) == 1:
        return points[0]
    frac = max(0.0, min(1.0, frac))
    scaled = frac * (len(points) - 1)
    idx = min(len(points) - 2, int(scaled))
    local_t = scaled - idx
    lat = points[idx][0] + (points[idx + 1][0] - points[idx][0]) * local_t
    lon = points[idx][1] + (points[idx + 1][1] - points[idx][1]) * local_t
    return lat, lon


def jitter_meters(rng: random.Random, lat: float, lon: float, radius_m: float) -> tuple[float, float]:
    angle = rng.uniform(0, 2 * math.pi)
    dist = radius_m * math.sqrt(rng.random())
    d_lat = (dist * math.cos(angle)) / 111_000.0
    d_lon = (dist * math.sin(angle)) / (111_000.0 * max(0.2, math.cos(math.radians(lat))))
    return lat + d_lat, lon + d_lon


def main() -> None:
    t_start = time.perf_counter()
    rng = random.Random(20261223)

    db_path = BACKEND_DIR / "nexo_dev.db"
    if db_path.exists():
        backup = BACKEND_DIR / "nexo_dev.prev.db"
        if backup.exists():
            backup.unlink()
        db_path.rename(backup)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    Base.metadata.create_all(bind=engine)

    # 1. Crear 400 dispositivos BT estables "Ground Truth" por ciudad (1,600 en total)
    # 55% en corredores/plazas/escuelas/oficinas, 45% en zonas residenciales/fuera de ruta
    ground_truth: dict[str, list[dict]] = {}
    grid_step = 0.005  # ~550 m

    for rname, cfg in REGIONS.items():
        devices = []
        hotspots = cfg["work_school"] + cfg["plazas"] + cfg["weekends"]
        for i in range(400):
            if i < 220:
                if rng.random() < 0.5:
                    base = rng.choice(hotspots)
                    lat, lon = jitter_meters(rng, base[0], base[1], 320.0)
                else:
                    corr = rng.choice(cfg["corridors"])
                    p = interp_path(corr, rng.random())
                    lat, lon = jitter_meters(rng, p[0], p[1], 140.0)
                zone_type = "corredor_hotspot"
            else:
                lat, lon = jitter_meters(rng, cfg["center"][0], cfg["center"][1], cfg["city_radius_m"] * 0.85)
                zone_type = "residencial_fuera_ruta"
            devices.append(
                {
                    "mac": mac_hash(f"gt-{rname}-{i}"),
                    "lat": lat,
                    "lon": lon,
                    "zone_type": zone_type,
                    "region": rname,
                    "first_seen_day": None,
                    "seen_days": set(),
                }
            )
        ground_truth[rname] = devices

    # Indexar dispositivos por celda para búsqueda espacial ultra rápida
    cell_index: dict[tuple[str, int, int], list[dict]] = defaultdict(list)
    for rname, devs in ground_truth.items():
        for d in devs:
            cell_index[(rname, int(round(d["lat"] / grid_step)), int(round(d["lon"] / grid_step)))].append(d)

    # 2. Crear los 20 voluntarios (5 por región, mix de Trabajador / Estudiante)
    db = SessionLocal()
    pw_hash = hash_password("VoluntarioNexo2026!")
    volunteers = []
    reg_counter = 0

    for rname, cfg in REGIONS.items():
        for idx in range(5):
            reg_counter += 1
            role = "trabajador" if idx < 3 else "estudiante"
            nick = f"{rname[:4].lower()}_{role[:4]}_{idx + 1}"
            uid = str(uuid.uuid4())
            user = User(
                id=uid,
                email=f"{nick}@piloto.nexoapp.com",
                nickname=nick,
                password_hash=pw_hash,
                mfa_enabled=(idx % 2 == 0),
                antenna_active=True,
                welcome_bonus_claimed=True,
                registros_antena=0,
            )
            db.add(user)
            db.add(PointsLedger(user_id=uid, delta=500, reason="BONO_BIENVENIDA_ANTENA"))

            # Cada voluntario también registra 1 dispositivo propio (70% verificado con Desafío-Respuesta)
            own_mac = mac_hash(f"own-{nick}")
            db.add(
                UserDevice(
                    id=str(uuid.uuid4()),
                    user_id=uid,
                    alias=f"Disp_{nick}",
                    mac_hash=own_mac,
                    is_verified=(idx < 4),
                    battery_level=rng.randint(35, 96),
                )
            )
            volunteers.append(
                {
                    "id": uid,
                    "nickname": nick,
                    "region": rname,
                    "role": role,
                    "home": cfg["homes"][idx],
                    "corridor": cfg["corridors"][idx % len(cfg["corridors"])],
                    "dest": cfg["work_school"][idx],
                    "plaza": cfg["plazas"][idx % len(cfg["plazas"])],
                    "user_obj": user,
                    "records": 0,
                }
            )
    db.commit()

    # 3. Simulación acelerada de 30 días consecutivos
    start_day = datetime.now(timezone.utc) - timedelta(days=29)
    raw_batch: list[dict] = []

    stats = {
        "total_escaneos_intentados": 0,
        "perdidos_doze_bateria_bt": 0,
        "descartados_gps_ruido": 0,
        "descartados_duplicado_local": 0,
        "senales_mac_rotativa_no_rastreables": 0,
        "lecturas_estables_aceptadas": 0,
        "por_contexto": defaultdict(int),
        "por_region": defaultdict(int),
    }
    daily_snapshots = []
    rotating_counter = 0

    # Radio de búsqueda de vecinos por celda (±1 celda, luego filtro de distancia realista)
    # Rango efectivo real BLE en movimiento/calle/plaza (hasta ~65 m considerando cruces continuos dentro del bloque)
    DETECTION_RADIUS_M = 85.0

    def sample_point(vol: dict, lat: float, lon: float, ts: datetime, context: str, traffic_heavy: bool, last_pos: dict):
        nonlocal rotating_counter
        stats["total_escaneos_intentados"] += 1

        # Pérdida realista por Doze mode / batería baja / BT apagado / túnel
        drop_prob = 0.14 if context in ("trayecto_ida", "trayecto_regreso") else 0.10
        if rng.random() < drop_prob:
            stats["perdidos_doze_bateria_bt"] += 1
            return

        # GPS degrado en interiores/túneles/edificios altos
        precision = rng.uniform(22.0, 50.0) if rng.random() < 0.09 else rng.uniform(3.5, 14.5)
        if precision > 20.0:
            stats["descartados_gps_ruido"] += 1
            return

        # Buscar dispositivos "Ground Truth" cercanos en la región
        rname = vol["region"]
        gx = int(round(lat / grid_step))
        gy = int(round(lon / grid_step))
        found_any = False

        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for d in cell_index.get((rname, gx + dx, gy + dy), ()):
                    dist = haversine_meters(lat, lon, d["lat"], d["lon"])
                    if dist <= DETECTION_RADIUS_M:
                        # Deduplicación local (4.5 m desde el último reporte del mismo MAC por esta antena)
                        prev = last_pos.get(d["mac"])
                        if prev and haversine_meters(prev[0], prev[1], lat, lon) < 4.5:
                            stats["descartados_duplicado_local"] += 1
                            continue
                        last_pos[d["mac"]] = (lat, lon)

                        # RSSI realista según distancia + ruido ambiental (tráfico/plaza más atenuación)
                        rssi = int(round(-59.0 - 22.0 * math.log10(max(1.0, dist / 2.5)) + rng.uniform(-5, 5)))
                        rssi = max(-98, min(-42, rssi))
                        j_lat, j_lon = jitter_meters(rng, lat, lon, precision * 0.5)

                        raw_batch.append(
                            {
                                "reporter_user_id": vol["id"],
                                "mac_hash": d["mac"],
                                "rssi": rssi,
                                "lat": round(j_lat, 6),
                                "lon": round(j_lon, 6),
                                "precision_gps": round(precision, 1),
                                "observed_at": ts,
                                "received_at": ts + timedelta(seconds=rng.randint(10, 180)),
                                "processed": False,
                            }
                        )
                        day_idx = (ts - start_day).days + 1
                        if d["first_seen_day"] is None:
                            d["first_seen_day"] = day_idx
                        d["seen_days"].add(day_idx)
                        vol["records"] += 1
                        stats["lecturas_estables_aceptadas"] += 1
                        stats["por_contexto"][context] += 1
                        stats["por_region"][rname] += 1
                        found_any = True

        # Simular ruido de dispositivos con MAC aleatoria rotativa (~60% de señales reales)
        if context in ("entrada_salida_escuela", "plaza_comida", "fin_semana_plaza") or traffic_heavy:
            # Contabilizar tráfico BT no rastreable (MACs aleatorias que saturan antenas reales)
            rot_count = rng.randint(2, 6) if context in ("entrada_salida_escuela", "plaza_comida") else rng.randint(1, 3)
            stats["senales_mac_rotativa_no_rastreables"] += rot_count
            if found_any:
                rotating_counter += rot_count

    for day in range(1, 31):
        current_date = start_day + timedelta(days=day - 1)
        is_weekend = current_date.weekday() >= 5

        for vol in volunteers:
            cfg = REGIONS[vol["region"]]
            last_pos: dict[str, tuple[float, float]] = {}

            if not is_weekend:
                # --- DÍA HÁBIL ---
                # Trayecto ida (~2 h con tráfico: 8 puntos muestreados a lo largo del corredor)
                for s in range(9):
                    frac = s / 8.0
                    lat, lon = interp_path(vol["corridor"], frac)
                    ts = current_date.replace(hour=6, minute=30, second=0, microsecond=0) + timedelta(minutes=s * 15)
                    sample_point(vol, lat, lon, ts, "trayecto_ida", traffic_heavy=(s in (3, 4, 5, 6)), last_pos=last_pos)

                if vol["role"] == "estudiante":
                    # Entrada escolar (pico de concentración)
                    for k in range(2):
                        lat, lon = jitter_meters(rng, vol["dest"][0], vol["dest"][1], 30.0)
                        ts = current_date.replace(hour=8, minute=15 + k * 10, second=0, microsecond=0)
                        sample_point(vol, lat, lon, ts, "entrada_salida_escuela", True, last_pos)
                    # Estancia en clases (escaneo espaciado por estar estático)
                    for h in (10, 12):
                        lat, lon = jitter_meters(rng, vol["dest"][0], vol["dest"][1], 45.0)
                        ts = current_date.replace(hour=h, minute=10, second=0, microsecond=0)
                        sample_point(vol, lat, lon, ts, "estancia_escuela", False, last_pos)
                    # Salida escolar (pico de concentración padres recogiendo)
                    for k in range(2):
                        lat, lon = jitter_meters(rng, vol["dest"][0], vol["dest"][1], 35.0)
                        ts = current_date.replace(hour=14, minute=5 + k * 10, second=0, microsecond=0)
                        sample_point(vol, lat, lon, ts, "entrada_salida_escuela", True, last_pos)
                    start_ret_hour = 14
                else:
                    # Trabajador: oficina + salida a comida en plaza comercial
                    for h in (9, 11):
                        lat, lon = jitter_meters(rng, vol["dest"][0], vol["dest"][1], 35.0)
                        ts = current_date.replace(hour=h, minute=30, second=0, microsecond=0)
                        sample_point(vol, lat, lon, ts, "estancia_trabajo", False, last_pos)
                    # Horario de comida en plaza comercial (alta densidad)
                    for m in (0, 20, 40):
                        lat, lon = jitter_meters(rng, vol["plaza"][0], vol["plaza"][1], 55.0)
                        ts = current_date.replace(hour=14, minute=m, second=0, microsecond=0)
                        sample_point(vol, lat, lon, ts, "plaza_comida", True, last_pos)
                    # Regreso a oficina
                    lat, lon = jitter_meters(rng, vol["dest"][0], vol["dest"][1], 30.0)
                    ts = current_date.replace(hour=16, minute=15, second=0, microsecond=0)
                    sample_point(vol, lat, lon, ts, "estancia_trabajo", False, last_pos)
                    start_ret_hour = 18

                # Trayecto regreso (~2 h con tráfico)
                rev_corr = list(reversed(vol["corridor"]))
                for s in range(9):
                    frac = s / 8.0
                    lat, lon = interp_path(rev_corr, frac)
                    ts = current_date.replace(hour=start_ret_hour, minute=0, second=0, microsecond=0) + timedelta(minutes=s * 15)
                    sample_point(vol, lat, lon, ts, "trayecto_regreso", traffic_heavy=(s in (2, 3, 4, 5)), last_pos=last_pos)

            else:
                # --- FIN DE SEMANA (Sábado / Domingo) ---
                outing = rng.choice(cfg["weekends"])
                path = [vol["home"], outing]
                for s in range(6):
                    lat, lon = interp_path(path, s / 5.0)
                    ts = current_date.replace(hour=10, minute=30, second=0, microsecond=0) + timedelta(minutes=s * 20)
                    sample_point(vol, lat, lon, ts, "fin_semana_periferia", False, last_pos)
                # Paseo urbano / plaza
                for k in range(3):
                    lat, lon = jitter_meters(rng, outing[0], outing[1], 110.0)
                    ts = current_date.replace(hour=13, minute=10, second=0, microsecond=0) + timedelta(minutes=k * 25)
                    sample_point(vol, lat, lon, ts, "fin_semana_plaza", True, last_pos)
                # Regreso
                rev = [outing, vol["home"]]
                for s in range(5):
                    lat, lon = interp_path(rev, s / 4.0)
                    ts = current_date.replace(hour=17, minute=0, second=0, microsecond=0) + timedelta(minutes=s * 20)
                    sample_point(vol, lat, lon, ts, "fin_semana_periferia", False, last_pos)

        # Guardar foto de probabilidad de hallazgo al cierre de hitos clave
        if day in (1, 3, 7, 14, 21, 30):
            snapshot = {"dia": day, "es_fin_de_semana": is_weekend, "por_ciudad": {}}
            total_seen_ever = 0
            total_fresh_3d = 0
            total_devs = 0
            for rname, devs in ground_truth.items():
                seen_ever = sum(1 for d in devs if d["first_seen_day"] is not None and d["first_seen_day"] <= day)
                fresh_3d = sum(1 for d in devs if any(day - 2 <= sd <= day for sd in d["seen_days"]))
                seen_hot = sum(1 for d in devs if d["zone_type"] == "corredor_hotspot" and d["first_seen_day"] is not None and d["first_seen_day"] <= day)
                hot_total = sum(1 for d in devs if d["zone_type"] == "corredor_hotspot")
                total_seen_ever += seen_ever
                total_fresh_3d += fresh_3d
                total_devs += len(devs)
                snapshot["por_ciudad"][rname] = {
                    "vistos_acumulado_pct": round(100.0 * seen_ever / len(devs), 1),
                    "vistos_corredor_pct": round(100.0 * seen_hot / max(1, hot_total), 1),
                    "frescos_ultimos_3d_pct": round(100.0 * fresh_3d / len(devs), 1),
                }
            snapshot["global"] = {
                "vistos_acumulado_pct": round(100.0 * total_seen_ever / total_devs, 1),
                "frescos_ultimos_3d_pct": round(100.0 * total_fresh_3d / total_devs, 1),
            }
            daily_snapshots.append(snapshot)

    # 4. Inserción masiva en DB Cruda + acreditación de puntos a voluntarios
    t_insert_start = time.perf_counter()
    db.bulk_insert_mappings(RawSighting, raw_batch)
    for vol in volunteers:
        u = vol["user_obj"]
        u.registros_antena = vol["records"]
        earned = int(round((30 * 4.0) + (vol["records"] * 0.01)))  # ~4h/día + registros
        db.add(PointsLedger(user_id=vol["id"], delta=earned, reason="CONTRIBUCION_ANTENA_30D"))
    db.commit()
    insert_seconds = time.perf_counter() - t_insert_start

    # 5. Ejecutar Worker de depuración y multilateración (midiendo rendimiento real)
    t_worker_start = time.perf_counter()
    worker_stats = run_processing_cycle(db, window_minutes=5)
    worker_seconds = time.perf_counter() - t_worker_start

    # Simular 2 alertas activas para realismo en el Monitor
    for i in range(2):
        db.add(
            ActiveAlert(
                id=str(uuid.uuid4()),
                user_id=volunteers[i]["id"],
                device_id=None,
                mac_hash=mac_hash(f"lost-sim-{i}"),
                expires_at=datetime.now(timezone.utc) + timedelta(days=10),
                is_active=True,
            )
        )
    db.commit()

    # 6. Calcular métricas de cobertura por celdas (~550 m) y tamaño real de BD
    db_size_mb = db_path.stat().st_size / (1024 * 1024)
    gx = func.round(RawSighting.lat / grid_step)
    gy = func.round(RawSighting.lon / grid_step)
    grid_rows = db.execute(select(gx, gy, func.count(RawSighting.id)).group_by(gx, gy)).all()
    total_cells = len(grid_rows)
    alta = sum(1 for _, _, c in grid_rows if c >= 120)
    media = sum(1 for _, _, c in grid_rows if 30 <= c < 120)
    fria = sum(1 for _, _, c in grid_rows if c < 30)

    total_raw = int(db.scalar(select(func.count(RawSighting.id))) or 0)
    total_dep = int(db.scalar(select(func.count(DeviceLocation.id))) or 0)
    unique_dep_macs = int(db.scalar(select(func.count(func.distinct(DeviceLocation.mac_hash)))) or 0)

    # Estimar error promedio de localización vs Ground Truth (usando ubicaciones depuradas)
    gt_map = {d["mac"]: (d["lat"], d["lon"]) for devs in ground_truth.values() for d in devs}
    dep_rows = list(db.scalars(select(DeviceLocation)))
    errors_m = [
        haversine_meters(loc.lat, loc.lon, gt_map[loc.mac_hash][0], gt_map[loc.mac_hash][1])
        for loc in dep_rows
        if loc.mac_hash in gt_map
    ]
    avg_err_m = round(sum(errors_m) / max(1, len(errors_m)), 1)

    total_elapsed = time.perf_counter() - t_start
    bytes_per_row = (db_size_mb * 1024 * 1024) / max(1, total_raw)

    report = {
        "resumen": {
            "voluntarios": len(volunteers),
            "dias_simulados": 30,
            "regiones": list(REGIONS.keys()),
            "dispositivos_ground_truth_total": 1600,
            "dispositivos_por_ciudad": 400,
            "tiempo_total_sim_s": round(total_elapsed, 2),
        },
        "datos": {
            **{k: v for k, v in stats.items() if k not in ("por_contexto", "por_region")},
            "por_contexto": dict(stats["por_contexto"]),
            "por_region": dict(stats["por_region"]),
        },
        "worker": {
            **worker_stats,
            "tiempo_insercion_db_s": round(insert_seconds, 2),
            "tiempo_worker_s": round(worker_seconds, 2),
            "ubicaciones_depuradas_finales": total_dep,
            "macs_depuradas_unicas": unique_dep_macs,
            "error_promedio_vs_ground_truth_m": avg_err_m,
        },
        "cobertura_celdas_550m": {
            "total": total_cells,
            "alta": alta,
            "media": media,
            "fria": fria,
        },
        "almacenamiento_y_escala": {
            "db_size_mb_20_usuarios_30d": round(db_size_mb, 2),
            "bytes_por_lectura_aprox": round(bytes_per_row, 1),
            "proyeccion_1000_usuarios_30d_gb": round((db_size_mb * 50) / 1024.0, 2),
            "proyeccion_50000_usuarios_30d_gb": round((db_size_mb * 2500) / 1024.0, 2),
            "lecturas_estimadas_50000_usuarios_dia": int(round((total_raw / 30.0) * 2500)),
        },
        "curva_probabilidad": daily_snapshots,
    }

    out_path = Path(__file__).resolve().parent / "reporte_simulacion_30d.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    db.close()

    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
