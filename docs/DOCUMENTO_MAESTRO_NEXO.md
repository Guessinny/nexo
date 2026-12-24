# 🚀 DOCUMENTO MAESTRO DE DESARROLLO - NEXO

**Versión:** 3.2 (Rebranding Nexo + Stack MVP y Plan de Validación Aprobados)
**Estado:** Stack aprobado — listo para planificar e iniciar Etapa 1
**Nombre del Proyecto:** **Nexo** *(anteriormente CACHAR)* — Red colaborativa de localización Bluetooth
**Logotipo Oficial:** `assets/logos/nexo_logo_oficial_claro.jpg` y `nexo_logo_oficial_oscuro.jpg` (Monograma geométrico `N` minimalista con canal diagonal y punto nodo `#00C2A8` sobre `#0B132B`). Ver `docs/IDENTIDAD_DE_MARCA_NEXO.md`.

---

## 1. VISIÓN GENERAL DE LA APLICACIÓN MÓVIL Y PROBLEMA QUE RESUELVE

### 1.1. Visión General
**Nexo** es una aplicación móvil y plataforma en la nube que conforma una **red colaborativa y descentralizada de localización de dispositivos Bluetooth (BT)**. Cualquier smartphone con la app instalada puede actuar como una **"Antena Móvil"** pasiva que detecta señales Bluetooth cercanas y las reporta de forma anónima a la nube.

### 1.2. Problema que Resuelve
Actualmente, los ecosistemas de rastreo existentes (como Apple Find My o Samsung SmartThings) suelen ser cerrados a sus propias marcas de hardware y requieren la compra de *tags* propietarios. Cuando un usuario pierde un dispositivo Bluetooth genérico (audífonos, relojes inteligentes, bocinas, *trackers* de terceros), carece de una red comunitaria abierta y segura que le ayude a reconstruir la trayectoria del objeto y encontrarlo.

### 1.3. Propuesta de Valor y Pilares del Sistema
1. **Confidencialidad y Seguridad:** Uso de hashing avanzado para contraseñas y direcciones MAC (`mac_hash`), Autenticación Multi-Factor (MFA) y protocolo de validación de propiedad **Desafío-Respuesta** para evitar el rastreo no autorizado de terceros.
2. **Economía Colaborativa (Sistema de Puntos):** Los usuarios que activan su dispositivo como **Antena Móvil** reciben Puntos en la nube por su contribución (tiempo activo + registros únicos aportados).
3. **Precisión por Multilateración Ponderada:** En lugar de depender de una sola lectura GPS imprecisa, el servidor agrupa múltiples reportes cercanos en el tiempo y calcula un **Centroide Ponderado** usando la intensidad de señal (`RSSI`), entregando una ruta histórica y un **Área de Confianza (Polígono de Error)**.

---

## 2. USUARIOS OBJETIVO Y PRINCIPALES CASOS DE USO

### 2.1. Perfiles de Usuario (Personas)
1. **Usuario Colaborador ("Antena Móvil"):** Usuario que mantiene activa la función de escaneo Bluetooth en segundo plano mientras se desplaza. Busca acumular Puntos para realizar búsquedas gratuitas en caso de extravío propio y participar en campañas de gamificación (ej. cobertura de "zonas frías").
2. **Usuario Cliente / Buscador:** Usuario que ha extraviado un dispositivo Bluetooth propio registrado y utiliza sus Puntos acumulados (o comprados en la Etapa 2) para consultar su última ruta y ubicarlo.
3. **Usuario No Colaborador (De Pago - Etapa 2):** Usuario que prefiere no activar la Antena Móvil (por ahorro de batería/datos o preferencia personal), pero adquiere paquetes de Puntos mediante compras *in-app* para usar el servicio de búsqueda cuando lo necesita.
4. **Propietario de Hardware Nexo (Etapa 3):** Usuario que adquiere los Tags Bluetooth oficiales de la marca Nexo para adherirlos a objetos sin Bluetooth nativo (llaves, mochilas, mascotas).

