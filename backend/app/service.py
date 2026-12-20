"""Business logic, kept separate from HTTP so the CLI/tests can reuse it."""
from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from . import models as m
from . import schemas as s
from .generator import DataGenerator


class NotFound(LookupError):
    pass


# ---------- templates ----------
def latest_template(db: Session, name: str, version: int | None = None) -> m.Template:
    q = select(m.Template).where(m.Template.name == name)
    q = q.where(m.Template.version == version) if version else q.order_by(m.Template.version.desc())
    tpl = db.scalars(q.limit(1)).first()
    if not tpl:
        raise NotFound(f"Template '{name}'" + (f" v{version}" if version else "") + " not found")
    return tpl


def save_template(db: Session, body: s.TemplateIn, user: str | None) -> m.Template:
    """Templates are immutable: saving an existing name creates the next version."""
    current = db.scalar(select(func.max(m.Template.version)).where(m.Template.name == body.name)) or 0
    tpl = m.Template(name=body.name, version=current + 1, description=body.description,
                     fields=body.fields, created_by=user)
    db.add(tpl)
    db.commit()
    return tpl


# ---------- records ----------
def apply_filter(q: Select, f: s.RecordFilter) -> Select:
    R = m.Record
    conds = []
    if f.ids:
        conds.append(R.id.in_(f.ids))
    for col in ("template_name", "template_version", "environment", "release", "app_version", "feature", "batch_id"):
        val = getattr(f, col)
        if val is not None:
            conds.append(getattr(R, col) == val)
    if f.status:
        conds.append(R.status == f.status)
    if f.created_before:
        conds.append(R.created_at < f.created_before)
    if f.created_after:
        conds.append(R.created_at >= f.created_after)
    q = q.where(and_(*conds)) if conds else q
    return q


def _post_filter(rows: list[m.Record], f: s.RecordFilter) -> list[m.Record]:
    """JSON filters (tags / data fields) evaluated in Python so SQLite and Postgres behave the same."""
    if f.tag:
        rows = [r for r in rows if f.tag in (r.tags or [])]
    if f.data_contains:
        rows = [r for r in rows if all(r.data.get(k) == v for k, v in f.data_contains.items())]
    return rows


def find(db: Session, f: s.RecordFilter, limit: int | None = None, offset: int = 0,
         for_update: bool = False) -> list[m.Record]:
    q = apply_filter(select(m.Record), f).order_by(m.Record.id)
    needs_post = bool(f.tag or f.data_contains)
    if not needs_post:
        q = q.offset(offset).limit(limit) if limit else q.offset(offset)
    if for_update:
        q = q.with_for_update(skip_locked=True)  # Postgres: safe parallel checkouts
    rows = _post_filter(list(db.scalars(q)), f)
    if needs_post:
        rows = rows[offset:offset + limit] if limit else rows[offset:]
    return rows


def count(db: Session, f: s.RecordFilter) -> int:
    if f.tag or f.data_contains:
        return len(find(db, f))
    return db.scalar(apply_filter(select(func.count(m.Record.id)), f)) or 0


def snapshot(db: Session, rec: m.Record, action: str, user: str | None, note: str | None = None) -> None:
    db.add(m.RecordHistory(record_id=rec.id, revision=rec.revision, data=rec.data, status=rec.status,
                           action=action, note=note, changed_by=user))


def _labels(labels: s.Labels) -> dict:
    return {"environment": labels.environment, "release": labels.release, "app_version": labels.app_version,
            "feature": labels.feature, "tags": labels.tags}


def generate(db: Session, req: s.GenerateRequest, user: str | None) -> s.GenerateResponse:
    tpl = None
    if req.template_name:
        tpl = latest_template(db, req.template_name, req.template_version)
        fields = tpl.fields
    elif req.fields:
        fields = req.fields
    else:
        raise ValueError("Provide either template_name or fields")

    gen = DataGenerator(locale=req.locale, seed=req.seed)
    payloads = [gen.generate(fields, req.overrides) for _ in range(req.count)]
    if not req.persist:
        return s.GenerateResponse(batch_id=None, count=len(payloads), records=payloads)

    batch_id = uuid.uuid4().hex[:12]
    expires = m.utcnow() + timedelta(days=req.ttl_days) if req.ttl_days else None
    recs = [m.Record(template_name=tpl.name if tpl else None, template_version=tpl.version if tpl else None,
                     data=p, batch_id=batch_id, expires_at=expires, **_labels(req.labels)) for p in payloads]
    db.add_all(recs)
    db.flush()
    for r in recs:
        snapshot(db, r, "generated", user)
    db.commit()
    return s.GenerateResponse(batch_id=batch_id, count=len(recs),
                              records=[{"id": r.id, **r.data} for r in recs])


def import_records(db: Session, req: s.ImportRequest, user: str | None) -> s.BulkResult:
    batch_id = uuid.uuid4().hex[:12]
    expires = m.utcnow() + timedelta(days=req.ttl_days) if req.ttl_days else None
    recs = [m.Record(template_name=req.template_name, data=d, batch_id=batch_id, expires_at=expires,
                     **_labels(req.labels)) for d in req.records]
    db.add_all(recs)
    db.flush()
    for r in recs:
        snapshot(db, r, "imported", user)
    db.commit()
    return s.BulkResult(affected=len(recs), ids=[r.id for r in recs])


def update_record(db: Session, rec: m.Record, req: s.RecordUpdate, user: str | None) -> m.Record:
    if req.data is not None:
        rec.data = {**rec.data, **req.data} if req.merge else req.data
    if req.labels is not None:
        for k, v in _labels(req.labels).items():
            setattr(rec, k, v)
    if req.status is not None:
        rec.status = req.status
        if req.status != "leased":
            rec.leased_by, rec.lease_until = None, None
    rec.revision += 1
    snapshot(db, rec, "updated", user, req.note)
    db.commit()
    return rec


