"""
Adds about 80 realistic (synthetic) rows to transactions_raw.csv so the
dashboard has enough data for the slicers to be meaningful.

Run it ONCE from VS Code, in the same folder as the app:

    python generate_extra_rows.py

What it does
  - reads the real account IDs and transaction types from transactions.csv,
    so the new rows connect to accounts your app already knows (this keeps
    the risk slicer meaningful)
  - reads the column order from your transactions_raw.csv and writes the new
    rows in exactly that layout
  - keeps your 8 deliberately messy rows untouched; the new rows are all clean
  - saves a backup first (transactions_raw.backup.csv)

The rows are synthetic (made up for the demo) — say so if asked.
Use --force to run it again on a file that was already extended.
"""
import csv
import os
import random
import re
import shutil
import sys
from datetime import date, timedelta

from finguard_phase_3 import FIELD_ALIASES, REQUIRED_FIELDS, normalize_date, read_raw_csv

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN_CSV = os.path.join(HERE, "transactions.csv")
RAW_CSV = os.path.join(HERE, "transactions_raw.csv")
BACKUP_CSV = os.path.join(HERE, "transactions_raw.backup.csv")
HOW_MANY = 80
SEED = 2026


def fail(message):
    print(f"\nStopped: {message}")
    sys.exit(1)


def column_positions(header):
    """Position of each required field in the raw file's header row."""
    positions = {}
    for index, name in enumerate(header):
        norm = re.sub(r"[^a-z0-9]", "", name.lower())
        for field, aliases in FIELD_ALIASES.items():
            if norm in aliases and field not in positions:
                positions[field] = index
    missing = [f for f in REQUIRED_FIELDS if f not in positions]
    if missing:
        fail(f"could not match these columns in transactions_raw.csv: {missing}. Header found: {header}")
    return positions


def pick_amount(rng):
    roll = rng.random()
    if roll < 0.55:
        return rng.randrange(200, 5000, 10)
    if roll < 0.85:
        return rng.randrange(5000, 30000, 50)
    if roll < 0.94:
        return rng.randrange(30000, 50000, 100)
    return rng.randrange(50500, 150000, 500)           # over the Rs 50,000 rule


def main():
    force = "--force" in sys.argv
    for path in (MAIN_CSV, RAW_CSV):
        if not os.path.exists(path):
            fail(f"{os.path.basename(path)} was not found next to this script.")

    # real accounts and types from the main dataset
    try:
        main_rows = read_raw_csv(MAIN_CSV)
    except ValueError as exc:
        fail(f"could not read transactions.csv: {exc}")
    accounts = sorted({r["from_acc"].strip() for r in main_rows} | {r["to_acc"].strip() for r in main_rows})
    accounts = [a for a in accounts if a]
    types = sorted({r["txn_type"].strip() for r in main_rows if r["txn_type"].strip()}) or ["TRANSFER", "PAYMENT"]
    if len(accounts) < 3:
        fail("transactions.csv has fewer than 3 accounts to reuse.")

    # raw file: header, existing ids, date range
    with open(RAW_CSV, newline="", encoding="utf-8-sig") as f:
        header = next(csv.reader(f), None)
    if not header:
        fail("transactions_raw.csv is empty.")
    positions = column_positions(header)
    existing = read_raw_csv(RAW_CSV)
    if len(existing) > 30 and not force:
        fail(f"transactions_raw.csv already has {len(existing)} rows, so it looks extended already. "
             f"Use --force to add more anyway.")

    ids = []
    for r in existing:
        try:
            ids.append(int(float(r["txn_id"])))
        except ValueError:
            pass
    next_id = (max(ids) if ids else 9000) + 1
    valid_days = [d for d in (normalize_date(r["date"]) for r in existing) if d]
    start = date.fromisoformat(min(valid_days)) if valid_days else date(2026, 8, 1)

    rng = random.Random(SEED)
    # a few accounts act as busy "hubs"; a few days are busier than others
    weights = [1.0 / (i + 1) for i in range(len(accounts))]
    rng.shuffle(accounts)
    days = [start + timedelta(days=i) for i in range(45)]
    day_weights = [1.0] * len(days)
    for busy in rng.sample(range(len(days)), 3):
        day_weights[busy] = 3.5

    new_rows = []
    for _ in range(HOW_MANY):
        sender = rng.choices(accounts, weights)[0]
        receiver = rng.choices(accounts, weights)[0]
        while receiver == sender:
            receiver = rng.choices(accounts, weights)[0]
        values = {
            "txn_id": next_id,
            "date": rng.choices(days, day_weights)[0].isoformat(),
            "from_acc": sender, "to_acc": receiver,
            "amount": pick_amount(rng),
            "txn_type": rng.choice(types),
        }
        next_id += 1
        row = [""] * len(header)
        for field, index in positions.items():
            row[index] = values[field]
        new_rows.append(row)

    if not os.path.exists(BACKUP_CSV):
        shutil.copyfile(RAW_CSV, BACKUP_CSV)
        print(f"Backup saved: {os.path.basename(BACKUP_CSV)}")

    with open(RAW_CSV, "rb") as f:                      # make sure the last line ends with a newline
        content = f.read()
    newline = "\r\n" if b"\r\n" in content else "\n"        # match the file's own line endings
    with open(RAW_CSV, "a", newline="", encoding="utf-8") as f:
        if content and not content.endswith(b"\n"):
            f.write(newline)
        csv.writer(f, lineterminator=newline).writerows(new_rows)

    print(f"Added {len(new_rows)} rows (IDs {new_rows[0][positions['txn_id']]}-{new_rows[-1][positions['txn_id']]}) "
          f"to {os.path.basename(RAW_CSV)}.")
    print("Your original rows were not changed. Now run the app.")


if __name__ == "__main__":
    main()
