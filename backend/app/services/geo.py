import math
from dataclasses import dataclass

EARTH_RADIUS_METERS = 6_371_000.0


@dataclass(frozen=True)
class GeoSample:
    lat: float
    lon: float
    rssi: int
    precision_gps: float = 5.0


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia en metros entre dos coordenadas WGS84 usando fórmula Haversine."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_METERS * c


def rssi_to_distance_meters(rssi: int, tx_power_1m: float = -59.0, path_loss_n: float = 2.2) -> float:
    """Conversión logarítmica RSSI -> distancia estimada en metros."""
    exponent = (tx_power_1m - float(rssi)) / (10.0 * path_loss_n)
    return max(0.5, min(200.0, 10.0**exponent))


def weighted_centroid(
    samples: list[GeoSample],
    tx_power_1m: float = -59.0,
    path_loss_n: float = 2.2,
) -> tuple[float, float, float]:
    """Calcula (lat_centroide, lon_centroide, radio_confianza_m) ponderando por RSSI y GPS."""
    if not samples:
        raise ValueError("Se requiere al menos una muestra para calcular el centroide.")

    weights: list[float] = []
    for s in samples:
        dist = rssi_to_distance_meters(s.rssi, tx_power_1m, path_loss_n)
        # Mayor intensidad de señal (menor distancia) y mejor precisión GPS = mayor peso.
        weight = 1.0 / (dist * max(1.0, s.precision_gps / 5.0))
        weights.append(weight)

    total_weight = sum(weights)
    lat_c = sum(s.lat * w for s, w in zip(samples, weights)) / total_weight
    lon_c = sum(s.lon * w for s, w in zip(samples, weights)) / total_weight

    if len(samples) == 1:
        est_dist = rssi_to_distance_meters(samples[0].rssi, tx_power_1m, path_loss_n)
        radius = round(max(5.0, samples[0].precision_gps + est_dist * 0.5), 2)
        return lat_c, lon_c, radius

    weighted_var = (
        sum(w * (haversine_meters(lat_c, lon_c, s.lat, s.lon) ** 2) for s, w in zip(samples, weights))
        / total_weight
    )
    spread = math.sqrt(weighted_var)
    avg_precision = sum(s.precision_gps * w for s, w in zip(samples, weights)) / total_weight
    radius = round(max(5.0, spread + avg_precision * 0.5), 2)
    return lat_c, lon_c, radius
