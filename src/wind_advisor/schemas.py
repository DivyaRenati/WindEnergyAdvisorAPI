"""Pydantic v2 schemas for the Wind Energy Production Advisor API."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class WindEstimateRequest(BaseModel):
    location: str | None = Field(
        default=None,
        description="Optional city or region name for live wind forecast lookup (e.g., 'Calgary').",
        examples=["Calgary"],
    )
    avg_wind_speed_ms: float | None = Field(
        default=None,
        ge=0.0,
        le=60.0,
        description="Average wind speed at hub height in m/s (used if hourly_wind_speeds_ms is not provided).",
        examples=[8.5],
    )
    hourly_wind_speeds_ms: list[float] | None = Field(
        default=None,
        description="Optional explicit hourly wind speeds at hub height (m/s).",
        examples=[[7.2, 8.1, 9.0, 10.4, 8.8, 7.5]],
    )
    turbine_count: int = Field(default=20, ge=1, le=5000, description="Number of active wind turbines.")
    rated_capacity_mw: float = Field(
        default=3.0,
        gt=0.0,
        le=25.0,
        description="Rated nameplate capacity per turbine in MW.",
    )
    hours: int = Field(default=24, ge=1, le=168, description="Planning horizon in hours.")
    grid_demand_mwh: float | None = Field(
        default=None,
        gt=0.0,
        description="Target grid demand over the planning horizon (MWh). Used to compute curtailment or deficit.",
        examples=[600.0],
    )
    reserve_margin_pct: float = Field(
        default=10.0,
        ge=0.0,
        le=40.0,
        description="Operational reserve margin (%) held back for grid stability.",
    )
    availability_pct: float = Field(
        default=95.0,
        gt=0.0,
        le=100.0,
        description="Fleet availability (%) accounting for maintenance/downtime.",
    )
    cut_in_speed_ms: float = Field(default=3.0, ge=0.5, le=8.0)
    rated_speed_ms: float = Field(default=12.0, gt=5.0, le=20.0)
    cut_out_speed_ms: float = Field(default=25.0, gt=15.0, le=40.0)

    @model_validator(mode="after")
    def validate_wind_source(self) -> WindEstimateRequest:
        if not self.hourly_wind_speeds_ms and self.avg_wind_speed_ms is None and not self.location:
            raise ValueError("Provide at least one of: location, avg_wind_speed_ms, or hourly_wind_speeds_ms.")
        if not (self.cut_in_speed_ms < self.rated_speed_ms < self.cut_out_speed_ms):
            raise ValueError("Speeds must satisfy cut_in_speed_ms < rated_speed_ms < cut_out_speed_ms.")
        return self


class WindAdviseRequest(WindEstimateRequest):
    question: str = Field(
        default="How much wind energy should we produce over this horizon and what operational steps should we take?",
        min_length=5,
        max_length=1000,
        description="Decision question for the LLM energy advisor.",
    )
    constraints: str | None = Field(
        default=None,
        max_length=500,
        description="Optional operational constraints (e.g., battery storage, transmission limits, maintenance).",
        examples=["50 MWh battery storage available; 2 turbines scheduled for inspection."],
    )


class HourlyPoint(BaseModel):
    hour: int
    wind_speed_ms: float
    power_mw: float


class WindEstimateResponse(BaseModel):
    wind_data_source: str
    installed_capacity_mw: float
    hours: int
    mean_wind_speed_ms: float
    max_wind_speed_ms: float
    gross_available_mwh: float
    recommended_production_mwh: float
    capacity_factor_pct: float
    curtailment_mwh: float
    grid_deficit_mwh: float
    cut_out_hours: int
    low_wind_hours: int
    hourly_profile: list[HourlyPoint]


class LLMAdvice(BaseModel):
    recommended_target_mwh: float
    strategy_summary: str
    operational_actions: list[str]
    risks_and_mitigations: list[str]


class WindAdviseResponse(BaseModel):
    mode: Literal["azure_openai", "anthropic", "physics_only"]
    model: str
    estimate: WindEstimateResponse
    advice: LLMAdvice


class HealthResponse(BaseModel):
    status: Literal["ok"]
    llm_provider: str
    llm_configured: bool
    model: str