### 2.2. Principales Casos de Uso
* **Registro y Seguridad:** Crear cuenta con nickname/email, activar MFA (TOTP/Email) y gestionar bloqueos por intentos fallidos.
* **Contribución Pasiva (Antena Móvil):** Activar/desactivar el escaneo BT dinámico según velocidad, elegir política de envío de datos (Solo Wi-Fi, Periódico, Tiempo Real), recibir acreditación de Puntos y purgar los datos locales tras confirmación del servidor.
* **Registro y Validación de Dispositivos Propios:** Registrar un dispositivo por su MAC y alias, demostrar posesión legítima mediante el asistente de **Desafío-Respuesta** (renombrado temporal BT) y consultar nivel de batería (vía GATT).
* **Reporte de Extravío y Consulta de Ruta:** Marcar un dispositivo como extraviado (costo: 100 Puntos), visualizar los últimos 10 puntos históricos (cola FIFO) en un mapa y el Área de Confianza alrededor del último punto.
* **Gestión de Alertas y Reembolsos:** Si no hay resultados iniciales, recibir reembolso automático de 90 Puntos y optar por activar una "Alerta Activa" por 10 días (costo neto: 10 Puntos).
* **Búsqueda Final de Proximidad (Hot/Cold):** Una vez dentro del Área de Confianza física, activar el radar RSSI local en el teléfono para guiar al usuario en los últimos metros.
* **Compra de Paquetes de Puntos (Etapa 2):** Adquirir saldo vía Google Play Billing / Apple StoreKit.
* **Registro de Tags Oficiales Nexo (Etapa 3):** Validar prefijo OUI de la MAC y otorgar bono inicial de 200 Puntos.

---

## 3. TODAS LAS FASES DEL PROYECTO (FUNCIONALIDADES, ENTREGABLES Y PRIORIDADES)

### 🚀 Etapa 1: Crecimiento, Confianza y MVP (Prioridad Alta - Inmediata)
* **Objetivo:** Construir la masa crítica de datos y validar la seguridad y precisión de la red antes de monetizar.
* **Métricas de Éxito para pasar a Etapa 2:**
  * Alcanzar **50,000 usuarios activos** como "Antena Móvil" en 3 meses.
  * Lograr que el Mapa de Cobertura muestre una **probabilidad de hallazgo > 70%** en las 3 ciudades principales objetivo.
