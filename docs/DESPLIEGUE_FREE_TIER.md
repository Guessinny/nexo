# Despliegue en la Nube — **Nexo (\$0/mes Free Tier)**

Esta guía te deja **Nexo API + PostgreSQL/PostGIS** en internet con **HTTPS real** sin pagar nada, listo para tu piloto cerrado con amigos y familiares.

---

## Paso 1: Crear la Base de Datos gratis (**Neon Free** o **Supabase Free**)
1. Crea cuenta gratis en **https://neon.tech** (o **https://supabase.com**).
2. Crea un proyecto nuevo llamado **`nexo`** (región más cercana, ej. US East).
3. Copia la **cadena de conexión PostgreSQL** (`postgresql://...`).  
   *(No necesitas editarla: el backend la convierte automáticamente al formato `postgresql+psycopg://`.)*

---

## Paso 2: Subir este repositorio a **GitHub** (privado)
1. Crea una cuenta/repositorio **privado** llamado `nexo` en **https://github.com/new**.
2. En tu PC (PowerShell), conecta y sube tu proyecto:
   ```powershell
   Set-Location "C:\Users\guess\.gemini\antigravity\scratch\nexo"
   git remote add origin https://github.com/TU_USUARIO/nexo.git
   git push -u origin main
   ```

---

## Paso 3: Publicar la API gratis en **Render**
1. Crea cuenta gratis en **https://render.com** (inicia sesión con GitHub).
2. Clic en **New → Blueprint** y elige tu repo `nexo`.
3. Render leerá automáticamente **`render.yaml`** y creará:
   - **`JWT_SECRET_KEY`** aleatorio seguro (generado automáticamente).
   - **`MONITOR_API_KEY`** aleatorio seguro (anótalo para acceder a tu Monitor en producción).
4. Cuando te pida **`DATABASE_URL`**, pega la cadena de **Neon/Supabase** del Paso 1 y pulsa **Apply**.
5. En ~3 minutos te dará tu URL pública HTTPS (ej. `https://nexo-api.onrender.com`). Verifica entrando a `https://TU_URL/health`.

---

## Paso 4 (Opcional): Conectar tu dominio `lemuslink.com.mx`
En el panel DNS de `lemuslink.com.mx`, crea un registro **`CNAME`**:
- **Nombre:** `api-nexo`
- **Destino:** `nexo-api.onrender.com` *(el dominio que te dio Render)*
- En Render → **Settings → Custom Domains** agrega `api-nexo.lemuslink.com.mx` y Render genera el certificado HTTPS gratis.

---

## Paso 5: Nota importante del *Free Tier*
- En Render Free el servidor se "duerme" tras ~15 min sin tráfico y tarda ~30–50 s en despertar en la primera petición. Para un piloto cerrado de 2–20 voluntarios es **perfecto y gratis**.
- El **Monitor** queda protegido con `X-Monitor-Key` para que nadie externo vea tus datos ni ejecute el Worker.
