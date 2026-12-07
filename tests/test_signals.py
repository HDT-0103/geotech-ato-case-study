from datetime import datetime, timedelta

import pytest

from src.data_quality import load_customers, load_transactions
from src.evidence import build_evidence
from src.signals import card_testing_burst, rule_metrics

T0 = datetime(2020, 9, 19, 20, 0)


def tx(tx_id, minutes, amount, device="DEV1", customer="Lan"):
    return {"tx_id": tx_id, "customer": customer, "device_id": device,
            "amount_vnd": amount, "timestamp": T0 + timedelta(minutes=minutes)}


def test_rule_metrics_match_hand_calculation():
    a = rule_metrics(1500, 150, 200, 300)
    assert a["precision"] == pytest.approx(0.10)
    assert a["recall"] == pytest.approx(0.75)
    assert a["capacity_recall"] == pytest.approx(0.15)
    b = rule_metrics(250, 90, 200, 300)
    assert b["precision"] == pytest.approx(0.36)
    assert b["capacity_recall"] == pytest.approx(0.45)
    assert b["spare_capacity"] == 50


def test_burst_flags_three_micro_charges_in_window():
    txs = [tx(1, 0, 10_000), tx(2, 2, 10_000), tx(3, 5, 20_000), tx(4, 19, 4_800_000)]
    assert card_testing_burst(txs) == {1, 2, 3}


def test_burst_ignores_spread_out_or_large_charges():
    spread = [tx(1, 0, 10_000), tx(2, 30, 10_000), tx(3, 60, 10_000)]
    large = [tx(1, 0, 900_000), tx(2, 1, 900_000), tx(3, 2, 900_000)]
    assert card_testing_burst(spread) == set()
    assert card_testing_burst(large) == set()


def test_burst_is_per_customer_and_device():
    mixed = [tx(1, 0, 10_000, device="A"), tx(2, 1, 10_000, device="B"),
             tx(3, 2, 10_000, device="A", customer="Thao")]
    assert card_testing_burst(mixed) == set()


def test_burst_on_real_data_finds_lan_card_testing():
    assert card_testing_burst(load_transactions()) == {17, 18, 19}


def test_evidence_marks_shared_device_and_spares_minh():
    ev = {e["tx_id"]: e for e in build_evidence(load_transactions(), load_customers())}
    assert any("DEVICE shared" in f for f in ev[20]["flags"])
    # Minh's only flag is the weak shared IP, never a strong one
    assert not any("[strong]" in f for i in range(11, 16) for f in ev[i]["flags"])
