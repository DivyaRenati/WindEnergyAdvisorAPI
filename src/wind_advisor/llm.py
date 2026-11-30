"""Unified LLM client supporting Azure OpenAI and Anthropic with deterministic fallback."""
from __future__ import annotations

import json
import logging

import httpx

from .config import Settings
from .schemas import LLMAdvice, WindAdviseRequest, WindEstimateResponse

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a senior renewable energy dispatch engineer advising a wind farm operator. "
    "Use ONLY the provided physics calculations and constraints. Return valid JSON with keys:\n"
    "- recommended_target_mwh (number)\n"
    "- strategy_summary (string, concise 2-3 sentence executive recommendation)\n"
    "- operational_actions (array of 3-5 concrete action strings)\n"
    "- risks_and_mitigations (array of 2-4 concise risk/mitigation strings)"
)


def _fallback_advice(req: WindAdviseRequest, est: WindEstimateResponse) -> LLMAdvice:
    actions = [
        f"Set dispatch target to {est.recommended_production_mwh:.1f} MWh over the next {est.hours}h "
        f"(capacity factor {est.capacity_factor_pct:.1f}%).",
        f"Maintain the {req.reserve_margin_pct:.0f}% operational reserve margin for frequency stability.",
    ]
    if est.curtailment_mwh > 0:
        actions.append(
            f"Curtail or store {est.curtailment_mwh:.1f} MWh of surplus wind energy in battery/grid exports."
        )
    if est.grid_deficit_mwh > 0:
        actions.append(
            f"Schedule {est.grid_deficit_mwh:.1f} MWh from backup generation or storage to cover the wind shortfall."
        )
    if req.constraints:
        actions.append(f"Account for operator constraint: {req.constraints}")

    risks = []
    if est.cut_out_hours > 0:
        risks.append(
            f"High-wind cut-out detected for {est.cut_out_hours}h (max {est.max_wind_speed_ms} m/s); "
            "prepare automated turbine feathering and ramp-down reserves."
        )
    if est.low_wind_hours > 0:
        risks.append(
            f"Low-wind periods below cut-in for {est.low_wind_hours}h; pre-stage spinning reserves or battery discharge."
        )
    if not risks:
        risks.append("Monitor short-term wind ramp rates against forecast and adjust pitch control as needed.")

    summary = (
        f"Target {est.recommended_production_mwh:.1f} MWh of wind generation over {est.hours}h "
        f"from {est.installed_capacity_mw:.1f} MW installed capacity (gross available {est.gross_available_mwh:.1f} MWh, "
        f"mean wind {est.mean_wind_speed_ms:.1f} m/s)."
    )
    return LLMAdvice(
        recommended_target_mwh=est.recommended_production_mwh,
        strategy_summary=summary,
        operational_actions=actions,
        risks_and_mitigations=risks,
    )


def _build_user_payload(req: WindAdviseRequest, est: WindEstimateResponse) -> str:
    payload = {
        "question": req.question,
        "constraints": req.constraints,
        "physics_estimate": est.model_dump(exclude={"hourly_profile"}),
        "sample_hourly_profile": [p.model_dump() for p in est.hourly_profile[:12]],
    }
    return json.dumps(payload, indent=2)


def _call_azure_openai(settings: Settings, user_content: str) -> dict:
    url = (
        f"{settings.azure_endpoint}/openai/deployments/{settings.azure_deployment}"
        f"/chat/completions?api-version={settings.azure_api_version}"
    )
    headers = {"api-key": settings.azure_api_key, "Content-Type": "application/json"}
    body = {
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    }
    resp = httpx.post(url, headers=headers, json=body, timeout=settings.llm_timeout_s)
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return json.loads(content)


def _call_anthropic(settings: Settings, user_content: str) -> dict:
    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    body = {
        "model": settings.anthropic_model,
        "max_tokens": 600,
        "temperature": 0.2,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user_content}],
    }
    resp = httpx.post(url, headers=headers, json=body, timeout=settings.llm_timeout_s)
    resp.raise_for_status()
    text = resp.json()["content"][0]["text"].strip()
    # Strip optional markdown code fences if Anthropic wraps the JSON
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    return json.loads(text)


def generate_advice(
    settings: Settings,
    req: WindAdviseRequest,
    est: WindEstimateResponse,
) -> tuple[str, str, LLMAdvice]:
    """Return (mode, model_name, LLMAdvice) using Azure OpenAI, Anthropic, or deterministic fallback."""
    if not settings.is_llm_configured:
        return "physics_only", "deterministic-power-curve", _fallback_advice(req, est)

    user_content = _build_user_payload(req, est)
    try:
        if settings.llm_provider == "azure_openai":
            raw = _call_azure_openai(settings, user_content)
            return "azure_openai", settings.azure_deployment, LLMAdvice.model_validate(raw)
        if settings.llm_provider == "anthropic":
            raw = _call_anthropic(settings, user_content)
            return "anthropic", settings.anthropic_model, LLMAdvice.model_validate(raw)
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        log.warning("LLM provider '%s' failed (%s); falling back to physics_only.", settings.llm_provider, exc)

    return "physics_only", "deterministic-power-curve", _fallback_advice(req, est)
