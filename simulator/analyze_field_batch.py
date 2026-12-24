"""Analizador multi-archivo para capturas reales de campo de Nexo BLE PoC.

Procesa todas las capturas en una carpeta, calcula:
- Total de paquetes, tasa por segundo y ahorro real por deduplicación en ventana
- Proporción REAL en calle de MAC estable vs. MAC rotativa
- Dispositivos (por mac_hash) que reaparecen en múltiples capturas a lo largo del día
- Distribución RSSI (mín, p10, mediana, p90, máx)
- Dispositivos con mayor ruido/variabilidad RSSI y lecturas GATT de batería
"""

from __future__ import annotations

import collections
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def percentile(sorted_vals: list[int], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * pct
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac, 1)


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "field_data_2026_12_24"
    files = sorted(p for p in folder.iterdir() if p.is_file())

    per_file = []
    all_macs: dict[str, dict] = {}
    all_rssis: list[int] = []
    total_valid = 0
    total_battery_reads = 0
    window_dedup_count = 0  # 1 registro por (archivo, mac_hash)

    for fp in files:
        raw = fp.read_bytes().replace(b"\x00", b"").decode("utf-8", errors="replace")
        lines = [ln for ln in raw.splitlines() if ln.strip()]
        rows = []
        for ln in lines[1:]:
            parts = ln.split(",")
            if len(parts) >= 5 and parts[0].isdigit():
                rssi_str = parts[3].strip()
                if rssi_str.lstrip("-").isdigit():
                    rssi = int(rssi_str)
                    if -120 <= rssi <= 0:
                        rows.append((int(parts[0]), parts[1].strip(), parts[2].strip(), rssi, parts[4].strip().lower() == "true", parts[5].strip() if len(parts) > 5 else ""))

        if not rows:
            continue

        ts_min = min(r[0] for r in rows)
        ts_max = max(r[0] for r in rows)
        dur_s = round((ts_max - ts_min) / 1000.0, 2)
        file_macs = {}
        file_bat = 0
        for ts, mac, name, rssi, is_rand, bat in rows:
            all_rssis.append(rssi)
            if bat:
                file_bat += 1
                total_battery_reads += 1
            file_macs[mac] = is_rand
            entry = all_macs.setdefault(
                mac,
                {"count": 0, "is_rand": is_rand, "files": set(), "rssis": [], "has_name": False, "first_ts": ts, "last_ts": ts, "sample_type": ""},
            )
            entry["count"] += 1
            entry["files"].add(fp.name)
            entry["rssis"].append(rssi)
            entry["first_ts"] = min(entry["first_ts"], ts)
            entry["last_ts"] = max(entry["last_ts"], ts)
            if name and name != "(Sin nombre)":
                entry["has_name"] = True
                # Clasificación genérica sin exponer nombres personales
                nl = name.lower()
                if "tv" in nl or "samsung" in nl or "lg " in nl:
                    entry["sample_type"] = "SmartTV/Pantalla"
                elif "band" in nl or "watch" in nl or "fit" in nl:
                    entry["sample_type"] = "Wearable"
                elif "bud" in nl or "airpod" in nl or "wh-" in nl or "head" in nl:
                    entry["sample_type"] = "Audífonos"
                elif "ty" == nl or "melk" in nl or "led" in nl:
                    entry["sample_type"] = "IoT/LED fijo"
                elif "poco" in nl or "galaxy" in nl or "iphone" in nl or "redmi" in nl or "honor" in nl:
                    entry["sample_type"] = "Smartphone/Wearable"
                elif not entry["sample_type"]:
                    entry["sample_type"] = "Nombrado"

        total_valid += len(rows)
        window_dedup_count += len(file_macs)
        rand_f = sum(1 for v in file_macs.values() if v)
        stab_f = len(file_macs) - rand_f
        t_label = datetime.fromtimestamp(ts_min / 1000.0, tz=timezone.utc).astimezone().strftime("%H:%M:%S")
        per_file.append(
            {
                "archivo": fp.name.replace("Nexo BLE PoC — Registro de ", ""),
                "hora_local": t_label,
                "duracion_s": dur_s,
                "paquetes": len(rows),
                "pkt_seg": round(len(rows) / max(0.1, dur_s), 1),
                "unicos": len(file_macs),
                "estables": stab_f,
                "rotativas": rand_f,
                "pct_estables": round(100.0 * stab_f / max(1, len(file_macs)), 1),
                "baterias_gatt": file_bat,
            }
        )

    # Analizar SOLO las 13 capturas de calle (excluyendo Campo0_casa_madrugada)
    street_macs: dict[str, dict] = {}
    for fp in files:
        if fp.name.startswith("Campo0_"):
            continue
        raw = fp.read_bytes().replace(b"\x00", b"").decode("utf-8", errors="replace")
        for ln in raw.splitlines()[1:]:
            parts = ln.split(",")
            if len(parts) >= 5 and parts[0].isdigit() and parts[3].strip().lstrip("-").isdigit():
                mac = parts[1].strip()
                is_rand = parts[4].strip().lower() == "true"
                e = street_macs.setdefault(mac, {"is_rand": is_rand, "files": set(), "count": 0})
                e["files"].add(fp.name)
                e["count"] += 1

    all_rssis.sort()
    total_unique = len(all_macs)
    total_rand = sum(1 for v in all_macs.values() if v["is_rand"])
    total_stable = total_unique - total_rand

    street_unique = len(street_macs)
    street_rand = sum(1 for v in street_macs.values() if v["is_rand"])
    street_stable = street_unique - street_rand

    recurring = []
    for mac, e in sorted(all_macs.items(), key=lambda kv: (-len(kv[1]["files"]), -kv[1]["count"])):
        if len(e["files"]) >= 2:
            span_min = round((e["last_ts"] - e["first_ts"]) / 60000.0, 1)
            recurring.append(
                {
                    "mac_hash": mac,
                    "capturas": len(e["files"]),
                    "paquetes": e["count"],
                    "estable": not e["is_rand"],
                    "lapso_min": span_min,
                    "rssi_min": min(e["rssis"]),
                    "rssi_max": max(e["rssis"]),
                    "tipo": e["sample_type"] or ("Con nombre" if e["has_name"] else "Sin nombre"),
                }
            )

    summary = {
        "archivos_analizados": len(per_file),
        "paquetes_validos_total": total_valid,
        "resumenes_tras_dedup_por_captura": window_dedup_count,
        "reduccion_trafico_pct": round(100.0 * (1.0 - window_dedup_count / max(1, total_valid)), 1),
        "baterias_gatt_leidas": total_battery_reads,
        "global_macs": {
            "unicas": total_unique,
            "estables": total_stable,
            "rotativas": total_rand,
            "pct_estables": round(100.0 * total_stable / max(1, total_unique), 1),
        },
        "solo_calle_hoy_macs": {
            "unicas": street_unique,
            "estables": street_stable,
            "rotativas": street_rand,
            "pct_estables": round(100.0 * street_stable / max(1, street_unique), 1),
        },
        "rssi_distribucion": {
            "min": all_rssis[0] if all_rssis else 0,
            "p10": percentile(all_rssis, 0.10),
            "mediana": percentile(all_rssis, 0.50),
            "p90": percentile(all_rssis, 0.90),
            "max": all_rssis[-1] if all_rssis else 0,
        },
        "recurrentes_en_multiples_capturas": recurring[:20],
        "por_captura": per_file,
    }

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
