# App Android — **Nexo `0.6.0`** (Piloto Inteligente)

Compatible con **Android Studio 2023.2 (Iguana)** (`AGP 8.3.2`, `Gradle 8.4`, `Kotlin 1.9.22`, `compileSdk 34`).

## Novedades de `0.6.0`
1. **Login / Registro más claro (sin campo de servidor):**
   - Se ocultó la línea editable **`Servidor (avanzado)`** (URL HTTPS fija interna).
   - Spinner + mensaje **`"Conectando con Nexo…"`** y banner de éxito/error **justo debajo** de los botones **`Entrar`** / **`Crear cuenta`**.
   - Validación de campos vacíos antes de enviar.
2. **Reporte de versión instalada (`0.6.0-pilot`):**
   - `versionCode = 6`, `versionName = "0.6.0-pilot"`, `APP_VERSION = "0.6.0-pilot"` para seguimiento en el Monitor.
3. **Mapa real de búsqueda `Extraviado` dentro de la app:**
   - Vista oscura Leaflet/OpenStreetMap vía `WebView` con la **ruta histórica FIFO** (hasta 10 pts) y el **círculo de confianza** `±radio_metros`.
4. **Seguridad en búsquedas:**
   - El botón **`Extraviado`** solo se habilita para equipos verificados (y el backend valida `is_verified == true` antes de cobrar puntos).

## Cómo generar el `.apk` firmado (`release`)
1. Abre `C:\Users\guess\.gemini\antigravity\scratch\nexo\android` en **Android Studio** → **Sync (`↻`)** (ícono del elefante).
2. **Build → Generate Signed Bundle / APK… → APK**.
3. Crea o selecciona tu llave (`.jks`) **fuera del repo**, elige **`release`** y genera el APK.
4. Renombra `app-release.apk` a **`Nexo-v0.6.0.apk`** y compártelo con los voluntarios.
