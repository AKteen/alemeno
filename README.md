# AI-Powered Transaction Processing Pipeline

Backend assignment: accept a dirty transactions CSV, process it asynchronously via Celery, use Groq LLM for classification and narrative summary, and expose results through a polling API.

## Stack

| Layer | Technology |
|-------|------------|
| API | FastAPI + async SQLAlchemy (asyncpg) |
| Worker | Celery (sync) + pandas |
| Queue | Redis |
| Database | PostgreSQL 16 |
| LLM | Groq (`llama-3.1-8b-instant`) |
| Frontend | React 19 + Vite (optional UI) |
| Containers | Docker Compose |

## Quick start

### 1. Configure environment

```bash
cp backend/.env.example backend/.env
```

Edit `backend/.env` and set your Groq API key:

```
GROQ_API_KEY=your_groq_api_key_here
```

Get a free key at https://console.groq.com

### 2. Start everything

```bash
docker compose up --build
```

No manual database setup — migrations run automatically on container start.

| Service | URL |
|---------|-----|
| API | http://localhost:8000 |
| API docs (Swagger) | http://localhost:8000/docs |
| Frontend | http://localhost:3000 |
| LLM health check | http://localhost:8000/health/llm |

### 3. Test with sample data

Use the included [`transactions.csv`](transactions.csv) (~90 rows).

```bash
curl -X POST http://localhost:8000/jobs/upload -F "file=@transactions.csv"
```

Poll until `status` is `completed`, then fetch full results:

```bash
curl http://localhost:8000/jobs/{job_id}/status
curl http://localhost:8000/jobs/{job_id}/results
```

---

## Architecture

```
┌─────────────┐   POST /jobs/upload    ┌─────────────────┐
│   Frontend  │ ─────────────────────► │   FastAPI API   │
│  React :3000│ ◄───────────────────── │     :8000       │
└─────────────┘   job_id / poll status  └────────┬────────┘
                                                  │ enqueue
                                                  ▼
                                        ┌─────────────────┐
                                        │  Redis (broker) │
                                        └────────┬────────┘
                                                  │ dequeue
                                                  ▼
                                        ┌─────────────────┐
                                        │  Celery Worker  │
                                        │  1. clean CSV   │
                                        │  2. anomalies   │
                                        │  3. LLM classify│
                                        │  4. LLM summary │
                                        └────────┬────────┘
                         ┌────────────────────────┼────────────────────────┐
                         ▼                        ▼                        ▼
                  ┌─────────────┐         ┌─────────────┐         ┌─────────────┐
                  │ PostgreSQL  │         │ csv_storage │         │  Groq API   │
                  │ jobs        │         │   volume    │         │             │
                  │ transactions│         └─────────────┘         └─────────────┘
                  │ job_summaries│
                  └─────────────┘
```

### Request lifecycle

1. Client uploads CSV → API validates columns, hashes file (SHA-256), saves to shared volume, creates `Job(status=pending)`, enqueues Celery task.
2. Worker reads CSV from volume → cleans data → detects anomalies → batch LLM classification → single LLM narrative call.
3. Worker persists `transactions` + `job_summaries`, marks job `completed`.
4. Client polls `GET /jobs/{id}/status` until done, then calls `GET /jobs/{id}/results`.

### Project structure

```
backend/
  app/
    api/routes/jobs.py    # REST endpoints
    services/             # cleaner, anomaly, llm, aggregator
    worker/tasks.py       # Celery process_job pipeline
    models/models.py      # Job, Transaction, JobSummary
  alembic/                # DB migrations
  .env.example            # copy to .env before first run
frontend/src/             # React upload + results UI
docker-compose.yml
transactions.csv          # sample data
```

---

## API endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Liveness check |
| `GET` | `/health/llm` | Groq connectivity check |
| `POST` | `/jobs/upload` | Upload CSV; returns `job_id` (201) or 409 if duplicate |
| `GET` | `/jobs` | List all jobs; filter with `?status=completed` |
| `GET` | `/jobs/{job_id}/status` | Poll status: `pending` / `processing` / `completed` / `failed` |
| `GET` | `/jobs/{job_id}/results` | Full output: transactions, anomalies, category spend, summary |
| `POST` | `/jobs/{job_id}/reprocess` | Re-run pipeline on stored CSV (bonus feature) |

### Example curl commands

**Upload**
```bash
curl -X POST http://localhost:8000/jobs/upload \
  -F "file=@transactions.csv"
```

**List jobs**
```bash
curl http://localhost:8000/jobs
curl "http://localhost:8000/jobs?status=completed"
```

**Poll status**
```bash
curl http://localhost:8000/jobs/{job_id}/status
```

**Full results**
```bash
curl http://localhost:8000/jobs/{job_id}/results
```

**LLM health**
```bash
curl http://localhost:8000/health/llm
```

### Example results shape

```json
{
  "job_id": "...",
  "transactions": [...],
  "anomalies": [...],
  "category_spend": [
    { "category": "Shopping", "total_inr": 45000.0, "total_usd": 0.0, "transaction_count": 12 }
  ],
  "summary": {
    "total_spend_inr": 120000.0,
    "total_spend_usd": 500.0,
    "top_merchants": [{"merchant": "Amazon", "amount": 25000.0}],
    "anomaly_count": 3,
    "narrative": "Total spending was concentrated in Shopping and Food categories...",
    "risk_level": "medium"
  }
}
```

The **narrative** is a 2–3 sentence plain-English spending summary generated by the LLM. Numeric totals, top merchants, anomaly count, and risk level are computed in Python.

---

## Processing pipeline

1. **Data cleaning** — ISO 8601 dates, strip `$` from amounts, uppercase status/currency, fill blank categories with `Uncategorised`, remove exact duplicate rows.
2. **Anomaly detection** — Flag amounts > 3× account median; flag USD at domestic merchants (Swiggy, Ola, IRCTC, etc.).
3. **LLM classification** — Batch classify uncategorised rows via Groq (20 per call, 3× exponential backoff). Failed batches mark rows `llm_failed` but do not fail the job.
4. **LLM narrative** — Single Groq call produces the spending narrative. On failure, job still completes with a fallback message.

---

## Environment variables

Copy [`backend/.env.example`](backend/.env.example) to `backend/.env`:

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | Sync Postgres URL (worker) |
| `ASYNC_DATABASE_URL` | Async Postgres URL (API) |
| `REDIS_URL` | Celery broker/backend |
| `GROQ_API_KEY` | Groq API key (**required** for LLM) |
| `GROQ_MODEL` | Model name (default: `llama-3.1-8b-instant`) |
| `CSV_STORAGE_PATH` | Uploaded CSV directory inside container |

---

## Idempotency

Uploading the same CSV twice returns **HTTP 409** with the existing job's details. The UI offers a **Reprocess** button. If the previous job had `status=failed`, reprocessing starts automatically.

---

## Tests

```bash
cd backend
pip install -r requirements.txt
pytest
```

---

## Submission checklist

- [ ] Public GitHub repository link
- [ ] Public draw.io architecture diagram
- [ ] 3-minute technical video (camera on, public access)

See [`docs/VIDEO_OUTLINE.md`](docs/VIDEO_OUTLINE.md) for a timed script outline.
