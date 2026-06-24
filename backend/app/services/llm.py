import json
import re
import time
import logging
import pandas as pd
import httpx
from groq import Groq, RateLimitError, APIStatusError
from app.core.config import settings

logger = logging.getLogger(__name__)

VALID_CATEGORIES = ["Food", "Shopping", "Travel", "Transport", "Utilities", "Cash Withdrawal", "Entertainment", "Other"]
DOMESTIC_BRANDS = ["Swiggy", "Ola", "IRCTC", "Zomato", "BigBasket", "Blinkit", "Meesho"]
BATCH_SIZE = 20
MAX_RETRIES = 3
HTTP_TIMEOUT = httpx.Timeout(30.0, connect=10.0)

_client: Groq | None = None


def _get_client() -> Groq:
    global _client
    if _client is None:
        http_client = httpx.Client(timeout=HTTP_TIMEOUT)
        _client = Groq(api_key=settings.GROQ_API_KEY, http_client=http_client)
    return _client


def _extract_json(raw: str) -> dict:
    """Parse JSON from LLM output, stripping markdown fences if present."""
    text = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()
    start = text.find("{")
    end = text.rfind("}") + 1
    if start == -1 or end <= start:
        raise ValueError(f"No JSON object found in LLM response: {raw[:200]!r}")
    return json.loads(text[start:end])


def _call_with_retry(messages: list[dict]) -> str:
    for attempt in range(MAX_RETRIES):
        try:
            response = _get_client().chat.completions.create(
                model=settings.GROQ_MODEL,
                messages=messages,
                temperature=0.1,
                max_tokens=1024,
            )
            return response.choices[0].message.content
        except RateLimitError as e:
            retry_after = getattr(e, "response", None)
            retry_after = int(retry_after.headers.get("retry-after", 2 ** attempt)) if retry_after else 2 ** attempt
            logger.warning(f"Groq rate limit hit (attempt {attempt + 1}), waiting {retry_after}s")
            if attempt == MAX_RETRIES - 1:
                raise
            time.sleep(retry_after)
        except APIStatusError as e:
            logger.error(f"Groq API error {e.status_code}: {e.message}")
            if attempt == MAX_RETRIES - 1:
                raise
            time.sleep(2 ** attempt)
        except Exception as e:
            if attempt == MAX_RETRIES - 1:
                raise
            wait = 2 ** attempt
            logger.warning(
                f"LLM call failed (attempt {attempt + 1}), retrying in {wait}s: "
                f"{type(e).__name__}: {e}"
            )
            time.sleep(wait)


def ping_llm() -> dict:
    """Lightweight Groq connectivity check for /health/llm."""
    try:
        raw = _call_with_retry([{"role": "user", "content": 'Reply with JSON only: {"ok": true}'}])
        result = _extract_json(raw)
        return {"status": "ok", "model": settings.GROQ_MODEL, "response": result}
    except Exception as e:
        logger.error(f"LLM health check failed: {type(e).__name__}: {e}")
        return {"status": "error", "model": settings.GROQ_MODEL, "error": f"{type(e).__name__}: {e}"}


def classify_categories(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    needs_classification = df[
        df["category"].isin(["Uncategorised", "", None]) |
        df["category"].isna()
    ].copy()

    if needs_classification.empty:
        return df

    indices = needs_classification.index.tolist()

    for batch_start in range(0, len(indices), BATCH_SIZE):
        batch_indices = indices[batch_start: batch_start + BATCH_SIZE]
        batch_rows = df.loc[batch_indices, ["merchant", "amount", "currency", "notes"]]

        rows_text = "\n".join(
            f"id={idx} merchant={r['merchant']}, amount={r['amount']} {r['currency']}, notes={r['notes']}"
            for idx, r in batch_rows.iterrows()
        )

        prompt = (
            f"Classify each transaction into exactly one category from: {', '.join(VALID_CATEGORIES)}.\n"
            f"Return ONLY a JSON object mapping each id to its category, e.g. {{\"0\": \"Food\", \"1\": \"Travel\"}}.\n\n"
            f"{rows_text}"
        )

        try:
            raw = _call_with_retry([{"role": "user", "content": prompt}])
            mapping = _extract_json(raw)

            for idx in batch_indices:
                cat = mapping.get(str(idx), "Other")
                cat = cat if cat in VALID_CATEGORIES else "Other"
                df.at[idx, "llm_category"] = cat
                df.at[idx, "category"] = cat
                df.at[idx, "llm_raw_response"] = raw

        except Exception as e:
            logger.error(f"LLM classification batch failed: {type(e).__name__}: {e}")
            for idx in batch_indices:
                df.at[idx, "llm_failed"] = True

    return df


def generate_narrative(df: pd.DataFrame) -> dict:
    inr_total = df[df["currency"] == "INR"]["amount"].sum()
    usd_total = df[df["currency"] == "USD"]["amount"].sum()
    top_merchants = (
        df.groupby("merchant")["amount"].sum()
        .sort_values(ascending=False)
        .head(3)
        .reset_index()
        .to_dict(orient="records")
    )
    anomaly_count = int(df["is_anomaly"].sum())

    summary_input = (
        f"Total INR spend: {inr_total:.2f}, Total USD spend: {usd_total:.2f}. "
        f"Top merchants: {top_merchants}. Anomalies detected: {anomaly_count}. "
        f"Transaction statuses: {df['status'].value_counts().to_dict()}."
    )

    total_txns = len(df)
    anomaly_rate = (anomaly_count / total_txns * 100) if total_txns else 0

    # Determine risk level in Python — don't trust LLM for this
    if anomaly_rate >= 10 or anomaly_count >= 8:
        computed_risk = "high"
    elif anomaly_rate >= 5 or anomaly_count >= 3:
        computed_risk = "medium"
    else:
        computed_risk = "low"

    prompt = (
        "You are a financial analyst. Write a 2-3 sentence narrative summarising this transaction data.\n"
        "Return ONLY a JSON object with a single key: narrative (string).\n\n"
        f"{summary_input} Anomaly rate: {anomaly_rate:.1f}%.\n\nReturn ONLY valid JSON."
    )

    fallback = {
        "total_spend_inr": round(float(inr_total), 2),
        "total_spend_usd": round(float(usd_total), 2),
        "top_merchants": top_merchants,
        "anomaly_count": anomaly_count,
        "risk_level": computed_risk,
    }

    try:
        raw = _call_with_retry([{"role": "user", "content": prompt}])
        result = _extract_json(raw)
        fallback["narrative"] = result.get("narrative") or "Unable to generate narrative."
        return fallback
    except Exception as e:
        logger.error(f"LLM narrative generation failed: {type(e).__name__}: {e}")
        fallback["narrative"] = "Narrative generation failed."
        return fallback
