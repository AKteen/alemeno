import pandas as pd

from app.services.anomaly import detect


def test_anomaly_flags_high_amount():
    df = pd.DataFrame([
        {"account_id": "A", "amount": 100, "currency": "INR", "merchant": "X"},
        {"account_id": "A", "amount": 100, "currency": "INR", "merchant": "X"},
        {"account_id": "A", "amount": 100, "currency": "INR", "merchant": "X"},
        {"account_id": "A", "amount": 500, "currency": "INR", "merchant": "X"},
    ])
    result = detect(df)
    assert result.iloc[3]["is_anomaly"] == True


def test_anomaly_flags_usd_at_domestic_merchant():
    df = pd.DataFrame([
        {"account_id": "A", "amount": 50, "currency": "USD", "merchant": "Swiggy"},
    ])
    result = detect(df)
    assert result.iloc[0]["is_anomaly"] == True
    assert "domestic" in result.iloc[0]["anomaly_reason"].lower()
