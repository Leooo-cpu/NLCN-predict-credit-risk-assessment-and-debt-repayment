from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.roles import ADMIN, OFFICER
from app.database import get_db
from app.dependencies import require_roles
from app.models.credit_batch import CreditBatch, CreditBatchItem
from app.models.credit_case import CreditCase
from app.schemas.credit_batch import BatchConfirmation, BatchCreate, CaseSelection
from app.services.credit_batches import count_cases, enqueue, get_job, job_scope, public_job, selection_filters

router = APIRouter(prefix="/api/credit-batches", tags=["credit-batches"])
access = require_roles(ADMIN, OFFICER)


@router.post("/preview")
def preview(selection: CaseSelection, db: Session = Depends(get_db), user=Depends(access)):
    return {"total": count_cases(db, selection_filters(selection, user))}


@router.post("", status_code=202)
def create(payload: BatchCreate, db: Session = Depends(get_db), user=Depends(access)):
    return public_job(enqueue(db, user, payload, selection_filters(payload.selection, user)))


@router.get("")
def history(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
            db: Session = Depends(get_db), user=Depends(access)):
    scope = job_scope(user)
    total = db.scalar(select(func.count()).select_from(CreditBatch).where(*scope))
    jobs = db.scalars(select(CreditBatch).where(*scope).order_by(CreditBatch.id.desc())
                      .offset((page - 1) * page_size).limit(page_size))
    return {"items": [public_job(job) for job in jobs], "total": total, "page": page, "page_size": page_size}


@router.get("/imports")
def imports(db: Session = Depends(get_db), user=Depends(access)):
    filters = [CreditCase.import_id.is_not(None)]
    if user.role != ADMIN:
        filters.append(CreditCase.imported_by == user.id)
    rows = db.execute(select(CreditCase.import_id, func.count(), func.min(CreditCase.created_at))
                      .where(*filters).group_by(CreditCase.import_id)
                      .order_by(func.min(CreditCase.created_at).desc(), CreditCase.import_id))
    return {"items": [{"id": row[0], "total": row[1], "created_at": row[2]} for row in rows]}


@router.get("/{job_id}")
def detail(job_id: int, page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
           db: Session = Depends(get_db), user=Depends(access)):
    job = get_job(db, user, job_id)
    errors = db.execute(select(CreditBatchItem, CreditCase.display_name).join(
        CreditCase, CreditCase.id == CreditBatchItem.case_id,
    ).where(CreditBatchItem.job_id == job.id, CreditBatchItem.status == "failed")
        .order_by(CreditBatchItem.case_id).offset((page - 1) * page_size).limit(page_size))
    return {**public_job(job), "errors": [
        {"case_id": item.case_id, "display_name": name, "input_revision": item.input_revision, "message": item.error}
        for item, name in errors
    ]}


@router.post("/{job_id}/retry", status_code=202)
def retry(job_id: int, payload: BatchConfirmation, db: Session = Depends(get_db), user=Depends(access)):
    job = get_job(db, user, job_id)
    if job.status != "completed" or not job.failed:
        raise AppError("Chỉ chạy lại được hồ sơ lỗi của tác vụ đã hoàn tất.", 409)
    failed = select(CreditBatchItem.case_id).where(CreditBatchItem.job_id == job.id, CreditBatchItem.status == "failed")
    return public_job(enqueue(db, user, payload, [CreditCase.id.in_(failed)], parent_id=job.id))
