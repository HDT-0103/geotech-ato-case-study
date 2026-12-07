"""Distance and implied speed from each customer's previous *valid* transaction.

Rows with invalid coordinates are reported but skipped as a reference point,
so one bad GPS value does not poison the next row's speed.
Run:  python -m src.geo_analysis
"""
import math

from src.data_quality import has_valid_coords, load_customers, load_transactions

EARTH_RADIUS_KM = 6371.0
# Commercial jets cruise at ~900 km/h; above this, travel is not physically plausible.
IMPOSSIBLE_SPEED_KMH = 1000


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def compute_speeds(transactions):
    """One dict per transaction, sorted by customer then time."""
    out, last_valid = [], {}
    for row in sorted(transactions, key=lambda r: (r["customer"], r["timestamp"])):
        rec = {"tx_id": row["tx_id"], "customer": row["customer"],
               "timestamp": row["timestamp"], "prev_tx": None,
               "hours": None, "km": None, "kmh": None, "note": ""}
        if not has_valid_coords(row):
            rec["note"] = "invalid coords - skipped"
            out.append(rec)
            continue
        prev = last_valid.get(row["customer"])
        if prev is None:
            rec["note"] = "first valid tx"
        else:
            hours = (row["timestamp"] - prev["timestamp"]).total_seconds() / 3600
            km = haversine_km(prev["latitude"], prev["longitude"],
                              row["latitude"], row["longitude"])
            rec.update(prev_tx=prev["tx_id"], hours=hours, km=km)
            if hours > 0:
                rec["kmh"] = km / hours
                if rec["kmh"] > IMPOSSIBLE_SPEED_KMH:
                    rec["note"] = "IMPOSSIBLE TRAVEL"
            elif km > 0:
                rec["kmh"] = float("inf")
                rec["note"] = "IMPOSSIBLE TRAVEL (same minute)"
        last_valid[row["customer"]] = row
        out.append(rec)
    return out


def main():
    _ = load_customers()  # fail fast if customers.csv is missing
    print(f"{'#':>3} {'customer':<8} {'time (GMT+7)':<17} {'prev':>4} "
          f"{'hours':>7} {'km':>9} {'km/h':>8}  note")
    for r in compute_speeds(load_transactions()):
        fmt = lambda v, spec: "-" if v is None else format(v, spec)
        print(f"{r['tx_id']:>3} {r['customer']:<8} {r['timestamp']:%Y-%m-%d %H:%M} "
              f"{fmt(r['prev_tx'], 'd'):>4} {fmt(r['hours'], '.1f'):>7} "
              f"{fmt(r['km'], ',.0f'):>9} {fmt(r['kmh'], ',.0f'):>8}  {r['note']}")


if __name__ == "__main__":
    main()