* **Estrategia de Incentivos Iniciales:** Consultas gratuitas ilimitadas durante la etapa inicial, Bono de Bienvenida de 500 Puntos al activar la Antena Móvil, campañas de *Geo-Targeting* y gamificación 2x/3x Puntos en "zonas frías".
* **Historias de Usuario Incluidas:**
  * **Módulo A (Autenticación y Seguridad - App/Backend):**
    * `A.1` Registro con nickname y email (Hashing Bcrypt/Argon2, JWT + Refresh Tokens).
    * `A.2` Activación de Autenticación Multi-Factor (MFA vía TOTP / Email).
    * `A.3` Política de bloqueo temporal (15 min) tras 5 intentos fallidos.
    * `A.4` Módulo "Acerca de" (Versión, Términos, Política de Privacidad, Contacto Soporte vía `mailto:`).
  * **Módulo B (Antena Móvil y Recompensas - App):**
    * `B.1` Toggle maestro para activar/desactivar Antena Móvil.
    * `B.2` Frecuencia de escaneo BT dinámica según velocidad (<5 km/h: cada 2-3 min; >20 km/h: cada 30-45 seg).
    * `B.3` Selector de conectividad para envío de datos (Solo Wi-Fi, Periódico, Tiempo Real).
    * `B.4` Actualización de saldo de Puntos en la Nube.
    * `B.5` Borrado local inmediato (*Garbage Collection* en SQLite/Realm) tras recibir `HTTP 200 OK`.
  * **Módulo C (Dispositivos y Validación de Propiedad - App):**
    * `C.1` CRUD de dispositivos propios (Alias + MAC).
    * `C.2` Asistente de validación "Desafío-Respuesta" (Prueba de Posesión).
    * `C.3` Indicador de nivel de batería (lectura de característica GATT si está expuesta).
    * `C.4` Botón "Reportar Extravío" (Disparador de búsqueda).
  * **Módulo D (Búsqueda y Resultados - App UX):**
    * `D.1` Descuento de 100 Puntos al activar la búsqueda (cuando se habilite el cobro).
    * `D.2` Visualización en mapa de la ruta con los últimos 10 puntos (polilínea).
    * `D.3` Visualización del "Área de Confianza" (Polígono/Círculo de Error).
    * `D.4` Reembolso de 90 Puntos si la búsqueda inicial no arroja resultados.
    * `D.5` Activación y vencimiento de "Alerta Activa" por 10 días (costo neto: 10 Puntos).
    * `D.7` Interfaz de Búsqueda por Proximidad ("Hot/Cold") activada al entrar al Área de Confianza.
  * **Módulo E (Ingesta y DB Cruda - Backend):**
    * `E.1` Recepción y almacenamiento seguro de paquetes (`MAC`, `GPS`, `Timestamp`, `User_ID_Antena`, `RSSI`).
    * `E.2` Escalabilidad para soportar hasta 30,000,000 de registros/día.
    * `E.3` Política de retención (TTL) de 30 días en DB Cruda.
  * **Módulo F (Depuración y DB Principal - Backend):**
    * `F.1` Worker/Cron Job de limpieza ejecutado cada hora.
    * `F.2` Filtro de unicidad espacial (4.0 a 5.0 metros usando fórmula Haversine).
    * `F.3` Cola FIFO de máximo 10 registros únicos por `mac_hash`.
    * `F.4` Filtros de detección de fraude (descartar registros sin coordenadas o repetidos sin movimiento).
  * **Módulo G (Multilateración y Resultados - Backend):**
    * `G.1` Agrupación de reportes de una misma MAC en ventanas de tiempo cortas (ej. 5 min).
    * `G.2` Conversión logarítmica de `RSSI` a distancia estimada.
    * `G.3` Cálculo del **Centroide Ponderado** dando mayor peso a las antenas con RSSI más fuerte.
    * `G.4` Cálculo del tamaño del Polígono de Error / Área de Confianza.
    * `G.5` API de respuesta enviando ruta histórica (10 pts) + Polígono de Confianza.
  * **Módulo H (Análisis de Red y Cobertura - Backend):**
    * `H.1` Mapeo de densidad de datos por zonas geográficas (*Heatmaps*).
    * `H.2` API de consulta de "zonas frías" para campañas de incentivos de marketing.
    * `H.3` Indicador de "probabilidad de éxito" en la app basado en densidad de cobertura local.
* **Entregables Etapa 1:** App Android funcional, Backend API + DB Cruda + DB Principal, Worker horario de multilateración, `strings_nexo.json` integrado y URLs legales alojadas.

### 💰 Etapa 2: Monetización y Transición (Prioridad Media)
* **Objetivo:** Activar ingresos una vez alcanzada la masa crítica de la Etapa 1.
* **Acciones:** Activar cobro de 100 Puntos por consulta y habilitar venta de paquetes para usuarios no colaboradores.
* **Estructura de Precios de Paquetes de Puntos:**
  * **Paquete Básico ("El Resuelve-Dudas"):** 100 Puntos (1 consulta) — **$1.99 USD** ($1.99/consulta, 0% ahorro).
  * **Paquete Estándar ("El Asegurador"):** 350 Puntos (3.5 consultas) — **$5.99 USD** ($1.71/consulta, ~14% ahorro).
  * **Paquete Premium ("El Familiar"):** 1,000 Puntos (10 consultas) — **$14.99 USD** ($1.50/consulta, ~25% ahorro).
