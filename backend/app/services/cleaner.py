import re
import pandas as pd


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # Normalize dates to ISO 8601 — try dayfirst, then explicit formats
    df["date"] = pd.to_datetime(df["date"], dayfirst=True, errors="coerce")
    mask = df["date"].isna()
    if mask.any():
        for fmt in ["%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y", "%Y-%m-%d", "%d-%m-%Y"]:
            still_na = df["date"].isna()
            if not still_na.any():
                break
            df.loc[still_na, "date"] = pd.to_datetime(
                df.loc[still_na, "date"], format=fmt, errors="coerce"
            )
    df["date"] = df["date"].dt.strftime("%Y-%m-%d").where(df["date"].notna(), None)

    # Strip currency symbols and cast amount to float
    df["amount"] = (
        df["amount"].astype(str).str.replace(r"[^\d.]", "", regex=True)
    )
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")

    # Normalize string fields
    df["currency"] = df["currency"].astype(str).str.upper().str.strip()
    df["status"] = df["status"].astype(str).str.upper().str.strip()
    df["merchant"] = df["merchant"].astype(str).str.strip()

    # Fill blanks
    df["category"] = df["category"].fillna("Uncategorised").replace("", "Uncategorised")
    df["txn_id"] = df["txn_id"].fillna("").astype(str).str.strip()
    # Generate IDs for blank txn_ids
    blank_mask = df["txn_id"] == ""
    df.loc[blank_mask, "txn_id"] = [
        f"TXN_AUTO_{i}" for i in df.index[blank_mask]
    ]

    # Remove exact duplicate rows
    df = df.drop_duplicates()

    return df.reset_index(drop=True)
