from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import training_jobs
from app.config import get_settings
from app.deployments import deployment_state, publish
from app.main import app
from training import train
from training.activate import verify_and_activate


def test_nested_calibration_keeps_outer_validation_outside_every_fit(monkeypatch):
    training, holdout = train.split_training_test(train.make_smoke_frame())
    original = train.Pipeline.fit
    fits = []
    def track(self, x, y, **kwargs):
        fits.append(set(x.index))
        return original(self, x, y, **kwargs)
    monkeypatch.setattr(train.Pipeline, "fit", track)
    probabilities, audit = train.calibrated_oof(training, "LogisticRegression")
    splitter = train.StratifiedKFold(5, shuffle=True, random_state=43)
    assert len(fits) == 20
    assert np.isfinite(probabilities).all()
    for index, (_, valid) in enumerate(splitter.split(training.x, training.y)):
        assert audit[index]["validation_ids_sha256"] == train._partition_digest(training.record_ids[valid])
        for rows in fits[4 * index:4 * index + 4]:
            assert rows.isdisjoint(training.x.iloc[valid].index)
            assert rows.isdisjoint(holdout.x.index)


def test_threshold_equality_and_ties():
    cutoff = 0.066
    y = [0, 1, 1]
    probabilities = [np.nextafter(cutoff, 0), cutoff, np.nextafter(cutoff, 1)]
    row, = train.threshold_metrics(y, probabilities, [cutoff])
    assert row["confusion_matrix"] == [[1, 0], [0, 2]]
    assert row["f2"] == 1 and row["specificity"] == 1
    choices = [{"f2": 0.5, "precision": p, "threshold": t} for p, t in [(0.3, 0.8), (0.4, 0.6), (0.4, 0.7)]]
    assert train.best_threshold(choices, "f2") == choices[-1]


def test_deployment_numbers_are_atomic_and_stable(tmp_path):
    def register(version):
        return publish(tmp_path, {
            "version": version, "algorithm": "XGBoost",
            "classification_threshold": 0.5, "pipeline_sha256": version,
        })
    with ThreadPoolExecutor(4) as pool:
        allocations = list(pool.map(register, ["first", "second", "first", "third"]))
    assert allocations[0] == allocations[2]
    assert set(allocations) == {1, 2, 3}
    assert register("first") == allocations[0]
    assert deployment_state(tmp_path)["active_version"] == "first"


def test_failed_activation_preserves_previous_version(tmp_path):
    source = Path(__file__).resolve().parents[1] / "artifacts"
    version = "home-credit-v1-20261108"
    shutil.copytree(source / "versions" / version, tmp_path / "versions" / version)
    first = verify_and_activate(version, tmp_path)
    assert first["deployment_number"] == 1
    broken_version = "tampered"
    broken = tmp_path / "versions" / broken_version
    shutil.copytree(source / "versions" / version, broken)
    metadata_path = broken / "model_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata.update(version=broken_version, classification_threshold=0.7)
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(ValueError, match="Selection lock"):
        verify_and_activate(broken_version, tmp_path)
    assert deployment_state(tmp_path)["active_version"] == version
    assert len(deployment_state(tmp_path)["deployments"]) == 1


def test_training_token_and_competing_operation(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "ml_training_token", "nlcn-test-token")
    monkeypatch.setattr(training_jobs, "artifact_root", lambda: tmp_path)
    monkeypatch.setattr(training_jobs, "dataset_status", lambda: {"ready": True})
    class QueuedWorker:
        def wait(self):
            pass
    monkeypatch.setattr(training_jobs.subprocess, "Popen", lambda *args, **kwargs: QueuedWorker())
    client = TestClient(app)
    data = {"requested_by": 1, "requester_name": "Admin fixture"}
    headers = {"X-ML-Training-Token": "nlcn-test-token"}
    assert client.post("/training", json=data).status_code == 403
    assert client.post("/training", json=data, headers=headers).status_code == 202
    assert client.post("/training", json=data, headers=headers).status_code == 409
    assert client.post("/training/activate/unknown", headers=headers).status_code == 409
    persisted = client.get("/training", headers=headers).json()
    assert persisted["history_total"] == 1 and persisted["job"]["requester_name"] == "Admin fixture"
    publish(tmp_path, {
        "version": "already-serving", "algorithm": "XGBoost",
        "classification_threshold": 0.5, "pipeline_sha256": "fixture",
    })

    def unreadable_csv():
        raise ValueError("The dataset disappeared after the readiness check")

    monkeypatch.setattr(train, "load_home_credit", unreadable_csv)
    training_jobs.run_job(tmp_path, persisted["job"]["version"])
    failed = client.get("/training", headers=headers).json()["job"]
    assert failed["status"] == "failed"
    assert failed["deployment_number"] is None
    assert deployment_state(tmp_path)["active_version"] == "already-serving"
    assert len(deployment_state(tmp_path)["deployments"]) == 1
