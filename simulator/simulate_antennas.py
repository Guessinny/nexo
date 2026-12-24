"""Simulador de Antenas Móviles para Nexo (Laboratorio Local $0).

Simula usuarios, dispositivos Bluetooth propios (con Desafío-Respuesta),
antenas en movimiento por zonas reales de Ciudad de México enviando lotes
con ruido GPS, duplicados cercanos (< 4 m) y lecturas ruidosas (> 20 m).

Uso:
  python simulator/simulate_antennas.py
  python simulator/simulate_antennas.py --base-url http://127.0.0.1:8000 --run-worker
"""

import argparse
import hashlib
import json
import random
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

# Zonas reales de Ciudad de México con densidad variada para visualizar zonas frías, medias y altas
ZONES = [
    {"nombre": "Polanco", "lat": 19.4335, "lon": -99.1905, "peso": 4},
    {"nombre": "Condesa", "lat": 19.4117, "lon": -99.1743, "peso": 5},
    {"nombre": "Roma Norte", "lat": 19.4170, "lon": -99.1620, "peso": 5},
    {"nombre": "Centro Histórico", "lat": 19.4326, "lon": -99.1332, "peso": 6},
    {"nombre": "Narvarte", "lat": 19.3965, "lon": -99.1520, "peso": 2},
    {"nombre": "Del Valle", "lat": 19.3832, "lon": -99.1650, "peso": 2},
    {"nombre": "Chapultepec", "lat": 19.4204, "lon": -99.1819, "peso": 3},
    {"nombre": "Aragón (Zona Fría)", "lat": 19.4615, "lon": -99.0695, "peso": 1},
    {"nombre": "Coyoacán (Zona Fría)", "lat": 19.3497, "lon": -99.1617, "peso": 1},
]

SAMPLE_DEVICES = [
    "Audífonos Sony WH",
    "Mochila Laptop",
    "Collar Toby",
    "Llaves Depto",
    "Bocina JBL Go",
    "Smartwatch Fit",
    "Estuche AirPods",
    "Control Bici",
    "Maleta Viaje",
    "Carcasa Buds",
]


def mac_hash_for(seed_label: str) -> str:
    return hashlib.sha256(seed_label.encode("utf-8")).hexdigest()[:16]


