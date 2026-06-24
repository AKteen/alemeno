import hashlib
import logging
import os
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.config import settings
from app.core.database import get_db
from app.core.limiter import limiter
from app.models.models import Job, JobStatus, JobSummary, Transaction
from app.schemas.schemas import (
    DuplicateJobResponse, ExistingJobInfo, JobCreatedResponse,
    JobListItem, JobResultsResponse, JobStatusResponse,
    ReprocessResponse, SummaryOut, TransactionOut,
)
from app.services.aggregator import compute_category_spend
from app.worker.tasks import process_job

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/jobs", tags=["jobs"])

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
REQUIRED_COLUMNS = {"txn_id", "date", "merchant", "amount", "currency", "status", "category", "account_id"}


# ── POST /jobs/upload ─────────────────────────────────────────────────────────

@router.post("/upload", status_code=201)
@limiter.limit("10/minute")
async def upload_csv(
    request: Request,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    try:
        if not file.filename.endswith(".csv"):
            raise HTTPException(status_code=422, detail="Only CSV files are accepted")

        contents = await file.read()

        if len(contents) == 0:
            raise HTTPException(status_code=422, detail="Uploaded file is empty")

        if len(contents) > MAX_FILE_SIZE:
            raise HTTPException(status_code=413, detail="File exceeds 10MB limit")

        # Validate CSV columns
        try:
            first_line = contents.decode("utf-8").splitlines()[0]
            headers = {h.strip().lower() for h in first_line.split(",")}
            missing = REQUIRED_COLUMNS - headers
            if missing:
                raise HTTPException(status_code=422, detail=f"CSV missing required columns: {missing}")
        except UnicodeDecodeError:
            raise HTTPException(status_code=422, detail="File is not valid UTF-8 encoded CSV")

        file_hash = hashlib.sha256(contents).hexdigest()
        file_size = len(contents)

        # Duplicate check
        try:
            result = await db.execute(select(Job).where(Job.file_hash == file_hash))
            existing = result.scalars().first()
        except SQLAlchemyError as e:
            logger.error(f"DB error during duplicate check: {e}")
            raise HTTPException(status_code=503, detail="Database unavailable, please retry")

        if existing:
            if existing.status == JobStatus.failed:
                return await _enqueue_job(db, existing.file_path, file.filename, file_hash, file_size, contents, save_file=False)

            return _duplicate_response(existing)

        return await _enqueue_job(db, None, file.filename, file_hash, file_size, contents, save_file=True)

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Unexpected error during upload: {e}")
        raise HTTPException(status_code=500, detail="Internal server error during upload")


# ── POST /jobs/{job_id}/reprocess ─────────────────────────────────────────────

@router.post("/{job_id}/reprocess", response_model=ReprocessResponse)
@limiter.limit("20/minute")
async def reprocess_job(request: Request, job_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(select(Job).where(Job.id == job_id))
        job = result.scalars().first()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        if not os.path.exists(job.file_path):
            raise HTTPException(status_code=409, detail="Original file no longer exists on disk, please re-upload")

        new_job = Job(
            filename=job.filename,
            file_hash=job.file_hash,
            file_path=job.file_path,
            file_size=job.file_size,
            status=JobStatus.pending,
        )
        db.add(new_job)
        await db.commit()
        await db.refresh(new_job)

        process_job.delay(str(new_job.id))

        return ReprocessResponse(job_id=new_job.id, status="pending", message="Reprocessing started")

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"DB error during reprocess: {e}")
        raise HTTPException(status_code=503, detail="Database unavailable, please retry")
    except Exception as e:
        logger.exception(f"Unexpected error during reprocess: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# ── GET /jobs ─────────────────────────────────────────────────────────────────

@router.get("", response_model=list[JobListItem])
@limiter.limit("60/minute")
async def list_jobs(
    request: Request,
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    try:
        query = select(Job).order_by(Job.created_at.desc())
        if status:
            try:
                status_enum = JobStatus(status)
            except ValueError:
                raise HTTPException(status_code=422, detail=f"Invalid status '{status}'. Valid: pending, processing, completed, failed")
            query = query.where(Job.status == status_enum)

        result = await db.execute(query)
        jobs = result.scalars().all()
        return [
            JobListItem(
                job_id=j.id,
                filename=j.filename,
                status=j.status.value,
                row_count_raw=j.row_count_raw,
                created_at=j.created_at,
            )
            for j in jobs
        ]
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"DB error listing jobs: {e}")
        raise HTTPException(status_code=503, detail="Database unavailable")
    except Exception as e:
        logger.exception(f"Unexpected error listing jobs: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# ── GET /jobs/{job_id}/status ─────────────────────────────────────────────────

@router.get("/{job_id}/status", response_model=JobStatusResponse)
@limiter.limit("60/minute")
async def job_status(request: Request, job_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(select(Job).where(Job.id == job_id))
        job = result.scalars().first()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        summary = None
        if job.status == JobStatus.completed:
            s_result = await db.execute(select(JobSummary).where(JobSummary.job_id == job_id))
            s = s_result.scalars().first()
            if s:
                summary = SummaryOut.model_validate(s)

        return JobStatusResponse(
            job_id=job.id,
            status=job.status.value,
            filename=job.filename,
            row_count_raw=job.row_count_raw,
            row_count_clean=job.row_count_clean,
            created_at=job.created_at,
            completed_at=job.completed_at,
            error_message=job.error_message,
            summary=summary,
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"DB error fetching job status {job_id}: {e}")
        raise HTTPException(status_code=503, detail="Database unavailable")
    except Exception as e:
        logger.exception(f"Unexpected error fetching status for {job_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# ── GET /jobs/{job_id}/results ────────────────────────────────────────────────

@router.get("/{job_id}/results", response_model=JobResultsResponse)
@limiter.limit("30/minute")
async def job_results(request: Request, job_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(select(Job).where(Job.id == job_id))
        job = result.scalars().first()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if job.status == JobStatus.pending or job.status == JobStatus.processing:
            raise HTTPException(status_code=202, detail=f"Job still in progress (status: {job.status.value})")
        if job.status == JobStatus.failed:
            raise HTTPException(status_code=410, detail=f"Job failed: {job.error_message or 'unknown error'}")

        txn_result = await db.execute(select(Transaction).where(Transaction.job_id == job_id))
        transactions = txn_result.scalars().all()

        s_result = await db.execute(select(JobSummary).where(JobSummary.job_id == job_id))
        summary_row = s_result.scalars().first()

        txn_out = [TransactionOut.model_validate(t) for t in transactions]
        anomalies = [t for t in txn_out if t.is_anomaly]
        category_spend = compute_category_spend(txn_out)

        return JobResultsResponse(
            job_id=job_id,
            transactions=txn_out,
            anomalies=anomalies,
            category_spend=category_spend,
            summary=SummaryOut.model_validate(summary_row) if summary_row else None,
        )
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"DB error fetching results {job_id}: {e}")
        raise HTTPException(status_code=503, detail="Database unavailable")
    except Exception as e:
        logger.exception(f"Unexpected error fetching results for {job_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _duplicate_response(existing: Job) -> JSONResponse:
    body = DuplicateJobResponse(
        existing_job=ExistingJobInfo(
            job_id=existing.id,
            filename=existing.filename,
            status=existing.status.value,
            created_at=existing.created_at,
        )
    )
    return JSONResponse(status_code=409, content=body.model_dump(mode="json"))


async def _enqueue_job(
    db: AsyncSession,
    existing_path: str | None,
    filename: str,
    file_hash: str,
    file_size: int,
    contents: bytes,
    save_file: bool,
) -> JobCreatedResponse:
    try:
        if save_file:
            os.makedirs(settings.CSV_STORAGE_PATH, exist_ok=True)
            file_path = os.path.join(settings.CSV_STORAGE_PATH, f"{file_hash}.csv")
            with open(file_path, "wb") as f:
                f.write(contents)
        else:
            file_path = existing_path

        job = Job(
            filename=filename,
            file_hash=file_hash,
            file_path=file_path,
            file_size=file_size,
            status=JobStatus.pending,
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)

        process_job.delay(str(job.id))

        return JobCreatedResponse(job_id=job.id, status="pending", filename=job.filename)

    except IntegrityError:
        # Race condition: another request inserted the same hash simultaneously
        await db.rollback()
        result = await db.execute(select(Job).where(Job.file_hash == file_hash))
        existing = result.scalars().first()
        if existing:
            return _duplicate_response(existing)
        raise HTTPException(status_code=500, detail="Failed to create job due to conflict")
    except OSError as e:
        logger.error(f"Failed to write CSV to disk: {e}")
        raise HTTPException(status_code=507, detail="Storage error, unable to save file")
    except SQLAlchemyError as e:
        logger.error(f"DB error enqueuing job: {e}")
        raise HTTPException(status_code=503, detail="Database unavailable")
