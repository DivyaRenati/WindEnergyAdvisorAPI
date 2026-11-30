"""Optional live hourly wind-speed lookup using the free Open-Meteo API."""
from __future__ import annotations

import math

import httpx

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def fetch_hourly_wind_speeds(location: str, hours: int, timeout_s: float = 8.0) -> tuple[list[float], str]:
    """Fetch hourly 80m hub-height wind speeds (m/s) for a city via Open-Meteo."""
    with httpx.Client(timeout=timeout_s) as client:
        geo = client.get(GEOCODE_URL, params={"name": location, "count": 1})
        geo.raise_for_status()
        results = geo.json().get("results") or []
        if not results:
            raise ValueError(f"Location '{location}' not found in Open-Meteo geocoding.")
        place = results[0]
        lat, lon = place["latitude"], place["longitude"]
        resolved_name = ", ".join(p for p in (place.get("name"), place.get("country")) if p)

        days = max(1, min(7, math.ceil(hours / 24)))
        fc = client.get(
            FORECAST_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "hourly": "wind_speed_80m",
                "wind_speed_unit": "ms",
                "forecast_days": days,
            },
        )
        fc.raise_for_status()
        speeds = fc.json().get("hourly", {}).get("wind_speed_80m") or []
        if not speeds:
            raise ValueError(f"No hourly wind speeds returned for '{resolved_name}'.")
        return [float(v) for v in speeds[:hours]], f"open-meteo ({resolved_name}, 80m hub height)"
