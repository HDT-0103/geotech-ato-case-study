"""Part 2: rule metrics and one new fraud signal.

Run:  python -m src.signals
"""
from collections import defaultdict
from datetime import timedelta

from src.data_quality import load_transactions


# ------------------------------------------------------------ rule metrics
def rule_metrics(flagged_per_day, fraud_in_flagged, total_fraud_per_day, capacity_per_day):
    """Precision, recall, false positives, and recall if analysts can only
    review `capacity_per_day` of the flags (picked at random, i.e. unranked)."""
    precision = fraud_in_flagged / flagged_per_day
    recall = fraud_in_flagged / total_fraud_per_day
    reviewed = min(flagged_per_day, capacity_per_day)
    caught = reviewed * precision
    return {
        "precision": precision,
        "recall": recall,
        "false_positives_per_day": flagged_per_day - fraud_in_flagged,
        "reviewed_per_day": reviewed,
        "fraud_caught_per_day": caught,
        "capacity_recall": caught / total_fraud_per_day,
        "spare_capacity": max(0, capacity_per_day - flagged_per_day),
    }


# ------------------------------------------------------------ new signal
def card_testing_burst(transactions, max_amount=50_000, min_count=3, window_minutes=15):
    """Flag micro-transaction bursts: >= `min_count` charges of <= `max_amount`
    VND on the same customer + device within `window_minutes`.

    Fraudsters test a stolen card with tiny charges before the real cash-out
    (Lan #17-#19 -> #20). Rule A misses it when IP and GPS agree; Rule B misses
    it because the amounts are tiny. Returns the set of flagged tx_ids.
    """
    window = timedelta(minutes=window_minutes)
    small = defaultdict(list)
    for t in transactions:
        if t["amount_vnd"] is not None and t["amount_vnd"] <= max_amount:
            small[(t["customer"], t["device_id"])].append(t)

    flagged = set()
    for txs in small.values():
        txs.sort(key=lambda t: t["timestamp"])
        start = 0
        for end in range(len(txs)):  # sliding window over time-sorted txs
            while txs[end]["timestamp"] - txs[start]["timestamp"] > window:
                start += 1
            if end - start + 1 >= min_count:
                flagged.update(t["tx_id"] for t in txs[start:end + 1])
    return flagged


def main():
    print("Rule metrics (50,000 tx/day, 200 fraud/day, 300 reviews/day)")
    for name, flagged, tp in [("A", 1500, 150), ("B", 250, 90)]:
        m = rule_metrics(flagged, tp, 200, 300)
        print(f"  Rule {name}: precision {m['precision']:.0%}, recall {m['recall']:.0%}, "
              f"FP/day {m['false_positives_per_day']:,}, recall within capacity "
              f"{m['capacity_recall']:.1%}, spare slots {m['spare_capacity']}")
    print("\ncard_testing_burst flags:", sorted(card_testing_burst(load_transactions())))


if __name__ == "__main__":
    main()
