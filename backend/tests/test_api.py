from datetime import datetime, timezone

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import DeviceLocation
from app.services.geo import haversine_meters, rssi_to_distance_meters, weighted_centroid, GeoSample


def _register_and_auth(client: TestClient, email: str = "ana@nexoapp.com", nickname: str = "ana_nexo") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "nickname": nickname, "password": "PasswordSegura123!"},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "OK"


def test_register_login_refresh_and_lockout(client: TestClient):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "luis@nexoapp.com", "nickname": "luis_bt", "password": "Password123!"},
    )
    assert reg.status_code == 201
    refresh_token = reg.json()["refresh_token"]

    # Refresh funciona y rota el token anterior
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert ref.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token}).status_code == 401

    # 5 intentos fallidos bloquean la cuenta (HTTP 423)
    for attempt in range(4):
        bad = client.post("/api/v1/auth/login", json={"email": "luis@nexoapp.com", "password": "wrong"})
        assert bad.status_code == 401, f"Attempt {attempt + 1}: {bad.text}"

    fifth = client.post("/api/v1/auth/login", json={"email": "luis@nexoapp.com", "password": "wrong"})
    assert fifth.status_code == 423
    assert fifth.json()["codigo"] == "ERROR_CUENTA_BLOQUEADA"

    # Incluso con la contraseña correcta sigue bloqueada
    blocked = client.post("/api/v1/auth/login", json={"email": "luis@nexoapp.com", "password": "Password123!"})
    assert blocked.status_code == 423

    # Restablecimiento desde Monitor desbloquea y cambia contraseña
    rst = client.post(
        "/api/v1/monitor/reset-password",
        json={"email": "luis@nexoapp.com", "new_password": "NuevaPassword123!"},
    )
    assert rst.status_code == 200
    assert rst.json()["status"] == "OK"
    assert client.post("/api/v1/auth/login", json={"email": "luis@nexoapp.com", "password": "Password123!"}).status_code == 401
    ok = client.post("/api/v1/auth/login", json={"email": "luis@nexoapp.com", "password": "NuevaPassword123!"})
    assert ok.status_code == 200


def test_mfa_totp_flow(client: TestClient):
    headers = _register_and_auth(client, email="mfa@nexoapp.com", nickname="mfa_user")
    setup = client.post("/api/v1/auth/mfa/setup", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]

    code = pyotp.TOTP(secret).now()
    verify = client.post("/api/v1/auth/mfa/verify", headers=headers, json={"code": code})
    assert verify.status_code == 200

    # Login sin MFA falla
    no_mfa = client.post("/api/v1/auth/login", json={"email": "mfa@nexoapp.com", "password": "PasswordSegura123!"})
    assert no_mfa.status_code == 401
    assert no_mfa.json()["codigo"] == "ERROR_MFA_INVALIDO"

    # Login con MFA válido funciona
    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "mfa@nexoapp.com", "password": "PasswordSegura123!", "mfa_code": code},
    )
    assert ok.status_code == 200


def test_antenna_welcome_bonus_and_ingesta(client: TestClient):
    headers = _register_and_auth(client)

    # Sin activar antena no puede ingerir
    now_ts = int(datetime.now(timezone.utc).timestamp())
    batch = {
        "session_minutes": 60,
        "dispositivos": [
            {"mac_hash": "aabbccdd11223344", "rssi": -65, "lat": 19.4326, "lon": -99.1332, "timestamp": now_ts, "precision_gps": 5.0},
            {"mac_hash": "eeff001122334455", "rssi": -80, "lat": 19.4330, "lon": -99.1330, "timestamp": now_ts, "precision_gps": 45.0},
        ],
    }
    assert client.post("/api/v1/ingesta", headers=headers, json=batch).status_code == 403

    # Activa antena -> bono único de 500 pts
    t1 = client.patch("/api/v1/usuario/antena", headers=headers, json={"active": True})
    assert t1.status_code == 200
    assert t1.json()["bono_bienvenida_otorgado"] == 500
    assert t1.json()["puntos_actuales"] == 500

    # Apagar y volver a prender no duplica bono
    client.patch("/api/v1/usuario/antena", headers=headers, json={"active": False})
    t2 = client.patch("/api/v1/usuario/antena", headers=headers, json={"active": True})
    assert t2.json()["bono_bienvenida_otorgado"] == 0
    assert t2.json()["puntos_actuales"] == 500

    # Ingesta descarta lectura con GPS impreciso (> 20 m)
    ing = client.post("/api/v1/ingesta", headers=headers, json=batch)
    assert ing.status_code == 200
    body = ing.json()
    assert body["aceptados"] == 1
    assert body["descartados"] == 1
    assert body["puntos_ganados"] == 2  # 60/30 + 0.01 = 2.01 -> 2

    user = client.get("/api/v1/usuario", headers=headers).json()
    assert user["puntos_actuales"] == 502
    assert user["registros_antena"] == 1


