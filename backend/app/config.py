from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Nexo API"
    api_version: str = "1.0.0"

    # Base de datos (por defecto SQLite local solo para pruebas rápidas;
    # en Docker/producción se usa postgresql+psycopg://...)
    database_url: str = "sqlite:///./nexo_dev.db"

    # Seguridad y Auth
    jwt_secret_key: str = "dev-only-secret-change-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_access_expire_minutes: int = 30
    jwt_refresh_expire_days: int = 14
    max_failed_login_attempts: int = 5
    lockout_minutes: int = 15

    # Reglas de negocio (Etapa 1)
    welcome_bonus_points: int = 500
    search_cost_points: int = 100
    search_refund_no_results: int = 90
    active_alert_days: int = 10
    points_per_new_record: float = 0.01

    # Parámetros geoespaciales y BLE
    max_gps_precision_meters: float = 20.0
    min_spatial_uniqueness_meters: float = 4.5
    max_window_outlier_distance_meters: float = 150.0
    max_fifo_locations_per_mac: int = 10
    raw_retention_days: int = 30
    rssi_tx_power_1m: float = -59.0
    rssi_path_loss_exponent: float = 2.2
    challenge_code_expire_minutes: int = 10

    # Monitor visual (vacío = abierto en desarrollo local; definir en producción)
    monitor_api_key: str = ""
    coverage_grid_degrees: float = 0.005  # ~550 m por celda en latitud


@lru_cache
def get_settings() -> Settings:
    return Settings()
