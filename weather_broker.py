"""weather_broker.py — Open-Meteo adapter.

All HTTP calls and response parsing live here, mirroring the role of
alpaca_broker.py in the Day 3 reference. Keeping this separate from the MCP
tool functions means the @mcp.tool wrappers stay thin.

Open-Meteo requires NO API key, so unlike alpaca_broker.py there is no
_secret()/WorkspaceClient layer. (If you swapped in a keyed provider such as
WeatherAPI.com, this is exactly where the Databricks-secret lookup would go.)

Open-Meteo's forecast API takes lat/lon, so place names are first resolved via
its free companion geocoding endpoint.
"""

import requests

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 20

# WMO weather interpretation codes -> human-readable text.
WMO = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    61: "Light rain", 63: "Moderate rain", 65: "Heavy rain",
    66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Light snow", 73: "Moderate snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Light rain showers", 81: "Rain showers", 82: "Violent rain showers",
    85: "Snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Severe thunderstorm with hail",
}


def _describe(code) -> str:
    return WMO.get(code, f"Unknown (WMO {code})")


def _is_number(text: str) -> bool:
    try:
        float(text)
        return True
    except (TypeError, ValueError):
        return False


def _resolve(location: str) -> dict:
    """Resolve a place name or 'lat,lon' string to {lat, lon, name}.

    Raises ValueError if a place name can't be geocoded.
    """
    parts = [p.strip() for p in str(location).strip().split(",")]

    # Direct "lat,lon" input.
    if len(parts) == 2 and _is_number(parts[0]) and _is_number(parts[1]):
        return {"lat": float(parts[0]), "lon": float(parts[1]), "name": str(location).strip()}

    # Otherwise geocode by the first token (the city name).
    name = parts[0]
    resp = requests.get(GEOCODE_URL, params={"name": name, "count": 1}, timeout=TIMEOUT)
    resp.raise_for_status()
    results = resp.json().get("results")
    if not results:
        raise ValueError(f"Could not resolve location: {location!r}")
    g = results[0]
    label = ", ".join(x for x in (g.get("name"), g.get("admin1"), g.get("country_code")) if x)
    return {"lat": g["latitude"], "lon": g["longitude"], "name": label}


def get_current(location: str) -> dict:
    """Current conditions for a location."""
    loc = _resolve(location)
    resp = requests.get(
        FORECAST_URL,
        params={
            "latitude": loc["lat"],
            "longitude": loc["lon"],
            "timezone": "auto",
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code,precipitation",
        },
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    c = resp.json()["current"]
    return {
        "location": loc["name"],
        "temperature_c": c["temperature_2m"],
        "conditions": _describe(c["weather_code"]),
        "humidity_pct": c["relative_humidity_2m"],
        "wind_kmh": c["wind_speed_10m"],
        "precipitation_mm": c.get("precipitation"),
    }


def get_forecast(location: str, days: int = 3) -> dict:
    """Multi-day daily forecast for a location (days clamped to 1..16)."""
    days = max(1, min(int(days), 16))
    loc = _resolve(location)
    resp = requests.get(
        FORECAST_URL,
        params={
            "latitude": loc["lat"],
            "longitude": loc["lon"],
            "timezone": "auto",
            "forecast_days": days,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
        },
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    d = resp.json()["daily"]
    periods = [
        {
            "date": d["time"][i],
            "high_c": d["temperature_2m_max"][i],
            "low_c": d["temperature_2m_min"][i],
            "precip_chance_pct": d["precipitation_probability_max"][i],
            "conditions": _describe(d["weather_code"][i]),
        }
        for i in range(len(d["time"]))
    ]
    return {"location": loc["name"], "days": periods}
