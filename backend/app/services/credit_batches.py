import hashlib
import logging
from datetime import datetime, timedelta, timezone
from threading import Event, Thread
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, insert, literal, or_, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.exceptions import AppError, NotFoundError
from app.core.roles import ADMIN
from app.database import SessionLocal
from app.models.audit_log import AuditLog
from app.models.credit_batch import CreditBatch, CreditBatchItem
from app.models.credit_case import CreditCase
from app.schemas.credit_batch import ExplicitCases, FilteredCases
from app.services.credit_predictions import case_filters, prediction_record
from app.services.ml_client import request_home_credit

logger = logging.getLogger(__name__)
CHUNK_SIZE = 8
LEASE_TIME = timedelta(minutes=3)


def job_scope(user):
    return () if user.role == ADMIN else (CreditBatch.created_by == user.id,)


def get_job(db, user, job_id):
    job = db.scalar(select(CreditBatch).where(CreditBatch.id == job_id, *job_scope(user)))
    if job is None:
        raise NotFoundError("Không tìm thấy tác vụ đánh giá hàng loạt.")
    return job


def selection_filters(selection, user):
    if isinstance(selection, ExplicitCases):
        return [CreditCase.id.in_(set(selection.case_ids))]
    if isinstance(selection, FilteredCases):
        return case_filters(selection.q.strip(), selection.predicted)
    filters = [CreditCase.import_id == selection.import_id]
    if user.role != ADMIN:
        filters.append(CreditCase.imported_by == user.id)
    return filters


def count_cases(db, filters):
    return db.scalar(select(func.count()).select_from(CreditCase).where(*filters))


def public_job(job):
    processed = job.succeeded + job.failed
    return {
        "id": job.id, "parent_id": job.parent_id, "status": job.status,
        "model_version": job.model_version, "algorithm": job.algorithm,
        "deployment_number": job.deployment_number, "classification_threshold": job.threshold,
        "total": job.total, "processed": processed, "succeeded": job.succeeded, "failed": job.failed,
        "progress": round(100 * processed / job.total, 2),
        "created_at": job.created_at.astimezone(timezone.utc) if job.created_at.tzinfo else job.created_at.replace(tzinfo=timezone.utc),
        "finished_at": job.finished_at.replace(tzinfo=job.finished_at.tzinfo or timezone.utc) if job.finished_at else None,
    }


def enqueue(db, user, confirmation, filters, *, parent_id=None):
    signature = hashlib.sha256(f"{parent_id}:{confirmation.model_dump_json()}".encode()).hexdigest()
    request_key = str(confirmation.request_key)
    user_id = user.id

    def existing_request():
        prior = db.scalar(select(CreditBatch).filter_by(created_by=user_id, request_key=request_key))
        if prior is not None and prior.request_signature != signature:
            raise AppError("Mã xác nhận đã được dùng cho yêu cầu khác.", 409)
        return prior

    prior = existing_request()
    if prior is not None:
        return prior
    model = request_home_credit("GET", "/model/info")
    job = CreditBatch(
        created_by=user_id, request_key=request_key, request_signature=signature, parent_id=parent_id,
        model_version=model["version"], model_checksum=model["pipeline_sha256"],
        algorithm=model["algorithm"], deployment_number=model.get("deployment_number"),
        threshold=model["classification_threshold"], total=confirmation.expected_total,
    )
    db.add(job)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        prior = existing_request()
        if prior is None:
            raise
        return prior
    source = select(literal(job.id), CreditCase.id, CreditCase.input_revision,
                    CreditCase.inputs_json, literal("pending")).where(*filters)
    db.execute(insert(CreditBatchItem).from_select(
        ["job_id", "case_id", "input_revision", "inputs_snapshot", "status"], source,
    ))
    captured = db.scalar(select(func.count()).select_from(CreditBatchItem).where(CreditBatchItem.job_id == job.id))
    if captured != confirmation.expected_total:
        db.rollback()
        raise AppError("Số hồ sơ đã thay đổi. Hãy kiểm tra số lượng và xác nhận lại.", 409)
    db.add(AuditLog(user_id=user_id, action="CREATE_CREDIT_BATCH", entity_type="credit_batch",
                    entity_id=job.id, details_json={"total": captured, "model_version": job.model_version}))
    db.commit()
    return job


