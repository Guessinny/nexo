# Prueba de Campo Ciudad #02 — **HONOR ELI-NX9**

**Fecha:** 2026-12-24  
**Rango horario:** `10:04 a. m.` a `12:37 p. m.` (más captura de casa `00:11 a. m.`)  
**Archivos analizados:** 14 (`13` de calle en `Datos Nexo` + `1` de madrugada)  
**Paquetes válidos totales:** **10,167** (`1,064` `mac_hash` únicos; `1,051` solo en calle)  
**Script:** `simulator/analyze_field_batch.py`

> **Privacidad:** los archivos crudos locales (`simulator/field_data_2026_12_24/`) quedaron excluidos de Git (`.gitignore`) y este reporte no almacena nombres Bluetooth de terceros.

---

## 1. Hallazgo Principal: la calle real es mejor de lo que asumimos

| Captura única | Hora local | Duración | Paquetes | Tasa (`pkt/s`) | Únicos | `MAC estable` | `MAC rotativa` | `% estable` |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Campo0` *(casa)* | `00:11:37` | `12.26 s` | 702 | 57.3 | 16 | 12 | 4 | **75.0%** |
| `Campo1` | `10:04:35` | `13.72 s` | 728 | 53.1 | 28 | 20 | 8 | **71.4%** |
| `Campo2` | `10:43:31` | `5.54 s` | 736 | **132.9** | 51 | 31 | 20 | **60.8%** |
| `Campo3` | `11:13:44` | `6.32 s` | 725 | 114.7 | 207 | 110 | 97 | **53.1%** |
| `Campo4` *(dup. en 5–10)* | `11:26:57` | `5.82 s` | 728 | 125.1 | 204 | 114 | 90 | **55.9%** |
| `Campo11` *(dup. en 12)* | `12:20:55` | `6.62 s` | 724 | 109.4 | **292** | 140 | 152 | **47.9%** |
| `Campo13` *(dup. en 14)* | `12:37:09` | `6.32 s` | 730 | 115.5 | **302** | 171 | 131 | **56.6%** |

- **Proporción real en calle:** **`53.5%` de MACs estables** (`562` de `1,051`), mejor que el supuesto conservador inicial (`40%`).
- **Densidad real:** hasta **`302` dispositivos únicos en `6.3 segundos`** en zonas concurridas.
- **Distribución real de `RSSI` (`10,167` paquetes):** mín `-101` · **p10 `-93`** · **mediana `-80 dBm`** · **p90 `-64`** · máx `-31 dBm`.

---

## 2. Dos bugs reales detectados en el PoC (`0.1.0-poc`)

1. **Buffer fijo sin limpiar al exportar:** `Campo4–10` contienen el mismo bloque de `11:26:57`, `Campo11–12` el de `12:20:55` y `Campo13–14` el de `12:37:09`. Al llegar al tope de `3,000` filas, el PoC seguía exportando el inicio del buffer.
2. **Corte a `40,000` caracteres (`EXTRA_TEXT`):** con `109–133 pkt/s` en calle, ese tope se llena en apenas **`5.5 a 6.6 segundos`**.

*(También es normal que `baterias_gatt_leidas` sea `0`: en la calle nadie pulsa "Leer GATT" manualmente sobre dispositivos ajenos.)*

---

## 3. ¿Por qué NO se subieron estos CSV a `raw_sightings`?

El PoC actual (`0.1.0-poc`) no incluía **GPS (`lat`/`lon`, `precision_gps`)**. Insertar registros con coordenadas inventadas contaminaría los datos reales y el mapa del Monitor.

---

## 4. Mejoras exactas para la siguiente versión de la app (`0.2.0`)

1. **Agregar GPS real** (*Fused Location Provider*) a cada detección.
2. **Agregación local en ventana** (1 resumen por `mac_hash` cada ventana con **mediana de RSSI**, reduciendo tráfico **> 73–97%**).
3. **Limpiar buffer** tras exportar o recibir `HTTP 200 OK` (historia `B.5`).
4. **Exportar archivo real con `FileProvider`** (adiós al corte de `40,000` bytes).
5. **Enviar lotes reales a `POST /api/v1/ingesta`** para ver tus recorridos reales iluminando **Nexo Monitor**.
6. **Filtrado de ruido/balizas fijas en Worker** + **descartar señales `RSSI < -93 dBm`** si se busca mejorar precisión.
