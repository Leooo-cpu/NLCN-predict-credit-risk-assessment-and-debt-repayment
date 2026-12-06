from uuid import uuid4

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models.credit_case import CreditCase, CreditPrediction
from app.models.user import User
from app.services import credit_batches
from tests.test_credit_case_imports import auth as import_auth
from tests.test_credit_cases import INPUTS, headers

ROOT = "/api/credit-batches"
MODEL = {"version": "pinned", "pipeline_sha256": "a" * 64, "classification_threshold": 0.4,
         "algorithm": "RandomForest", "deployment_number": 7}
RESULT = {"payment_difficulty_probability": 0.43, "classification_threshold": 0.4,
          "predicted_payment_difficulty": True, "model_version": "pinned", "algorithm": "RandomForest",
          "deployment_number": 7, "data_source": "Home Credit Default Risk", "risk_level": "NOT_VALIDATED",
          "credit_score": 613.50, "explanation": {"status": "unavailable"}}


def add_cases():
    with SessionLocal() as db:
        officer_id = db.scalar(select(User.id).where(User.role == "OFFICER"))
        cases = [
            CreditCase(display_name=f"Kiểm thử {i}", source="excel_import", input_revision=1,
                       import_id="a" * 32, imported_by=officer_id, inputs_json={**INPUTS, "AMT_CREDIT": 100 + i})
            for i in range(3)
        ]
        db.add_all(cases)
        db.flush()
        ids = [case.id for case in cases]
        db.commit()
        return ids


def test_batch_snapshot_partial_failure_idempotence_and_retry(client, monkeypatch):
    auth = headers(client)
    ids = add_cases()
    calls = []

    def ml(method, path, payload=None, **kwargs):
        if path == "/model/info":
            return MODEL
        assert (method, path, kwargs) == ("POST", "/predict/batch", {"training": True})
        assert (payload["model_version"], payload["model_checksum"], payload["threshold"]) == ("pinned", "a" * 64, 0.4)
        calls.append(payload["rows"])
        if len(calls) == 1:
            return {"rows": [{"result": RESULT}, {"result": RESULT}, {"error": "Đầu vào thiếu"}]}
        return {"rows": [{"result": RESULT} for _ in payload["rows"]]}

    monkeypatch.setattr(credit_batches, "request_home_credit", ml)
    assert client.get(f"{ROOT}/imports", headers=auth).json()["items"][0]["total"] == 3
    for selection in ({"mode": "cases", "case_ids": ids}, {"mode": "filter", "q": "Kiểm thử"},
                      {"mode": "import", "import_id": "a" * 32}):
        response = client.post(f"{ROOT}/preview", headers=auth, json=selection)
        assert response.status_code == 200, response.text
        assert response.json() == {"total": 3}
    request = {"request_key": str(uuid4()), "selection": selection, "expected_total": 3}
    stale_count = client.post(ROOT, headers=auth, json={**request, "expected_total": 2})
    assert stale_count.status_code == 409, stale_count.text
    queued = client.post(ROOT, headers=auth, json=request)
    assert queued.status_code == 202, queued.text
    job = queued.json()
    job_url = f"{ROOT}/{job['id']}"
    assert client.post(ROOT, headers=auth, json=request).json()["id"] == job["id"]
    assert client.post(ROOT, headers=auth, json={**request, "expected_total": 1}).status_code == 409
    with SessionLocal() as db:
        edited = db.get(CreditCase, ids[1])
        edited.input_revision += 1
        edited.inputs_json = {**edited.inputs_json, "AMT_CREDIT": 567}
        db.commit()
    assert credit_batches.process_next_chunk()
    assert not credit_batches.process_next_chunk()
    assert calls[0][1]["AMT_CREDIT"] == 101
    detail = client.get(job_url, headers=auth).json()
    assert (detail["processed"], detail["succeeded"], detail["failed"], detail["progress"]) == (3, 1, 2, 100)
    assert detail["errors"][0]["input_revision"] == 1
    assert "đã thay đổi" in detail["errors"][0]["message"]
    assert detail["errors"][1]["message"] == "Đầu vào thiếu"
    with SessionLocal() as db:
        assert db.scalar(select(func.count(CreditPrediction.id))) == 1
    retry_body = {"request_key": str(uuid4()), "expected_total": 2}
    retry = client.post(f"{job_url}/retry", headers=auth, json=retry_body)
    assert retry.status_code == 202, retry.text
    retry_url = f"{ROOT}/{retry.json()['id']}"
    assert credit_batches.process_next_chunk()
    assert calls[1][0]["AMT_CREDIT"] == 567
    assert client.get(retry_url, headers=auth).json()["succeeded"] == 2
    assert client.get(job_url, headers=auth).json()["failed"] == 2
    assert client.get(f"/api/credit-cases/{ids[1]}/predictions", headers=auth).json()[0]["input_revision"] == 2


def test_batch_visibility_and_reclaim_expired_worker(client, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.models.credit_batch import CreditBatch

    auth = headers(client)
    admin = import_auth(client, "admin")
    ids = add_cases()
    monkeypatch.setattr(credit_batches, "request_home_credit",
                        lambda method, path, *args, **kwargs: MODEL if method == "GET" else {"rows": [{"result": RESULT}]})
    response = client.post(ROOT, headers=admin, json={
        "selection": {"mode": "cases", "case_ids": [ids[0]]}, "request_key": str(uuid4()), "expected_total": 1,
    })
    assert response.status_code == 202, response.text
    job_id = response.json()["id"]
    assert client.get(f"{ROOT}/{job_id}", headers=auth).status_code == 404
    assert client.get(ROOT, headers=auth).json()["items"] == []
    assert client.get(ROOT).status_code == 401
    with SessionLocal() as db:
        job = db.get(CreditBatch, job_id)
        job.status = "running"
        job.lease_token = "expired"
        job.lease_until = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert credit_batches.process_next_chunk()
    assert client.get(f"{ROOT}/{job_id}", headers=admin).json()["succeeded"] == 1
