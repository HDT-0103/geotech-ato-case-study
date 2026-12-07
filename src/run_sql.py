"""Load the CSV into an in-memory SQLite DB and run a .sql file.

Run:  python -m src.run_sql                 (defaults to shared_devices.sql)
      python -m src.run_sql path/to/query.sql
"""
import csv
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_db(csv_path=ROOT / "data" / "transactions.csv"):
    con = sqlite3.connect(":memory:")
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        con.execute(f"CREATE TABLE transactions ({', '.join(header)})")
        con.executemany(
            f"INSERT INTO transactions VALUES ({', '.join('?' * len(header))})", reader)
    return con


def run(sql_path=ROOT / "src" / "shared_devices.sql", con=None):
    con = con or load_db()
    cur = con.execute(Path(sql_path).read_text())
    return [d[0] for d in cur.description], cur.fetchall()


def main():
    cols, rows = run(*(sys.argv[1:2] or []))
    print(" | ".join(cols))
    for row in rows:
        print(" | ".join(str(v) for v in row))
    if not rows:
        print("(no device is shared across customers)")


if __name__ == "__main__":
    main()
