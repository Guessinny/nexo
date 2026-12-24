# Prueba de Campo BLE #01 — **HONOR ELI-NX9**

**Fecha:** 2026-12-24  
**Duración de captura:** `12.26 s`  
**Fuente:** `Nexo BLE PoC — Registro de Campo.csv` (`702` registros válidos)  
**Analizador:** `simulator/analyze_ble_csv.py`

## 1. Métricas reales obtenidas

| Métrica | Valor real |
| --- | :---: |
| **Paquetes crudos capturados** | **702** (`57.3 paquetes/seg` en `SCAN_MODE_LOW_LATENCY`) |
| **Dispositivos únicos** | **16** |
| **Con `MAC estable`** | **12 (75.0%)** *(incluye `Redmi Smart Band 2 E18C`, TV Samsung, IoT Tuya)* |
| **Con `MAC rotativa`** | **4 (25.0%)** *(incluye `MELK-OA10 BE`)* |
| **Reducción al agrupar por `mac_hash` (1 resumen/ventana)** | **97.7%** (`702 → 16` registros) |

## 2. Variabilidad real de `RSSI` (ruido por rebotes / cuerpo)

| Dispositivo | Muestras | `RSSI` mín / máx | Promedio | Lectura clave |
| --- | :---: | :---: | :---: | --- |
| `MELK-OA10 BE` | 177 | `-87` / `-60 dBm` | `-69.3 dBm` | Salto de **27 dB** en dispositivo fijo |
| `[TV] Samsung 7 Series (55)` | 148 | `-61` / `-48 dBm` | `-52.3 dBm` | Salto de **13 dB** (baliza fija) |
| `Redmi Smart Band 2 E18C` | 11 | `-55` / `-42 dBm` | `-46.3 dBm` | Salto de **13 dB** — wearable objetivo real |
| `(Sin nombre) 85c85b60...` | 95 | `-39` / `-31 dBm` | `-33.1 dBm` | Muy cercano (< 1 m) |
| `TY` (`7de8ee...` / `c91b7b...`) | 60 / 17 | `-87..-72` / `-91..-83` | `-77.7` / `-87.4` | Dispositivos IoT fijos |
| `POCO X6 Pro 5G de Alan` | 5 | `-91` / `-83 dBm` | `-86.8 dBm` | Confirma regla de **NO enviar nombres** en `/ingesta` |

## 3. Cambios de diseño confirmados para Sprint 5

1. **Agregación local obligatoria:** agrupar por `mac_hash` en el teléfono antes de subir (1 resumen por ventana usando **mediana de RSSI**), reduciendo tráfico **> 97%**.
2. **Suavizado de señal (mediana / media móvil):** aplicar filtro de 5 muestras en el **Radar Hot/Cold** para evitar que saltos de `±13 dB` hagan brincar la distancia en metros.
3. **Separar modos de escaneo:** `LOW_POWER` / `BALANCED` en segundo plano (Antena Móvil); `LOW_LATENCY` **solo** en pantalla **Radar Hot/Cold**.
4. **Detección de balizas fijas:** marcar en el Worker los `mac_hash` que nunca se mueven durante días (TVs, focos, tiras LED) para no gastar almacenamiento inútil.
5. **Privacidad confirmada:** la ingesta nunca envía el nombre Bluetooth del dispositivo, únicamente `mac_hash`.
6. **Exportación real de CSV:** usar `FileProvider` en lugar de `EXTRA_TEXT` truncado a 40,000 caracteres.
