# Roadmap y Pendientes Vigentes — **Nexo**

Última actualización: 2026-12-29

## ✅ Completado hasta ahora
- Rebranding oficial **CACHAR → Nexo** + Kit de Marca (`#0B132B` / `#00C2A8`).
- Backend **FastAPI + PostgreSQL/PostGIS** desplegado en **Render Free + Supabase Free (`us-east-1`, PostGIS 3.3, RLS)**.
- **Nexo Monitor** en vivo (`X-Monitor-Key` desde UI, mapa dark OSM, filtro de zonas, ruta FIFO de 10 pts, `Ejecutar Worker`, gráficas 30d/12h).
- **Piloto real activo:** `6` voluntarios (`5` enviando datos), **`2,962` lecturas reales**, **`70` dispositivos vistos por 2+ antenas distintas**.
- **`Nexo Android 0.4.0`:** *Foreground Service*, GPS real, agregación cada 60 s con mediana de `RSSI`, URL HTTPS fija, *Refresh Token*, auto-subida y consentimiento de privacidad.

---

## 🎯 Próxima versión — **`Nexo Android 0.5.0`**
1. **Detección visible de Bluetooth y GPS apagados:**
   - Diálogo claro en pantalla al pulsar **`Iniciar Antena`** si Bluetooth o Ubicación están apagados.
   - Botón directo **`Activar Bluetooth`** (`BluetoothAdapter.ACTION_REQUEST_ENABLE`) y acceso a ajustes de Ubicación.
2. **Registro real y verificación de dispositivos propios en la nube:**
   - Conectar formulario **`Registrar dispositivo`** (`Alias` + `mac_hash` desde escaneo) a **`POST /api/v1/dispositivos`**.
   - Conectar pestaña **`Desafío`** a **`POST /api/v1/dispositivos/{id}/challenge`** y **`/verify`** (para que equipos como los audífonos *Shokz* aparezcan en el Monitor como verificados).
   - Lista de **`Mis Dispositivos`** + botón **`Reportar Extraviado`** (`POST /api/v1/busqueda`).
3. **Optimización inteligente de batería (escaneo adaptativo por ráfagas / *duty cycling*):**
   - **Estático / pasivo (`< 1.5 km/h` por 5+ min):** ráfaga BLE de `10 s` cada `3–5 min` + GPS en bajo consumo (evita gastar batería toda la noche/oficina).
   - **Caminando (`1.5–12 km/h`):** ráfaga de `12 s` cada `60–90 s`.
   - **Auto / transporte (`> 12 km/h`):** ráfaga de `15 s` cada `25–35 s` para no perder dispositivos al pasar rápido.
   - **Protección batería baja (`< 15%`):** pasar a modo ultra-ahorro automáticamente.
4. **Identidad visual oficial (app + Monitor):**
   - Ícono adaptativo oficial de **Nexo** (`nexo_app_icon.jpg`) en el launcher Android.
   - **Favicon** de **Nexo** en la pestaña del navegador para `monitor.html`.
5. **APK firmado (`release`):**
   - Evitar bloqueos de *Play Protect / HyperOS* en equipos como **Xiaomi / POCO F7**.

---

## 📌 Pendientes Vigentes (para activar más adelante)
- **Worker automático horario en producción:** configurar un cron gratuito externo que llame cada hora a `POST https://nexo-e0m0.onrender.com/api/v1/monitor/procesar` con el header `X-Monitor-Key` *(mientras tanto se ejecuta manualmente desde **`Ejecutar Worker`** en el Monitor)*.
- **Filtros de eficiencia en Worker:** detectar y etiquetar **balizas fijas** (TVs, focos, LEDs) y evaluar descartar señales muy débiles (`RSSI < -95 dBm`).
- **Dominio propio:** apuntar `api-nexo.lemuslink.com.mx` a Render mediante `CNAME`.
- **Calibración y legal:** definir constantes finales `TxPower` / `n`, validar disponibilidad de marca/dominio **Nexo** y publicar URLs de Términos y Política de Privacidad.
