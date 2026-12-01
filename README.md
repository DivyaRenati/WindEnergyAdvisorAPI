# Wind Energy Production Advisor API

A **FastAPI** + **LLM** REST API that calculates how much wind energy a wind farm should produce and generates executive dispatch recommendations using **Azure OpenAI** or **Anthropic** (with a built-in deterministic fallback when no API key is configured).

## Features
- **FastAPI + Interactive Swagger UI** at `/docs`
- **Wind Turbine Power-Curve Engine** (`physics.py`): cubic ramp between cut-in and rated speeds, rated plateau, high-wind cut-out protection, availability, reserve margin, curtailment, and grid-deficit analysis
- **Optional Live Wind Forecast** (`weather.py`): fetches hourly 80m hub-height wind speeds via the free Open-Meteo API
- **Dual LLM Provider Support** (`llm.py`): switch between `azure_openai` and `anthropic` via `.env`

## Architecture

```
Client JSON (POST /estimate or /advise)
        │
        ▼
   [FastAPI app] ──(location given)──► [weather.py] Open-Meteo hourly 80 m wind speeds
        │                                   │
        ▼                                   │
   [physics.py] ◄───────────────────────────┘
   power curve, availability, reserve margin, curtailment, grid deficit
        │
        ├──► /estimate response
        ▼
   [llm.py] Azure OpenAI or Anthropic ──(no API key)──► physics_only fallback
        │
        ▼
   /advise response (estimate + dispatch advice)
```

## Inputs and outputs

**Input** (`POST /api/v1/wind/estimate` or `/advise`): at least one of `location`, `avg_wind_speed_ms`, `hourly_wind_speeds_ms`. Optional: `turbine_count` (20), `rated_capacity_mw` (3.0), `hours` (24), `grid_demand_mwh`, `reserve_margin_pct`, `availability_pct`, and the cut-in, rated and cut-out speeds. `/advise` also takes `question` and `constraints`.

**Output:**
- `/estimate`: gross and recommended MWh, capacity factor, curtailment, grid deficit, cut-out and low-wind hours, and an hourly profile.
- `/advise`: the same estimate plus `mode`, a target MWh, a strategy summary, operational actions, and risks with mitigations.

## Setup

```powershell
cd "c:\Users\renati.divya\OneDrive - Subex Limited\Divya\Data Science\AI Projects\WindEnergyAdvisorAPI"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in either your **Azure OpenAI** or **Anthropic** credentials (or leave blank to test in `physics_only` fallback mode).

## Run the API Server

```powershell
$env:PYTHONPATH="src"
uvicorn wind_advisor.app:app --reload --port 8000
```

Open Swagger UI in your browser: `http://127.0.0.1:8000/docs`

## Endpoints
- `GET /health` — Service health and active LLM provider status
- `POST /api/v1/wind/estimate` — Fast physics-only wind production estimate
- `POST /api/v1/wind/advise` — Full physics estimate + Azure OpenAI / Anthropic dispatch recommendation

## Run Tests

```powershell
$env:PYTHONPATH="src"
pytest -v
```
