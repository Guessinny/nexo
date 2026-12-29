from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import Base, engine
from app.routers import auth, busqueda, cobertura, dispositivos, ingesta, monitor, usuario
from app.security import ApiError

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.api_version,
        description="API REST de Nexo — Red colaborativa de localización Bluetooth.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Restringir en producción al dominio oficial
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ApiError)
    async def api_error_handler(_request: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content=exc.detail)

    @app.get("/", tags=["Sistema"])
    def root():
        return {
            "status": "OK",
            "service": settings.app_name,
            "version": settings.api_version,
            "health": "/health",
            "docs": "/docs",
            "monitor": "/monitor",
        }

    @app.get("/health", tags=["Sistema"])
    def health():
        return {"status": "OK", "service": settings.app_name, "version": settings.api_version}

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/monitor", include_in_schema=False)
    def monitor_dashboard():
        return FileResponse(str(STATIC_DIR / "monitor.html"))

    app.include_router(auth.router)
    app.include_router(usuario.router)
    app.include_router(dispositivos.router)
    app.include_router(ingesta.router)
    app.include_router(busqueda.router)
    app.include_router(cobertura.router)
    app.include_router(monitor.router)

    return app


app = create_app()