* **Historias de Usuario Incluidas (`Módulo I`):**
  * `I.1` Catálogo de paquetes de Puntos en la app.
  * `I.2` Integración con pasarelas nativas (**Google Play Billing** y **Apple StoreKit**) con validación de recibos en backend.
  * `I.3` Registro contable/financiero de transacciones en servidor.
  * `I.4` Acreditación instantánea mediante Webhook de confirmación de pago.

### 🔗 Etapa 3: Ecosistema de Hardware Propio (Prioridad Baja / Expansión)
* **Objetivo:** Comercializar Tags Bluetooth personalizados de **Nexo**.
* **Historias de Usuario Incluidas (`Módulo J`):**
  * `J.1` Flujo de registro de Tag Bluetooth oficial de Nexo.
  * `J.2` Validación de MAC contra el prefijo **OUI** oficial asignado al fabricante de Nexo.
  * `J.3` Acreditación automática de bono de **200 Puntos** iniciales al registrar un Tag oficial.
  * `J.4` Renderizado de icono distintivo de marca "Nexo" en la lista de dispositivos.

---

## 4. PANTALLAS, FLUJOS DE USUARIO Y REGLAS DE NEGOCIO

### 4.1. Pantallas y Bocetos Visuales (Wireframes)
1. **Boceto 1 — Asistente de Seguridad (Desafío-Respuesta / Historia C.2):**
   * *Pantalla 1 (Justificación):* Icono de candado. Título: "Tu Privacidad, Nuestra Prioridad". Explica que se verifica el control del dispositivo sin guardar datos personales en la nube.
   * *Pantalla 2 (El Desafío):* Instrucción para ir a Ajustes Bluetooth y renombrar el dispositivo a un código temporal (ej. `NEXO-XYZ`) con botón `[Copiar Código]`.
   * *Pantalla 3 (Verificación):* Spinner de escaneo "Verificando tu Dispositivo..." con validación automática al detectar el nuevo nombre.
2. **Boceto 5 — Mapa de Resultados de Búsqueda (Historia D.2 / D.3):**
   * Renderizado en Google Maps / Mapbox.
   * Polilínea conectando hasta los últimos 10 puntos históricos.
   * Marcador diferenciado para la última ubicación estimada.
   * Círculo/Polígono semitransparente representando el **Área de Confianza** con el texto "Alta probabilidad dentro del Área de Confianza."
3. **Boceto 6 — Búsqueda por Proximidad (Hot/Cold / Historia D.7):**
   * *Trigger:* Se activa cuando el usuario entra físicamente en el Área de Confianza.
   * *Medidor Central (RSSI):* Indicador visual tipo radar/velocímetro que oscila entre **FRÍO** (señal débil / lejos) y **CALIENTE** (señal fuerte / muy cerca).
   * *Distancia Estimada:* Texto dinámico en metros (ej. "Aprox. 8 metros").
   * *Instrucción:* "Muévete lentamente, el indicador te guiará al dispositivo."

### 4.2. Flujos Principales
* **Flujo de Ingesta (Asíncrono):**
  `App Móvil (Antena)` $\rightarrow$ Recolecta `(MAC, GPS, RSSI, Timestamp)` con filtro local de 4-5m $\rightarrow$ `API Gateway (POST /api/v1/ingesta)` $\rightarrow$ `DB Cruda (TTL 30 días)` $\rightarrow$ `Servidor de Puntos` acredita saldo $\rightarrow$ App recibe `200 OK` y borra datos locales $\rightarrow$ `Worker Horario` agrupa por MAC, calcula **Centroide Ponderado** $\rightarrow$ `DB Principal` inserta si distancia > 4-5m manteniendo cola **FIFO de max 10 registros**.
