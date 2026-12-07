from datetime import datetime

import pytest

from src.data_quality import (check_row, device_format, is_valid_ipv4,
                              is_valid_lat, load_customers, load_transactions,
                              ocean_region)
from src.geo_analysis import compute_speeds, haversine_km


def make_row(**overrides):
    row = {"tx_id": 99, "customer": "Thao",
           "timestamp": datetime(2020, 9, 1, 12, 0), "amount_vnd": 100000.0,
           "vendor": "Test", "latitude": 10.77, "longitude": 106.70,
           "ip_address": "118.69.35.205", "device_id": "F4:5C:89:A3:03:A7"}
    row.update(overrides)
    return row


# ------------------------------------------------------------ data quality
def test_invalid_latitude_is_an_error():  # tx #7
    errors, _ = check_row(make_row(latitude=-92.253425))
    assert any("invalid_latitude" in e for e in errors)


def test_invalid_ip_octet_is_an_error():  # tx #9
    assert not is_valid_ipv4("156.33.341.9")
    errors, _ = check_row(make_row(ip_address="156.33.341.9"))
    assert any("invalid_ipv4" in e for e in errors)


def test_ip_ending_in_zero_is_valid():  # tx #3: must NOT be rejected
    assert is_valid_ipv4("13.32.32.0")


@pytest.mark.parametrize("ip", ["", "1.2.3", "a.b.c.d", "::1", "256.1.1.1"])
def test_other_bad_ips(ip):
    assert not is_valid_ipv4(ip)


def test_clean_row_has_no_errors_or_warnings():  # tx #1
    errors, warnings = check_row(make_row())
    assert errors == [] and warnings == []


def test_latitude_boundaries():
    assert is_valid_lat(90) and is_valid_lat(-90)
    assert not is_valid_lat(90.0001) and not is_valid_lat(None)


def test_mac_and_uuid_are_both_valid_formats():
    assert device_format("A8:20:66:58:8D:41") == "mac"
    assert device_format("BE084451-3CC0-46FB-8CCE-F29D2C48B68D") == "uuid"
    assert device_format("not-a-device") == "unknown"


def test_open_ocean_is_warning_not_error():  # tx #6
    assert ocean_region(-30.418506, -131.569966) == "South Pacific"
    errors, warnings = check_row(make_row(latitude=-30.418506, longitude=-131.569966))
    assert errors == []
    assert any("open_ocean" in w for w in warnings)


def test_real_cities_are_not_ocean():
    for lat, lon in [(10.77, 106.70), (38.8973, -77.0375), (-37.81, 144.97),
                     (35.68, 139.65), (-33.45, -70.66)]:  # incl. Santiago, Chile
        assert ocean_region(lat, lon) is None


def test_dataset_has_exactly_the_two_known_errors():
    """Guards the CSV transcription: only #7 (lat) and #9 (IP) are broken."""
    customers = load_customers()
    bad = {r["tx_id"] for r in load_transactions()
           if check_row(r, customers.get(r["customer"]))[0]}
    assert bad == {7, 9}


# ------------------------------------------------------------ geo analysis
def test_haversine_known_distance():
    # Hanoi -> Ho Chi Minh City is roughly 1,140 km
    assert haversine_km(21.0285, 105.8542, 10.7769, 106.7009) == pytest.approx(1140, abs=20)


def test_speed_skips_invalid_coordinates():
    rows = [make_row(tx_id=1, timestamp=datetime(2020, 9, 1, 0, 0)),
            make_row(tx_id=2, timestamp=datetime(2020, 9, 1, 1, 0), latitude=-92.0),
            make_row(tx_id=3, timestamp=datetime(2020, 9, 1, 2, 0))]
    by_id = {r["tx_id"]: r for r in compute_speeds(rows)}
    assert by_id[2]["kmh"] is None
    assert by_id[3]["prev_tx"] == 1  # measured from last VALID row


def test_lan_21_is_impossible_travel():
    by_id = {r["tx_id"]: r for r in compute_speeds(load_transactions())}
    assert by_id[21]["kmh"] > 1000
    assert by_id[13]["kmh"] < 1000  # Minh's Singapore -> Tokyo flight is plausible
