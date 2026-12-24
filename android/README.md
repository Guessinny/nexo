# App Android — Nexo BLE PoC (Sprint 4)

Proyecto mínimo en **Kotlin + Jetpack Compose** con la identidad visual oficial de **Nexo** (`#0B132B` / `#00C2A8`), diseñado para validar el **Riesgo #1** en teléfonos reales antes de construir la app completa (Sprint 5).

## Qué incluye esta prueba de concepto
1. **Escáner BLE:** lista dispositivos cercanos en vivo con `RSSI`, `mac_hash` (SHA-256), conteo de detecciones y heurística **MAC estable vs. MAC aleatoria rotativa**.
2. **Lectura de batería GATT (`C.3`):** consulta la característica oficial `0x180F / 0x2A19` en dispositivos que la expongan.
3. **Exportación CSV:** guarda hasta 3,000 lecturas de campo para comparar con nuestro simulador.
4. **Radar Hot/Cold (`D.7`):** indicador circular dinámico en vivo con *sliders* para calibrar **`TxPower`** y el factor ambiental **`n`** en interiores vs. calle.
5. **Desafío-Respuesta (`C.2`):** prueba local con código temporal `NEXO-XXXXXX`.

## Cómo abrirlo y probarlo en tu teléfono real (15 minutos)
1. Abre **Android Studio** → **Open** → selecciona `C:\Users\guess\.gemini\antigravity\scratch\nexo\android`.
2. Espera a que termine **Gradle Sync** (la primera vez descargará dependencias de Android/Compose).
3. En tu teléfono Android: activa **Opciones de desarrollador** y **Depuración USB** y conéctalo por cable.
4. Presiona **Run (▶)** en Android Studio.
5. **Protocolo sugerido de campo:**
   - Prueba con **2–3 dispositivos reales** (audífonos, bocina, reloj).
   - Anota cuántos muestran **`MAC estable`** vs **`MAC rotativa`**.
   - Coloca el dispositivo a **1 metro** y ajusta `TxPower` para calibrar el radar **Hot/Cold**.
   - Camina a **5 m, 10 m y 20 m** (interior y exterior) y exporta el **CSV** para ajustar las constantes del backend.
