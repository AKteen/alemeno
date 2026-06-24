import uuid

from app.schemas.schemas import TransactionOut
from app.services.aggregator import compute_category_spend


def test_compute_category_spend():
    txns = [
        TransactionOut(
            id=uuid.uuid4(), txn_id="T1", date="2024-01-01", merchant="A",
            amount=100.0, currency="INR", status="SUCCESS", category="Food",
            account_id="A", notes=None, is_anomaly=False, anomaly_reason=None,
            llm_category=None, llm_failed=False,
        ),
        TransactionOut(
            id=uuid.uuid4(), txn_id="T2", date="2024-01-02", merchant="B",
            amount=50.0, currency="USD", status="SUCCESS", category="Travel",
            account_id="A", notes=None, is_anomaly=False, anomaly_reason=None,
            llm_category=None, llm_failed=False,
        ),
        TransactionOut(
            id=uuid.uuid4(), txn_id="T3", date="2024-01-03", merchant="C",
            amount=999.0, currency="INR", status="FAILED", category="Food",
            account_id="A", notes=None, is_anomaly=False, anomaly_reason=None,
            llm_category=None, llm_failed=False,
        ),
    ]
    result = compute_category_spend(txns)
    by_cat = {r.category: r for r in result}
    assert by_cat["Food"].total_inr == 100.0
    assert by_cat["Food"].transaction_count == 1
    assert by_cat["Travel"].total_usd == 50.0
