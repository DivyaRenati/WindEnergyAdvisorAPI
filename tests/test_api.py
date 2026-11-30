"""Unit and FastAPI integration tests for WindEnergyAdvisorAPI."""
from __future__ import annotations

import json
import pytest
from fastapi.testclient import TestClient

from wind_advisor import llm
from wind_advisor.app import app
from wind_advisor.physics import turbine_power_mw

client = TestClient(app)


def test_turbine_power_curve_boundaries() -> None:
    assert turbine_power_mw(2.5, rated_capacity_mw=3.0) == 0.0  # below cut-in
    assert turbine_power_mw(12.0, rated_capacity_mw=3.0) == 3.0  # rated plateau
    assert turbine_power_mw(25.0, rated_capacity_mw=3.0) == 0.0  # cut-out safety shutdown
    mid = turbine_power_mw(8.0, rated_capacity_mw=3.0)
    assert 0.5 < mid < 1.5


def test_health_endpoint() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "llm_provider" in body


def test_estimate_endpoint_curtailment_and_deficit() -> None:
    # High wind -> surplus curtailed against 200 MWh demand
    resp = client.post(
        "/api/v1/wind/estimate",
        json={
            "avg_wind_speed_ms": 13.0,
            "turbine_count": 10,
            "rated_capacity_mw": 3.0,
            "hours": 10,
            "grid_demand_mwh": 200.0,
            "reserve_margin_pct": 10.0,
            "availability_pct": 100.0,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["gross_available_mwh"] == 300.0
    assert data["recommended_production_mwh"] == 200.0
    assert data["curtailment_mwh"] == 70.0
    assert data["grid_deficit_mwh"] == 0.0


def test_advise_endpoint_physics_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AZURE_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    resp = client.post(
        "/api/v1/wind/advise",
        json={
            "hourly_wind_speeds_ms": [2.0, 8.0, 12.0, 26.0],
            "turbine_count": 10,
            "rated_capacity_mw": 3.0,
            "grid_demand_mwh": 80.0,
            "question": "How much wind energy should we produce over these 4 hours?",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "physics_only"
    assert body["estimate"]["cut_out_hours"] == 1
    assert body["estimate"]["low_wind_hours"] == 1
    assert body["advice"]["recommended_target_mwh"] == body["estimate"]["recommended_production_mwh"]


def test_advise_endpoint_with_mocked_anthropic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")

    fake_json = {
        "recommended_target_mwh": 420.5,
        "strategy_summary": "Produce 420.5 MWh and hold 10% spinning reserve.",
        "operational_actions": ["Dispatch 20 turbines at standard pitch."],
        "risks_and_mitigations": ["Monitor evening ramp-down."],
    }

    class FakeResp:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return {"content": [{"text": json.dumps(fake_json)}]}

    monkeypatch.setattr(llm.httpx, "post", lambda *a, **kw: FakeResp())

    resp = client.post(
        "/api/v1/wind/advise",
        json={"avg_wind_speed_ms": 9.5, "turbine_count": 20, "rated_capacity_mw": 3.0, "hours": 24},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "anthropic"
    assert body["advice"]["recommended_target_mwh"] == 420.5
