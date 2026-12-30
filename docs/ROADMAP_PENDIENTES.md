# Roadmap y Pendientes Vigentes — **Nexo**

Última actualización: 2026-12-30

## ✅ Completado hasta ahora
- Rebranding oficial **CACHAR → Nexo** + Kit de Marca (`#0B132B` / `#00C2A8`).
- Backend **FastAPI + PostgreSQL/PostGIS** desplegado en **Render Free + Supabase Free (`us-east-1`, PostGIS 3.3, RLS)**.
- **Nexo Monitor** en vivo (`X-Monitor-Key` desde UI, mapa dark OSM, filtro de zonas, ruta FIFO de 10 pts, `Ejecutar Worker`, gráficas 30d/12h, favicon oficial y conteo de `app_version`).
- **Piloto real activo:** `6` voluntarios (`5` enviando datos), **`6,246` lecturas reales**, **`110` dispositivos vistos por 2+ antenas distintas** (corte `2026-12-29`).
- **`Nexo Android 0.4.0`:** *Foreground Service*, GPS real, agregación cada 60 s con mediana de `RSSI`, URL HTTPS fija, *Refresh Token*, auto-subida y consentimiento de privacidad.
- **`Nexo Android 0.5.0`:** detección visible de BT/GPS apagados, registro/verificación real de dispositivos propios, escaneo adaptativo inteligente por ráfagas (*duty cycling*) y logo oficial.

---

## 🚀 Listo para compilar — **`Nexo v0.6.0`**
1. **Auth UX mejorada (`MainActivity.kt`):**
   - Campo **`Servidor (avanzado)` oculto** (URL HTTPS fija interna).
   - **Feedback inmediato y spinner** `"Conectando con Nexo…"` justo debajo de **`Entrar` / `Crear cuenta`** (verde en éxito, coral en error).
2. **Reporte real de `app_version` (`0.6.0-pilot`):**
   - Actualizados `versionCode = 6`, `versionName = "0.6.0-pilot"` y `APP_VERSION = "0.6.0-pilot"` para seguimiento en el Monitor.
3. **Mapa real de búsqueda `Extraviado` dentro de la app:**
   - Vista Leaflet/OSM modo oscuro integrada vía `WebView` con ruta histórica FIFO (hasta 10 pts) y círculo de confianza `±radio_metros`.
4. **Seguridad en búsqueda (`POST /api/v1/busqueda`):**
   - El backend ahora exige que el dispositivo exista en la cuenta del usuario y tenga **`is_verified == true`** antes de descontar puntos o devolver ubicaciones.
   - En la app, el botón **`Extraviado`** solo se habilita para equipos verificados.
5. **APK firmado (`release`):**
   - Generar desde Android Studio (`Build → Generate Signed Bundle / APK → APK`) para evitar bloqueos de *Play Protect / HyperOS* en equipos como **Xiaomi / POCO F7**.

---

## 📌 Pendientes Vigentes (para activar más adelante)
- **Ranking Top 10 dentro de la app (`v0.7.0`+):** temporada semanal/mensual con índice compuesto (*MACs únicas + zonas nuevas + días de racha*) y opción de perfil privado. *(Ya disponible en el Monitor para el piloto.)*
- **Recuperación de contraseña en la app (`v0.7.0`+):** botón **`¿Olvidaste tu contraseña?`** con código temporal por correo (**Resend Free** o **SMTP Google Workspace** `lemuslink.com.mx`). *(Durante el piloto ya existe restablecimiento seguro desde el Monitor con `X-Monitor-Key`.)*
- **Worker automático horario en producción:** configurar un cron gratuito externo que llame cada hora a `POST https://nexo-e0m0.onrender.com/api/v1/monitor/procesar` con el header `X-Monitor-Key` *(mientras tanto se ejecuta manualmente desde **`Ejecutar Worker`** en el Monitor)*.
- **Filtros de eficiencia en Worker:** detectar y etiquetar **balizas fijas** (TVs, focos, LEDs) y evaluar descartar señales muy débiles (`RSSI < -95 dBm`).
- **Dominio propio:** apuntar `api-nexo.lemuslink.com.mx` a Render mediante `CNAME`.
- **Calibración y legal:** definir constantes finales `TxPower` / `n`, validar disponibilidad de marca/dominio **Nexo** y publicar URLs de Términos y Política de Privacidad.
