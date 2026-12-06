from pathlib import Path
import shutil
import sqlite3

from sqlalchemy import create_engine

from app.database import Base
from app.migrations import apply_migrations


def test_migration_on_copy_preserves_history_and_is_idempotent(tmp_path):
    original = tmp_path / "legacy.sqlite3"
    engine = create_engine("sqlite:///" + original.as_posix())
    Base.metadata.create_all(engine)
    engine.dispose()
    with sqlite3.connect(original) as db:
        db.execute("ALTER TABLE credit_cases DROP COLUMN external_code")
        db.execute("ALTER TABLE credit_cases DROP COLUMN import_fingerprint")
        db.execute("DROP TABLE credit_case_imports")
        db.execute("DROP TABLE credit_batch_items")
        db.execute("DROP TABLE credit_batches")
        db.execute("DROP TABLE data_drift_runs")
        db.execute("DROP TABLE data_drift_schedule")
        db.execute("DROP INDEX ix_credit_cases_import_id")
        db.execute("ALTER TABLE credit_cases DROP COLUMN import_id")
        db.execute("ALTER TABLE credit_cases DROP COLUMN imported_by")
        db.execute("ALTER TABLE credit_cases DROP COLUMN data_origin")
        db.execute("INSERT INTO schema_migrations VALUES ('20261108_two_active_roles')")
        db.execute("""INSERT INTO credit_cases
            (id, display_name, source, inputs_json, input_revision) VALUES (41,'Fixture','user_supplied','{}',2)""")
        db.execute("""INSERT INTO credit_predictions
            (id,case_id,input_revision,inputs_snapshot,model_version,algorithm,data_source,
             payment_difficulty_probability,predicted_payment_difficulty,classification_threshold,
             risk_level,credit_score,response_json)
            VALUES(92,41,1,'{}','home-credit-v1-20261108','XGBoost','Home Credit',
                   0.43,0,0.5,'NOT_VALIDATED',613.5,'{}')""")
        before = db.execute("SELECT * FROM credit_predictions").fetchall()

    copied = tmp_path / "migration-copy.sqlite3"
    shutil.copy2(original, copied)
    engine = create_engine("sqlite:///" + copied.as_posix())
    for _ in range(2):
        apply_migrations(engine)
    engine.dispose()

    with sqlite3.connect(copied) as db:
        assert db.execute("SELECT * FROM credit_predictions").fetchall() == before
        assert db.execute("SELECT id, input_revision, external_code FROM credit_cases").fetchall() == [(41, 2, None)]
        assert db.execute("SELECT COUNT(*) FROM schema_migrations").fetchone() == (4,)
        assert db.execute("SELECT COUNT(*) FROM credit_batches").fetchone() == (0,)
        assert db.execute("SELECT import_id FROM credit_cases").fetchone() == (None,)
        assert db.execute("SELECT data_origin FROM credit_cases").fetchone() == (None,)
        assert db.execute("SELECT COUNT(*) FROM data_drift_runs").fetchone() == (0,)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    assert original != copied
