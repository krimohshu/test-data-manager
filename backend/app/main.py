"""Test Data Manager (TDM) REST API.

OpenAPI / Swagger UI is served at /docs, so any client (Java, Python, Postman, pipelines) can integrate.
The built React UI is served from the same container at / (one deployable, no extra hosting).
"""
import os
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from . import schemas as s
from . import service as svc
from .db import Base, engine, get_db
from .generator import COMMON_FAKER_PROVIDERS, SUPPORTED_TYPES, GeneratorError, validate_fields

API_KEYS = {k.strip() for k in os.getenv("TDM_API_KEYS", "").split(",") if k.strip()}

Base.metadata.create_all(engine)  # simple bootstrap; switch to Alembic if the schema starts changing often

app = FastAPI(title="Test Data Manager", version="1.0.0")


def auth(x_api_key: str | None = Header(default=None)) -> None:
    if API_KEYS and x_api_key not in API_KEYS:
        raise HTTPException(401, "Missing or invalid X-API-Key")


def current_user(x_user: str | None = Header(default=None)) -> str | None:
    return x_user


api = Depends(auth)


def _errors(fn):
    try:
        return fn()
    except svc.NotFound as e:
        raise HTTPException(404, str(e))
    except (GeneratorError, ValueError) as e:
        raise HTTPException(422, str(e))


# ---------- meta ----------
@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/generators", dependencies=[api])
def generators():
    return {"types": SUPPORTED_TYPES, "faker_providers": COMMON_FAKER_PROVIDERS}


@app.get("/api/stats", dependencies=[api])
def stats(db: Session = Depends(get_db)):
    return svc.stats(db)


# ---------- templates ----------
@app.get("/api/templates", response_model=list[s.TemplateOut], dependencies=[api])
def list_templates(all_versions: bool = False, db: Session = Depends(get_db)):
    rows = db.scalars(select(m.Template).order_by(m.Template.name, m.Template.version.desc())).all()
    if all_versions:
        return rows
    seen, latest = set(), []
    for r in rows:
        if r.name not in seen:
            seen.add(r.name)
            latest.append(r)
    return latest


@app.get("/api/templates/{name}", response_model=s.TemplateOut, dependencies=[api])
def get_template(name: str, version: int | None = None, db: Session = Depends(get_db)):
    return _errors(lambda: svc.latest_template(db, name, version))


@app.get("/api/templates/{name}/versions", response_model=list[s.TemplateOut], dependencies=[api])
def template_versions(name: str, db: Session = Depends(get_db)):
    return db.scalars(select(m.Template).where(m.Template.name == name).order_by(m.Template.version.desc())).all()


@app.post("/api/templates", response_model=s.TemplateOut, status_code=201, dependencies=[api])
def create_template(body: s.TemplateIn, db: Session = Depends(get_db), user=Depends(current_user)):
    _errors(lambda: validate_fields(body.fields))
    return svc.save_template(db, body, user)


# ---------- generation / import ----------
@app.post("/api/generate", response_model=s.GenerateResponse, dependencies=[api])
def generate(body: s.GenerateRequest, db: Session = Depends(get_db), user=Depends(current_user)):
    return _errors(lambda: svc.generate(db, body, user))


@app.post("/api/records/import", response_model=s.BulkResult, dependencies=[api])
def import_records(body: s.ImportRequest, db: Session = Depends(get_db), user=Depends(current_user)):
    return svc.import_records(db, body, user)


# ---------- records ----------
@app.post("/api/records/search", response_model=s.RecordPage, dependencies=[api])
def search(f: s.RecordFilter, limit: int = Query(50, le=10000), offset: int = 0, db: Session = Depends(get_db)):
    return {"total": svc.count(db, f), "items": svc.find(db, f, limit=limit, offset=offset)}


@app.get("/api/records", response_model=s.RecordPage, dependencies=[api])
def list_records(template_name: str | None = None, environment: str | None = None, release: str | None = None,
                 app_version: str | None = None, feature: str | None = None, tag: str | None = None,
                 status: str | None = None, batch_id: str | None = None,
                 limit: int = Query(50, le=10000), offset: int = 0, db: Session = Depends(get_db)):
    """Simple query-string version of /api/records/search (handy for curl and browsers)."""
    f = s.RecordFilter(template_name=template_name, environment=environment, release=release,
                       app_version=app_version, feature=feature, tag=tag, status=status, batch_id=batch_id)
    return {"total": svc.count(db, f), "items": svc.find(db, f, limit=limit, offset=offset)}


def _get(db: Session, rid: int) -> m.Record:
    rec = db.get(m.Record, rid)
    if not rec:
        raise HTTPException(404, f"Record {rid} not found")
    return rec


@app.get("/api/records/{rid}", response_model=s.RecordOut, dependencies=[api])
def get_record(rid: int, db: Session = Depends(get_db)):
    return _get(db, rid)


@app.patch("/api/records/{rid}", response_model=s.RecordOut, dependencies=[api])
def update_record(rid: int, body: s.RecordUpdate, db: Session = Depends(get_db), user=Depends(current_user)):
    return svc.update_record(db, _get(db, rid), body, user)


@app.get("/api/records/{rid}/history", response_model=list[s.HistoryOut], dependencies=[api])
def history(rid: int, db: Session = Depends(get_db)):
    _get(db, rid)
    return db.scalars(select(m.RecordHistory).where(m.RecordHistory.record_id == rid)
                      .order_by(m.RecordHistory.id.desc())).all()


@app.delete("/api/records/{rid}", status_code=204, dependencies=[api])
def delete_record(rid: int, db: Session = Depends(get_db)):
    db.query(m.RecordHistory).filter(m.RecordHistory.record_id == rid).delete()
    db.delete(_get(db, rid))
    db.commit()


# ---------- lifecycle ----------
@app.post("/api/records/checkout", response_model=list[s.RecordOut], dependencies=[api])
def checkout(body: s.CheckoutRequest, db: Session = Depends(get_db), user=Depends(current_user)):
    rows = _errors(lambda: svc.checkout(db, body, user))
    if len(rows) < body.count:
        db.rollback()
        raise HTTPException(409, f"Only {len(rows)} of {body.count} matching records available")
    return rows


@app.post("/api/records/release", response_model=s.BulkResult, dependencies=[api])
def release(ids: list[int], consumed: bool = False, db: Session = Depends(get_db), user=Depends(current_user)):
    """Return leased records to the pool, or mark them consumed (data was mutated by the test)."""
    return svc.release(db, ids, consumed, user)


@app.post("/api/taint", response_model=s.BulkResult, dependencies=[api])
def taint(body: s.TaintRequest, db: Session = Depends(get_db), user=Depends(current_user)):
    return svc.taint(db, body, user)


@app.post("/api/untaint", response_model=s.BulkResult, dependencies=[api])
def untaint(f: s.RecordFilter, db: Session = Depends(get_db), user=Depends(current_user)):
    return svc.untaint(db, f, user)


@app.post("/api/promote", response_model=s.BulkResult, dependencies=[api])
def promote(body: s.PromoteRequest, db: Session = Depends(get_db), user=Depends(current_user)):
    return svc.promote(db, body, user)


@app.post("/api/cleanup", response_model=s.BulkResult, dependencies=[api])
def cleanup(body: s.CleanupRequest, db: Session = Depends(get_db)):
    return svc.cleanup(db, body)


# ---------- React UI (built into ./static by the Dockerfile) ----------
STATIC = Path(__file__).resolve().parent.parent / "static"
if STATIC.exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        return FileResponse(STATIC / "index.html")