def reclaim_expired_leases(db: Session) -> int:
    now = m.utcnow()
    rows = db.scalars(select(m.Record).where(m.Record.status == "leased", m.Record.lease_until < now)).all()
    for r in rows:
        r.status, r.leased_by, r.lease_until = "available", None, None
    db.commit()
    return len(rows)


def checkout(db: Session, req: s.CheckoutRequest, user: str | None) -> list[m.Record]:
    """Lease N available records exclusively to one test run (no two tests get the same data)."""
    reclaim_expired_leases(db)
    f = req.filter.model_copy(update={"status": "available"})
    now = m.utcnow()
    rows = [r for r in find(db, f, limit=None if (f.tag or f.data_contains) else req.count, for_update=True)
            if not r.expires_at or r.expires_at > now][: req.count]

    missing = req.count - len(rows)
    if missing > 0 and req.generate_if_missing and f.template_name:
        labels = s.Labels(environment=f.environment, release=f.release, app_version=f.app_version,
                          feature=f.feature, tags=[f.tag] if f.tag else [])
        res = generate(db, s.GenerateRequest(template_name=f.template_name, template_version=f.template_version,
                                             count=missing, labels=labels, overrides=f.data_contains), user)
        rows += list(db.scalars(select(m.Record).where(m.Record.batch_id == res.batch_id)))

    until = now + timedelta(minutes=req.lease_minutes)
    for r in rows:
        r.status, r.leased_by, r.lease_until = "leased", req.leased_by, until
        snapshot(db, r, "leased", user, req.leased_by)
    db.commit()
    return rows


def release(db: Session, ids: list[int], consumed: bool, user: str | None) -> s.BulkResult:
    rows = find(db, s.RecordFilter(ids=ids))
    for r in rows:
        r.status = "consumed" if consumed else "available"
        r.leased_by, r.lease_until = None, None
        snapshot(db, r, "consumed" if consumed else "released", user)
    db.commit()
    return s.BulkResult(affected=len(rows), ids=[r.id for r in rows])


def taint(db: Session, req: s.TaintRequest, user: str | None) -> s.BulkResult:
    rows = [r for r in find(db, req.filter) if r.status != "tainted"]
    for r in rows:
        r.status, r.tainted_reason = "tainted", req.reason
        r.leased_by, r.lease_until = None, None
        snapshot(db, r, "tainted", user, req.reason)
    db.commit()
    return s.BulkResult(affected=len(rows), ids=[r.id for r in rows])


def untaint(db: Session, f: s.RecordFilter, user: str | None) -> s.BulkResult:
    rows = find(db, f.model_copy(update={"status": "tainted"}))
    for r in rows:
        r.status, r.tainted_reason = "available", None
        snapshot(db, r, "untainted", user)
    db.commit()
    return s.BulkResult(affected=len(rows), ids=[r.id for r in rows])


def promote(db: Session, req: s.PromoteRequest, user: str | None) -> s.BulkResult:
    """Copy matching records forward to a new release/app version (originals are untouched)."""
    src = find(db, req.filter)
    if req.filter.status is None:  # never carry tainted data forward unless asked explicitly
        src = [r for r in src if r.status != "tainted"]
    batch_id = uuid.uuid4().hex[:12]
    target = {k: v for k, v in _labels(req.target).items() if v not in (None, [])}
    new = [m.Record(template_name=r.template_name, template_version=r.template_version, data=dict(r.data),
                    environment=r.environment, release=r.release, app_version=r.app_version, feature=r.feature,
                    tags=list(r.tags or []), batch_id=batch_id, expires_at=r.expires_at) for r in src]
    for n in new:
        for k, v in target.items():
            setattr(n, k, v)
    db.add_all(new)
    db.flush()
    for n, r in zip(new, src):
        snapshot(db, n, "promoted", user, f"copied from record {r.id}")
    db.commit()
    return s.BulkResult(affected=len(new), ids=[n.id for n in new])


def cleanup(db: Session, req: s.CleanupRequest) -> s.BulkResult:
    now = m.utcnow()
    R = m.Record
    conds = []
    if req.statuses:
        status_cond = R.status.in_(req.statuses)
        if req.older_than_days:
            status_cond = and_(status_cond, R.updated_at < now - timedelta(days=req.older_than_days))
        conds.append(status_cond)
    if req.include_expired:
        conds.append(and_(R.expires_at.is_not(None), R.expires_at < now, R.status != "leased"))
    if not conds:
        return s.BulkResult(affected=0)
    rows = list(db.scalars(select(R).where(or_(*conds))))
    ids = [r.id for r in rows]
    if not req.dry_run and ids:
        db.query(m.RecordHistory).filter(m.RecordHistory.record_id.in_(ids)).delete(synchronize_session=False)
        db.query(R).filter(R.id.in_(ids)).delete(synchronize_session=False)
        db.commit()
    return s.BulkResult(affected=len(ids), ids=ids)


def stats(db: Session) -> dict:
    R = m.Record
    by_status = dict(db.execute(select(R.status, func.count()).group_by(R.status)).all())
    by_template = [
        {"template": t or "(imported)", "status": st, "count": c}
        for t, st, c in db.execute(select(R.template_name, R.status, func.count())
                                   .group_by(R.template_name, R.status)).all()
    ]
    by_release = [
        {"release": rel or "(none)", "count": c}
        for rel, c in db.execute(select(R.release, func.count()).group_by(R.release)).all()
    ]
    return {"total": sum(by_status.values()), "by_status": by_status,
            "by_template": by_template, "by_release": by_release,
            "templates": db.scalar(select(func.count(func.distinct(m.Template.name)))) or 0}
