from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.roles import ADMIN
from app.database import get_db
from app.dependencies import require_roles
from app.models.audit_log import AuditLog
from app.models.data_drift import DataDriftRun, DataDriftSchedule
from app.services.data_drift import (
    ALERT, ALERT_STATUSES, MIN_SAMPLE, WATCH, model_reference, run_check, run_summary, schedule_public,
)

router = APIRouter(prefix="/api/data-drift", tags=["data-drift"])
admin = require_roles(ADMIN)


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    window_days: int = Field(ge=1, le=365)


class ScheduleRequest(RunRequest):
    interval_hours: int | None = Field(ge=1, le=720)


def _detail(run):
    return {**run_summary(run), **run.report_json}


@router.get("")
def status(db: Session = Depends(get_db), _=Depends(admin)):
    model = model_reference()
    latest = db.scalar(select(DataDriftRun).where(DataDriftRun.model_version == model["model_version"])
                       .order_by(DataDriftRun.id.desc()).limit(1))
    return {
        "active_version": model["model_version"], "algorithm": model["algorithm"],
        "deployment_number": model["deployment_number"], "reference_available": model["reference"] is not None,
        "thresholds": {"watch": WATCH, "alert": ALERT, "minimum_sample": MIN_SAMPLE},
        "latest": _detail(latest) if latest else None, "schedule": schedule_public(db.get(DataDriftSchedule, 1)),
    }


@router.post("/runs", status_code=201)
def check(payload: RunRequest, db: Session = Depends(get_db), user=Depends(admin)):
    return _detail(run_check(db, payload.window_days, user))


@router.get("/runs")
def history(alerts_only: bool = False, page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
            db: Session = Depends(get_db), _=Depends(admin)):
    filters = (DataDriftRun.status.in_(ALERT_STATUSES),) if alerts_only else ()
    count = db.scalar(select(func.count()).select_from(DataDriftRun).where(*filters))
    rows = db.scalars(select(DataDriftRun).where(*filters).order_by(DataDriftRun.id.desc())
                      .offset((page - 1) * page_size).limit(page_size))
    return {"items": [run_summary(row) for row in rows], "total": count, "page": page, "page_size": page_size}


@router.get("/runs/{run_id}")
def details(run_id: int, db: Session = Depends(get_db), _=Depends(admin)):
    result = db.get(DataDriftRun, run_id)
    if not result:
        raise NotFoundError("Không tìm thấy lần giám sát dữ liệu.")
    return _detail(result)


@router.put("/schedule")
def schedule(payload: ScheduleRequest, db: Session = Depends(get_db), user=Depends(admin)):
    next_run = datetime.now(timezone.utc) + timedelta(hours=payload.interval_hours) if payload.interval_hours else None
    values = {**payload.model_dump(), "next_run_at": next_run}
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    db.execute(insert(DataDriftSchedule).values(id=1, **values).on_conflict_do_update(index_elements=["id"], set_=values))
    db.add(AuditLog(user_id=user.id, action="CONFIGURE_CREDIT_DATA_DRIFT", entity_type="data_drift_schedule",
                    entity_id=1, details_json=payload.model_dump()))
    db.commit()
    return schedule_public(db.get(DataDriftSchedule, 1))
