"""
FinGuard — Phase 3: Data Processing using Searching and Sorting
=================================================================
Workflow (the investigator's story):

    raw batch CSV  ->  CLEAN  ->  MERGE with main data  ->  SORT (merge sort)
                   ->  SEARCH (linear vs binary)  ->  ANALYSE / DASHBOARD
    flagged cases  ->  HEAP (priority review queue)

This file is pure logic (no Streamlit) so it can be run straight from
VS Code:   python finguard_phase_3.py
It does not touch finguard.py or finguard_phase_2.py.
"""
import csv
import math
import os
import re
from collections import Counter
from datetime import datetime


# ---------------------------------------------------------------
# 1. DATA CLEANING
# ---------------------------------------------------------------
# The raw CSV's column names are matched loosely (case, spaces and
# underscores are ignored), so "TransactionID", "txn_id" and "Txn ID"
# all work.

FIELD_ALIASES = {
    "txn_id":   {"transactionid", "txnid", "id", "transactionno", "transactionnumber", "txnno"},
    "date":     {"date", "transactiondate", "txndate", "timestamp", "datetime"},
    "from_acc": {"fromaccount", "fromacc", "from", "sender", "senderaccount", "source",
                 "sourceaccount", "nameorig", "origin", "fromaccountid", "fromaccountno"},
    "to_acc":   {"toaccount", "toacc", "to", "receiver", "receiveraccount", "destination",
                 "destinationaccount", "namedest", "recipient", "toaccountid", "toaccountno"},
    "amount":   {"amount", "transactionamount", "txnamount", "value"},
    "txn_type": {"transactiontype", "txntype", "type", "category"},
}
REQUIRED_FIELDS = ["txn_id", "date", "from_acc", "to_acc", "amount", "txn_type"]
FIELD_LABELS = {
    "txn_id": "Transaction ID", "date": "Date", "from_acc": "From account",
    "to_acc": "To account", "amount": "Amount", "txn_type": "Transaction type",
}

DUPLICATE_REASON = "Duplicate transaction ID"
_DAY_FIRST_FORMATS = ["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y"]