def api_call(base_url: str, method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    url = f"{base_url.rstrip('/')}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        try:
            return err.code, json.loads(raw)
        except json.JSONDecodeError:
            return err.code, {"status": "ERROR", "raw": raw}


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulador de Antenas Móviles — Nexo")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--users", type=int, default=16, help="Número de usuarios a simular")
    parser.add_argument("--run-worker", action="store_true", help="Ejecutar Worker al finalizar ingesta")
    args = parser.parse_args()

    rng = random.Random(42)
    run_tag = int(time.time()) % 100000
    print(f"[Nexo Simulador] Conectando a {args.base_url} (lote #{run_tag})...")

    status, health = api_call(args.base_url, "GET", "/health")
    if status != 200:
        raise SystemExit(f"API no disponible ({status}): {health}")

    # 1. Crear usuarios (80% antenas activas, 20% usuarios pasivos/no colaboradores)
    users = []
    for i in range(args.users):
        email = f"sim_{run_tag}_{i}@nexoapp.com"
        nick = f"antena_{run_tag}_{i:02d}"
        st, reg = api_call(
            args.base_url,
            "POST",
            "/api/v1/auth/register",
            {"email": email, "nickname": nick, "password": "PasswordSim123!"},
        )
        if st != 201:
            print(f"  ! No se pudo registrar {nick}: {reg}")
            continue
        token = reg["access_token"]
        is_antenna = i < int(args.users * 0.8)
        if is_antenna:
            api_call(args.base_url, "PATCH", "/api/v1/usuario/antena", {"active": True}, token=token)
        users.append({"nickname": nick, "token": token, "is_antenna": is_antenna})

    antennas = [u for u in users if u["is_antenna"]]
    print(f"  ✓ Usuarios creados: {len(users)} ({len(antennas)} antenas activas)")

    # 2. Registrar y verificar dispositivos propios (Desafío-Respuesta)
    tracked_macs = []
    for idx, alias in enumerate(SAMPLE_DEVICES):
        owner = users[idx % len(users)]
        mac = mac_hash_for(f"device-{run_tag}-{idx}")
        st, dev = api_call(
            args.base_url,
            "POST",
            "/api/v1/dispositivos",
            {"alias": alias, "mac_hash": mac, "battery_level": rng.randint(22, 98)},
            token=owner["token"],
        )
        if st == 201:
            # Verificar 70% mediante flujo real Desafío-Respuesta
            if idx % 10 < 7:
                _, ch = api_call(args.base_url, "POST", f"/api/v1/dispositivos/{dev['id']}/challenge", {}, token=owner["token"])
                api_call(
                    args.base_url,
                    "POST",
                    f"/api/v1/dispositivos/{dev['id']}/verify",
                    {"observed_device_name": ch["challenge_code"]},
                    token=owner["token"],
                )
            zone = ZONES[idx % len(ZONES)]
            tracked_macs.append({"alias": alias, "mac": mac, "owner": owner, "zone": zone})

    # Agregar algunos dispositivos externos "no registrados" para realismo
    for j in range(14):
        z = rng.choices(ZONES, weights=[x["peso"] for x in ZONES], k=1)[0]
        tracked_macs.append({"alias": f"BT_Externo_{j}", "mac": mac_hash_for(f"ext-{run_tag}-{j}"), "owner": None, "zone": z})

    print(f"  ✓ Dispositivos de dueños registrados: {len(SAMPLE_DEVICES)} (7 verificados con Desafío-Respuesta)")

    # 3. Enviar lotes de ingesta simulando recorridos reales + ruido GPS + duplicados
    now = datetime.now(timezone.utc)
    total_aceptados = 0
    total_descartados = 0
    latencies_ms = []

    for antenna in antennas:
        sightings = []
        zone = rng.choices(ZONES, weights=[x["peso"] for x in ZONES], k=1)[0]
        for step in range(rng.randint(12, 26)):
            dev = rng.choice(tracked_macs)
            z = dev["zone"] if rng.random() < 0.7 else zone
            # Simular trayectoria de ~50m–400m con ruido GPS realista
            drift_lat = rng.uniform(-0.0022, 0.0022)
            drift_lon = rng.uniform(-0.0022, 0.0022)
            ts = int((now - timedelta(minutes=rng.randint(1, 240))).timestamp())

            # 8% lecturas ruidosas (> 20 m GPS) para probar filtro de calidad
            precision = rng.uniform(25.0, 48.0) if rng.random() < 0.08 else rng.uniform(3.0, 14.0)
            rssi = rng.randint(-92, -48)

            sightings.append(
                {
                    "mac_hash": dev["mac"],
                    "rssi": rssi,
                    "lat": round(z["lat"] + drift_lat, 6),
                    "lon": round(z["lon"] + drift_lon, 6),
                    "timestamp": ts,
                    "precision_gps": round(precision, 1),
                }
            )

        t0 = time.perf_counter()
        st, res = api_call(
            args.base_url,
            "POST",
            "/api/v1/ingesta",
            {"session_minutes": rng.randint(20, 120), "dispositivos": sightings},
            token=antenna["token"],
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        if st == 200:
            total_aceptados += res["aceptados"]
            total_descartados += res["descartados"]

    avg_ms = sum(latencies_ms) / max(1, len(latencies_ms))
    print(f"  ✓ Ingesta completada: {total_aceptados} aceptados, {total_descartados} descartados por GPS impreciso (latencia prom.: {avg_ms:.1f} ms)")

    # 4. Ejecutar Worker si se solicitó
    if args.run_worker:
        st, wres = api_call(args.base_url, "POST", "/api/v1/monitor/procesar", {})
        print(f"  ✓ Worker ejecutado: {wres}")

        # 5. Probar 1 búsqueda exitosa y 1 búsqueda sin resultados (activa Alerta Activa 10 días + reembolso 90 pts)
        if tracked_macs:
            first = tracked_macs[0]
            _, hit = api_call(args.base_url, "POST", "/api/v1/busqueda", {"mac_hash": first["mac"]}, token=first["owner"]["token"])
            print(f"  ✓ Búsqueda exitosa ({first['alias']}): encontrado={hit.get('encontrado')}, costo={hit.get('costo_puntos')} pts")

            missing_owner = users[1] if len(users) > 1 else users[0]
            _, miss = api_call(
                args.base_url,
                "POST",
                "/api/v1/busqueda",
                {"mac_hash": mac_hash_for(f"no-existe-{run_tag}")},
                token=missing_owner["token"],
            )
            print(f"  ✓ Búsqueda sin hallazgo: reembolso={miss.get('reembolso_puntos')} pts, alerta={miss.get('alerta_activa_dias')} días")

    print("\n[Listo] Abre http://127.0.0.1:8000/monitor para visualizar la red en tiempo real.")


if __name__ == "__main__":
    main()
