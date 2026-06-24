import pandas as pd

from app.services.cleaner import clean


def test_cleaner_normalizes_dates_and_amounts():
    df = pd.DataFrame([{
        "txn_id": "T1",
        "date": "04-09-2024",
        "merchant": "Swiggy",
        "amount": "$100.50",
        "currency": "inr",
        "status": "success",
        "category": "",
        "account_id": "ACC001",
        "notes": "",
    }])
    result = clean(df)
    assert result.iloc[0]["date"] == "2024-09-04"
    assert result.iloc[0]["amount"] == 100.50
    assert result.iloc[0]["currency"] == "INR"
    assert result.iloc[0]["status"] == "SUCCESS"
    assert result.iloc[0]["category"] == "Uncategorised"


def test_cleaner_removes_duplicates():
    row = {
        "txn_id": "T1", "date": "01-01-2024", "merchant": "A", "amount": 10,
        "currency": "INR", "status": "SUCCESS", "category": "Food",
        "account_id": "ACC001", "notes": "",
    }
    df = pd.DataFrame([row, row])
    assert len(clean(df)) == 1
