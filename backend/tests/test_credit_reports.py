from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from sqlalchemy import select

from app.database import SessionLocal
from app.models.audit_log import AuditLog
from app.models.credit_batch import CreditBatch, CreditBatchItem
from app.models.credit_case import CreditCase
from app.routers import credit_cases
from tests.test_credit_case_imports import auth as import_auth
from tests.test_credit_cases import INPUTS, headers, ml_stub

ROOT = "/api/credit-reports"
NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def score(client, auth, name):
    case = client.post("/api/credit-cases", headers=auth, json={"display_name": name, "inputs": INPUTS}).json()
    prediction = client.post(f"/api/credit-cases/{case['id']}/score", headers=auth,
                             json={"expected_revision": 1}).json()
    return case["id"], prediction["id"]


def sheet(response):
    assert response.status_code == 200, response.text
    with ZipFile(BytesIO(response.content)) as book:
        return ET.fromstring(book.read("xl/worksheets/sheet1.xml"))


def test_pdf_and_excel_use_saved_data_and_plain_text_cells(client, ml_stub, monkeypatch):
    auth = headers(client)
    case_id, prediction_id = score(client, auth, "=SUM(1,2)")
    other_case, other_prediction = score(client, auth, "Hồ sơ thứ hai")
    with SessionLocal() as db:
        case = db.get(CreditCase, case_id)
        case.external_code = "+HS-00001"
        case.inputs_json = {**INPUTS, "AMT_CREDIT": 111.0}
        case.input_revision = 2
        db.commit()

    def unavailable(*args, **kwargs):
        raise AssertionError("Reports must not call the ML service")

    monkeypatch.setattr(credit_cases, "request_home_credit", unavailable)
    pdf_url = f"{ROOT}/predictions/{prediction_id}/pdf"
    assert client.get(pdf_url).status_code == 401
    response = client.get(pdf_url, headers=auth)
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"%PDF-") and b"/FontFile2" in response.content
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-type"] == "application/pdf"
    binary = client.get(pdf_url, headers={**auth, "Accept": "application/octet-stream"})
    assert binary.headers["content-type"] == "application/octet-stream" and binary.content.startswith(b"%PDF-")
    filtered = sheet(client.post(f"{ROOT}/excel", headers=auth, json={"mode": "filter", "q": "HS-00001"}))
    assert filtered.find(".//x:f", NS) is None
    assert filtered.find(".//x:c[@r='A2']/x:is/x:t", NS).text == "+HS-00001"
    assert filtered.find(".//x:c[@r='B2']/x:is/x:t", NS).text == "=SUM(1,2)"
    assert float(filtered.find(".//x:c[@r='N2']/x:v", NS).text) == INPUTS["AMT_CREDIT"]
    assert float(filtered.find(".//x:c[@r='P2']/x:v", NS).text) == -INPUTS["DAYS_BIRTH"]
    assert float(filtered.find(".//x:c[@r='Q2']/x:v", NS).text) == -INPUTS["DAYS_EMPLOYED"]
    assert float(filtered.find(".//x:c[@r='G2']/x:v", NS).text) == 0.3
    assert filtered.find(".//x:autoFilter", NS).get("ref") == "A1:S2"
    assert len(filtered.findall(".//x:col", NS)) > 1
    selected = sheet(client.post(f"{ROOT}/excel", headers=auth,
                                 json={"mode": "predictions", "prediction_ids": [prediction_id, other_prediction]}))
    assert len(selected.findall(".//x:row", NS)) == 3
    by_case = sheet(client.post(f"{ROOT}/excel", headers=auth, json={"mode": "case", "case_id": other_case}))
    assert by_case.find(".//x:c[@r='B2']/x:is/x:t", NS).text == "Hồ sơ thứ hai"
    with SessionLocal() as db:
        actions = db.scalars(select(AuditLog.action).where(AuditLog.action.like("EXPORT_CREDIT%"))).all()
        assert sorted(actions) == ["EXPORT_CREDIT_EXCEL"] * 3 + ["EXPORT_CREDIT_PDF"] * 2


def test_batch_report_limits_scope_and_excludes_failures(client, ml_stub):
    auth = headers(client)
    admin = import_auth(client, "admin")
    case_id, prediction_id = score(client, auth, "Đã xử lý")
    other_id, _ = score(client, auth, "Có lịch sử riêng")
    with SessionLocal() as db:
        batch = CreditBatch(created_by=1, request_key="test-report", request_signature="test",
                            model_version="fixture", model_checksum="a" * 64, algorithm="XGBoost",
                            threshold=0.5, total=2, succeeded=1, failed=1, status="completed")
        db.add(batch)
        db.flush()
        for id_, state, result in [(case_id, "succeeded", prediction_id), (other_id, "failed", None)]:
            db.add(CreditBatchItem(job_id=batch.id, case_id=id_, input_revision=1,
                                   status=state, prediction_id=result, inputs_snapshot=INPUTS))
        batch_id = batch.id
        db.commit()
    payload = {"mode": "batch", "batch_id": batch_id}
    assert client.post(f"{ROOT}/excel", headers=auth, json=payload).status_code == 404
    admin_sheet = sheet(client.post(f"{ROOT}/excel", headers=admin, json=payload))
    assert len(admin_sheet.findall(".//x:row", NS)) == 2
    assert admin_sheet.find(".//x:c[@r='B2']/x:is/x:t", NS).text == "Đã xử lý"