* **Flujo de Consulta (Síncrono):**
  `App Móvil` marca "Extraviado" $\rightarrow$ `POST /api/v1/busqueda` $\rightarrow$ `Servidor` verifica saldo y bloquea 100 Puntos $\rightarrow$ Consulta `DB Principal` $\rightarrow$ Calcula **Área de Confianza** $\rightarrow$ Devuelve `ruta_historica` + `area_confianza` $\rightarrow$ Si no hay resultados: reembolsa **90 Puntos** y ofrece **Alerta Activa por 10 días** (costo neto: 10 Puntos) $\rightarrow$ Al acercarse físicamente, App activa **Proximidad Hot/Cold**.

### 4.3. Reglas de Negocio Críticas
* **Fórmula de Puntos por Contribución:** `(Tiempo_Sesión / 30min) + (Registros_Nuevos * 0.01)` (sujeta a ajuste fino en etapa de calibración).
* **Costo de Búsqueda:** 100 Puntos.
* **Política de Reembolso:** Si no hay hallazgos en la consulta inicial, se reembolsan 90 Puntos (costo real de la Alerta Activa por 10 días = 10 Puntos).
* **Frecuencia Dinámica de Escaneo:**
  * Velocidad $< 5\text{ km/h}$ (estático/caminando): Escaneo cada 2-3 minutos.
  * Velocidad $> 20\text{ km/h}$ (vehículo): Escaneo cada 30-45 segundos.
* **Filtro Espacial de Unicidad:** Una nueva coordenada solo entra a la `DB Principal` si está a más de $4.0\text{ a }5.0\text{ metros}$ del último registro (calculado con fórmula Haversine).
* **Límite de Historial:** Máximo 10 ubicaciones únicas por `mac_hash` bajo estructura FIFO.

---

## 5. ARQUITECTURA, STACK TECNOLÓGICO PROPUESTO Y MODELO DE DATOS

### 5.1. Stack Tecnológico Aprobado (Cero *Vendor Lock-In*)
* **Cliente Móvil (MVP Android):** Kotlin / Android SDK, *Fused Location Provider*, *Foreground/Background Services & WorkManager*, Bluetooth Low Energy (BLE) APIs + GATT, **Room / SQLite** (buffer local encriptado con envío por lotes / *batching*).
* **Mapas y Visualización (MVP):** **MapLibre + OpenStreetMap** (gratuito, sin *lock-in*; intercambiable por Google Maps SDK o Mapbox más adelante).
* **Backend API + Worker:** **Python + FastAPI** (empaquetado en **Docker**), generando documentación **OpenAPI** automática. Ideal para algoritmos geoespaciales, Haversine, multilateración RSSI y *heatmaps*.
* **Autenticación y Seguridad:** Email/Password con **Argon2** (o Bcrypt cost 12), **JWT** de expiración corta + Refresh Tokens (`Authorization: Bearer <token>`), MFA (TOTP / Email), bloqueo temporal tras 5 intentos fallidos y Rate Limiting (estándares OWASP).
* **Base de Datos (MVP → Escala):** **PostgreSQL + PostGIS** (estándar abierto).
  * *Etapa 1 (MVP):* Una sola instancia alberga cuentas, ledger atómico de Puntos (ACID), `DB Principal` geoespacial y `DB Cruda` en tabla **particionada por día** (retención de 30 días vía `DROP TABLE`).
  * *Escalamiento:* Agregar cola asíncrona (Redis) y extensión **TimescaleDB**, o separar `DB Cruda` a ClickHouse / Cassandra / ScyllaDB sin cambiar los contratos de API ni la app móvil.
* **Despliegue / Portabilidad:** **Contenedores Docker** — desarrollo local con `docker compose`, piloto en *Free Tiers* (**Supabase / Neon** para Postgres+PostGIS + **Render / Koyeb** para API) y migración transparente a AWS / GCP / VPS cuando haya tráfico pago real.
* **Pagos (Etapa 2):** Google Play Billing SDK y Apple StoreKit con validación de recibos *server-side*.

