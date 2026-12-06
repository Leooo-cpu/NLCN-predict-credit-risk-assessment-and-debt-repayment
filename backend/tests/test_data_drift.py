from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models.credit_case import CreditCase
from app.models.data_drift import DataDriftSchedule
from app.services import data_drift
from tests.test_credit_case_imports import auth
from tests.test_credit_cases import INPUTS, headers

ROOT = "/api/data-drift"


def reference():
    return {"training_size": 200, "features": {
        "AMT_CREDIT": {"kind": "numeric", "minimum": 1, "maximum": 10, "cutpoints": [5],
                       "labels": ["Thiếu", "< 1", "[1, 5)", "[5, 10]", "> 10"], "counts": [0, 0, 100, 100, 0]},
        "OCCUPATION_TYPE": {"kind": "categorical", "common": ["Laborers"], "rare": ["IT staff"],
                            "labels": ["Thiếu", "Nhóm hiếm", "Chưa xuất hiện", "Laborers"], "counts": [1, 1, 0, 198]},
    }}


def comparison_inputs(credit, occupation="Laborers"):
    return {**INPUTS, "AMT_CREDIT": credit, "OCCUPATION_TYPE": occupation}


def test_psi_checks_sample_and_counts_missing_and_new_categories():
    same = [comparison_inputs(3)] * 100 + [comparison_inputs(7)] * 98
    same += [comparison_inputs(7, None), comparison_inputs(7, "IT staff")]
    outcome, size, fields = data_drift.compare(reference(), same)
    assert outcome == "stable" and size == 200
    assert all(field["psi"] == pytest.approx(0) for field in fields)
    outcome, size, fields = data_drift.compare(reference(), same[:199])
    assert outcome == "insufficient_sample" and size == 199 and fields[0]["psi"] is None
    changed = [comparison_inputs(12, "Unseen")] * 190 + [comparison_inputs(3, "XNA")] * 10
    outcome, _, fields = data_drift.compare(reference(), changed)
    assert outcome == "alert" and all(field["psi"] >= 0.25 for field in fields)
    assert fields[0]["bins"][-1]["observed_share"] == 0.95
    assert fields[1]["bins"][2]["observed_share"] == 0.95
    assert fields[1]["observed_missing_rate"] == 0.05


def test_admin_monitoring_filters_sources_and_persists_alerts(client, monkeypatch):
    admin = auth(client, "admin")
    officer = headers(client)
    active = {"model_version": "v1", "algorithm": "XGBoost", "deployment_number": 1, "reference": None}
    monkeypatch.setattr(data_drift, "request_home_credit", lambda *args, **kwargs: active)
    assert client.get(ROOT, headers=officer).status_code == 403
    assert client.post(f"{ROOT}/runs", headers=officer, json={"window_days": 30}).status_code == 403
    assert client.put(f"{ROOT}/schedule", headers=officer, json={"window_days": 30, "interval_hours": 1}).status_code == 403
    with SessionLocal() as db:
        for i in range(200):
            db.add(CreditCase(display_name=f"Kiểm thử thực tế {i}", source="user_supplied" if i < 150 else "excel_import",
                              data_origin="real", inputs_json=comparison_inputs(12, "Unseen")))
        db.add_all([
            CreditCase(display_name="Từ bộ dữ liệu", input_revision=1, source="Home Credit Data",
                       source_application_id=910, data_origin="real", inputs_json=INPUTS),
            CreditCase(display_name="CSV dataset", source="excel_import", data_origin="dataset", inputs_json=INPUTS),
            CreditCase(display_name="Hồ sơ mẫu", source="user_supplied", data_origin="sample", inputs_json=INPUTS),
            CreditCase(display_name="Hồ sơ cũ", source="excel_import", inputs_json=INPUTS),
            CreditCase(display_name="Ngoài khoảng", source="user_supplied", data_origin="real", inputs_json=INPUTS,
                       created_at=datetime.now(timezone.utc) - timedelta(days=90)),
        ])
        db.commit()
    first = client.post(f"{ROOT}/runs", headers=admin, json={"window_days": 30})
    assert first.status_code == 201, first.text
    assert first.json()["status"] == "no_reference" and first.json()["features"] == []
    active.update(model_version="v2", deployment_number=2, reference=reference())
    fresh = client.get(ROOT, headers=admin).json()
    assert fresh["reference_available"] and fresh["latest"] is None
    result = client.post(f"{ROOT}/runs", headers=admin, json={"window_days": 30}).json()
    assert result["status"] == "alert" and result["model_version"] == "v2"
    assert result["sample_size"] == 200
    assert result["source_counts"] == {"real_manual": 150, "real_import": 50, "dataset": 2, "sample": 1, "unverified": 1}
    assert client.get(f"{ROOT}/runs?alerts_only=true", headers=admin).json()["total"] == 1
    assert client.get(f"{ROOT}/runs/{result['id']}", headers=admin).json() == result
    assert "data_drift" not in client.get("/api/credit-cases/summary", headers=officer).json()
    assert client.get("/api/credit-cases/summary", headers=admin).json()["data_drift"]["id"] == result["id"]


def test_scheduler_claims_a_due_run_once(client, monkeypatch):
    admin = auth(client, "admin")
    monkeypatch.setattr(data_drift, "request_home_credit",
                        lambda *args, **kwargs: {"model_version": "old", "reference": None, "deployment_number": 1})
    saved = client.put(f"{ROOT}/schedule", headers=admin, json={"window_days": 15, "interval_hours": 2})
    assert saved.status_code == 200, saved.text
    assert saved.json()["next_run_at"]
    with SessionLocal() as db:
        schedule = db.scalar(select(DataDriftSchedule))
        schedule.next_run_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert data_drift.scheduled_check()
    assert not data_drift.scheduled_check()
    history = client.get(f"{ROOT}/runs", headers=admin).json()["items"]
    assert len(history) == 1 and history[0]["trigger"] == "scheduled"
    assert history[0]["status"] == "no_reference"
    assert client.put(f"{ROOT}/schedule", headers=admin, json={"window_days": 15, "interval_hours": None}).json()["next_run_at"] is None