def test_device_challenge_response_flow(client: TestClient):
    headers = _register_and_auth(client, email="dev@nexoapp.com", nickname="dev_owner")
    created = client.post(
        "/api/v1/dispositivos",
        headers=headers,
        json={"alias": "Audífonos Sony", "mac_hash": "1122334455667788", "battery_level": 85},
    )
    assert created.status_code == 201
    device_id = created.json()["id"]

    challenge = client.post(f"/api/v1/dispositivos/{device_id}/challenge", headers=headers)
    assert challenge.status_code == 200
    code = challenge.json()["challenge_code"]
    assert code.startswith("NEXO-")

    wrong = client.post(
        f"/api/v1/dispositivos/{device_id}/verify",
        headers=headers,
        json={"observed_device_name": "NEXO-000000"},
    )
    assert wrong.status_code == 400

    ok = client.post(
        f"/api/v1/dispositivos/{device_id}/verify",
        headers=headers,
        json={"observed_device_name": code},
    )
    assert ok.status_code == 200

    user = client.get("/api/v1/usuario", headers=headers).json()
    assert user["dispositivos_propios"][0]["is_verified"] is True


def _register_and_verify_device(client: TestClient, headers: dict[str, str], alias: str, mac_hash: str) -> str:
    created = client.post(
        "/api/v1/dispositivos",
        headers=headers,
        json={"alias": alias, "mac_hash": mac_hash},
    )
    assert created.status_code == 201, created.text
    dev_id = created.json()["id"]
    ch = client.post(f"/api/v1/dispositivos/{dev_id}/challenge", headers=headers)
    assert ch.status_code == 200, ch.text
    code = ch.json()["challenge_code"]
    vf = client.post(f"/api/v1/dispositivos/{dev_id}/verify", headers=headers, json={"observed_device_name": code})
    assert vf.status_code == 200, vf.text
    return dev_id