### 5.1.1. Plan de Validación Antes de Pagar Infraestructura
1. **Nivel 1 — Laboratorio Local (\$0):** `docker compose` (FastAPI + PostgreSQL/PostGIS + Worker) + **Simulador de Antenas Móviles** (prueba de Haversine 4–5 m, FIFO 10 pts, Centroide Ponderado, Puntos y carga) + pruebas reales en emulador y 2 teléfonos Android.
2. **Nivel 2 — Piloto Privado en *Free Tiers* (\$0/mes):** mismos contenedores desplegados en capas gratuitas con 5–20 testers de confianza (APK firmado o Google Play *Internal Testing*). Permite medir batería, *Doze mode*, MAC aleatorias rotativas y precisión real de `RSSI` en calle vs. interiores.
3. **Nivel 3 — Pre-Lanzamiento y Producción:** calibrar parámetros con datos reales del piloto, estimar costo real por cada 1,000 usuarios y migrar limpiamente a infraestructura paga. *(Los créditos "trial" con caducidad se reservan para pruebas de estrés previas al lanzamiento público.)*

### 5.2. Algoritmo de Multilateración Ponderada
La ubicación estimada se calcula mediante el **Centroide Ponderado**:
$$\text{Ubicación} = \frac{\sum (\text{Pos}_i \times \text{Peso}_i)}{\sum \text{Peso}_i}$$
Donde $\text{Peso}_i$ es inversamente proporcional a la distancia estimada a partir del `RSSI` (conversión logarítmica: mayor intensidad de señal = mayor peso en el cálculo).

### 5.3. Contratos de API (Schemas JSON)
Todos los valores decimales deben usar punto (`.`).

#### A. API de Ingesta (`POST /api/v1/ingesta`)
* **Auth:** Header `Auth_Token` (JWT).
* **Request Body:**
```json
{
    "api_version": "string",
    "auth_token": "string",
    "user_id": "string",
    "dispositivos": [
        {
            "mac_hash": "string",
            "rssi": "integer",
            "lat": 40.7128,
            "lon": -74.0060,
            "timestamp": 1700000000,
            "precision_gps": 5.5
        }
    ]
}
```
* **Response OK (`200`):**
```json
{
    "status": "OK",
    "puntos_ganados": 15,
    "mensaje": "Datos procesados y puntos acreditados."
}
```

#### B. API de Búsqueda (`POST /api/v1/busqueda`)
* **Auth:** Header `Auth_Token` (JWT).
* **Request Body:**
```json
{
    "auth_token": "string",
    "mac_hash": "string"
}
```
* **Response OK (`200`):**
```json
{
    "status": "OK",
    "costo_puntos": 100,
    "area_confianza": {
        "lat_centroide": 40.7128,
        "lon_centroide": -74.0060,
        "radio_metros": 12.5
    },
    "ruta_historica": [
        {
            "lat": 40.7125,
            "lon": -74.0055,
            "timestamp": 1699999000
        }
    ]
}
```
* **Códigos de Error Estandarizados (`4xx`):**
  * `ERROR_SALDO_INSUFICIENTE`: Saldo menor a 100 Puntos.
  * `ERROR_MAC_NO_ENCONTRADA`: Sin registros recientes en DB Principal.
  * `ERROR_PAGO_FALLIDO`: Error al bloquear los 100 Puntos.

#### C. API de Usuario (`GET /api/v1/usuario`)
* **Auth:** Header `Auth_Token` (JWT).
* **Response OK (`200`):**
```json
{
    "status": "OK",
    "user_id": "string",
    "puntos_actuales": 950,
    "registros_antena": 420,
    "dispositivos_propios": [
        {
            "alias": "Auriculares Sony",
            "mac_hash": "string"
        }
    ]
}
```

### 5.4. Recursos de Interfaz (`strings_nexo.json`)
Todos los textos de la interfaz (UX) están centralizados en `strings_nexo.json` para facilitar su implementación en Android y futura internacionalización (i18n).

---

## 6. DECISIONES YA TOMADAS, RESTRICCIONES Y PENDIENTES ABIERTOS

