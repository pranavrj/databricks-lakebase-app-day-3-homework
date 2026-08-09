# Weather-Forecast MCP Server + Agent

A Model Context Protocol (MCP) server that exposes weather-forecast tools,
plus a Databricks agent (via **AI Playground**) that calls those tools to
answer natural-language weather questions. Built on **Databricks Free Edition**,
modeled on the Day 3 Alpaca paper-trading reference (`mcp_server/` pattern).

## Architecture

```
AI Playground (tools-enabled model)
        |  (MCP tool calls, streamable HTTP)
        v
weather_mcp_server.py  (FastMCP, deployed as a Databricks App)
        |
        v
weather_broker.py  --(HTTPS, no API key)-->  Open-Meteo
                                             (geocoding + forecast APIs)
```

- `weather_mcp_server.py` — FastMCP server; thin `@mcp.tool` functions served
  over streamable HTTP on `DATABRICKS_APP_PORT`.
- `weather_broker.py` — adapter holding all Open-Meteo HTTP/parsing. No secrets.

## Data source and auth

**Open-Meteo**, chosen because it needs no signup and no API key, so the whole
pipeline can be built and tested with zero secrets management. Place names are
resolved to coordinates with Open-Meteo's free geocoding endpoint, then the
forecast endpoint is queried. Auth method: **none required**.

## Tools

| Tool | Purpose |
|------|---------|
| `get_current_weather(location)` | Current temp, conditions, humidity, wind. |
| `get_forecast(location, days)` | Daily high/low, precip chance, conditions for N days (1–16). |
| `predict_umbrella_needed(location, date)` | Derived judgment: umbrella advised when the day's max precip probability exceeds the threshold (default 40%). Returns the probability, a boolean, and its reasoning. |

`location` accepts a city name (e.g. `"Chicago"`) or a `"lat,lon"` string.
Every tool returns `{"error": ...}` on a bad location or API failure rather
than raising, so the agent can respond sensibly instead of crashing.

## Setup

### 1. Run and test locally (optional but recommended)

```bash
pip install -r requirements.txt
python weather_mcp_server.py        # serves MCP on :8000
```

Sanity-check with an MCP Inspector or curl before deploying.

### 2. Deploy as a Databricks App

Free Edition allows one app per account, so this MCP server is that app (the
optional dashboard from the reference is skipped). Push this folder to a Git
repo, create a Git folder in Databricks, then **Compute > Apps > Create app >
Custom**, point its source at this folder (so it picks up `app.yaml`), and
deploy. Copy the app URL — that's the MCP endpoint.

### 3. Register the MCP server in AI Playground

1. Open **AI Playground** and pick a model labeled **Tools enabled**.
2. **Tools > + Add tool > MCP Servers > External MCP servers**.
3. Add the deployed app URL (streamable HTTP) and save. The three tools appear.

### 4. Agent system prompt

> You are a weather assistant. Only state weather facts that come from a tool
> call — always call a tool before answering. Resolve the location first; if it
> can't be resolved, ask the user to clarify rather than guessing. For
> "should I bring an umbrella / a jacket" questions, call
> `predict_umbrella_needed` (or `get_forecast`) and explain the reasoning. If a
> tool returns an error, tell the user you couldn't retrieve the data.

## Demo (replace with your own screenshots/transcripts)

1. **"What's the weather in Chicago right now?"** → calls `get_current_weather("Chicago")` → reports temp/conditions/humidity/wind.
2. **"Will it rain in Austin this weekend?"** → calls `get_forecast("Austin", 5)` → summarizes weekend precip chances.
3. **"Should I bring an umbrella to Seattle tomorrow?"** → calls `predict_umbrella_needed("Seattle")` → returns the boolean + reasoning.

## Known limitations / future work

- Open-Meteo is forecast/current only — no severe-weather alerts. Layering in
  the NWS alerts API as a fourth tool would add US severe-weather coverage.
- Geocoding takes the first match; ambiguous names ("Springfield") resolve to
  the most prominent one. Accepting a country/state hint would disambiguate.
- Agent runs via AI Playground MCP tools rather than a full Agent Bricks agent,
  as Agent Bricks was not enabled in this Free Edition workspace.
- Units are metric (°C, km/h); a units parameter could add imperial output.
