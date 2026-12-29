from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


# --- Errores ---
class ErrorResponse(BaseModel):
    status: str = "ERROR"
    codigo: str
    mensaje: str


# --- Auth ---
class RegisterRequest(BaseModel):
    email: EmailStr
    nickname: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    mfa_code: str | None = Field(default=None, min_length=6, max_length=8)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16)


class TokenResponse(BaseModel):
    status: str = "OK"
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user_id: str


class MfaSetupResponse(BaseModel):
    status: str = "OK"
    secret: str
    otpauth_uri: str


class MfaVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class GenericOkResponse(BaseModel):
    status: str = "OK"
    mensaje: str


# --- Usuario ---
class DeviceSummary(BaseModel):
    id: str
    alias: str
    mac_hash: str
    is_verified: bool
    battery_level: int | None = None
    is_official_tag: bool = False


class UsuarioResponse(BaseModel):
    status: str = "OK"
    user_id: str
    nickname: str
    antenna_active: bool
    mfa_enabled: bool
    puntos_actuales: int
    registros_antena: int
    dispositivos_propios: list[DeviceSummary]


class AntennaToggleRequest(BaseModel):
    active: bool


class AntennaToggleResponse(BaseModel):
    status: str = "OK"
    antenna_active: bool
    bono_bienvenida_otorgado: int = 0
    puntos_actuales: int


# --- Dispositivos y Desafío-Respuesta ---
class CreateDeviceRequest(BaseModel):
    alias: str = Field(min_length=2, max_length=80)
    mac_hash: str = Field(min_length=8, max_length=128)
    battery_level: int | None = Field(default=None, ge=0, le=100)


class ChallengeResponse(BaseModel):
    status: str = "OK"
    device_id: str
    challenge_code: str
    expires_at: datetime


class VerifyChallengeRequest(BaseModel):
    observed_device_name: str = Field(min_length=1, max_length=128)


# --- Ingesta ---
class SightingIn(BaseModel):
    mac_hash: str = Field(min_length=8, max_length=128)
    rssi: int = Field(ge=-120, le=0)
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    timestamp: int = Field(gt=0)
    precision_gps: float = Field(gt=0.0, le=50000.0)


class IngestaRequest(BaseModel):
    api_version: str = "1.0"
    app_version: str | None = Field(default=None, max_length=32)
    session_minutes: int = Field(default=0, ge=0, le=1440)
    dispositivos: list[SightingIn] = Field(min_length=1, max_length=1000)


class IngestaResponse(BaseModel):
    status: str = "OK"
    aceptados: int
    descartados: int
    puntos_ganados: int
    mensaje: str


# --- Búsqueda ---
class BusquedaRequest(BaseModel):
    mac_hash: str = Field(min_length=8, max_length=128)


class AreaConfianza(BaseModel):
    lat_centroide: float
    lon_centroide: float
    radio_metros: float


class RutaPoint(BaseModel):
    lat: float
    lon: float
    timestamp: int


class BusquedaResponse(BaseModel):
    status: str = "OK"
    encontrado: bool
    costo_puntos: int
    reembolso_puntos: int = 0
    alerta_activa_dias: int = 0
    area_confianza: AreaConfianza | None = None
    ruta_historica: list[RutaPoint] = Field(default_factory=list)
    mensaje: str
