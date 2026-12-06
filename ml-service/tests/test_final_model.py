import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import scoring
from app.home_credit_features import FEATURES
from app.main import app
from training import train


def test_selection_ap_then_auc_then_fixed_order():
    def results(ap, auc):
        return {name: {"summary": {"ap_mean": ap[i], "roc_auc_mean": auc[i]}} for i, name in enumerate(train.MODEL_NAMES)}
    assert train.select_model(results([0.3, 0.2, 0.1], [0.5, 0.9, 0.9])) == "LogisticRegression"
    assert train.select_model(results([0.3, 0.3, 0.1], [0.6, 0.7, 0.9])) == "RandomForest"
    assert train.select_model(dict(reversed(list(results([0.3] * 3, [0.6] * 3).items())))) == "LogisticRegression"


@pytest.fixture()
def active_client(monkeypatch):
    # Only reload/predict on the saved Training sample. Never load or evaluate the Test CSV.
    root = Path(__file__).resolve().parents[1] / "artifacts"
    manifest = root / "active_model.json"
    if not manifest.is_file():
        pytest.skip("Train/activate a version to run saved-model API integration checks")
    monkeypatch.setattr(scoring, "_PIPELINE", None)
    monkeypatch.setattr(scoring, "_METADATA", {})
    with TestClient(app) as client:
        yield client, client.get("/model/sample").json()


def test_active_model_api_valid_missing_extra_and_null(active_client, monkeypatch):
    client, sample = active_client
    assert not {"TARGET", "SK_ID_CURR"} & set(sample)
    valid = client.post("/predict", json=sample)
    assert valid.status_code == 200, valid.text
    prediction = valid.json()
    assert prediction["data_source"].startswith("Home Credit")
    assert prediction["risk_level"] == "NOT_VALIDATED"
    assert not prediction["risk_bands_validated"]
    info = client.get("/model/info").json()
    assert prediction["classification_threshold"] == info["classification_threshold"]
    assert prediction["deployment_number"] == info["deployment_number"]
    assert prediction["predicted_payment_difficulty"] == (
        prediction["payment_difficulty_probability"] >= info["classification_threshold"]
    )
    assert prediction["shap_explanation"] == []
    explanation = prediction["explanation"]
    assert explanation["status"] == "available"
    assert explanation["baseline_probability"] + sum(row["value"] for row in explanation["contributions"]) == pytest.approx(
        prediction["payment_difficulty_probability"]
    )
    assert client.post("/predict?include_explanation=false", json=sample).json()["explanation"] is None
    assert "repayment_probability" not in prediction
    assert client.post("/predict", json={**sample, "TARGET": 1}).status_code == 422
    assert client.post("/predict", json={**sample, "SK_ID_CURR": 1}).status_code == 422
    assert client.post("/predict", json={name: value for name, value in sample.items() if name != "DAYS_BIRTH"}).status_code == 422
    assert client.post("/predict", json={**sample, "amount_unit": "VND"}).status_code == 422
    assert client.post("/predict", json={**sample, "AMT_CREDIT": -1}).status_code == 422
    assert client.post("/predict", json={**sample, "DAYS_BIRTH": 12000}).status_code == 422
    assert client.post("/predict", json={**sample, "AMT_CREDIT": "227520"}).status_code == 422
    explicit_null = client.post("/predict", json={**sample, "AMT_ANNUITY": None, "DAYS_EMPLOYED": 365243, "OCCUPATION_TYPE": None})
    assert explicit_null.status_code == 200
    assert set(explicit_null.json()["imputed_features"]) == {"AMT_ANNUITY", "DAYS_EMPLOYED", "OCCUPATION_TYPE"}
    assert list(client.get("/model/input-schema").json()["features"]) == FEATURES

    pipeline, _ = scoring._ensure_loaded()
    cutoff = info["classification_threshold"]
    for p, expected in [(np.nextafter(cutoff, 0), False), (cutoff, True), (np.nextafter(cutoff, 1), True)]:
        monkeypatch.setattr(pipeline, "predict_proba", lambda frame: np.array([[1 - p, p]]))
        boundary = client.post("/predict?include_explanation=false", json=sample)
        assert boundary.status_code == 200
        assert boundary.json()["predicted_payment_difficulty"] is expected


