from contextlib import asynccontextmanager
from hmac import compare_digest
from pathlib import Path

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query
from pydantic import ValidationError

from app import training_jobs
from app.config import get_settings
from app.deployments import artifact_directory, deployment_state
from app.drift_reference import read_drift_reference
from app.schemas import BatchPredictRequest, PredictRequest, PredictResponse, SimulationRequest, TrainingRequest
from app.scoring import (
    ModelArtifactUnavailable, evaluation_curves, input_contract, metadata, predict,
    predict_bundle, sample_request, serving_bundle,
)

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from training.activate import bootstrap_existing

    try:
        bootstrap_existing(Path(get_settings().artifact_dir).resolve())
        metadata()
    except Exception as exc:  # noqa: BLE001
        print(f"Khởi tạo mô hình thất bại: {exc}")
        raise
    yield


app = FastAPI(
    title="Credit Risk ML Service",
    description=(
        "Ước lượng rủi ro gặp khó khăn thanh toán theo TARGET Home Credit Default Risk. "
        "Không dùng cho phê duyệt tín dụng thật."
    ),
    version="2.0.0-home-credit",
    lifespan=lifespan,
)


@app.get("/health")
def health():
    info = metadata()
    return {"status": "ok", "service": "ml-service", "model_ready": True, "model_version": info["version"]}


@app.get("/model/info")
def model_info():
    return metadata()


@app.get("/model/input-schema")
def model_input_schema():
    return input_contract()


@app.get("/model/sample")
def model_sample():
    return sample_request()


@app.get("/model/curves")
def model_curves():
    return evaluation_curves()


@app.get("/model/deployments")
def model_deployments():
    return deployment_state(training_jobs.artifact_root())


def require_training_token(x_ml_training_token: str = Header(default="")):
    expected = get_settings().ml_training_token
    if not expected:
        raise HTTPException(503, "Chưa cấu hình huấn luyện trong ML Service.")
    if not compare_digest(expected.encode(), x_ml_training_token.encode()):
        raise HTTPException(403, "Không có quyền điều khiển huấn luyện.")


training_guard = [Depends(require_training_token)]


@app.get("/model/drift-reference", dependencies=training_guard)
def model_drift_reference():
    info = metadata()
    directory = artifact_directory(Path(get_settings().artifact_dir), info["version"])
    return {"model_version": info["version"], "algorithm": info["algorithm"],
            "deployment_number": info.get("deployment_number"),
            "reference": read_drift_reference(directory, info)}


@app.get("/training", dependencies=training_guard)
def training_status(page: int = Query(1, ge=1, le=10000)):
    return training_jobs.status(page)


@app.post("/training", status_code=202, dependencies=training_guard)
def start_training(payload: TrainingRequest):
    if not training_jobs.dataset_status()["ready"]:
        raise HTTPException(409, "Dữ liệu Home Credit chưa sẵn sàng.")
    try:
        return training_jobs.start(payload.requested_by, payload.requester_name)
    except training_jobs.OperationInProgress as exc:
        raise HTTPException(409, "Đã có tác vụ huấn luyện hoặc kích hoạt đang chạy.") from exc


@app.post("/training/activate/{version}", dependencies=training_guard)
def activate_training(version: str):
    try:
        return training_jobs.activate_saved(version)
    except training_jobs.OperationInProgress as exc:
        raise HTTPException(409, "Đã có tác vụ huấn luyện hoặc kích hoạt đang chạy.") from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, "Không tìm thấy phiên bản hoặc artifact.") from exc
    except Exception as exc:
        raise HTTPException(422, "Không thể xác minh artifact của phiên bản.") from exc


@app.post("/predict", response_model=PredictResponse)
def predict_endpoint(payload: PredictRequest, include_explanation: bool = True):
    try:
        return predict(payload, include_explanation=include_explanation)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Lỗi dự đoán: {exc}") from exc


@app.post("/validate")
def validate_inputs(payload: PredictRequest):
    from app.home_credit_features import CONTRACT_VERSION
    return {"inputs": payload.model_dump(), "contract_version": CONTRACT_VERSION}


@app.post("/predict/comparison", dependencies=training_guard)
def compare_predictions(payload: SimulationRequest):
    try:
        pipeline, info = serving_bundle(payload.model_version)
        fallback = False
    except ModelArtifactUnavailable:
        pipeline, info = serving_bundle()
        fallback = True
    baseline = predict_bundle(payload.baseline, pipeline, info)
    scenario = predict_bundle(payload.scenario, pipeline, info)
    return {
        "model_version": info["version"],
        "deployment_number": info.get("deployment_number"),
        "algorithm": info["algorithm"],
        "classification_threshold": info["classification_threshold"],
        "baseline_probability": baseline.payment_difficulty_probability,
        "scenario_probability": scenario.payment_difficulty_probability,
        "difference": scenario.payment_difficulty_probability - baseline.payment_difficulty_probability,
        "fallback_used": fallback,
    }


@app.post("/predict/batch", dependencies=training_guard)
def predict_batch(payload: BatchPredictRequest):
    try:
        pipeline, info = serving_bundle(payload.model_version)
    except ModelArtifactUnavailable as exc:
        raise HTTPException(409, "Artifact đã khóa cho tác vụ không còn khả dụng.") from exc
    if info["pipeline_sha256"] != payload.model_checksum or info["classification_threshold"] != payload.threshold:
        raise HTTPException(409, "Artifact hoặc ngưỡng của tác vụ đã thay đổi.")
    rows = []
    for row in payload.rows:
        try:
            inputs = PredictRequest.model_validate(row)
            result = predict_bundle(inputs, pipeline, info, include_explanation=True)
            rows.append({"result": result.model_dump()})
        except ValidationError:
            rows.append({"error": "Đầu vào không phù hợp với hợp đồng Home Credit."})
        except Exception:
            rows.append({"error": "ML Service không thể chấm hồ sơ này."})
    return {"rows": rows}


@app.post("/validate/batch")
def validate_batch(rows: list[dict] = Body(min_length=1, max_length=100)):
    results = []
    for row in rows:
        try:
            results.append({"inputs": PredictRequest.model_validate(row).model_dump()})
        except ValidationError as exc:
            results.append({"errors": exc.errors(include_input=False, include_context=False, include_url=False)})
    return results
