from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["available", "leased", "consumed", "tainted"]


class Labels(BaseModel):
    environment: str | None = None
    release: str | None = None
    app_version: str | None = None
    feature: str | None = None
    tags: list[str] = Field(default_factory=list)


# ---------- templates ----------
class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_\-\.]+$")
    description: str | None = None
    fields: dict[str, Any]


class TemplateOut(TemplateIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    version: int
    created_at: datetime
    created_by: str | None


# ---------- records ----------
class RecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    template_name: str | None
    template_version: int | None
    data: dict[str, Any]
    environment: str | None
    release: str | None
    app_version: str | None
    feature: str | None
    tags: list[str]
    status: str
    tainted_reason: str | None
    leased_by: str | None
    lease_until: datetime | None
    revision: int
    batch_id: str | None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None


class RecordPage(BaseModel):
    total: int
    items: list[RecordOut]


class RecordUpdate(BaseModel):
    data: dict[str, Any] | None = None
    merge: bool = True  # merge into existing data (True) or replace it (False)
    labels: Labels | None = None
    status: Status | None = None
    note: str | None = None


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    revision: int
    data: dict[str, Any]
    status: str
    action: str
    note: str | None
    changed_at: datetime
    changed_by: str | None


class RecordFilter(BaseModel):
    """Shared selector used by list, checkout, taint, promote and cleanup."""
    ids: list[int] | None = None
    template_name: str | None = None
    template_version: int | None = None
    environment: str | None = None
    release: str | None = None
    app_version: str | None = None
    feature: str | None = None
    tag: str | None = None
    status: Status | None = None
    batch_id: str | None = None
    created_before: datetime | None = None
    created_after: datetime | None = None
    data_contains: dict[str, Any] | None = None  # top-level equality match on data fields


# ---------- operations ----------
class GenerateRequest(BaseModel):
    template_name: str | None = None
    template_version: int | None = None  # default = latest
    fields: dict[str, Any] | None = None  # ad-hoc fields instead of a saved template
    count: int = Field(1, ge=1, le=10000)
    overrides: dict[str, Any] | None = None
    labels: Labels = Field(default_factory=Labels)
    seed: int | None = None
    locale: str = "en_GB"
    ttl_days: int | None = Field(None, ge=1)
    persist: bool = True  # False = preview only


class GenerateResponse(BaseModel):
    batch_id: str | None
    count: int
    records: list[dict[str, Any]]


class ImportRequest(BaseModel):
    records: list[dict[str, Any]] = Field(min_length=1, max_length=10000)
    template_name: str | None = None
    labels: Labels = Field(default_factory=Labels)
    ttl_days: int | None = Field(None, ge=1)


class CheckoutRequest(BaseModel):
    filter: RecordFilter = Field(default_factory=RecordFilter)
    count: int = Field(1, ge=1, le=1000)
    leased_by: str = Field(description="Test run / pipeline / user that owns the lease")
    lease_minutes: int = Field(60, ge=1, le=7 * 24 * 60)
    generate_if_missing: bool = True  # top up from the filter's template if not enough data


class TaintRequest(BaseModel):
    filter: RecordFilter
    reason: str


class PromoteRequest(BaseModel):
    filter: RecordFilter
    target: Labels


class CleanupRequest(BaseModel):
    statuses: list[Status] = Field(default_factory=lambda: ["tainted", "consumed"])
    older_than_days: int = 0
    include_expired: bool = True
    dry_run: bool = True


class BulkResult(BaseModel):
    affected: int
    ids: list[int] = Field(default_factory=list)
