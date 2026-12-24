# App Android — Nexo BLE **0.2.0** (Field Ready)

Proyecto en **Kotlin + Jetpack Compose** compatible con **Android Studio 2023.2 (Iguana)** (`AGP 8.3.2`, `Gradle 8.4`, `Kotlin 1.9.22`, `compileSdk 34`).

## Mejoras de `0.2.0` (basadas en la prueba real en calle)
1. **Foreground Service (`NexoAntennaService`):** notificación persistente para evitar cierres agresivos de **Android / HONOR MagicOS** al apagar la pantalla.
2. **GPS real (`LocationManager`):** adjunta `lat`, `lon` y `precision_gps` sin depender de Google Play Services.
3. **Persistencia local en disco (`FieldStore`):** guarda en `filesDir/exports/nexo_field_v2.csv` resúmenes cada **60 s** (1 fila por `mac_hash` con **mediana de `RSSI`** y conteo de muestras, **sin nombres personales**).
4. **Throttling de UI (1 vez/seg)** y modo **`BALANCED`** en segundo plano (`LOW_LATENCY` solo en pestaña **Radar Hot/Cold**).
5. **Radar suavizado:** mediana móvil de 5 muestras para evitar saltos de `±13 dB`.
6. **Exportación CSV real (`FileProvider`)** sin el corte de `40,000` bytes + botón **Limpiar** para evitar duplicados.

## Cómo instalarlo en tu móvil
1. Abre `C:\Users\guess\.gemini\antigravity\scratch\nexo\android` en **Android Studio**.
2. Pulsa **Sync** (`↻`) y luego **Run (▶)** con tu teléfono conectado.
3. Acepta permisos de **Bluetooth**, **Ubicación** y **Notificaciones**.
4. *(Tip HONOR)* En *Ajustes → Batería → Inicio de aplicaciones*, pon **Nexo BLE 0.2** en **Manual** con **Ejecutar en segundo plano** activo.
