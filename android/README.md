# App Android — **Nexo `0.4.0`** (Lista para Piloto Cerrado)

Compatible con **Android Studio 2023.2 (Iguana)** (`AGP 8.3.2`, `Gradle 8.4`, `Kotlin 1.9.22`, `compileSdk 34`).

## Novedades de `0.4.0`
- **URL HTTPS oficial preconfigurada:** `https://nexo-e0m0.onrender.com` (`usesCleartextTraffic="false"`).
- **Renovación automática de sesión (*Refresh Token*):** cuando el JWT expira tras 30 min, se renueva solo sin volver a pedir contraseña.
- **Auto-subida periódica en segundo plano:** configurable (`15 min`, `30 min` o `Manual`) dentro de la pestaña **`Nube`**, con timeout amplio (`60 s`) para despertar Render Free.
- **Pantalla de privacidad / consentimiento (*opt-in*):** informa claramente que solo se sube `mac_hash` anónimo + GPS y permite detener/desinstalar en cualquier momento.

## Cómo generar el `.apk` para compartir con tus primeros voluntarios
1. Abre `C:\Users\guess\.gemini\antigravity\scratch\nexo\android` en **Android Studio**.
2. Pulsa **Sync** (`↻`) para que quede en verde.
3. En el menú superior: **Build → Build Bundle(s) / APK(s) → Build APK(s)**.
4. Cuando termine, pulsa **`locate`** en el aviso inferior — ahí encontrarás **`app-debug.apk`**, listo para renombrar a **`Nexo-v0.4.0.apk`** y compartir por WhatsApp o Google Drive.
5. Instrucciones simples para tus voluntarios:
   - Instalar el `.apk` *(permitir "Instalar apps desconocidas" la primera vez)*.
   - Aceptar el aviso de privacidad → pestaña **`Nube`** → **Crear cuenta** *(reciben +500 pts)*.
   - Pestaña **`Antena`** → **Iniciar Antena** *(listo, auto-subida cada 15 min)*.
