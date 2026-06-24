import pandas as pd

DOMESTIC_MERCHANTS = {"swiggy", "ola", "irctc", "zomato", "bigbasket", "blinkit", "meesho"}


def detect(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["is_anomaly"] = False
    df["anomaly_reason"] = None

    # Flag: amount > 3× median per account
    medians = df.groupby("account_id")["amount"].median()
    for idx, row in df.iterrows():
        account_median = medians.get(row["account_id"])
        if pd.notna(account_median) and account_median > 0 and pd.notna(row["amount"]):
            if row["amount"] > 3 * account_median:
                df.at[idx, "is_anomaly"] = True
                df.at[idx, "anomaly_reason"] = f"Amount {row['amount']} exceeds 3x account median ({account_median:.2f})"

    # Flag: USD transaction at domestic-only merchant
    for idx, row in df.iterrows():
        merchant_lower = str(row.get("merchant", "")).lower()
        if row.get("currency") == "USD" and any(d in merchant_lower for d in DOMESTIC_MERCHANTS):
            existing = df.at[idx, "anomaly_reason"]
            df.at[idx, "is_anomaly"] = True
            df.at[idx, "anomaly_reason"] = (
                f"{existing}; USD at domestic merchant" if existing else "USD at domestic merchant"
            )

    return df
