# Backend — Nexo (FastAPI + PostgreSQL/PostGIS)

Carpeta reservada para el **Sprint 1** y **Sprint 2** de la Etapa 1:

- API REST (FastAPI + Pydantic + OpenAPI automático).
- Autenticación (Argon2, JWT + Refresh Tokens, MFA TOTP, bloqueo tras 5 intentos).
- Ingesta por lotes (`POST /api/v1/ingesta`), Búsqueda (`POST /api/v1/busqueda`) y Cuenta (`GET /api/v1/usuario`).
- Worker horario (Haversine 4–5 m, cola FIFO de 10 pts, Centroide Ponderado por RSSI y *heatmaps*).
- Pruebas automatizadas (`pytest`).
