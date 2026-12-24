# Notas de Migración y Auditoría Técnica — CACHAR

Fecha de migración: 2026-12-21

## 1. Inventario de fuentes migradas

| Fuente original | Ubicación en el proyecto | Estado |
| --- | --- | --- |
| `documento_maestro_de_migraci_n_a_desarrollo_cachar.md` | `docs/DOCUMENTO_MAESTRO_CACHAR.md` | Migrado |
| `textos_de_interfaz_ux_cachar.json` | `docs/originales/textos_de_interfaz_ux_cachar.json` + versión limpia `docs/strings_cachar.json` | Migrado y limpiado |
| `infograf_a_del_proyecto_cachar.html` | `docs/referencia-web/infografia_cachar.html` | Migrado |
| `arquitectura_interactiva_de_la_api_cachar.html` | `docs/referencia-web/api_interactiva_cachar.html` | Migrado |
| 3 logotipos (`.webp`) | `assets/logos/` | Migrados |
| 6 bocetos únicos (`.webp`) | `assets/wireframes/` | Migrados (se omitió 1 duplicado de *Pantalla 1: Justificación de Seguridad*) |
| PDF *Especificación Técnica y de Producto (V2.0)* (5 págs.) | Revisado durante la migración | Pendiente opcional: guardar copia física en `docs/originales/` si la tienes local |
| PDF *Contratos de API (V1.0)* (3 págs.) | Revisado durante la migración | Pendiente opcional: guardar copia física en `docs/originales/` si la tienes local |

## 2. Hallazgos y diferencias detectadas

1. **JSON con comentarios (`textos_de_interfaz_ux_cachar.json`):** el archivo original incluye líneas `// --- ... ---`, que no son JSON estricto. Se preservó intacto en `docs/originales/` y se creó `docs/strings_cachar.json` en JSON válido para usarlo directamente en Android (`strings.xml`) / backend / i18n.
2. **Tono de tratamiento en textos UX:** en `strings_cachar.json` se mezclan *"tú"* (`"Para asegurar que sólo TÚ..."`, `"Ve a los ajustes..."`) y *"usted"* (`"¿Desea continuar?"`, `"Muévase lentamente..."`). Conviene unificarlo antes de publicar.
3. **Imagen rota en `infografia_cachar.html`:** la línea 72 apunta a `httpsStorage/LOGO CACHAR Ver1.0.jpg` (ruta inexistente, ocultada por `onerror`). Cuando se elija el logo oficial se puede corregir la ruta.
4. **3 opciones de logotipo:** el Documento Maestro menciona `LOGO CACHAR Ver1.0.jpg`, pero se recibieron **3 variantes distintas**:
   - Opción 1: `logo_cachar_opcion_1_pin_y_nombre.webp` (C geométrica azul oscuro con malla, ondas cian, pin rojo y texto *CACHAR*).
   - Opción 2: `logo_cachar_opcion_2_malla_degradada_pin.webp` (C con malla degradada cian/azul marino, pin rojo y ondas laterales, sin texto).
   - Opción 3: `logo_cachar_opcion_3_hexagonal_ondas.webp` (C hexagonal azul degradado con malla y ondas a la derecha + texto *CACHAR*, sin pin).
5. **Erratas menores en wireframes:** al ser bocetos generados con IA, incluyen pequeños errores tipográficos (*"Antena Móviel"*, *"Mis Lllyes"*, *"Tu Privicidad"*, *"Verificiando"*, *"Cancalar"*, etc.). Se usarán solo como referencia visual de distribución y se cargarán los textos limpios desde `strings_cachar.json`.
   - Además, el wireframe `01_home_mis_dispositivos.webp` muestra el botón `"Marcar como Extraviado (100 P)"`, barra inferior (`Mapa`, `Perfil`, `Info`), nivel de batería por dispositivo y un estado `"Alerta Activa: 7 Días"` (útil para diseñar el UI de Etapa 1).
   - El wireframe `05_mapa_resultados_area_confianza.webp` añade el botón `"Buscar cerca (Modo Proximidad)"` para transicionar al radar Hot/Cold.
   - El wireframe `03_asistente_seguridad_pantalla2_renombrar_codigo.webp` muestra un botón `"Ya Renombré el Dispositivo, ¡Continuar!"` y ejemplo de código `CACHAR-XYZ123`.
6. **Diferencias de numeración entre Documento Maestro (v3.0) y PDF V2.0:**
   - En el PDF V2.0 las historias saltan de `B.3` a `B.5`, de `D.2` a `D.7`, de `I.2` a `I.4` y de `J.2` a `J.4` (la especificación v3.0 completó `B.4`, `C.4`, `D.3`, `D.4`, `D.5`, `E.2`, `E.3`, `F.1`, `F.2`, `F.4`, `G.1`, `G.2`, `G.4`, `G.5`, `H.2`, `H.3`, `I.3` y `J.1`). Solo `D.6` quedó sin usar en ambos documentos.
   - El PDF V2.0 menciona `Search_Token` en el flujo de consulta (paso 2: *Servidor de Pagos* emite `Search_Token`), que no aparece explícitamente en los contratos JSON v1.0.
   - El PDF V2.0 menciona `JSON/Protobuf` en el API Gateway y `acelerómetro/GPS` para la frecuencia dinámica de escaneo.
   - El PDF `Contratos de API (V1.0)` incluye un **schema de error estándar** (`status`, `codigo`, `mensaje`) para `4xx/5xx` en `/api/v1/ingesta`.
7. **Ajustes recomendados a los contratos de API antes de programar:**
   - Estandarizar autenticación en el header `Authorization: Bearer <JWT>` y quitar `auth_token` duplicado del body.
   - En `POST /api/v1/ingesta`, obtener `user_id` del JWT en el servidor en lugar de confiar en un campo `user_id` enviado en el body.
   - Convertir la gráfica de `api_interactiva_cachar.html` en referencia conceptual (la `ruta_historica` devuelve `lat/lon/timestamp`, aunque el gráfico de ejemplo del HTML muestra `RSSI` simulado).
   - Corregir comas finales (*trailing commas*) y tipos como texto en los ejemplos de `api_interactiva_cachar.html` al crear la especificación OpenAPI final.
8. **Decisiones técnicas pendientes antes de codificar Etapa 1:**
   - Algoritmo exacto para `mac_hash` (considerando que Android/iOS modernos usan direcciones BLE aleatorias rotativas).
   - Stack tecnológico de **Backend, Base de Datos y Nube** (por ejemplo: Node.js/TypeScript, Python/FastAPI, Go o Kotlin/Spring Boot; PostgreSQL+PostGIS, MongoDB, Firebase/Supabase, GCP/AWS).
   - Proveedor de mapas (Google Maps SDK vs Mapbox).
   - Umbral de `precision_gps` y calibración inicial de la fórmula RSSI (`TxPower`, `n`).
   - Dominio definitivo para URLs legales (Términos y Política de Privacidad).
