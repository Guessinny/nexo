# Nexo — Red Colaborativa de Localización Bluetooth

**Nexo** *(anteriormente CACHAR)* es una aplicación móvil y plataforma en la nube que convierte smartphones en **"Antenas Móviles"** pasivas para detectar y localizar dispositivos Bluetooth cercanos de forma anónima, segura y colaborativa.

---

## Estructura del Proyecto

```text
nexo/
├── README.md                                  # Resumen y mapa del proyecto
├── docs/
│   ├── DOCUMENTO_MAESTRO_NEXO.md              # Blueprint consolidado (v3.2 — Marca Nexo + Stack MVP)
│   ├── IDENTIDAD_DE_MARCA_NEXO.md             # Paleta, tipografía, logo y reglas de uso
│   ├── strings_nexo.json                      # Textos UX limpios en JSON estricto (tono unificado "tú")
│   ├── referencia-web/                        # Prototipos HTML históricos de arquitectura y API
│   └── originales/cachar-historico/           # Archivo intacto de documentos originales (CACHAR)
└── assets/
    ├── logos/
    │   ├── nexo_logo_oficial_claro.jpg        # Logo oficial fondo claro (Monograma Geométrico N)
    │   ├── nexo_logo_oficial_oscuro.jpg       # Logo oficial fondo oscuro (#0B132B)
    │   ├── nexo_app_icon.jpg                  # Ícono oficial para Android / iOS
    │   ├── nexo_tag_hardware_mockup.jpg       # Referencia industrial del Tag físico (Etapa 3)
    │   ├── nexo-exploracion/                  # Las 3 propuestas originales de Nexo
    │   └── historico-cachar/                  # Logotipos históricos de CACHAR
    └── wireframes/                            # 6 pantallas de referencia (UI/UX)
```

---

## Etapas del Proyecto

| Etapa | Enfoque | Módulos | Prioridad |
| --- | --- | --- | --- |
| **Etapa 1** | Crecimiento, Confianza y MVP | A–H (Auth/MFA, Antena Móvil, Dispositivos + Desafío-Respuesta, Búsqueda + Hot/Cold, Ingesta, Depuración, Multilateración, Cobertura) | Alta (Inmediata) |
| **Etapa 2** | Monetización (paquetes de Puntos \$1.99 / \$5.99 / \$14.99 USD) | I (Google Play Billing / Apple StoreKit) | Media |
| **Etapa 3** | Hardware propio (Tags Nexo con prefijo OUI + bono 200 Pts) | J (Validación OUI y branding) | Baja |

---

## Próximos Pasos

1. **Configurar `C:\Users\guess\.gemini\antigravity\scratch\nexo` como *workspace* activo** en Antigravity.
2. **Validar disponibilidad de marca y dominio** para **Nexo** (registro de marca, `.com`/`.app`, tiendas de apps).
3. ~~**Definir el stack de Backend/BD/Nube**~~ — **Aprobado:** Android (Kotlin) + Python/FastAPI + PostgreSQL/PostGIS + Docker + MapLibre/OSM (validación en Laboratorio Local \$0 → *Free Tiers* → Producción).
4. **Usar `/plan`** para estructurar e iniciar la implementación de la **Etapa 1** (empezando por Backend mínimo + simulador de Antenas y prueba real de Bluetooth en Android).
