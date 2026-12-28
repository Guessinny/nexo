"""Importa un CSV real de Nexo Antena v0.2 hacia la API FastAPI + PostgreSQL/PostGIS.

Uso:
  python simulator/import_v02_csv.py --csv simulator/field_data_weekend/nexo_field_weekend.csv --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.error
import urllib.request
from pathlib import Path


def api_call(base_url: str, method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    url = f"{base_url.rstrip('/')}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        try:
            return err.code, json.loads(raw)
        except json.JSONDecodeError:
            return err.code, {"status": "ERROR", "raw": raw}


def main() -> None:
    parser = argparse.ArgumentParser(description="Importar CSV real v0.2 a Nexo API")
    parser.add_argument("--csv", required=True, help="Ruta al CSV de Nexo v0.2")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--batch-size", type=int, default=400)
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        raise SystemExit(f"No existe el archivo: {csv_path}")

    st, health = api_call(args.base_url, "GET", "/health")
    if st != 200:
        raise SystemExit(f"API no disponible ({st}): {health}")

    # Registrar o iniciar sesión con una cuenta dedicada a la prueba real del HONOR
    email = "honor_real@nexoapp.com"
    pw = "HonorField2026!"
    st, auth = api_call(args.base_url, "POST", "/api/v1/auth/login", {"email": email, "password": pw})
    if st != 200:
        st, auth = api_call(
            args.base_url,
            "POST",
            "/api/v1/auth/register",
            {"email": email, "nickname": "honor_eli_nx9", "password": pw},
        )
        if st != 201:
            raise SystemExit(f"No se pudo autenticar: {auth}")
    token = auth["access_token"]
    api_call(args.base_url, "PATCH", "/api/v1/usuario/antena", {"active": True}, token=token)

    sightings = []
    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            try:
                lat_s = r["lat"].strip()
                lon_s = r["lon"].strip()
                prec_s = r["precision_gps"].strip()
                if not lat_s or not lon_s or not prec_s:
                    continue
                rssi = int(r["median_rssi"])
                if not (-120 <= rssi <= 0):
                    continue
                prec = float(prec_s)
                if prec <= 0:
                    continue
                sightings.append(
                    {
                        "mac_hash": r["mac_hash"].strip().lower(),
                        "rssi": rssi,
                        "lat": float(lat_s),
                        "lon": float(lon_s),
                        "timestamp": int(int(r["timestamp_ms"]) / 1000),
                        "precision_gps": prec,
                    }
                )
            except (KeyError, ValueError, TypeError):
                continue

    print(f"[Nexo Import] Subiendo {len(sightings)} resúmenes reales en lotes de {args.batch_size}...")
    aceptados = 0
    descartados = 0
    t0 = time.perf_counter()

    for i in range(0, len(sightings), args.batch_size):
        chunk = sightings[i : i + args.batch_size]
        st, res = api_call(
            args.base_url,
            "POST",
            "/api/v1/ingesta",
            {"session_minutes": 10 if i == 0 else 0, "dispositivos": chunk},
            token=token,
        )
        if st == 200:
            aceptados += res["aceptados"]
            descartados += res["descartados"]
        else:
            print(f"  ! Error en lote {i}: {st} {res}")

    elapsed = time.perf_counter() - t0
    print(f"  ✓ Carga lista en {elapsed:.2f} s: aceptados={aceptados}, descartados_gps={descartados}")

    st, wres = api_call(args.base_url, "POST", "/api/v1/monitor/procesar", {})
    print(f"  ✓ Worker ejecutado: {wres}")
    print("\n[Listo] Abre http://127.0.0.1:8000/monitor para ver tu recorrido real en el mapa.")


if __name__ == "__main__":
    main()