def test_model_bundle_refuses_incompatible_or_tampered_metadata(tmp_path):
    (tmp_path / "model_metadata.json").write_text(json.dumps({"contract_version": "synthetic"}))
    with pytest.raises(ValueError, match="contract"):
        scoring.load_bundle(tmp_path)


def test_comparison_uses_one_artifact_or_rescores_both(active_client, monkeypatch):
    from app import main

    client, sample = active_client
    monkeypatch.setattr(main, "get_settings", lambda: type("Settings", (), {"ml_training_token": "test-token"})())
    headers = {"X-ML-Training-Token": "test-token"}
    scenario = {**sample, "AMT_CREDIT": sample["AMT_CREDIT"] * 1.2}
    initial = client.post("/predict?include_explanation=false", json=sample).json()
    modified = client.post("/predict?include_explanation=false", json=scenario).json()
    body = {"model_version": initial["model_version"], "baseline": sample, "scenario": scenario}
    assert client.post("/predict/comparison", json=body).status_code == 403
    for version, fallback in [(initial["model_version"], False), ("unavailable-test-model", True)]:
        response = client.post("/predict/comparison", json={**body, "model_version": version}, headers=headers)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["model_version"] == initial["model_version"]
        assert result["fallback_used"] is fallback
        assert result["baseline_probability"] == initial["payment_difficulty_probability"]
        assert result["scenario_probability"] == modified["payment_difficulty_probability"]
        assert result["difference"] == pytest.approx(result["scenario_probability"] - result["baseline_probability"])


def test_batch_isolates_invalid_items_and_locks_artifact(active_client, monkeypatch):
    from app import main

    client, sample = active_client
    monkeypatch.setattr(main, "get_settings", lambda: type("Settings", (), {"ml_training_token": "test-token"})())
    headers = {"X-ML-Training-Token": "test-token"}
    info = client.get("/model/info").json()
    body = {"model_version": info["version"], "model_checksum": info["pipeline_sha256"],
            "threshold": info["classification_threshold"], "rows": [sample, {"invalid": True}, sample]}
    response = client.post("/predict/batch", headers=headers, json=body)
    assert response.status_code == 200, response.text
    first, invalid, last = response.json()["rows"]
    assert first == last and first["result"]["explanation"]["status"] == "available"
    assert invalid["error"]
    assert client.post("/predict/batch", headers=headers, json={**body, "model_checksum": "a" * 64}).status_code == 409
    assert client.post("/predict/batch", headers=headers, json={**body, "model_version": "missing"}).status_code == 409


def test_full_training_orchestration_locks_before_test_and_never_activates(tmp_path, monkeypatch):
    # Small fixture. Stub CV to avoid duplicate model comparisons; fit a real LR Pipeline.
    frame = train.make_smoke_frame(150)
    cv = {"selected_model": "LogisticRegression", "models": {}}

    def compare(training, *, progress):
        return cv

    monkeypatch.setattr(train, "compare_on_training", compare)
    real_evaluate = train.evaluate_on_test
    calls = []

    def evaluate(fitted, test, **kwargs):
        artifact = tmp_path / "versions" / "fixture-v1"
        assert (artifact / "selection_lock.json").exists()
        reference = json.loads((artifact / "drift_reference.json").read_text(encoding="utf-8"))
        training, _ = train.split_training_test(frame)
        assert reference["training_size"] == len(fitted.training_record_ids) == 120
        assert reference["features"]["AMT_CREDIT"]["maximum"] == training.x.AMT_CREDIT.max()
        calls.append(len(test.y))
        return real_evaluate(fitted, test, **kwargs)

    monkeypatch.setattr(train, "evaluate_on_test", evaluate)
    metadata = train.train_version(frame, "fixture-v1", tmp_path)
    assert calls == [30]
    assert metadata["test_evaluation_count"] == 1
    assert metadata["probability_calibrated"]
    assert set(metadata["test_metrics"]["threshold_comparison"]) == {"baseline", "f1", "f2"}
    assert not (tmp_path / "active_model.json").exists()
    with pytest.raises(FileExistsError):
        train.train_version(frame, "fixture-v1", tmp_path)
    assert calls == [30]
