"""One evidence line per transaction, combining every check in the repo.

This does NOT output verdicts: it lists the facts an analyst weighs.
Re-run it after adding rows to data/*.csv to see what changes.
Run:  python -m src.evidence
"""
from collections import defaultdict

from src.data_quality import check_all, is_valid_ipv4, load_customers, load_transactions
from src.geo_analysis import compute_speeds
from src.signals import card_testing_burst


def ip_prefix(ip, octets=2):
    """First `octets` octets, e.g. 156.33 (only for valid IPv4)."""
    return ".".join(ip.split(".")[:octets]) if is_valid_ipv4(ip) else None


def build_evidence(transactions, customers):
    dq = {r["tx_id"]: r for r in check_all(transactions, customers)}
    speed = {r["tx_id"]: r for r in compute_speeds(transactions)}
    burst = card_testing_burst(transactions)

    device_customers, ip_customers, prefix_customers = (defaultdict(set) for _ in range(3))
    for t in transactions:
        device_customers[t["device_id"]].add(t["customer"])
        ip_customers[t["ip_address"]].add(t["customer"])
        if ip_prefix(t["ip_address"]):
            prefix_customers[ip_prefix(t["ip_address"])].add(t["customer"])

    out = []
    for t in sorted(transactions, key=lambda r: r["tx_id"]):
        cust = customers.get(t["customer"], {})
        flags = []
        if t["device_id"] != cust.get("usual_device"):
            flags.append("not usual device")
        others = device_customers[t["device_id"]] - {t["customer"]}
        if others:
            flags.append(f"DEVICE shared with {','.join(sorted(others))} [strong]")
        others = ip_customers[t["ip_address"]] - {t["customer"]}
        if others:
            flags.append(f"exact IP shared with {','.join(sorted(others))} [weak]")
        p = ip_prefix(t["ip_address"])
        others = (prefix_customers[p] - {t["customer"]}) if p else set()
        if others and not ip_customers[t["ip_address"]] - {t["customer"]}:
            flags.append(f"IP range {p}.x shared with {','.join(sorted(others))} [weak]")
        if t["tx_id"] in burst:
            flags.append("micro-tx burst (card testing)")
        if speed[t["tx_id"]]["note"].startswith("IMPOSSIBLE"):
            flags.append(f"impossible travel from #{speed[t['tx_id']]['prev_tx']}"
                         f" ({speed[t['tx_id']]['kmh']:,.0f} km/h)")
        out.append({"tx_id": t["tx_id"], "customer": t["customer"],
                    "amount": t["amount_vnd"], "vendor": t["vendor"],
                    "errors": dq[t["tx_id"]]["errors"],
                    "warnings": dq[t["tx_id"]]["warnings"], "flags": flags})
    return out


def main():
    for e in build_evidence(load_transactions(), load_customers()):
        amount = "?" if e["amount"] is None else f"{e['amount']:,.0f}"
        print(f"#{e['tx_id']:<3} {e['customer']:<5} {amount:>10} {e['vendor']:<17} "
              + " | ".join(["DATA ERROR: " + ";".join(e["errors"])] * bool(e["errors"])
                           + e["flags"] + e["warnings"]))


if __name__ == "__main__":
    main()
