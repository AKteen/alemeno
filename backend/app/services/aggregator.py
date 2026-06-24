from collections import defaultdict

from app.schemas.schemas import CategorySpendOut, TransactionOut


def compute_category_spend(transactions: list[TransactionOut]) -> list[CategorySpendOut]:
    totals: dict[str, dict[str, float]] = defaultdict(lambda: {"inr": 0.0, "usd": 0.0, "count": 0})

    for txn in transactions:
        if txn.status != "SUCCESS" or txn.amount is None:
            continue
        category = txn.llm_category or txn.category or "Uncategorised"
        totals[category]["count"] += 1
        if txn.currency == "INR":
            totals[category]["inr"] += txn.amount
        elif txn.currency == "USD":
            totals[category]["usd"] += txn.amount

    return [
        CategorySpendOut(
            category=category,
            total_inr=round(data["inr"], 2),
            total_usd=round(data["usd"], 2),
            transaction_count=int(data["count"]),
        )
        for category, data in sorted(totals.items(), key=lambda item: item[1]["inr"] + item[1]["usd"], reverse=True)
    ]
