"""Data-quality checks for the GeoTech transactions.

Errors   = values that cannot be true (lat outside [-90, 90], malformed IPv4).
Warnings = values that are valid but suspicious or worth a human look
           (open-ocean GPS, unknown device-ID format, GPS far from home).

Errors are NOT fraud signals by themselves; the analysis treats them as
missing values. Run:  python -m src.data_quality
"""
import csv
import ipaddress
import re
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TIME_FORMAT = "%Y-%m-%d %H:%M"  # all timestamps are GMT+7

MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$", re.IGNORECASE)
UUID_RE = re.compile(
    r"^[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}$", re.IGNORECASE
)

# Coarse open-ocean boxes (lat_min, lat_max, lon_min, lon_max). Deliberately
# rough: they only raise a *warning* for a human to check, never an error.
OCEAN_BOXES = {
    "South Pacific": (-60, -5, -170, -82),
    "North Pacific": (5, 45, -175, -130),
    "South Atlantic": (-55, -5, -30, 5),
    "North Atlantic": (15, 45, -60, -25),
    "Indian Ocean": (-45, -10, 60, 105),
}
FAR_FROM_HOME_KM = 1000


# ---------------------------------------------------------------- loading
def load_transactions(path=DATA_DIR / "transactions.csv"):
    """Read transactions as dicts. Unparseable numbers become None (no crash)."""
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for raw in csv.DictReader(f):
            row = {k: (v or "").strip() for k, v in raw.items()}
            row["tx_id"] = int(row["tx_id"])
            row["amount_vnd"] = _to_float(row["amount_vnd"].replace(",", ""))
            row["latitude"] = _to_float(row["latitude"])
            row["longitude"] = _to_float(row["longitude"])
            row["timestamp"] = datetime.strptime(row["timestamp"], TIME_FORMAT)
            rows.append(row)
    return rows


def load_customers(path=DATA_DIR / "customers.csv"):
    with open(path, newline="", encoding="utf-8") as f:
        customers = {}
        for row in csv.DictReader(f):
            row["home_lat"] = _to_float(row.get("home_lat", ""))
            row["home_lon"] = _to_float(row.get("home_lon", ""))
            customers[row["customer"]] = row
        return customers


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- checks
def is_valid_lat(lat):
    return lat is not None and -90 <= lat <= 90


def is_valid_lon(lon):
    return lon is not None and -180 <= lon <= 180


def has_valid_coords(row):
    return is_valid_lat(row["latitude"]) and is_valid_lon(row["longitude"])


def is_valid_ipv4(ip):
    """True for any syntactically valid IPv4, including ones ending in .0
    (13.32.32.0 is a normal host inside a larger CIDR block)."""
    try:
        return isinstance(ipaddress.ip_address(ip), ipaddress.IPv4Address)
    except ValueError:
        return False


def device_format(device_id):
    if MAC_RE.match(device_id or ""):
        return "mac"
    if UUID_RE.match(device_id or ""):
        return "uuid"
    return "unknown"


def ocean_region(lat, lon):
    """Name of the coarse ocean box the point falls in, else None."""
    if not (is_valid_lat(lat) and is_valid_lon(lon)):
        return None
    for name, (lat_lo, lat_hi, lon_lo, lon_hi) in OCEAN_BOXES.items():
        if lat_lo <= lat <= lat_hi and lon_lo <= lon <= lon_hi:
            return name
    return None


def check_row(row, customer=None):
    """Return (errors, warnings) for one transaction."""
    errors, warnings = [], []
    if not is_valid_lat(row["latitude"]):
        errors.append(f"invalid_latitude={row['latitude']}")
    if not is_valid_lon(row["longitude"]):
        errors.append(f"invalid_longitude={row['longitude']}")
    if not is_valid_ipv4(row["ip_address"]):
        errors.append(f"invalid_ipv4={row['ip_address']}")
    if row["amount_vnd"] is None or row["amount_vnd"] <= 0:
        errors.append(f"invalid_amount={row['amount_vnd']}")

    if device_format(row["device_id"]) == "unknown":
        warnings.append(f"unknown_device_format={row['device_id']}")
    region = ocean_region(row["latitude"], row["longitude"])
    if region:
        warnings.append(f"gps_in_open_ocean({region})")
    if customer and has_valid_coords(row) and customer.get("home_lat") is not None:
        from src.geo_analysis import haversine_km  # local import avoids a cycle

        d = haversine_km(row["latitude"], row["longitude"],
                         customer["home_lat"], customer["home_lon"])
        if d > FAR_FROM_HOME_KM:
            warnings.append(f"gps_far_from_home({d:,.0f} km)")
    return errors, warnings


def check_all(transactions, customers):
    """List of dicts: tx_id, customer, errors, warnings."""
    out = []
    for row in transactions:
        errors, warnings = check_row(row, customers.get(row["customer"]))
        out.append({"tx_id": row["tx_id"], "customer": row["customer"],
                    "errors": errors, "warnings": warnings})
    return out


def main():
    results = check_all(load_transactions(), load_customers())
    print(f"{'#':>3}  {'customer':<8} {'ERRORS':<32} WARNINGS")
    for r in results:
        print(f"{r['tx_id']:>3}  {r['customer']:<8} "
              f"{'; '.join(r['errors']) or '-':<32} {'; '.join(r['warnings']) or '-'}")
    n_err = sum(bool(r["errors"]) for r in results)
    print(f"\n{n_err} row(s) with hard errors out of {len(results)}.")


if __name__ == "__main__":
    main()
