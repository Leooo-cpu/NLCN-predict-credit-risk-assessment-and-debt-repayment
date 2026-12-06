from __future__ import annotations

import hashlib
import json
from pathlib import Path
from threading import Lock

import joblib
import numpy as np

from app.calibration import base_pipeline
from app.config import get_settings
from app.deployments import artifact_directory, deployed_identity, read_manifest
from app.home_credit_features import (
    CONTRACT_VERSION, DATASET, FEATURES, FEATURE_SPEC, TARGET_MEANING, frame_from_values,
)
from app.schemas import PredictRequest, PredictResponse

_PIPELINE = None
_METADATA: dict = {}
_LOAD_LOCK = Lock()
_CACHE_KEY = None
ALGORITHMS = {"LogisticRegression", "RandomForest", "XGBoost"}


class ModelArtifactUnavailable(Exception):
    pass


def load_bundle(directory: Path):
    directory = Path(directory)
    info = json.loads((directory / "model_metadata.json").read_text(encoding="utf-8"))
    binary = directory / "credit_pipeline.joblib"
    if info.get("contract_version") != CONTRACT_VERSION or info.get("features") != FEATURES:
        raise ValueError("Model input contract does not match the Home Credit API")
    if info.get("input_specification") != FEATURE_SPEC or info.get("amount_unit") != "HOME_CREDIT_SOURCE":
        raise ValueError("Model input types/units/missing-value contract does not match the API")
    if info.get("training_dataset") != DATASET or info.get("positive_class") != 1:
        raise ValueError("Model source or positive class does not match Home Credit")
    if hashlib.sha256(binary.read_bytes()).hexdigest() != info.get("pipeline_sha256"):
        raise ValueError("Pipeline checksum mismatch")
    threshold = info.get("classification_threshold")
    if info.get("algorithm") not in ALGORITHMS or not isinstance(threshold, (int, float)) or not 0 <= threshold <= 1:
        raise ValueError("Unsupported algorithm or classification threshold")
    lock = json.loads((directory / "selection_lock.json").read_text(encoding="utf-8"))
    if lock.get("selected_model") != info["algorithm"] or lock.get("classification_threshold") != threshold:
        raise ValueError("Selection lock disagrees with metadata")
    if info.get("probability_calibrated"):
        if (lock.get("threshold_selection") != info.get("threshold_selection") or
                lock.get("calibration") != info.get("calibration") or
                lock["threshold_selection"]["f2"]["threshold"] != threshold):
            raise ValueError("Calibrated thresholds do not match the selection lock")
        curves = json.loads((directory / "evaluation_curves.json").read_text(encoding="utf-8"))
        if len(curves.get("thresholds", [])) != 981 or not {"pr", "roc"} <= curves.keys():
            raise ValueError("Missing evaluation curves")
    pipeline = joblib.load(binary)
    if bool(getattr(pipeline, "calibrated_classifiers_", None)) != bool(info.get("probability_calibrated")):
        raise ValueError("Saved probability calibration does not match metadata")
    model = base_pipeline(pipeline).named_steps["model"]
    expected = "XGBClassifier" if info["algorithm"] == "XGBoost" else (
        "RandomForestClassifier" if info["algorithm"] == "RandomForest" else "LogisticRegression"
    )
    if type(model).__name__ != expected:
        raise ValueError("Saved estimator does not match metadata")
    if list(pipeline.feature_names_in_) != FEATURES or list(pipeline.classes_) != [0, 1]:
        raise ValueError("Saved pipeline features/classes do not match metadata")
    return pipeline, info


def _ensure_loaded():
    global _PIPELINE, _METADATA, _CACHE_KEY
    root = Path(get_settings().artifact_dir).resolve()
    with _LOAD_LOCK:
        active = read_manifest(root)
        if not active:
            raise FileNotFoundError("No validated active Home Credit model. Run training.activate after version training; never retrain at startup.")
        version = active["version"]
        key = (root, version, active.get("deployment_number"))
        if _PIPELINE is None or key != _CACHE_KEY:
            if active.get("relative_dir") != f"versions/{version}":
                raise ValueError("Active artifact path mismatch")
            pipeline, info = load_bundle(artifact_directory(root, version))
            if info["version"] != version:
                raise ValueError("Active model version mismatch")
            _PIPELINE, _METADATA = pipeline, {**info, "deployment_number": active.get("deployment_number")}
            _CACHE_KEY = key
        return _PIPELINE, _METADATA


