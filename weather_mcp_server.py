"""weather_mcp_server.py — FastMCP weather-forecast server.

Mirrors the Day 3 reference mcp_server/alpaca_mcp_server.py: thin @mcp.tool
functions delegating to a broker adapter (weather_broker.py), served over
streamable HTTP — the transport Databricks' MCP client/gateway expects when
you host your own MCP server as a Databricks App.

Exposes three tools:
    - get_current_weather(location)
    - get_forecast(location, days)
    - predict_umbrella_needed(location, date)   <- derived judgment, not a passthrough

Run locally:
    pip install -r requirements.txt
    python weather_mcp_server.py        # serves MCP on :8000
"""

import os

from fastmcp import FastMCP

import weather_broker

mcp = FastMCP("weather-forecast")

# Precipitation-probability threshold (%) above which an umbrella is advised.
# Tunable via app.yaml without a code change.
UMBRELLA_THRESHOLD = int(os.environ.get("UMBRELLA_THRESHOLD", "40"))


@mcp.tool
def get_current_weather(location: str) -> dict:
    """Get current weather conditions for a location.

    Args:
        location: City name (e.g. "Austin") or a "lat,lon" string
            (e.g. "30.27,-97.74").

    Returns:
        A dict with location, temperature_c, conditions, humidity_pct,
        wind_kmh, and precipitation_mm. On failure, a dict with an "error" key.
    """
    try:
        return weather_broker.get_current(location)
    except Exception as e:
        return {"error": f"Could not get current weather for {location!r}: {e}"}


@mcp.tool
def get_forecast(location: str, days: int = 3) -> dict:
    """Get a multi-day daily forecast for a location.

    Args:
        location: City name or "lat,lon" string.
        days: Number of days ahead to return (clamped to 1..16; default 3).

    Returns:
        A dict with location and a "days" list; each entry has date, high_c,
        low_c, precip_chance_pct, and conditions. On failure, {"error": ...}.
    """
    try:
        return weather_broker.get_forecast(location, days)
    except Exception as e:
        return {"error": f"Could not get forecast for {location!r}: {e}"}


@mcp.tool
def predict_umbrella_needed(location: str, date: str = None) -> dict:
    """Decide whether to bring an umbrella on a given day.

    This is a derived judgment call, not a raw API passthrough: it pulls the
    forecast, selects the target day, and applies an explicit rule — an
    umbrella is advised when that day's maximum precipitation probability
    exceeds the configured threshold (default 40%).

    Args:
        location: City name or "lat,lon" string.
        date: Target day as "YYYY-MM-DD". Defaults to the next forecast day.

    Returns:
        A dict with location, date, precip_chance_pct, umbrella_needed (bool),
        threshold_pct, and a human-readable reasoning string. On failure,
        {"error": ...}.
    """
    try:
        forecast = weather_broker.get_forecast(location, days=16)
        days = forecast["days"]
        if date:
            day = next((d for d in days if d["date"] == date), None)
            if day is None:
                return {
                    "error": f"No forecast available for {date}. "
                             f"Available range: {days[0]['date']} to {days[-1]['date']}."
                }
        else:
            day = days[0]

        chance = day["precip_chance_pct"]
        needed = chance is not None and chance > UMBRELLA_THRESHOLD
        verdict = "bring an umbrella" if needed else "an umbrella is not needed"
        return {
            "location": forecast["location"],
            "date": day["date"],
            "precip_chance_pct": chance,
            "threshold_pct": UMBRELLA_THRESHOLD,
            "umbrella_needed": needed,
            "reasoning": f"{chance}% chance of precipitation vs a {UMBRELLA_THRESHOLD}% "
                         f"threshold, so {verdict}.",
        }
    except Exception as e:
        return {"error": f"Could not evaluate umbrella need for {location!r}: {e}"}


if __name__ == "__main__":
    # Databricks Apps routes external HTTP traffic to this port via app.yaml.
    port = int(os.getenv("DATABRICKS_APP_PORT", os.getenv("PORT", "8000")))
    mcp.run(transport="http", host="0.0.0.0", port=port)
