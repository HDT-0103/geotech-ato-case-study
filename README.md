# GeoTech Account Takeover — Case Study

Investigation of 21 transactions (Sep 2020) for three customers, a detection-rule
trade-off, and the design of an AI investigation agent.

**Write-up:** [`report.md`](report.md) (Parts 1–3, agent flow diagram, verdict table in Appendix A).

## Setup

Python 3.9+ and only the standard library; `pytest` is the single dependency for tests.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Run

All commands run from the repository root. Every script reads `data/customers.csv`
and `data/transactions.csv` on each run, so adding a row and re-running is enough.

| Command | What it prints |
|---|---|
| `python -m src.data_quality` | Hard errors (impossible lat/lon, invalid IPv4, bad amount) and warnings (open-ocean GPS, unknown device format, GPS far from home) per transaction |
| `python -m src.geo_analysis` | Distance and implied speed from each customer's previous **valid** transaction; flags impossible travel (> 1,000 km/h) |
| `python -m src.run_sql` | Runs [`src/shared_devices.sql`](src/shared_devices.sql) (devices used by > 1 customer) on an in-memory SQLite DB |
| `python -m src.signals` | Part 2: precision/recall/capacity numbers for Rules A and B, and the card-testing signal's flags |
| `python -m src.evidence` | One line per transaction combining all of the above (the view I use to write verdicts) |

The SQL is plain SQL and also runs in DuckDB:

```bash
duckdb -c "CREATE TABLE transactions AS SELECT * FROM 'data/transactions.csv'; .read src/shared_devices.sql"
```

## Tests

```bash
python -m pytest -v
```

- `tests/test_data_quality.py`: invalid latitude (#7), invalid IP (#9), `.0` IP stays valid (#3), open-ocean warning (#6), clean row (#1), CSV transcription guard, haversine and speed logic.
- `tests/test_signals.py`: rule metrics, card-testing burst signal, cross-customer evidence.

## Layout

```text
data/            customers.csv, transactions.csv (transcribed from the PDF)
src/
  data_quality.py   loading + validation rules
  geo_analysis.py   haversine distance and implied speed
  shared_devices.sql + run_sql.py   devices shared across customers
  signals.py        Part 2 rule metrics + card_testing_burst signal
  evidence.py       combined per-transaction evidence view
tests/           pytest unit tests
report.md        write-up (<= 3 pages + appendix)
```

## Assumptions

- All timestamps are GMT+7 as stated, regardless of GPS location.
- `home_lat/home_lon` in `customers.csv` are city-centre coordinates I added (the PDF only names the city); they are used only for the "far from home" warning.
- Ocean detection uses a few coarse rectangles, so it is a warning for a human, never an error.
- Invalid values are treated as **unknown**, never repaired (e.g. `156.33.341.9` is not "corrected" to the attacker's range).
- No API keys, secrets or LLM calls anywhere in this repository (Part 3 is design only).
