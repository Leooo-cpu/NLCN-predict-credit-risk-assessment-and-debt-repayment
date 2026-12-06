from bisect import bisect_right
from datetime import datetime, timedelta, timezone
import logging
from math import log
from threading import Event, Thread

from sqlalchemy import func, select, update

from app.database import SessionLocal
from app.models.audit_log import AuditLog
from app.models.credit_case import CreditCase
from app.models.data_drift import DataDriftRun, DataDriftSchedule
from app.services.ml_client import request_home_credit

logger = logging.getLogger(__name__)
MIN_SAMPLE = 200
WATCH = 0.10
ALERT = 0.25
ALERT_STATUSES = ("watch", "alert")
SPECIAL = (None, "XNA", "XAP", "Unknown")


def aware(value):
    return value.replace(tzinfo=value.tzinfo or timezone.utc) if value else None


def model_reference():
    return request_home_credit("GET", "/model/drift-reference", training=True)


def _bucket(field, spec, value):
    if value in SPECIAL or (field == "DAYS_EMPLOYED" and value == 365243):
        return 0
    if spec["kind"] == "categorical":
        if value in spec["common"]:
            return 3 + spec["common"].index(value)
        return 1 if value in spec["rare"] else 2
    if spec["minimum"] is None:
        return 2
    amount = float(value)
    if amount < spec["minimum"]:
        return 1
    if amount > spec["maximum"]:
        return len(spec["counts"]) - 1
    return 2 + bisect_right(spec["cutpoints"], amount)


def _psi(reference_counts, observed_counts):
    # Add a half-observation to each bin to keep zero-count groups in the index.
    k = len(reference_counts)
    ref_total, obs_total = sum(reference_counts) + k / 2, sum(observed_counts) + k / 2
    p = [(n + 0.5) / ref_total for n in reference_counts]
    q = [(n + 0.5) / obs_total for n in observed_counts]
    return sum((actual - expected) * log(actual / expected) for expected, actual in zip(p, q, strict=True))


def _level(psi):
    if psi >= ALERT:
        return "alert"
    if psi >= WATCH:
        return "watch"
    return "stable"


def compare(reference, rows):
    reference_size = reference["training_size"]
    specs = reference["features"]
    tally = {field: [0] * len(spec["counts"]) for field, spec in specs.items()}
    sample_size = 0
    for inputs in rows:
        sample_size += 1
        for field, spec in specs.items():
            tally[field][_bucket(field, spec, inputs.get(field))] += 1
    enough = min(sample_size, reference_size) >= MIN_SAMPLE
    fields = []
    for field, spec in specs.items():
        observed, training = tally[field], spec["counts"]
        value = _psi(training, observed) if enough else None
        fields.append({
            "feature": field, "kind": spec["kind"], "psi": value, "status": _level(value) if enough else "insufficient_sample",
            "training_missing_rate": training[0] / reference_size,
            "observed_missing_rate": observed[0] / sample_size if sample_size else None,
            "bins": [{
                "label": label, "training_share": trained / reference_size,
                "observed_share": seen / sample_size if sample_size else None,
            } for label, trained, seen in zip(spec["labels"], training, observed, strict=True)],
        })
    status = _level(max(field["psi"] for field in fields)) if enough else "insufficient_sample"
    return status, sample_size, fields


def _sources(db, start, end):
    source_counts = dict.fromkeys(("real_manual", "real_import", "dataset", "sample", "unverified"), 0)
    imported_dataset = CreditCase.source_application_id.is_not(None)
    for origin, source, is_dataset, count in db.execute(select(
        CreditCase.data_origin, CreditCase.source, imported_dataset, func.count(),
    ).where(CreditCase.created_at >= start, CreditCase.created_at < end)
        .group_by(CreditCase.data_origin, CreditCase.source, imported_dataset)):
        if is_dataset or origin == "dataset":
            bucket = "dataset"
        elif origin == "real":
            bucket = "real_import" if source == "excel_import" else "real_manual"
        else:
            bucket = "sample" if origin == "sample" else "unverified"
        source_counts[bucket] += count
    return source_counts


def run_check(db, days, user=None, *, trigger="manual"):
    model = model_reference()
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    sources = _sources(db, start, end)
    reference = model["reference"]
    if reference:
        recent = db.scalars(select(CreditCase.inputs_json).where(
            CreditCase.data_origin == "real", CreditCase.source_application_id.is_(None),
            CreditCase.created_at >= start, CreditCase.created_at < end,
        ).execution_options(yield_per=500))
        status, size, fields = compare(reference, recent)
    else:
        status, size, fields = "no_reference", sources["real_manual"] + sources["real_import"], []
    result = DataDriftRun(
        model_version=model["model_version"], deployment_number=model["deployment_number"], status=status,
        trigger=trigger, requested_by=user.id if user else None, window_start=start, window_end=end,
        sample_size=size, report_json={"features": fields, "source_counts": sources,
                                       "training_size": reference["training_size"] if reference else None},
    )
    db.add(result)
    db.flush()
    db.add(AuditLog(user_id=result.requested_by, action="CHECK_CREDIT_DATA_DRIFT", entity_type="data_drift_run",
                    entity_id=result.id, details_json={"status": status, "trigger": trigger, "sample_size": size}))
    db.commit()
    return result


def run_summary(run):
    return {
        "id": run.id, "model_version": run.model_version, "deployment_number": run.deployment_number,
        "status": run.status, "window_start": aware(run.window_start), "window_end": aware(run.window_end),
        "sample_size": run.sample_size, "trigger": run.trigger, "created_at": aware(run.created_at),
    }


def schedule_public(schedule):
    return {
        "window_days": schedule.window_days if schedule else 30,
        "interval_hours": schedule.interval_hours if schedule else None,
        "next_run_at": aware(schedule.next_run_at) if schedule else None,
    }


def scheduled_check():
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        schedule = db.get(DataDriftSchedule, 1)
        if schedule is None or schedule.interval_hours is None or not schedule.next_run_at or aware(schedule.next_run_at) > now:
            return False
        days = schedule.window_days
        claim = db.execute(update(DataDriftSchedule).where(
            DataDriftSchedule.id == 1, DataDriftSchedule.next_run_at == schedule.next_run_at,
        ).values(next_run_at=now + timedelta(hours=schedule.interval_hours)))
        db.commit()
        if claim.rowcount != 1:
            return False
        try:
            run_check(db, days, trigger="scheduled")
        except Exception:
            logger.exception("Scheduled data drift check failed")
            db.rollback()
            db.add(DataDriftRun(status="error", trigger="scheduled", window_start=now - timedelta(days=days),
                                window_end=now, sample_size=0, report_json={"features": [], "source_counts": {}}))
            db.commit()
    return True


def start_drift_worker():
    stop = Event()

    def work():
        while not stop.is_set():
            try:
                scheduled_check()
            except Exception:
                logger.exception("Data drift scheduler tick failed")
            stop.wait(30)

    thread = Thread(target=work, name="credit-data-drift-scheduler", daemon=True)
    thread.start()
    return stop, thread