def test_busqueda_insufficient_refund_and_found(client: TestClient, db_session: Session):
    headers = _register_and_auth(client, email="search@nexoapp.com", nickname="search_user")

    # Sin registrar -> 403
    unreg = client.post("/api/v1/busqueda", headers=headers, json={"mac_hash": "deadbeef12345678"})
    assert unreg.status_code == 403
    assert unreg.json()["codigo"] == "ERROR_DISPOSITIVO_NO_REGISTRADO"

    # Registrado pero NO verificado -> 403
    created = client.post(
        "/api/v1/dispositivos",
        headers=headers,
        json={"alias": "Llaves Test", "mac_hash": "deadbeef12345678"},
    )
    assert created.status_code == 201
    unver_id = created.json()["id"]
    unver = client.post("/api/v1/busqueda", headers=headers, json={"mac_hash": "deadbeef12345678"})
    assert unver.status_code == 403
    assert unver.json()["codigo"] == "ERROR_DISPOSITIVO_NO_VERIFICADO"

    # Verificar el dispositivo
    ch = client.post(f"/api/v1/dispositivos/{unver_id}/challenge", headers=headers)
    code = ch.json()["challenge_code"]
    assert client.post(
        f"/api/v1/dispositivos/{unver_id}/verify",
        headers=headers,
        json={"observed_device_name": code},
    ).status_code == 200

    # Sin saldo -> 402
    low = client.post("/api/v1/busqueda", headers=headers, json={"mac_hash": "deadbeef12345678"})
    assert low.status_code == 402
    assert low.json()["codigo"] == "ERROR_SALDO_INSUFICIENTE"

    # Activa antena -> 500 pts
    client.patch("/api/v1/usuario/antena", headers=headers, json={"active": True})

    # Sin resultados -> reembolsa 90 pts y activa alerta de 10 días (costo neto 10)
    miss = client.post("/api/v1/busqueda", headers=headers, json={"mac_hash": "deadbeef12345678"})
    assert miss.status_code == 200
    assert miss.json()["encontrado"] is False
    assert miss.json()["reembolso_puntos"] == 90
    assert miss.json()["alerta_activa_dias"] == 10
    assert client.get("/api/v1/usuario", headers=headers).json()["puntos_actuales"] == 490

    # Registrar y verificar segundo equipo, insertar ubicación depurada -> búsqueda exitosa (costo 100)
    _register_and_verify_device(client, headers, "Audífonos Test", "cafebabe12345678")
    db_session.add(
        DeviceLocation(
            mac_hash="cafebabe12345678",
            lat=19.4326,
            lon=-99.1332,
            confidence_radius_m=11.5,
            sample_count=4,
            observed_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()

    hit = client.post("/api/v1/busqueda", headers=headers, json={"mac_hash": "cafebabe12345678"})
    assert hit.status_code == 200
    assert hit.json()["encontrado"] is True
    assert hit.json()["costo_puntos"] == 100
    assert hit.json()["area_confianza"]["radio_metros"] == 11.5
    assert len(hit.json()["ruta_historica"]) == 1
    assert client.get("/api/v1/usuario", headers=headers).json()["puntos_actuales"] == 390


def test_geo_math_helpers():
    d = haversine_meters(19.4326, -99.1332, 19.4326, -99.1332)
    assert d == 0.0
    assert 4.0 < haversine_meters(19.43260, -99.1332, 19.43264, -99.1332) < 5.0

    # Señal más fuerte da distancia más corta y jala el centroide hacia sí
    assert rssi_to_distance_meters(-55) < rssi_to_distance_meters(-85)
    lat_c, _lon_c, radius = weighted_centroid(
        [
            GeoSample(lat=19.4326, lon=-99.1332, rssi=-50, precision_gps=4.0),
            GeoSample(lat=19.4336, lon=-99.1332, rssi=-90, precision_gps=10.0),
        ]
    )
    assert abs(lat_c - 19.4326) < abs(lat_c - 19.4336)
    assert radius >= 5.0


def test_monitor_dashboard_metrics_and_coverage(client: TestClient, db_session: Session):
    headers = _register_and_auth(client, email="mon@nexoapp.com", nickname="mon_user")
    client.patch("/api/v1/usuario/antena", headers=headers, json={"active": True})
    client.post(
        "/api/v1/dispositivos",
        headers=headers,
        json={"alias": "Llaves", "mac_hash": "0011223344556677"},
    )
    now_ts = int(datetime.now(timezone.utc).timestamp())
    client.post(
        "/api/v1/ingesta",
        headers=headers,
        json={
            "app_version": "0.5.0-pilot",
            "session_minutes": 30,
            "dispositivos": [
                {"mac_hash": "0011223344556677", "rssi": -62, "lat": 19.4326, "lon": -99.1332, "timestamp": now_ts, "precision_gps": 5.0},
                {"mac_hash": "8899aabbccddeeff", "rssi": -74, "lat": 19.4328, "lon": -99.1330, "timestamp": now_ts, "precision_gps": 6.0},
            ],
        },
    )
    db_session.add(
        DeviceLocation(
            mac_hash="0011223344556677",
            lat=19.4326,
            lon=-99.1332,
            confidence_radius_m=9.5,
            sample_count=3,
            observed_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()

    page = client.get("/monitor")
    assert page.status_code == 200
    assert "Nexo Monitor" in page.text

    metrics = client.get("/api/v1/monitor/metrics")
    assert metrics.status_code == 200
    m = metrics.json()
    assert m["usuarios"]["total"] == 1
    assert m["usuarios"]["antenas_activas"] == 1
    assert m["dispositivos"]["registrados"] == 1
    assert m["bases"]["cruda_total"] == 2
    assert m["bases"]["cruda_pendientes"] == 2
    assert m["bases"]["depurada_total"] == 1
    assert len(m["ingestas_por_hora"]) == 12
    assert m["versiones_app"] == [{"version": "0.5.0-pilot", "usuarios": 1}]
    assert m["actividad_reciente"][0]["app_version"] == "0.5.0-pilot"
    assert len(m["ranking_top10"]) == 1
    assert m["ranking_top10"][0]["posicion"] == 1
    assert m["ranking_top10"][0]["nickname"] == "mon_user"
    assert m["ranking_top10"][0]["macs_unicas"] == 2
    assert m["ranking_top10"][0]["zonas_cubiertas"] == 1

    cov = client.get("/api/v1/monitor/cobertura")
    assert cov.status_code == 200
    c = cov.json()
    assert len(c["zonas"]) == 1
    assert c["zonas"][0]["macs_unicas"] == 2
    assert len(c["ubicaciones_depuradas"]) == 1


def test_worker_multilateration_haversine_fifo_and_ttl(client: TestClient, db_session: Session):
    from datetime import timedelta
    from app.models import RawSighting
    from app.services.worker import purge_old_raw_sightings, run_processing_cycle

    mac = "abcdef0123456789"
    base_time = (datetime.now(timezone.utc) - timedelta(hours=2)).replace(minute=0, second=0, microsecond=0)

    # 2 lecturas en la misma ventana de 5 min -> deben fusionarse en 1 centroide ponderado
    db_session.add_all([
        RawSighting(reporter_user_id="a1", mac_hash=mac, rssi=-52, lat=19.43260, lon=-99.13320, precision_gps=4.0, observed_at=base_time),
        RawSighting(reporter_user_id="a2", mac_hash=mac, rssi=-88, lat=19.43320, lon=-99.13320, precision_gps=10.0, observed_at=base_time + timedelta(seconds=60)),
        # Lectura casi idéntica (< 4 m) en la siguiente ventana -> debe omitirse por Haversine
        RawSighting(reporter_user_id="a3", mac_hash=mac, rssi=-52, lat=19.43261, lon=-99.13320, precision_gps=4.0, observed_at=base_time + timedelta(minutes=10)),
    ])
    # 12 ventanas distintas (> 4.5 m cada una) -> probar cola FIFO máx. 10
    for i in range(12):
        db_session.add(
            RawSighting(
                reporter_user_id="a1",
                mac_hash=mac,
                rssi=-60,
                lat=19.4326 + ((i + 1) * 0.0005),  # ~55 m entre cada paso
                lon=-99.1332,
                precision_gps=5.0,
                observed_at=base_time + timedelta(minutes=20 + i * 10),
            )
        )
    # 1 lectura vieja (> 30 días) para probar purga TTL
    db_session.add(
        RawSighting(
            reporter_user_id="a1",
            mac_hash="oldmac0000000000",
            rssi=-70,
            lat=19.4326,
            lon=-99.1332,
            precision_gps=5.0,
            observed_at=datetime.now(timezone.utc) - timedelta(days=45),
            processed=True,
        )
    )
    db_session.commit()

    stats = run_processing_cycle(db_session, window_minutes=5)
    assert stats["insertados"] == 13
    assert stats["omitidos_duplicado"] == 1
    assert stats["eliminados_fifo"] == 3

    saved = db_session.query(DeviceLocation).filter_by(mac_hash=mac).all()
    assert len(saved) == 10

    purged = purge_old_raw_sightings(db_session, retention_days=30)
    assert purged == 1

    # Probar endpoint de probabilidad de cobertura (zona alta vs zona fría)
    hot = client.get("/api/v1/cobertura/probabilidad?lat=19.4326&lon=-99.1332&radio_metros=2000")
    assert hot.status_code == 200
    assert hot.json()["reportes_cercanos"] >= 10

    cold = client.get("/api/v1/cobertura/probabilidad?lat=20.6597&lon=-103.3496&radio_metros=500")
    assert cold.status_code == 200
    assert cold.json()["clasificacion"] == "zona_fria"
    assert cold.json()["multiplicador_incentivo"] == 2

    # Probar trigger HTTP desde Monitor
    trig = client.post("/api/v1/monitor/procesar")
    assert trig.status_code == 200
    assert trig.json()["leidos"] == 0


def test_worker_rejects_spatial_outlier_and_monitor_30d(client: TestClient, db_session: Session):
    from datetime import timedelta
    from app.models import RawSighting
    from app.services.worker import run_processing_cycle

    mac = "outliertest00001"
    ts = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    # 2 lecturas legítimas cerca + 1 outlier a > 1 km en la misma ventana de 5 min
    db_session.add_all([
        RawSighting(reporter_user_id="a1", mac_hash=mac, rssi=-58, lat=19.43260, lon=-99.13320, precision_gps=5.0, observed_at=ts),
        RawSighting(reporter_user_id="a2", mac_hash=mac, rssi=-60, lat=19.43265, lon=-99.13322, precision_gps=5.0, observed_at=ts + timedelta(seconds=30)),
        RawSighting(reporter_user_id="a3", mac_hash=mac, rssi=-62, lat=19.44800, lon=-99.14800, precision_gps=5.0, observed_at=ts + timedelta(seconds=60)),
    ])
    db_session.commit()

    stats = run_processing_cycle(db_session, window_minutes=5)
    assert stats["outliers_descartados"] == 1
    assert stats["insertados"] == 1

    loc = db_session.query(DeviceLocation).filter_by(mac_hash=mac).one()
    assert loc.confidence_radius_m < 25.0  # El outlier NO infló el área de confianza

    metrics = client.get("/api/v1/monitor/metrics")
    assert metrics.status_code == 200
    assert len(metrics.json()["ingestas_por_dia"]) == 30

    route = client.get(f"/api/v1/monitor/ruta/{mac[:6]}")
    assert route.status_code == 200
    assert route.json()["mac_hash"] == mac
    assert len(route.json()["puntos"]) == 1


def test_normalize_database_url():
    from app.database import normalize_database_url

    assert normalize_database_url("postgres://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("postgresql://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("postgresql+psycopg://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("sqlite:///./local.db") == "sqlite:///./local.db"
