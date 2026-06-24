import uuid
import logging
from datetime import datetime, timezone
from io import StringIO

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.core.config import settings
from app.models.models import Job, JobStatus, Transaction, JobSummary
from app.services.cleaner import clean
from app.services.anomaly import detect
from app.services.llm import classify_categories, generate_narrative
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)

# Sync engine for Celery worker (Celery is sync)
sync_engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
SyncSession = sessionmaker(bind=sync_engine)


def _get_job(db: Session, job_id: uuid.UUID) -> Job | None:
    return db.query(Job).filter(Job.id == job_id).first()


@celery_app.task(bind=True, name="process_job")
def process_job(self, job_id: str):
    job_uuid = uuid.UUID(job_id)

    with SyncSession() as db:
        job = _get_job(db, job_uuid)
        if not job:
            logger.error(f"Job {job_id} not found")
            return

        # ── Mark processing ──────────────────────────────────────────────────
        job.status = JobStatus.processing
        db.commit()

        try:
            # ── Read CSV from volume ─────────────────────────────────────────
            with open(job.file_path, "r", encoding="utf-8") as f:
                content = f.read()

            df_raw = pd.read_csv(StringIO(content))
            job.row_count_raw = len(df_raw)

            # ── Step 1: Clean ────────────────────────────────────────────────
            df = clean(df_raw)
            job.row_count_clean = len(df)

            # ── Step 2: Anomaly detection ────────────────────────────────────
            df = detect(df)

            # ── Step 3: LLM category classification ─────────────────────────
            df["llm_category"] = None
            df["llm_raw_response"] = None
            df["llm_failed"] = False
            df = classify_categories(df)

            # ── Step 4: LLM narrative summary ────────────────────────────────
            narrative_data = generate_narrative(df)

            # ── Persist transactions ─────────────────────────────────────────
            transactions = []
            for _, row in df.iterrows():
                amount = row.get("amount")
                transactions.append(Transaction(
                    job_id=job_uuid,
                    txn_id=row.get("txn_id") or None,
                    date=row.get("date"),
                    merchant=row.get("merchant"),
                    amount=float(amount) if pd.notna(amount) else None,
                    currency=row.get("currency"),
                    status=row.get("status"),
                    category=row.get("category"),
                    account_id=row.get("account_id"),
                    notes=row.get("notes"),
                    is_anomaly=bool(row.get("is_anomaly", False)),
                    anomaly_reason=row.get("anomaly_reason"),
                    llm_category=row.get("llm_category"),
                    llm_raw_response=row.get("llm_raw_response"),
                    llm_failed=bool(row.get("llm_failed", False)),
                ))
            db.add_all(transactions)

            # ── Persist summary ──────────────────────────────────────────────
            summary = JobSummary(
                job_id=job_uuid,
                total_spend_inr=float(narrative_data.get("total_spend_inr", 0.0)),
                total_spend_usd=float(narrative_data.get("total_spend_usd", 0.0)),
                top_merchants=narrative_data.get("top_merchants", []),
                anomaly_count=narrative_data.get("anomaly_count", 0),
                narrative=narrative_data.get("narrative"),
                risk_level=narrative_data.get("risk_level", "low"),
            )
            db.add(summary)

            # ── Mark completed ───────────────────────────────────────────────
            job.status = JobStatus.completed
            job.completed_at = datetime.now(timezone.utc)
            db.commit()

        except Exception as e:
            logger.exception(f"Job {job_id} failed: {e}")
            db.rollback()
            job = _get_job(db, job_uuid)
            if job:
                job.status = JobStatus.failed
                job.error_message = str(e)
                db.commit()
