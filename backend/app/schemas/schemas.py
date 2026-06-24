from __future__ import annotations
import uuid
from datetime import datetime
from typing import Any
from pydantic import BaseModel


# ── Job ──────────────────────────────────────────────────────────────────────

class JobCreatedResponse(BaseModel):
    job_id: uuid.UUID
    status: str
    filename: str
    duplicate: bool = False


class DuplicateJobResponse(BaseModel):
    detail: str = "duplicate_file"
    existing_job: ExistingJobInfo


class ExistingJobInfo(BaseModel):
    job_id: uuid.UUID
    filename: str
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class JobStatusResponse(BaseModel):
    job_id: uuid.UUID
    status: str
    filename: str
    row_count_raw: int | None
    row_count_clean: int | None
    created_at: datetime
    completed_at: datetime | None
    error_message: str | None
    summary: SummaryOut | None = None

    class Config:
        from_attributes = True


class JobListItem(BaseModel):
    job_id: uuid.UUID
    filename: str
    status: str
    row_count_raw: int | None
    created_at: datetime

    class Config:
        from_attributes = True


# ── Transaction ───────────────────────────────────────────────────────────────

class TransactionOut(BaseModel):
    id: uuid.UUID
    txn_id: str | None
    date: str | None
    merchant: str | None
    amount: float | None
    currency: str | None
    status: str | None
    category: str | None
    account_id: str | None
    notes: str | None
    is_anomaly: bool
    anomaly_reason: str | None
    llm_category: str | None
    llm_failed: bool

    class Config:
        from_attributes = True


# ── Summary ───────────────────────────────────────────────────────────────────

class SummaryOut(BaseModel):
    total_spend_inr: float
    total_spend_usd: float
    top_merchants: Any
    anomaly_count: int
    narrative: str | None
    risk_level: str | None

    class Config:
        from_attributes = True


# ── Category spend ────────────────────────────────────────────────────────────

class CategorySpendOut(BaseModel):
    category: str
    total_inr: float
    total_usd: float
    transaction_count: int


# ── Results ───────────────────────────────────────────────────────────────────

class JobResultsResponse(BaseModel):
    job_id: uuid.UUID
    transactions: list[TransactionOut]
    anomalies: list[TransactionOut]
    category_spend: list[CategorySpendOut]
    summary: SummaryOut | None


# ── Reprocess ─────────────────────────────────────────────────────────────────

class ReprocessResponse(BaseModel):
    job_id: uuid.UUID
    status: str
    message: str


DuplicateJobResponse.model_rebuild()