def _normalise_header(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def read_raw_csv(path):
    """Reads the raw batch exactly as written (everything stays a string,
    nothing is fixed yet). Each row gets a '_line' number (header = line 1)."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        column_for = {}
        for header in headers:
            norm = _normalise_header(header)
            for field, aliases in FIELD_ALIASES.items():
                if norm in aliases and field not in column_for:
                    column_for[field] = header

        missing = [FIELD_LABELS[f] for f in REQUIRED_FIELDS if f not in column_for]
        if missing:
            raise ValueError(
                f"Could not find column(s) for: {', '.join(missing)}. "
                f"Headers found in the file: {headers}"
            )

        rows = []
        for i, raw in enumerate(reader, start=2):
            row = {field: (raw.get(column_for[field]) or "") for field in REQUIRED_FIELDS}
            row["_line"] = i
            rows.append(row)
    return rows


def normalize_date(text):
    """Returns the date as YYYY-MM-DD, or None if it can't be read.
    Slash/dash dates are read DAY-first (10/08/2026 = 10 August 2026)."""
    s = (text or "").strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s).date().isoformat()
    except ValueError:
        pass
    for fmt in _DAY_FIRST_FORMATS:
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def parse_amount(text):
    s = (text or "").strip()
    if not s:
        return None
    s = re.sub(r"[₹$,\s]|rs\.?", "", s, flags=re.IGNORECASE)
    try:
        value = float(s)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def parse_txn_id(text):
    s = (text or "").strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        try:
            f = float(s)
            return int(f) if f.is_integer() else None
        except ValueError:
            return None


def clean_transactions(raw_rows, existing_ids=None):
    """
    Cleans a raw batch. Every row ends up in exactly one of three buckets:
      - clean     : passed untouched
      - fixed     : accepted after a safe automatic fix (trim whitespace,
                    reformat date)
      - rejected  : NOT guessed or repaired — sent to quarantine with reasons
                    (missing/invalid/negative/zero amount, missing fields,
                    duplicate ID, sender == receiver, bad date, ID already
                    in the main dataset)
    Returns {"accepted": [...], "rejected": [...], "report": {...}}.
    """
    existing_ids = set(existing_ids or [])

    id_counts = Counter()
    for r in raw_rows:
        tid = parse_txn_id(r["txn_id"])
        if tid is not None:
            id_counts[tid] += 1

    seen_valid_ids = set()
    accepted, rejected = [], []
    fix_counts, reject_counts = Counter(), Counter()

    for r in raw_rows:
        fixes, problems = [], []        # fixes = (category, detail)
        values = {}

        for field in REQUIRED_FIELDS:
            raw = r.get(field, "") or ""
            stripped = raw.strip()
            if raw != stripped and stripped:
                fixes.append(("Trimmed whitespace",
                              f"{FIELD_LABELS[field]}: {raw!r} -> {stripped!r}"))
            values[field] = stripped
            if not stripped:
                problems.append(f"Missing {FIELD_LABELS[field].lower()}")

        tid = None
        if values["txn_id"]:
            tid = parse_txn_id(values["txn_id"])
            if tid is None:
                problems.append("Invalid transaction ID")
            elif tid in existing_ids:
                problems.append("Transaction ID already exists in main dataset")

        amount = None
        if values["amount"]:
            amount = parse_amount(values["amount"])
            if amount is None:
                problems.append("Invalid amount")
            elif amount < 0:
                problems.append("Negative amount")
            elif amount == 0:
                problems.append("Zero amount")

        iso_date = None
        if values["date"]:
            iso_date = normalize_date(values["date"])
            if iso_date is None:
                problems.append("Invalid date")
            elif iso_date != values["date"]:
                fixes.append(("Date reformatted",
                              f"Date: {values['date']!r} -> {iso_date!r}"))

        if values["from_acc"] and values["to_acc"]:
            if values["from_acc"].lower() == values["to_acc"].lower():
                problems.append("Sender and receiver are the same account")

        if tid is not None and id_counts[tid] > 1:
            if problems:
                problems.append(DUPLICATE_REASON)
            elif tid in seen_valid_ids:
                problems.append(DUPLICATE_REASON)
            else:
                seen_valid_ids.add(tid)

        if problems:
            rejected.append({"line": r["_line"], "txn_id": values["txn_id"],
                             "reasons": problems, "raw": r})
            reject_counts.update(problems)
        else:
            accepted.append({
                "txn_id": tid, "from_acc": values["from_acc"], "to_acc": values["to_acc"],
                "amount": amount, "date": iso_date, "txn_type": values["txn_type"],
                "status": "fixed" if fixes else "clean",
                "fixes": fixes, "line": r["_line"],
            })
            fix_counts.update(category for category, _ in fixes)

    report = {
        "rows_in": len(raw_rows),
        "clean": sum(1 for a in accepted if a["status"] == "clean"),
        "fixed": sum(1 for a in accepted if a["status"] == "fixed"),
        "rejected": len(rejected),
        "fix_counts": dict(fix_counts),
        "reject_counts": dict(reject_counts),
    }
    return {"accepted": accepted, "rejected": rejected, "report": report}


# ---------------------------------------------------------------
# 2. MERGE SORT  (stable, O(n log n))
# ---------------------------------------------------------------

def merge_sort(items, key=lambda x: x, reverse=False):
    """Top-down merge sort. Returns (sorted_list, comparisons_made).
    Equal keys keep their original order (stable)."""
    counter = {"comparisons": 0}

    def merge(left, right):
        out, i, j = [], 0, 0
        while i < len(left) and j < len(right):
            counter["comparisons"] += 1
            a, b = key(left[i]), key(right[j])
            take_left = (a >= b) if reverse else (a <= b)
            if take_left:
                out.append(left[i])
                i += 1
            else:
                out.append(right[j])
                j += 1
        out.extend(left[i:])
        out.extend(right[j:])
        return out

    def sort(lst):
        if len(lst) <= 1:
            return lst
        mid = len(lst) // 2
        return merge(sort(lst[:mid]), sort(lst[mid:]))

    return sort(list(items)), counter["comparisons"]


def _show(values):
    """Readable list for animation messages."""
    return "[" + ", ".join(f"{v:,.0f}" if isinstance(v, (int, float)) else str(v) for v in values) + "]"


def merge_sort_frames(values):
    """For the animation: runs a real merge sort on `values` and records a
    snapshot before and after every merge. Returns (frames, total_comparisons).
    Each frame: phase ('start' | 'split' | 'merge' | 'done'), the whole array
    at that moment, the range being merged (lo, mid, hi), the groups already
    merged (done_ranges) and a plain-English message."""
    arr = list(values)
    frames, done_ranges, total = [], [], [0]

    def snap(phase, lo=None, mid=None, hi=None, message=""):
        frames.append({"phase": phase, "array": list(arr), "lo": lo, "mid": mid, "hi": hi,
                       "done_ranges": list(done_ranges), "message": message})

    def sort(lo, hi):
        if lo >= hi:
            return
        mid = lo + (hi - lo + 1) // 2 - 1          # same split as merge_sort(): left half = len // 2
        sort(lo, mid)
        sort(mid + 1, hi)
        left, right = arr[lo:mid + 1], arr[mid + 1:hi + 1]
        snap("split", lo, mid, hi,
             f"Merge the sorted left half {_show(left)} with the sorted right half {_show(right)}.")
        i = j = 0
        k, comparisons = lo, 0
        while i < len(left) and j < len(right):
            comparisons += 1
            if left[i] <= right[j]:
                arr[k] = left[i]
                i += 1
            else:
                arr[k] = right[j]
                j += 1
            k += 1
        while i < len(left):
            arr[k] = left[i]
            i += 1
            k += 1
        while j < len(right):
            arr[k] = right[j]
            j += 1
            k += 1
        total[0] += comparisons
        done_ranges[:] = [r for r in done_ranges if not (r[0] >= lo and r[1] <= hi)] + [(lo, hi)]
        snap("merge", lo, mid, hi, f"Merged into {_show(arr[lo:hi + 1])} ({comparisons} comparisons).")

    snap("start", message="Unsorted list. Merge sort splits it into halves, sorts each half, then merges the halves.")
    sort(0, len(arr) - 1)
    snap("done", message=f"Sorted: {_show(arr)} — {total[0]} comparisons in total.")
    return frames, total[0]


# ---------------------------------------------------------------
# 3. LINEAR SEARCH and BINARY SEARCH
# ---------------------------------------------------------------

def linear_search(items, target, key=lambda x: x):
    """Scans from the start. Works on unsorted data.
    Returns (index or -1, comparisons_made)."""
    comparisons = 0
    for i, item in enumerate(items):
        comparisons += 1
        if key(item) == target:
            return i, comparisons
    return -1, comparisons


def binary_search(sorted_items, target, key=lambda x: x):
    """Halves the search range each step. REQUIRES data sorted by `key`.
    Returns (index or -1, comparisons_made, trace) — the trace records
    low / high / mid at every step so it can be shown on screen."""
    low, high = 0, len(sorted_items) - 1
    comparisons = 0
    trace = []
    while low <= high:
        mid = (low + high) // 2
        value = key(sorted_items[mid])
        comparisons += 1
        step = {"step": len(trace) + 1, "low": low, "high": high, "mid": mid, "value at mid": value}
        if value == target:
            step["decision"] = "FOUND"
            trace.append(step)
            return mid, comparisons, trace
        if value < target:
            step["decision"] = "too small -> go right"
            low = mid + 1
        else:
            step["decision"] = "too big -> go left"
            high = mid - 1
        trace.append(step)
    return -1, comparisons, trace


def first_index_greater(sorted_items, threshold, key=lambda x: x):
    """Binary-search variant for counting: the index of the FIRST item whose
    key is greater than `threshold` (len(items) if there is none). Needs the
    list sorted ascending. 'How many are above X?' = len(items) - index.
    Returns (index, comparisons_made)."""
    low, high = 0, len(sorted_items)
    comparisons = 0
    while low < high:
        mid = (low + high) // 2
        comparisons += 1
        if key(sorted_items[mid]) <= threshold:
            low = mid + 1
        else:
            high = mid
    return low, comparisons


# ---------------------------------------------------------------
# 3b. ANALYSIS HELPERS (used by the dashboard)
# ---------------------------------------------------------------

RISK_RANK = {"Low": 0, "Medium": 1, "High": 2, "Critical": 3}


def worst_risk(risk_a, risk_b):
    """A transaction is as risky as the riskier of its two accounts."""
    return risk_a if RISK_RANK.get(risk_a, 0) >= RISK_RANK.get(risk_b, 0) else risk_b


def account_volume(rows):
    """Money moved per account (sent + received). Returns a list of
    {'account', 'total', 'count'} dicts, unsorted."""
    totals = {}
    for r in rows:
        for acc in (r["from_acc"], r["to_acc"]):
            entry = totals.setdefault(acc, {"account": acc, "total": 0.0, "count": 0})
            entry["total"] += r["amount"]
            entry["count"] += 1
    return list(totals.values())


def daily_activity(rows):
    """Transactions and value per day, ordered by date with merge sort."""
    days = {}
    for r in rows:
        d = days.setdefault(r["date"], {"date": r["date"], "count": 0, "value": 0.0})
        d["count"] += 1
        d["value"] += r["amount"]
    ordered, _ = merge_sort(list(days.values()), key=lambda d: d["date"])
    return ordered


# ---------------------------------------------------------------
# 4. MAX-HEAP — priority-based review queue (basic usage)
# ---------------------------------------------------------------

RULE_WEIGHT = {"Large Amount": 2, "Structuring Pattern": 1}


def review_priority(rule_triggered, amount):
    """Higher tuple = reviewed sooner: rule weight first, then amount."""
    return (RULE_WEIGHT.get(rule_triggered, 0), float(amount))


class MaxHeap:
    """Binary max-heap stored in a list. Parent of i is (i-1)//2, children
    are 2i+1 and 2i+2. push / pop cost O(log n); peek costs O(1).
    Equal priorities come out in arrival order (first in, first out)."""

    def __init__(self):
        self._a = []        # entries: (priority, -arrival_number, item)
        self._arrivals = 0

    def __len__(self):
        return len(self._a)

    def _higher(self, i, j):
        return self._a[i][:2] > self._a[j][:2]

    def push(self, priority, item):
        self._a.append((priority, -self._arrivals, item))
        self._arrivals += 1
        i = len(self._a) - 1
        while i > 0:                                   # sift up
            parent = (i - 1) // 2
            if self._higher(i, parent):
                self._a[i], self._a[parent] = self._a[parent], self._a[i]
                i = parent
            else:
                break

    def peek(self):
        return (self._a[0][0], self._a[0][2]) if self._a else None

    def pop(self):
        if not self._a:
            return None
        top = self._a[0]
        last = self._a.pop()
        if self._a:
            self._a[0] = last
            i, n = 0, len(self._a)
            while True:                                # sift down
                left, right, biggest = 2 * i + 1, 2 * i + 2, i
                if left < n and self._higher(left, biggest):
                    biggest = left
                if right < n and self._higher(right, biggest):
                    biggest = right
                if biggest == i:
                    break
                self._a[i], self._a[biggest] = self._a[biggest], self._a[i]
                i = biggest
        return top[0], top[2]

    def as_list(self):
        """[(priority, item), ...] in heap-array order (index 0 = root)."""
        return [(p, item) for p, _, item in self._a]


# ---------------------------------------------------------------
# DEMO — run in VS Code:  python finguard_phase_3.py
# ---------------------------------------------------------------

if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    raw_path = os.path.join(here, "transactions_raw.csv")

    print("=== 1. CLEANING ===")
    result = clean_transactions(read_raw_csv(raw_path))
    rep = result["report"]
    print(f"rows in: {rep['rows_in']} | clean: {rep['clean']} | fixed: {rep['fixed']} | rejected: {rep['rejected']}")
    for row in result["accepted"]:
        for _, detail in row["fixes"]:
            print(f"  FIXED    line {row['line']} (T{row['txn_id']}): {detail}")
    for row in result["rejected"]:
        print(f"  REJECTED line {row['line']} (T{row['txn_id'] or '?'}): {'; '.join(row['reasons'])}")

    print("\n=== 2. MERGE SORT (by amount) ===")
    data = result["accepted"]
    ordered, cmps = merge_sort(data, key=lambda r: r["amount"])
    print([r["amount"] for r in ordered], f"-> {cmps} comparisons")

    print("\n=== 3. SEARCH ===")
    if ordered:
        target = ordered[len(ordered) // 2]["txn_id"]
        by_id, _ = merge_sort(data, key=lambda r: r["txn_id"])
        i1, c1 = linear_search(data, target, key=lambda r: r["txn_id"])
        i2, c2, _ = binary_search(by_id, target, key=lambda r: r["txn_id"])
        print(f"find T{target}: linear = {c1} comparisons, binary = {c2} comparisons")

    print("\n=== 4. HEAP ===")
    heap = MaxHeap()
    for name, rule, amt in [("T1", "Structuring Pattern", 9000), ("T2", "Large Amount", 60000),
                            ("T3", "Large Amount", 90000), ("T4", "Structuring Pattern", 15000)]:
        heap.push(review_priority(rule, amt), name)
    order_out = []
    while len(heap):
        order_out.append(heap.pop()[1])
    print("review order:", order_out)