def _claim(db):
    now = datetime.now(timezone.utc)
    # All workers contend for the oldest unfinished job. A replacement worker
    # can reclaim a crashed worker's lease without accepting its late response.
    job_id = db.scalar(select(CreditBatch.id).where(CreditBatch.status != "completed")
                       .order_by(CreditBatch.id).limit(1))
    if job_id is None:
        return None
    token = uuid4().hex
    claimed = db.execute(update(CreditBatch).where(
        CreditBatch.id == job_id, CreditBatch.status != "completed",
        or_(CreditBatch.lease_until.is_(None), CreditBatch.lease_until <= now),
    ).values(status="running", lease_token=token, lease_until=now + LEASE_TIME))
    db.commit()
    return (job_id, token) if claimed.rowcount == 1 else None


def _score_chunk(model, items):
    try:
        response = request_home_credit("POST", "/predict/batch", {
            "model_version": model[0], "model_checksum": model[1], "threshold": model[2],
            "rows": [item[2] for item in items],
        }, training=True)
        rows = response["rows"]
        if not isinstance(rows, list) or len(rows) != len(items):
            raise ValueError("Wrong batch response length")
        return rows
    except HTTPException as exc:
        error = exc.detail if exc.status_code == 409 else "ML Service không thể xử lý nhóm hồ sơ."
    except (AppError, KeyError, ValueError):
        error = "Không nhận được kết quả hợp lệ từ ML Service."
    return [{"error": error} for _ in items]


def _store_result(db, job, item, outcome):
    if not isinstance(outcome, dict) or not isinstance(outcome.get("result"), dict):
        error = outcome.get("error") if isinstance(outcome, dict) else None
        return None, str(error or "ML Service không trả kết quả cho hồ sơ.")[:255]
    result = outcome["result"]
    if (result.get("model_version"), result.get("classification_threshold"),
        result.get("deployment_number"), result.get("algorithm")) != (
        job.model_version, job.threshold, job.deployment_number, job.algorithm,
    ):
        return None, "Kết quả không khớp mô hình và ngưỡng đã khóa."
    try:
        prediction = prediction_record(item.case_id, item.input_revision, item.inputs_snapshot, result, job.created_by)
        with db.begin_nested():
            unchanged = db.execute(update(CreditCase).where(
                CreditCase.id == item.case_id, CreditCase.input_revision == item.input_revision,
            ).values(input_revision=CreditCase.input_revision, updated_at=CreditCase.updated_at))
            if unchanged.rowcount != 1:
                return None, "Hồ sơ đã thay đổi sau khi tạo tác vụ. Hãy chạy lại với đầu vào hiện tại."
            db.add(prediction)
            db.flush()
            return prediction.id, None
    except (AppError, KeyError, TypeError, ValueError, SQLAlchemyError):
        logger.exception("Unable to store prediction for batch %s, case %s", job.id, item.case_id)
        return None, "Không thể lưu kết quả cho hồ sơ này."


def process_next_chunk():
    with SessionLocal() as db:
        claim = _claim(db)
        if claim is None:
            return False
        job_id, token = claim
        job = db.get(CreditBatch, job_id)
        model = (job.model_version, job.model_checksum, job.threshold)
        items = db.execute(select(
            CreditBatchItem.case_id, CreditBatchItem.input_revision, CreditBatchItem.inputs_snapshot,
        ).where(CreditBatchItem.job_id == job_id, CreditBatchItem.status == "pending")
            .order_by(CreditBatchItem.case_id).limit(CHUNK_SIZE)).all()
    outcomes = _score_chunk(model, items) if items else []
    with SessionLocal() as db:
        locked = db.execute(update(CreditBatch).where(CreditBatch.id == job_id, CreditBatch.lease_token == token)
                            .values(lease_token=token))
        if locked.rowcount != 1:
            return False
        job = db.get(CreditBatch, job_id)
        for (case_id, _, _), outcome in zip(items, outcomes, strict=True):
            item = db.get(CreditBatchItem, (job_id, case_id))
            item.prediction_id, item.error = _store_result(db, job, item, outcome)
            item.status = "failed" if item.error else "succeeded"
            job.failed += int(item.error is not None)
            job.succeeded += int(item.error is None)
        job.lease_token = job.lease_until = None
        if job.succeeded + job.failed == job.total:
            job.status, job.finished_at = "completed", datetime.now(timezone.utc)
        db.commit()
    return True


def start_worker():
    stop = Event()

    def work():
        while not stop.is_set():
            try:
                if process_next_chunk():
                    continue
            except Exception:
                logger.exception("Credit batch worker tick failed")
            stop.wait(2)

    thread = Thread(target=work, name="credit-batch-worker", daemon=True)
    thread.start()
    return stop, thread
