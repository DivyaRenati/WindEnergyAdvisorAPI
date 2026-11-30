"""FastAPI application for the Wind Energy Production Advisor API."""
from __future__ import annotations

import httpx
from fastapi import FastAPI, HTTPException

from .config import get_settings
from .llm import generate_advice
from .physics import compute_wind_estimate
from .schemas import (
    HealthResponse,
    WindAdviseRequest,
    WindAdviseResponse,
    WindEstimateRequest,
    WindEstimateResponse,
)
from .weather import fetch_hourly_wind_speeds

app = FastAPI(
    title="Wind Energy Production Advisor API",
    description=(
        "FastAPI + LLM application that estimates how much wind energy should be produced "
        "using turbine power-curve physics, optional live Open-Meteo wind forecasts, and "
        "Azure OpenAI or Anthropic for executive dispatch recommendations."
    ),
    version="1.0.0",
)


def _resolve_hourly_winds(req: WindEstimateRequest, timeout_s: float) -> tuple[list[float], str]:
    if req.hourly_wind_speeds_ms:
        return [float(v) for v in req.hourly_wind_speeds_ms], "user_hourly_profile"

    if req.location:
        try:
            return fetch_hourly_wind_speeds(req.location, req.hours, timeout_s=timeout_s)
        except (httpx.HTTPError, ValueError) as exc:
            if req.avg_wind_speed_ms is not None:
                return [req.avg_wind_speed_ms] * req.hours, f"fallback_avg_wind_speed ({exc})"
            raise HTTPException(
                status_code=502,
                detail=(
                    f"Live weather lookup failed for '{req.location}': {exc}. "
                    "Provide 'avg_wind_speed_ms' or 'hourly_wind_speeds_ms' as a fallback."
                ),
            ) from exc

    assert req.avg_wind_speed_ms is not None
    return [req.avg_wind_speed_ms] * req.hours, "user_avg_wind_speed"


@app.get("/health", response_model=HealthResponse, tags=["System"])
def health() -> HealthResponse:
    settings = get_settings()
    model = (
        settings.azure_deployment
        if settings.llm_provider == "azure_openai"
        else settings.anthropic_model
        if settings.llm_provider == "anthropic"
        else "deterministic-power-curve"
    )
    return HealthResponse(
        status="ok",
        llm_provider=settings.llm_provider,
        llm_configured=settings.is_llm_configured,
        model=model,
    )


@app.post("/api/v1/wind/estimate", response_model=WindEstimateResponse, tags=["Wind Energy"])
def estimate_wind_production(req: WindEstimateRequest) -> WindEstimateResponse:
    """Calculate hourly and total recommended wind energy production (physics-only, zero LLM cost)."""
    settings = get_settings()
    winds, source = _resolve_hourly_winds(req, timeout_s=settings.weather_timeout_s)
    return compute_wind_estimate(req, winds, source)


@app.post("/api/v1/wind/advise", response_model=WindAdviseResponse, tags=["Wind Energy"])
def advise_wind_production(req: WindAdviseRequest) -> WindAdviseResponse:
    """Compute wind energy production and generate an Azure OpenAI / Anthropic dispatch recommendation."""
    settings = get_settings()
    winds, source = _resolve_hourly_winds(req, timeout_s=settings.weather_timeout_s)
    estimate = compute_wind_estimate(req, winds, source)
    mode, model, advice = generate_advice(settings, req, estimate)
    return WindAdviseResponse(mode=mode, model=model, estimate=estimate, advice=advice)
