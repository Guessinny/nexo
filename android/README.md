# App Android — **Nexo `0.5.0`** (Piloto Inteligente)

Compatible con **Android Studio 2023.2 (Iguana)** (`AGP 8.3.2`, `Gradle 8.4`, `Kotlin 1.9.22`, `compileSdk 34`).

## Novedades de `0.5.0`
1. **Ahorro inteligente de batería (*duty cycling* adaptativo):**
   - **Estático (`< 1.5 km/h` por 5+ min):** ráfaga BLE de `10 s` cada `3 min` + GPS en bajo consumo (`3 min`).
   - **Caminando (`1.5–12 km/h`):** ráfaga de `12 s` cada `75 s`.
   - **En ruta (`> 12 km/h`):** ráfaga de `15 s` cada `30 s`.
   - **Batería baja (`< 15%`):** ráfaga de `10 s` cada `8 min`.
   - **Radar Hot/Cold:** escaneo continuo `LOW_LATENCY` únicamente mientras miras esa pestaña.
2. **Aviso claro de Bluetooth y GPS apagados** con botón directo **`Activar Bluetooth`** y acceso a **Ubicación**.
3. **Pestaña `Equipos` conectada a Supabase/Render:**
   - Botón **`+ Registrar`** desde cada tarjeta en **`Antena`**.
   - **Verificación real `Desafío-Respuesta`** (`NEXO-XXXXXX` generado en el servidor → aparece como `Verificado` en el Monitor).
   - Botón **`Extraviado`** (`POST /api/v1/busqueda`: ruta + Área de Confianza o reembolso 90 pts + Alerta Activa 10 días).
4. **Ícono oficial de Nexo** en el launcher de Android + **auto-subida por defecto cada `30 min`** (`15m / 30m / 60m / Manual`).

## Cómo actualizar el `.apk`
1. Abre `C:\Users\guess\.gemini\antigravity\scratch\nexo\android` en **Android Studio** → **Sync (`↻`)**.
2. **Build → Build Bundle(s) / APK(s) → Build APK(s)** → pulsa **`locate`**.
3. Renombra `app-debug.apk` a **`Nexo-v0.5.0.apk`** y compártelo (tus voluntarios con `0.4.0` solo pulsan **Actualizar** y conservan su cuenta y puntos).
