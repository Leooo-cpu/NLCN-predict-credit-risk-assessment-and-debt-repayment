"""Versioned, transactional migrations used by the existing init_db lifecycle."""
from sqlalchemy import String, inspect, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SchemaMigration(Base):
    __tablename__ = "schema_migrations"
    version: Mapped[str] = mapped_column(String(128), primary_key=True)


def _two_active_roles(connection, postgres):
    if postgres:
        for check in inspect(connection).get_check_constraints("users"):
            if "role" in check["sqltext"].lower():
                name = connection.dialect.identifier_preparer.quote(check["name"])
                connection.execute(text(f"ALTER TABLE users DROP CONSTRAINT {name}"))
    connection.execute(text("UPDATE users SET role = 'OFFICER' WHERE role = 'CREDIT_OFFICER'"))
    connection.execute(text("UPDATE users SET is_active = false WHERE role IN ('VIEWER', 'RISK_VIEWER')"))
    if postgres:
        connection.execute(text("""ALTER TABLE users ADD CONSTRAINT users_role_check
            CHECK (role IN ('ADMIN', 'OFFICER') OR
                   (role IN ('VIEWER', 'RISK_VIEWER') AND is_active = false))"""))


def _case_import_columns(connection, _postgres):
    columns = {column["name"] for column in inspect(connection).get_columns("credit_cases")}
    if "external_code" not in columns:
        connection.execute(text("ALTER TABLE credit_cases ADD COLUMN external_code VARCHAR(64)"))
    if "import_fingerprint" not in columns:
        connection.execute(text("ALTER TABLE credit_cases ADD COLUMN import_fingerprint VARCHAR(64)"))
    connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_credit_cases_external_code ON credit_cases (lower(external_code))"))
    connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_credit_cases_import_fingerprint ON credit_cases (import_fingerprint)"))


def _batch_tables(connection, _postgres):
    columns = {column["name"] for column in inspect(connection).get_columns("credit_cases")}
    if "import_id" not in columns:
        connection.execute(text("ALTER TABLE credit_cases ADD COLUMN import_id VARCHAR(32)"))
    if "imported_by" not in columns:
        connection.execute(text("ALTER TABLE credit_cases ADD COLUMN imported_by INTEGER"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_credit_cases_import_id ON credit_cases (import_id)"))


def _drift_columns(connection, _postgres):
    for table in ("credit_cases", "credit_case_imports"):
        columns = {column["name"] for column in inspect(connection).get_columns(table)}
        if "data_origin" not in columns:
            connection.execute(text(f"ALTER TABLE {table} ADD COLUMN data_origin VARCHAR(16)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_credit_cases_data_origin_created_at ON credit_cases (data_origin, created_at)"))


def apply_migrations(engine) -> None:
    migrations = (
        ("20261108_two_active_roles", _two_active_roles),
        ("20261203_credit_case_excel_import", _case_import_columns),
        ("20261206_credit_batch", _batch_tables),
        ("20261206_model_data_drift", _drift_columns),
    )
    with engine.begin() as connection:
        postgres = connection.dialect.name == "postgresql"
        if postgres:
            connection.execute(text("SELECT pg_advisory_xact_lock(2026110801)"))
        else:
            connection.execute(text("BEGIN IMMEDIATE"))
        Base.metadata.create_all(bind=connection)
        applied = set(connection.execute(text("SELECT version FROM schema_migrations")).scalars())
        for version, migrate in migrations:
            if version not in applied:
                migrate(connection, postgres)
                connection.execute(text("INSERT INTO schema_migrations (version) VALUES (:version)"), {"version": version})
