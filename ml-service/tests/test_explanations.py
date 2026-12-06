import json

import numpy as np
import pytest
from sklearn.calibration import CalibratedClassifierCV

from app.explanations import explain, write_background
from app.home_credit_features import FEATURES
from app.schemas import PredictRequest
from app.scoring import request_to_frame
from training.train import MODEL_NAMES, _new_pipeline, make_smoke_frame, split_training_test


@pytest.mark.parametrize("algorithm", MODEL_NAMES)
def test_shap_reconciles_with_calibrated_prediction(algorithm, tmp_path):
    training, _ = split_training_test(make_smoke_frame(150))
    estimator = _new_pipeline(algorithm, training.y, profile="smoke")
    pipeline = CalibratedClassifierCV(estimator, cv=2, ensemble=False).fit(training.x, training.y)
    checksum = write_background(training.x, tmp_path)
    raw = training.x.iloc[0].to_dict()
    frame = request_to_frame(PredictRequest.model_validate({
        **raw, "DAYS_BIRTH": int(raw["DAYS_BIRTH"]), "DAYS_EMPLOYED": 365243,
        "AMT_ANNUITY": None, "OCCUPATION_TYPE": "unseen-occupation",
        "amount_unit": "HOME_CREDIT_SOURCE",
    }))
    probability = float(pipeline.predict_proba(frame)[0, 1])
    result = explain(frame, pipeline, probability, tmp_path, checksum)
    assert result.status == "available"
    assert result.output == "payment_difficulty_probability"
    assert result.background_size == 32
    assert result.baseline_probability == pytest.approx(pipeline.predict_proba(
        training.x.sample(n=32, random_state=42)
    )[:, 1].mean())
    assert [item.feature for item in result.contributions] == FEATURES
    assert result.baseline_probability + sum(item.value for item in result.contributions) == pytest.approx(probability)


def test_unavailable_background_does_not_emit_contributions(tmp_path):
    unavailable = explain(None, None, 0.2, tmp_path, None)
    assert unavailable.reason == "missing_reference"
    assert unavailable.contributions == []
    (tmp_path / "shap_background.json").write_text(json.dumps([{}]))
    tampered = explain(None, None, 0.2, tmp_path, "wrong-sha")
    assert tampered.status == "unavailable"
    assert tampered.contributions == []
