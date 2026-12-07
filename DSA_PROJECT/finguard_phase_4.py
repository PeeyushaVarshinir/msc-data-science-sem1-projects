"""
FinGuard — Phase 4: Basic Algorithmic Problem Solving for Data Optimization
============================================================================
ALGORITHM CHOSEN: DYNAMIC PROGRAMMING  (0/1 knapsack)

PROBLEM
    An investigator has a limited number of minutes. Each open case is worth
    the amount at stake and takes some minutes to review. Which cases should
    be reviewed so that the most value is covered within the time limit?

WHY DYNAMIC PROGRAMMING
    - It always finds the BEST possible plan.
    - It is fast: about (number of cases x time units) steps, because every
      small sub-problem is solved once and its answer is reused.
    - Trying every combination of cases would take 2^n steps, and a quick
      "best value per minute first" rule can miss the best combination.

Pure logic (no Streamlit). Run it from VS Code:   python finguard_phase_4.py

A "case" is a dict: {"id", "value" (Rs at stake), "minutes" (review time), ...}
"""

TIME_UNIT = 15          # minutes; the table has one column per time unit


def _ceil_div(a, b):
    return -(-a // b)


def knapsack_review_plan(cases, budget, unit=TIME_UNIT):
    """
    table[i][w] = the best total value using only the first i cases with
    w time units available. Every cell is the better of two choices:
        SKIP case i  ->  table[i-1][w]
        TAKE case i  ->  value_i + table[i-1][w - weight_i]   (only if it fits)
    The answer is table[n][cap]. Walking back through the table (traceback)
    shows which cases were taken.  Time and space: O(n x cap).

    Returns {"table", "weights", "unit", "cap", "chosen", "chosen_idx",
             "path", "value", "used"}.
    """
    n = len(cases)
    cap = budget // unit
    weights = [_ceil_div(c["minutes"], unit) for c in cases]

    table = [[0.0] * (cap + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        weight, value = weights[i - 1], cases[i - 1]["value"]
        for w in range(cap + 1):
            best = table[i - 1][w]                                   # skip
            if weight <= w and table[i - 1][w - weight] + value > best:
                best = table[i - 1][w - weight] + value              # take
            table[i][w] = best

    chosen_idx, path, w = [], [], cap
    for i in range(n, 0, -1):                                        # traceback
        path.append((i, w))
        if table[i][w] != table[i - 1][w]:       # value changed -> case i was taken
            chosen_idx.append(i - 1)
            w -= weights[i - 1]
    path.append((0, w))
    chosen_idx.reverse()
    chosen = [cases[i] for i in chosen_idx]

    return {"table": table, "weights": weights, "unit": unit, "cap": cap,
            "chosen": chosen, "chosen_idx": chosen_idx, "path": path,
            "value": table[n][cap], "used": sum(c["minutes"] for c in chosen)}


# ---------------------------------------------------------------
# DEMO — run in VS Code:  python finguard_phase_4.py
# ---------------------------------------------------------------

if __name__ == "__main__":
    cases = [{"id": i, "value": v, "minutes": m} for i, (v, m) in
             enumerate([(60000, 45), (90000, 60), (30000, 15), (45000, 30), (20000, 30), (75000, 45)], start=1)]
    budget = 120
    plan = knapsack_review_plan(cases, budget)
    print(f"Time budget: {budget} minutes, {len(cases)} open cases")
    for c in cases:
        print(f"  case {c['id']}: worth Rs {c['value']:,}, needs {c['minutes']} min")
    print("\nBest plan  :", [c["id"] for c in plan["chosen"]])
    print(f"Time used  : {plan['used']} of {budget} minutes")
    print(f"Value      : Rs {plan['value']:,.0f}")
    print("\nDP table (rows = cases considered, columns = time units of 15 min):")
    for i, row in enumerate(plan["table"]):
        print(f"  {'none' if i == 0 else 'case ' + str(i):7}", " ".join(f"{v / 1000:4.0f}k" for v in row))