import json

from app.drift_reference import read_drift_reference, write_drift_reference
from app.home_credit_features import FEATURES
from training.train import make_smoke_frame, split_training_test


def test_training_reference_counts_special_values_and_refuses_tampering(tmp_path):
    training, _ = split_training_test(make_smoke_frame(300))
    frame = training.x.copy()
    frame["DAYS_EMPLOYED"] = [365243] + [-10] * (len(frame) - 1)
    frame["OCCUPATION_TYPE"] = ["XNA", "Realty agents"] + ["Laborers"] * (len(frame) - 2)
    checksum = write_drift_reference(frame, tmp_path, "sample-v1")
    info = {"version": "sample-v1", "training_rows": len(frame), "drift_reference_sha256": checksum}
    reference = read_drift_reference(tmp_path, info)
    assert reference["method"] == "psi-v1"
    assert set(reference["features"]) == set(FEATURES)
    assert all(sum(spec["counts"]) == len(frame) for spec in reference["features"].values())
    employment = reference["features"]["DAYS_EMPLOYED"]
    assert employment["counts"] == [1, 0, len(frame) - 1, 0]
    occupation = reference["features"]["OCCUPATION_TYPE"]
    assert occupation["counts"] == [1, 1, 0, len(frame) - 2]
    assert occupation["common"] == ["Laborers"] and occupation["rare"] == ["Realty agents"]
    assert read_drift_reference(tmp_path, {"version": "old"}) is None
    assert read_drift_reference(tmp_path, {**info, "version": "another"}) is None
    (tmp_path / "drift_reference.json").write_text(json.dumps({"modified": True}))
    assert read_drift_reference(tmp_path, info) is None
