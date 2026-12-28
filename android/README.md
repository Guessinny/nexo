# App Android — Nexo BLE **0.3.0** (Sync directo a API)

Proyecto en **Kotlin + Jetpack Compose** compatible con **Android Studio 2023.2 (Iguana)** (`AGP 8.3.2`, `Gradle 8.4`, `Kotlin 1.9.22`, `compileSdk 34`).

## Novedades de `0.3.0`
- **Pestaña `Nube` (`NexoApiClient.kt`):**
  - Registro / login JWT (`Authorization: Bearer <token>`) y activación automática de Antena (`+500 pts`).
  - Subida por lotes (`400` resúmenes/petición) directo a **`POST /api/v1/ingesta`**.
  - Limpieza automática del buffer local únicamente tras recibir **`HTTP 200 OK`** *(historia `B.5`)* — **adiós a exportar CSV manualmente a Drive**.
- Conserva todas las mejoras de `0.2.0`: *Foreground Service*, GPS real sin GMS, agregación cada `60 s` con mediana de `RSSI`, *throttling* de UI (`1 vez/seg`), Radar **Hot/Cold** y `FileProvider` CSV.

## Cómo sincronizar desde tu móvil contra Docker local
1. En tu PC ejecuta `ipconfig` para ver tu IP local (ej. `192.168.1.45`).
2. Conecta tu teléfono al **mismo Wi-Fi que tu PC**.
3. Abre **Nexo BLE 0.3 → Nube**, pon `http://TU_IP_LOCAL:8000`, inicia sesión y pulsa **Subir ahora y limpiar buffer**.
4. Recarga **`http://127.0.0.1:8000/monitor`** en tu PC y verás tus nuevas lecturas al instante.