### 6.1. Decisiones Ya Tomadas
* **Stack MVP Portable:** Android (Kotlin) + Python/FastAPI + PostgreSQL/PostGIS + Docker + MapLibre/OSM.
* **Estrategia de Costo Cero para Validación:** Laboratorio local (\$0) → Piloto privado en *Free Tiers* (\$0/mes) → Producción paga solo con métricas reales.
* **Doble Base de Datos (lógica):** Separación estricta entre `DB Cruda` (ingesta masiva, retención 30 días por partición diaria) y `DB Principal` (depurada, cola FIFO de 10 puntos únicos > 4-5m).
* **Procesamiento Asíncrono:** La depuración y multilateración se ejecutan cada hora vía *Cron Job/Worker*, no durante la ingesta.
* **Seguridad:** Validación de propiedad por **Desafío-Respuesta** (renombrado temporal BT), contraseñas con Argon2/Bcrypt, MFA y bloqueo temporal tras 5 intentos fallidos.
* **Modelo de Precios Etapa 2:** Paquetes de $1.99, $5.99 y $14.99 USD.
* **Identidad Visual:** Nombre oficial **Nexo** y logotipo **Monograma Geométrico `N` + Nodo** (`assets/logos/nexo_logo_oficial_claro.jpg`).

### 6.2. Restricciones Técnicas y Legales
* **Restricciones de Plataforma (Android):** Permisos en segundo plano para ubicación y Bluetooth (BLE), restricciones de optimización de batería (*Doze mode*) y uso obligatorio de *Foreground/Background Services*.
* **Privacidad y Alojamiento Legal:** Los textos legales (Términos y Condiciones, Política de Privacidad) no se compilan dentro del binario; deben alojarse en la nube y abrirse vía *Webview*.
* **Escalabilidad:** La infraestructura de ingesta debe soportar picos de hasta 30 millones de registros/día.

### 6.3. Pendientes o Dudas Abiertas (Para Resolver en Desarrollo)
1. **Estandarización de `mac_hash`:** Definir el algoritmo exacto (ej. SHA-256 con o sin *salt* rotativo) compartido entre la App Android y el Backend.
2. **Umbral de `precision_gps`:** Establecer la precisión mínima aceptable (ej. descartar reportes con `precision_gps > 20m` para no contaminar el Centroide Ponderado).
3. **URLs Legales Definitivas:** Definir y publicar el dominio final (ej. `https://www.nexoapp.com/politica-privacidad`) para enlazarlo desde el módulo `A.4`.
4. **Calibración de Fórmula Logarítmica RSSI:** Ajustar las constantes de propagación de señal ($TxPower$ y factor ambiental $n$) durante pruebas de campo para la conversión `RSSI -> distancia`.
5. **Prefijo OUI (Etapa 3):** Gestionar la asignación oficial del bloque MAC (OUI) con el IEEE o el fabricante de los Tags Nexo.

---

## 7. LISTA DE TODAS LAS FUENTES Y NOTAS DEL CUADERNO

1. `Especificacion_Tecnica_CACHAR.md` *(PDF histórico)* — Especificación Técnica y de Producto (V2.0) con historias de usuario (App y Servidor), bocetos visuales, flujos y fases.
2. `Contratos_API_CACHAR.md` *(PDF histórico)* — Contratos de API (V1.0) con schemas JSON para Ingesta, Búsqueda y Usuario.
3. `docs/strings_nexo.json` — Archivo centralizado de textos de interfaz de usuario (UX) en JSON válido y tono unificado "tú".
4. `docs/referencia-web/infografia_cachar.html` — Infografía web interactiva histórica (SPA).
5. `docs/referencia-web/api_interactiva_cachar.html` — Explorador web interactivo histórico (SPA) de los contratos de API.
6. `assets/logos/nexo_logo_oficial_claro.jpg` *(+ versión oscura, ícono y Tag)* — Kit de marca oficial de **Nexo**.
7. `video_0` — Video de referencia ("Registra tu Marca" - YouTube).