def request_to_frame(payload: PredictRequest):
    return frame_from_values(payload.model_dump())


def serving_bundle(version=None):
    active = _ensure_loaded()
    if version is None or active[1]["version"] == version:
        return active
    root = Path(get_settings().artifact_dir).resolve()
    identity = deployed_identity(root, version)
    if identity is None:
        raise ModelArtifactUnavailable(version)
    number, algorithm, threshold, checksum = identity
    try:
        pipeline, info = load_bundle(artifact_directory(root, version))
    except (OSError, ValueError, KeyError, ImportError) as exc:
        raise ModelArtifactUnavailable(version) from exc
    if (info["version"], info["algorithm"], info["classification_threshold"], info["pipeline_sha256"]) != (
        version, algorithm, threshold, checksum,
    ):
        raise ModelArtifactUnavailable(version)
    return pipeline, {**info, "deployment_number": number}


def predict(payload: PredictRequest, *, include_explanation: bool = True) -> PredictResponse:
    pipeline, info = _ensure_loaded()
    return predict_bundle(payload, pipeline, info, include_explanation=include_explanation)


def predict_bundle(payload: PredictRequest, pipeline, info, *, include_explanation=False) -> PredictResponse:
    frame = request_to_frame(payload)
    probability = float(pipeline.predict_proba(frame)[0, 1])
    if not np.isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError("Model returned an invalid probability")
    cleaned = base_pipeline(pipeline).named_steps["preprocess"].named_steps["clean"].transform(frame)
    missing = cleaned.columns[cleaned.isna().iloc[0]].tolist()
    explanation = None
    if include_explanation:
        from app.explanations import explain
        directory = artifact_directory(Path(get_settings().artifact_dir), info["version"])
        explanation = explain(frame, pipeline, probability, directory, info.get("shap_background_sha256"))
    return PredictResponse(
        payment_difficulty_probability=probability,
        other_outcome_probability=1 - probability,
        predicted_payment_difficulty=probability >= info["classification_threshold"],
        classification_threshold=info["classification_threshold"],
        risk_level="NOT_VALIDATED", risk_bands_validated=False,
        credit_score=round(max(300, min(850, 850 - 550 * probability)), 2),
        model_version=info["version"], algorithm=info["algorithm"],
        deployment_number=info.get("deployment_number"),
        probability_calibrated=info.get("probability_calibrated", False),
        data_source=info["training_dataset"], outcome_definition=TARGET_MEANING["1"],
        imputed_features=missing, explanation=explanation,
    )


def metadata() -> dict:
    return _ensure_loaded()[1]


def evaluation_curves() -> dict:
    info = metadata()
    directory = artifact_directory(Path(get_settings().artifact_dir), info["version"])
    path = directory / "evaluation_curves.json"
    return {"version": info["version"], **(json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {})}


def input_contract() -> dict:
    pipeline, _ = _ensure_loaded()
    specs = {name: dict(spec) for name, spec in FEATURE_SPEC.items()}
    encoder = base_pipeline(pipeline).named_steps["preprocess"].named_steps["columns"].named_transformers_["cat"].named_steps["encoder"]
    specs["OCCUPATION_TYPE"]["choices"] = [value for value in encoder.categories_[1].tolist() if value != "__MISSING__"]
    return {
        "contract_version": CONTRACT_VERSION, "features": specs,
        "amount_unit": "HOME_CREDIT_SOURCE", "json_schema": PredictRequest.model_json_schema(),
        "missing_policy": "Every key required. Explicit null only for nullable fields; fitted Pipeline imputes it.",
    }


def sample_request() -> dict:
    info = metadata()
    directory = artifact_directory(Path(get_settings().artifact_dir), info["version"])
    sample = json.loads((directory / "sample_request.json").read_text(encoding="utf-8"))
    return PredictRequest.model_validate(sample).model_dump()
