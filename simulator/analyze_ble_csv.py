"""Analizador rápido de logs CSV exportados desde Nexo BLE PoC (Android)."""

from __future__ import annotations

import collections
import sys
from pathlib import Path


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Uso: python analyze_ble_csv.py <ruta_csv>")

    p = Path(sys.argv[1])
    raw = p.read_bytes().replace(b"\x00", b"").decode("utf-8", errors="replace")
    lines = [ln for ln in raw.splitlines() if ln.strip()]
    if not lines:
        raise SystemExit("Archivo vacío.")

    rows = []
    for ln in lines[1:]:
        parts = ln.split(",")
        if len(parts) >= 5 and parts[0].isdigit():
            rows.append(parts)

    ts = [int(r[0]) for r in rows]
    duration_s = round((max(ts) - min(ts)) / 1000.0, 2) if ts else 0.0

    by_mac: dict[str, list[list[str]]] = collections.defaultdict(list)
    for r in rows:
        by_mac[r[1]].append(r)

    rand_macs = sum(1 for rs in by_mac.values() if rs[-1][4].strip().lower() == "true")
    stable_macs = len(by_mac) - rand_macs

    print(f"ARCHIVO: {p}")
    print(f"LINEAS_TOTAL: {len(lines)} | REGISTROS_VALIDOS: {len(rows)}")
    print(f"DURACION_CAPTURA_S: {duration_s}")
    print(f"DISPOSITIVOS_UNICOS: {len(by_mac)} | MAC_ESTABLE: {stable_macs} ({100*stable_macs/max(1,len(by_mac)):.1f}%) | MAC_ROTATIVA: {rand_macs} ({100*rand_macs/max(1,len(by_mac)):.1f}%)")
    print(f"TASA_CRUDA_POR_SEG: {len(rows)/max(0.1, duration_s):.1f} paquetes/seg")
    print("--- DISPOSITIVOS DETECTADOS ---")
    for mac, rs in sorted(by_mac.items(), key=lambda kv: -len(kv[1])):
        rssis = [int(r[3]) for r in rs if r[3].lstrip("-").isdigit()]
        if not rssis:
            continue
        names = sorted({r[2].strip() for r in rs if r[2].strip() and r[2].strip() != "(Sin nombre)"})
        name_str = names[0] if names else "(Sin nombre)"
        bat = next((r[5].strip() for r in reversed(rs) if len(r) > 5 and r[5].strip()), "-")
        is_rand = rs[-1][4].strip().lower()
        avg_rssi = sum(rssis) / len(rssis)
        print(f"{mac} | n={len(rs):4d} | rand={is_rand:5s} | rssi=[{min(rssis):4d}, {max(rssis):4d}] avg={avg_rssi:5.1f} | bat={bat:>4s} | {name_str[:42]}")


if __name__ == "__main__":
    main()
