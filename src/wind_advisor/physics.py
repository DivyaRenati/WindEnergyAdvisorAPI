"""Deterministic wind turbine power-curve and dispatch production calculator."""
from __future__ import annotations

from .schemas import HourlyPoint, WindEstimateRequest, WindEstimateResponse


def turbine_power_mw(
    wind_speed_ms: float,
    rated_capacity_mw: float,
    cut_in_ms: float = 3.0,
    rated_ms: float = 12.0,
    cut_out_ms: float = 25.0,
) -> float:
    """Standard cubic power-curve model for a single wind turbine."""
    if wind_speed_ms < cut_in_ms or wind_speed_ms >= cut_out_ms:
        return 0.0
    if wind_speed_ms >= rated_ms:
        return rated_capacity_mw
    # Cubic ramp between cut-in and rated wind speed
    fraction = (wind_speed_ms**3 - cut_in_ms**3) / (rated_ms**3 - cut_in_ms**3)
    return rated_capacity_mw * fraction


def compute_wind_estimate(
    req: WindEstimateRequest,
    hourly_winds: list[float],
    wind_data_source: str,
) -> WindEstimateResponse:
    """Compute hourly and aggregate wind energy production, curtailment, and deficit."""
    installed_mw = req.turbine_count * req.rated_capacity_mw
    availability = req.availability_pct / 100.0
    reserve_factor = 1.0 - (req.reserve_margin_pct / 100.0)

    profile: list[HourlyPoint] = []
    cut_out_hours = 0
    low_wind_hours = 0
    gross_mwh = 0.0

    for idx, speed in enumerate(hourly_winds, start=1):
        if speed >= req.cut_out_speed_ms:
            cut_out_hours += 1
        elif speed < req.cut_in_speed_ms:
            low_wind_hours += 1

        per_turbine = turbine_power_mw(
            speed,
            rated_capacity_mw=req.rated_capacity_mw,
            cut_in_ms=req.cut_in_speed_ms,
            rated_ms=req.rated_speed_ms,
            cut_out_ms=req.cut_out_speed_ms,
        )
        fleet_mw = round(per_turbine * req.turbine_count * availability, 3)
        gross_mwh += fleet_mw
        profile.append(HourlyPoint(hour=idx, wind_speed_ms=round(speed, 2), power_mw=fleet_mw))

    hours = len(hourly_winds)
    dispatchable_mwh = gross_mwh * reserve_factor

    if req.grid_demand_mwh is not None:
        recommended_mwh = min(dispatchable_mwh, req.grid_demand_mwh)
        curtailment_mwh = max(0.0, dispatchable_mwh - req.grid_demand_mwh)
        grid_deficit_mwh = max(0.0, req.grid_demand_mwh - dispatchable_mwh)
    else:
        recommended_mwh = dispatchable_mwh
        curtailment_mwh = 0.0
        grid_deficit_mwh = 0.0

    max_possible_mwh = installed_mw * hours
    capacity_factor_pct = (gross_mwh / max_possible_mwh * 100.0) if max_possible_mwh > 0 else 0.0

    return WindEstimateResponse(
        wind_data_source=wind_data_source,
        installed_capacity_mw=round(installed_mw, 2),
        hours=hours,
        mean_wind_speed_ms=round(sum(hourly_winds) / hours, 2),
        max_wind_speed_ms=round(max(hourly_winds), 2),
        gross_available_mwh=round(gross_mwh, 2),
        recommended_production_mwh=round(recommended_mwh, 2),
        capacity_factor_pct=round(capacity_factor_pct, 2),
        curtailment_mwh=round(curtailment_mwh, 2),
        grid_deficit_mwh=round(grid_deficit_mwh, 2),
        cut_out_hours=cut_out_hours,
        low_wind_hours=low_wind_hours,
        hourly_profile=profile,
    )
