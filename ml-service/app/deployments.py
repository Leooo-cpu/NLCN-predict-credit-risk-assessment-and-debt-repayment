"""SQLite is the source of truth for the active artifact and its deployment number."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3


def _legacy_manifest(root):
    try:
        return json.loads((root / "active_model.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def read_manifest(root):
    state = root / "deployment_state.sqlite3"
    if state.is_file():
        with closing(sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='serving'").fetchone():
                row = db.execute("""
                    SELECT v.* FROM serving s JOIN deployments v ON v.version=s.version WHERE s.id=1
                """).fetchone()
                if row:
                    number, version, *_ = row
                    return {"version": version, "relative_dir": f"versions/{version}", "deployment_number": number}
    return _legacy_manifest(root)


def deployment_state(root):
    active = read_manifest(root)
    state = root / "deployment_state.sqlite3"
    releases = []
    if active.get("deployment_number") is not None:
        with closing(sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
            for number, version, algorithm, threshold, _ in db.execute("SELECT * FROM deployments ORDER BY number"):
                releases.append({
                    "deployment_number": number, "version": version, "algorithm": algorithm,
                    "classification_threshold": threshold,
                    "artifact_available": (root / "versions" / version / "credit_pipeline.joblib").is_file(),
                })
    return {"active_version": active.get("version"), "deployments": releases}


def deployed_identity(root, version):
    state = root / "deployment_state.sqlite3"
    if not state.is_file():
        return None
    with closing(sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
        return db.execute(
            "SELECT number, algorithm, threshold, checksum FROM deployments WHERE version=?",
            (version,),
        ).fetchone()


def artifact_directory(root, version):
    parent = root.resolve() / "versions"
    directory = (parent / version).resolve()
    if directory.parent != parent or directory.name != version:
        raise ValueError("Artifact version must name a directory inside versions")
    return directory


def publish(root, info, *, bootstrap=False):
    """Publish only a verified artifact. Allocate a number in the same transaction."""
    with closing(sqlite3.connect(root / "deployment_state.sqlite3", timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""
            CREATE TABLE IF NOT EXISTS deployments (
                number INTEGER PRIMARY KEY AUTOINCREMENT, version TEXT NOT NULL UNIQUE,
                algorithm TEXT NOT NULL, threshold REAL NOT NULL, checksum TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS serving (
                id INTEGER PRIMARY KEY CHECK(id=1), version TEXT NOT NULL REFERENCES deployments(version)
            )
        """)
        active = db.execute("SELECT version FROM serving WHERE id=1").fetchone()
        if bootstrap and active:
            return None
        version = info["version"]
        values = (info["algorithm"], info["classification_threshold"], info["pipeline_sha256"])
        prior = db.execute("SELECT number,algorithm,threshold,checksum FROM deployments WHERE version=?", (version,)).fetchone()
        if prior:
            if prior[1:] != values:
                raise ValueError("Artifact differs from the previously deployed version")
            number = prior[0]
        else:
            number = db.execute(
                "INSERT INTO deployments(version,algorithm,threshold,checksum) VALUES(?,?,?,?)", (version, *values),
            ).lastrowid
        db.execute("""
            INSERT INTO serving(id,version) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET version=excluded.version
        """, (version,))
        return number
