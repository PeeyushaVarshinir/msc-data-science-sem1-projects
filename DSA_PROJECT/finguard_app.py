"""
FinGuard - Fraud Detection & Risk Analysis
Streamlit version (converted from a customtkinter desktop app)

Notes on the conversion approach
---------------------------------
customtkinter is an event-loop desktop GUI: widgets stay alive on screen and
`.after()` callbacks update them over time (that's how the linked-list /
stack animations worked).

Streamlit has a different model: the ENTIRE script re-runs top-to-bottom on
every interaction, and there is no persistent widget state unless you put it
in `st.session_state`. So instead of true frame-by-frame animation, this
version uses STEP CONTROLS (Next Step / Play / Reset) backed by
`st.session_state`, which is the idiomatic Streamlit way to reproduce a
"walk through the algorithm" experience.

DO NOT CHANGE finguard.py / finguard_phase_2.py — same rule as the original.

Transaction Graph rendering
----------------------------
The graph is drawn with Graphviz via `st.graphviz_chart`. Graphviz output is
vector (SVG), so it stays sharp at any size, and its `dot` layout engine
arranges nodes top-to-bottom by money flow without overlaps. No extra Python
packages are needed (Streamlit renders it in the browser).

- Accounts are grouped into connected clusters (ignoring edge direction).
- A selector lets you view all clusters, or focus on a single cluster so the
  labels stay large and readable.
- Hover over a node or edge to see its risk level / transaction details.
"""

import os
import time

import streamlit as st

from finguard import (
    load_transactions_from_csv,
    TransactionLinkedList,
    check_large_amount_rule,
    detect_structuring,
    ReviewQueue,
    FlaggedItem,
    infix_to_postfix,
    evaluate_postfix,
    simulate_new_transaction,
)

from finguard_phase_2 import (
    TransactionGraph,
    build_risk_decision_tree,
    classify_risk,
    traverse_tree_preorder,
    traverse_tree_inorder,
    traverse_tree_postorder,
    AccountBST,
    build_account_profiles,
)

import datetime as _dt
import math

import altair as alt
import pandas as pd

from finguard_phase_4 import knapsack_review_plan
from finguard_phase_3 import (
    read_raw_csv,
    clean_transactions,
    normalize_date,
    merge_sort,
    merge_sort_frames,
    linear_search,
    binary_search,
    first_index_greater,
    account_volume,
    daily_activity,
    worst_risk,
    RISK_RANK,
    MaxHeap,
    review_priority,
)

# ===================================================================
# PAGE CONFIG
# ===================================================================

st.set_page_config(
    page_title="FinGuard - Fraud Detection & Risk Analysis",
    page_icon="🛡",
    layout="wide",
)

RULE_THRESHOLD = 50000


# ===================================================================
# BASE DATA (cached ONCE — just the raw CSV read + the single shared
# TransactionLinkedList instance that lives for the whole app process)
# ===================================================================

@st.cache_resource
def load_base():
    csv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "transactions.csv")
    raw_transactions = load_transactions_from_csv(csv_path)  # fixed, never mutated after this

    txn_list = TransactionLinkedList()
    for txn in raw_transactions:
        txn_list.append(txn)

    return raw_transactions, txn_list


BASE_TRANSACTIONS, BASE_TXN_LIST = load_base()

# The original, fixed set — used ONLY by the Linked List page's guided
# "watch it get built" animation, which must stay bounded to these (not
# grow as the live simulator adds more).
ORIGINAL_TXNS = BASE_TRANSACTIONS


# ===================================================================
# LIVE ANALYSIS — recomputed from BASE_TXN_LIST on EVERY script run
# (NOT cached), so every page always reflects the current state of the
# list, including anything the Live Transaction Simulator has added or
# removed. The dataset is tiny, so recomputing every run is cheap.
# ===================================================================

def compute_snapshot(txn_list):
    all_txns = txn_list.traverse_iterative()  # the CURRENT, live full list

    # ---- Large Amount rule ----
    large_amount_transactions = [t for t in all_txns if check_large_amount_rule(t)]

    # ---- Structuring pattern ----
    structuring_accounts = detect_structuring(all_txns)
    structuring_transactions = [t for t in all_txns if t.to_acc in structuring_accounts]

    # ---- Flagged items (for Dashboard's "recent activity" display only —
    # the actual interactive Review Queue lives in st.session_state and is
    # seeded once, then topped up live by the simulator; see below) ----
    seed_queue = ReviewQueue()
    for txn in all_txns:
        if check_large_amount_rule(txn):
            seed_queue.enqueue(FlaggedItem(txn, "Large Amount"))
        if txn.to_acc in structuring_accounts:
            seed_queue.enqueue(FlaggedItem(txn, "Structuring Pattern"))
    flagged_items = seed_queue.show_all()

    # ---- Phase 2: Graph ----
    graph = TransactionGraph()
    graph.build_from_transactions(all_txns)

    # ---- Phase 2: account profiles + circular transfers (DFS) ----
    profiles, cycles = build_account_profiles(all_txns, graph)

    # ---- Phase 2: decision tree (structure is fixed, cheap to rebuild) ----
    tree = build_risk_decision_tree()

    # ---- Phase 2: BST ----
    bst = AccountBST()
    for account, flags in profiles.items():
        risk = classify_risk(tree, flags)
        bst.insert(account, {"risk": risk, "reasons": sorted(flags["reasons"])})

    tree_traversal = traverse_tree_preorder(tree)

    rule_tokens = ["Amount", ">", str(RULE_THRESHOLD)]
    rule_postfix = infix_to_postfix(rule_tokens)

    return {
        "all_txns": all_txns,
        "large_amount_transactions": large_amount_transactions,
        "structuring_accounts": structuring_accounts,
        "structuring_transactions": structuring_transactions,
        "flagged_items": flagged_items,
        "graph": graph,
        "profiles": profiles,
        "cycles": cycles,
        "tree": tree,
        "bst": bst,
        "tree_traversal": tree_traversal,
        "rule_postfix": rule_postfix,
    }


DATA = compute_snapshot(BASE_TXN_LIST)
ALL_TXNS = DATA["all_txns"]  # the CURRENT live list — grows/shrinks with the simulator


# ===================================================================
# SESSION STATE INITIALISATION
# ===================================================================

def init_state():
    defaults = {
        "page": "Dashboard",
        # linked list animation
        "ll_index": 0,
        "ll_playing": False,
        # rule engine
        "rule_step": 0,
        "rule_stack": [],
        "rule_log": [],
        "rule_txn_id": next((t.txn_id for t in ALL_TXNS if t.txn_id == 28), ALL_TXNS[0].txn_id),
        "rule_playing": False,
        # review queue — a REAL mutable queue that lives for this browser session
        "review_queue": None,
        "queue_log": [],
        "queue_undo_stack": [],
        # account lookup (BST) — persisted so switching pages doesn't lose it
        "bst_target": None,
        # live transaction simulator (Phase 1 — insert/delete demo)
        "live_txn_list": None,
        "next_sim_txn_id": None,
        "sim_stats": {"total": 0, "success": 0, "failed": 0},
        "last_sim_result": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val

    if st.session_state.review_queue is None:
        # Seed from the ORIGINAL fixed set (this only runs once, on first
        # load of a session — before any live simulation has happened, so
        # ORIGINAL_TXNS and the live list are identical at this point anyway).
        q = ReviewQueue()
        structuring_accounts_now = detect_structuring(ORIGINAL_TXNS)
        for txn in ORIGINAL_TXNS:
            if check_large_amount_rule(txn):
                q.enqueue(FlaggedItem(txn, "Large Amount"))
            if txn.to_acc in structuring_accounts_now:
                q.enqueue(FlaggedItem(txn, "Structuring Pattern"))
        st.session_state.review_queue = q

    # Reuse the SAME shared TransactionLinkedList instance (BASE_TXN_LIST)
    # that the rest of the app's live analysis is built from — not a
    # separate list — so the linked list stays consistent app-wide.
    if st.session_state.live_txn_list is None:
        st.session_state.live_txn_list = BASE_TXN_LIST

    if st.session_state.next_sim_txn_id is None:
        st.session_state.next_sim_txn_id = max(t.txn_id for t in ORIGINAL_TXNS) + 1


init_state()


# ===================================================================
# SIDEBAR / NAVIGATION
# ===================================================================

with st.sidebar:
    st.markdown("## 🛡 FinGuard")
    st.caption("Fraud Detection System")

    st.button("🏠 Dashboard", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Dashboard"))

    st.markdown("**PHASE 1 — CORE DATA**")
    st.button("🔗 Transactions", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Transactions"))
    st.button("📚 Rule Engine", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Rule Engine"))
    st.button("🚨 Fraud Detection", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Fraud Detection"))
    st.button("📥 Review Queue", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Review Queue"))

    st.markdown("**PHASE 2 — STRUCTURED DATA**")
    st.button("🕸 Transaction Graph", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Transaction Graph"))
    st.button("🔄 DFS Analysis", use_container_width=True,
              on_click=lambda: st.session_state.update(page="DFS Analysis"))
    st.button("🌳 Risk Classification", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Risk Classification"))
    st.button("🔎 Account Lookup", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Account Lookup"))

    st.markdown("**PHASE 3 — DATA PROCESSING**")
    st.button("🧹 Data Cleaning", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Data Cleaning"))
    st.button("📊 Analytics Dashboard", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Analytics Dashboard"))
    st.button("🔍 Search & Sort", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Search & Sort"))
    st.button("⚡ Priority Review", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Priority Review"))

    st.markdown("**PHASE 4 — DECISION SUPPORT**")
    st.button("🎯 Decision Support", use_container_width=True,
              on_click=lambda: st.session_state.update(page="Decision Support"))

    st.markdown("---")
    st.caption("DSA Project • Phase 1, 2, 3 & 4")

page = st.session_state.page


# ===================================================================
# SHARED HELPERS
# ===================================================================

def stat_card(col, number, label):
    with col:
        st.metric(label, number)


# ===================================================================
# PAGE: DASHBOARD
# ===================================================================

def page_dashboard():
    st.title("Security Overview")
    st.caption("Monitor transactions and identify suspicious financial activity.")

    c1, c2, c3, c4 = st.columns(4)
    stat_card(c1, len(ALL_TXNS), "Total Transactions")
    stat_card(c2, len(DATA["flagged_items"]), "Flagged Activities")
    stat_card(c3, len(DATA["large_amount_transactions"]), "Large Amount")
    stat_card(c4, len(DATA["structuring_transactions"]), "Structuring Pattern")

    st.markdown("### 🚨 Recent Suspicious Activities")
    with st.container(border=True):
        for item in DATA["flagged_items"]:
            txn = item.transaction
            a, b, c = st.columns([1, 2, 1])
            a.markdown(f"**T{txn.txn_id}**")
            b.write(item.rule_triggered)
            c.markdown(f"₹{txn.amount:,.2f}")


# ===================================================================
# PAGE: TRANSACTIONS (Linked List)
# ===================================================================

def page_transactions():
    st.title("Transaction Linked List")
    st.caption("Visualizing how transactions are connected through nodes.")

    # NOTE: this page's guided "watch it get built" animation deliberately
    # uses ORIGINAL_TXNS (the fixed original set), NOT the live ALL_TXNS —
    # otherwise its bound would keep growing as the simulator adds more,
    # breaking the "0 / 33 -> Completed" animation semantics.
    total = len(ORIGINAL_TXNS)
    idx = st.session_state.ll_index
    completed = idx >= total

    # The REAL, current state of the linked list — reflects every live
    # insert/delete from the simulator below, not just the frozen original 33.
    live_txns = st.session_state.live_txn_list.traverse_iterative()
    shown_original = min(idx, total)
    extra_txns = live_txns[total:]  # anything simulated & still present, beyond the original set

    # A failed simulation was inserted then immediately deleted by
    # simulate_new_transaction() itself — it's already gone from live_txns
    # by the time we get here. We show it as a "ghost" node (struck through,
    # tagged REMOVED) purely so it's visible in the list it briefly occupied,
    # and it clears automatically the next time a new transaction is simulated.
    last_result = st.session_state.last_sim_result
    ghost = last_result["transaction"] if (last_result and not last_result["success"]) else None
    ghost_reason = last_result["reason"] if ghost else None

    st.metric("TOTAL NODES IN LIST (live)", len(live_txns))
    st.caption(
        f"{total} original + {len(extra_txns)} added live via the simulator below = {len(live_txns)} total. "
        f"The animation progress below (\"Original Revealed\") only tracks the walkthrough of the "
        f"original {total} — it's a teaching aid, not the real count."
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("ORIGINAL REVEALED", f"{shown_original} / {total}")
    c4.metric("LIVE ADDITIONS", len(extra_txns))
    if completed:
        c2.metric("CURRENT NODE", "NULL")
        c3.metric("STATUS", "Completed")
    elif idx > 0:
        c2.metric("CURRENT NODE", f"T{ORIGINAL_TXNS[idx - 1].txn_id}")
        c3.metric("STATUS", "Paused" if not st.session_state.ll_playing else "Playing")
    else:
        c2.metric("CURRENT NODE", "Waiting...")
        c3.metric("STATUS", "Ready")

    st.markdown("### 🔗 Linked List Structure")
    st.markdown("**HEAD** ↓")

    def render_node(txn, live=False):
        # Plain Phase 1 view — node identity, direction, amount only.
        # No fraud-detection badges here on purpose; flagging is shown on
        # the Fraud Detection / Dashboard / Risk Classification pages.
        a, b, c, d = st.columns([1, 2, 2, 1])
        a.markdown(f"{'🆕 ' if live else ''}**T{txn.txn_id}**")
        b.write(f"{txn.from_acc} → {txn.to_acc}")
        c.write(f"{txn.date} | {txn.txn_type}")
        d.markdown(f"**₹{txn.amount:,.2f}**")

    def render_arrow():
        st.markdown("<div style='text-align:center'>↓</div>", unsafe_allow_html=True)

    combined_nodes = ORIGINAL_TXNS[:shown_original] + extra_txns

    with st.container(border=True, height=420):
        for i, txn in enumerate(combined_nodes):
            is_live = i >= shown_original
            render_node(txn, live=is_live)
            if i < len(combined_nodes) - 1 or ghost is not None or completed:
                render_arrow()

        if ghost is not None:
            st.markdown(
                f"<div style='border:1px dashed #ef4444;border-radius:10px;padding:8px 14px;"
                f"opacity:0.6;text-decoration:line-through;font-family:monospace;'>"
                f"T{ghost.txn_id} &nbsp; {ghost.from_acc} → {ghost.to_acc} &nbsp; "
                f"₹{ghost.amount:,.2f}</div>",
                unsafe_allow_html=True,
            )
            st.caption(f"❌ Removed — {ghost_reason}")
            if completed:
                render_arrow()

        if completed:
            st.markdown("<div style='text-align:center'><b>NULL</b></div>", unsafe_allow_html=True)

    if completed:
        st.info("All original transactions successfully traversed → NULL")
    elif idx > 0:
        last = ORIGINAL_TXNS[idx - 1]
        st.info(f"Current Node: T{last.txn_id} | Amount: ₹{last.amount:,.2f} | Type: {last.txn_type}")
    else:
        st.info("Press START to begin the linked list animation.")

    ctrl = st.columns([1, 1, 1, 2])
    if ctrl[0].button("▶ Start / Play", use_container_width=True):
        st.session_state.ll_playing = True
    if ctrl[1].button("⏸ Pause", use_container_width=True):
        st.session_state.ll_playing = False
    if ctrl[2].button("↻ Reset", use_container_width=True):
        st.session_state.ll_index = 0
        st.session_state.ll_playing = False
        st.rerun()
    speed = ctrl[3].select_slider("Speed", options=["Slow", "Normal", "Fast"], value="Normal", label_visibility="collapsed")

    delay = {"Slow": 1.0, "Normal": 0.5, "Fast": 0.2}[speed]

    if st.session_state.ll_playing and not completed:
        time.sleep(delay)
        st.session_state.ll_index += 1
        if st.session_state.ll_index >= total:
            st.session_state.ll_playing = False
        st.rerun()

    st.caption("Tip: use **Start / Play** to auto-advance, or set speed and step through manually by pausing.")


    # ---------------------------------------------------------------
    # LIVE TRANSACTION SIMULATOR
    # Demonstrates insert AND delete on the same linked list, via a
    # realistic "incoming payment attempt" story. Uses simulate_new_transaction()
    # from finguard.py as-is — no backend logic duplicated here.
    # ---------------------------------------------------------------

    st.markdown("---")
    st.markdown("### 🔴 Live Transaction Simulator")
    st.caption(
        "Simulates an incoming UPI-style payment attempt. Most succeed and join the "
        "transaction log immediately, getting checked for fraud right away — just like "
        "every other transaction. Some fail due to a network issue; since a failed payment "
        "never actually moved money, it's briefly inserted then automatically deleted, the "
        "same way a payment app shows 'payment failed' and the attempt disappears. This "
        "demonstrates both insert and delete on the linked list in one realistic flow."
    )

    if st.button("➕ New Transaction", use_container_width=True):
        result = simulate_new_transaction(
            st.session_state.live_txn_list,
            st.session_state.next_sim_txn_id,
        )
        st.session_state.next_sim_txn_id += 1
        st.session_state.sim_stats["total"] += 1
        if result["success"]:
            st.session_state.sim_stats["success"] += 1
            if result["flagged"]:
                # Also put it in front of the investigator — Review Queue
                # should reflect live activity too, not just the original 33.
                st.session_state.review_queue.enqueue(
                    FlaggedItem(result["transaction"], result["reason"])
                )
        else:
            st.session_state.sim_stats["failed"] += 1
        st.session_state.last_sim_result = result
        # Force an immediate rerun so the node list (rendered earlier in this
        # same function, on every pass) picks up the mutation right away —
        # otherwise it only shows up on the NEXT click, one step behind.
        st.rerun()

    result = st.session_state.last_sim_result
    if result is not None:
        txn = result["transaction"]
        current_length = len(st.session_state.live_txn_list.traverse_iterative())

        if not result["success"]:
            # STATE 1 — failed attempt: inserted then immediately deleted
            with st.container(border=True):
                st.markdown(
                    f"⚠️ Payment attempt: {txn.from_acc} → {txn.to_acc} | ₹{txn.amount:,.2f}"
                )
                st.error(f"❌ FAILED — {result['reason']}")
                st.caption("Node inserted, then immediately deleted. Linked list length unchanged.")

        else:
            # STATE 2 — succeeded. This page only shows insert/delete
            # mechanics (Phase 1) — whether it got flagged is a
            # fraud-detection concern, shown on the Fraud Detection,
            # Dashboard, and Risk Classification pages instead, not here.
            with st.container(border=True):
                st.success(
                    f"✅ New transaction added: {txn.from_acc} → {txn.to_acc} | ₹{txn.amount:,.2f}"
                )
                st.caption(f"Inserted permanently. Linked list length: {current_length}")

    stats = st.session_state.sim_stats
    s1, s2, s3 = st.columns(3)
    s1.metric("Total Simulated", stats["total"])
    s2.metric("Succeeded", stats["success"])
    s3.metric("Failed", stats["failed"])


# ===================================================================
# PAGE: RULE ENGINE (Infix -> Postfix -> Stack)
# ===================================================================

RULE_STEP_MESSAGES = [
    "Step 1: Read the infix expression.",
    "Step 2: Infix expression converted to postfix.",
    "Step 3: PUSH 'Amount' onto the Stack.",
    "Step 4: PUSH '50000' onto the Stack.",
    "Step 5: PUSH the comparison operator '>'.",
    "Step 6: POP '>' — comparison operation begins.",
    "Step 7: POP '50000' as the right operand.",
    "Step 8: POP 'Amount' as the left operand.",
    "Step 9: Evaluate the expression.",
]


def get_selected_rule_txn():
    for t in ALL_TXNS:
        if t.txn_id == st.session_state.rule_txn_id:
            return t
    return ALL_TXNS[0]


def reset_rule_engine():
    st.session_state.rule_step = 0
    st.session_state.rule_stack = []
    st.session_state.rule_playing = False
    txn = get_selected_rule_txn()
    st.session_state.rule_log = [
        "RULE ENGINE INITIALIZED",
        "────────────────────────────",
        "Rule: Amount > 50000",
        f"Transaction: T{txn.txn_id}",
        f"Amount: ₹{txn.amount:,.2f}",
        "────────────────────────────",
    ]


def advance_rule_step():
    step = st.session_state.rule_step
    txn = get_selected_rule_txn()
    log = st.session_state.rule_log
    stack = st.session_state.rule_stack

    if step == 0:
        log += ["", "STEP 1", "Infix expression:", "Amount > 50000"]
    elif step == 1:
        log += ["", "STEP 2", "Converting Infix → Postfix...", "Amount 50000 >"]
    elif step == 2:
        stack.append("Amount")
        log += ["", "STEP 3", "PUSH → Amount"]
    elif step == 3:
        stack.append("50000")
        log += ["", "STEP 4", "PUSH → 50000"]
    elif step == 4:
        stack.append(">")
        log += ["", "STEP 5", "PUSH → >"]
    elif step == 5:
        if stack:
            stack.pop()
        log += ["", "STEP 6", "POP → >", "Operator requires two operands."]
    elif step == 6:
        if stack:
            stack.pop()
        log += ["", "STEP 7", "POP → 50000"]
    elif step == 7:
        if stack:
            stack.pop()
        log += ["", "STEP 8", "POP → Amount"]
    elif step == 8:
        result = evaluate_postfix(DATA["rule_postfix"], txn)
        log += [
            "",
            "STEP 9",
            f"Evaluation: ₹{txn.amount:,.2f} > ₹{RULE_THRESHOLD:,.2f}",
            f"Result → {result}",
        ]
        st.session_state.rule_result = result

    st.session_state.rule_step += 1
    st.session_state.rule_log = log
    st.session_state.rule_stack = stack


def page_rule_engine():
    st.title("Rule Engine — Stack Evaluation")
    st.caption("Evaluate the Large Amount rule using Infix → Postfix → Stack.")

    txn_options = {f"T{t.txn_id}  |  ₹{t.amount:,.2f}": t.txn_id for t in ALL_TXNS}
    labels = list(txn_options.keys())
    current_label = next(l for l, tid in txn_options.items() if tid == st.session_state.rule_txn_id)

    sel_col, info_col = st.columns([1, 2])
    chosen = sel_col.selectbox("Test Transaction", labels, index=labels.index(current_label))
    chosen_id = txn_options[chosen]
    if chosen_id != st.session_state.rule_txn_id:
        st.session_state.rule_txn_id = chosen_id
        reset_rule_engine()
        st.rerun()

    txn = get_selected_rule_txn()
    expected = "FLAG" if check_large_amount_rule(txn, RULE_THRESHOLD) else "PASS"
    info_col.info(f"T{txn.txn_id} | Amount: ₹{txn.amount:,.2f} | Expected: {expected}")

    p1, p2, p3 = st.columns(3)
    p1.metric("① INFIX", "Amount > 50000")
    p2.metric("② POSTFIX", "Amount 50000 >")
    if st.session_state.rule_step >= 9:
        p3.metric("③ RESULT", "TRUE" if st.session_state.get("rule_result") else "FALSE")
    else:
        p3.metric("③ RESULT", "WAITING")

    st.markdown("### 📚 Stack Operations")
    st.caption("The Stack follows LIFO — Last In, First Out")

    left, right = st.columns(2)
    with left:
        st.markdown("**STACK** (top → bottom)")
        with st.container(border=True, height=260):
            if st.session_state.rule_stack:
                for value in reversed(st.session_state.rule_stack):
                    st.markdown(
                        f"<div style='text-align:center;padding:8px;border:1px solid #ddd;"
                        f"border-radius:8px;margin-bottom:6px;font-family:monospace;"
                        f"font-weight:bold;'>{value}</div>",
                        unsafe_allow_html=True,
                    )
            else:
                st.caption("Stack is empty.")
    with right:
        st.markdown("**⚙ Operation Log**")
        st.code("\n".join(st.session_state.rule_log), language=None)

    if st.session_state.rule_step == 0:
        step_msg = "Press START to begin Stack evaluation."
    elif st.session_state.rule_step >= 9:
        step_msg = (
            "🚨 LARGE AMOUNT RULE TRIGGERED"
            if st.session_state.get("rule_result")
            else "✓ Transaction passed the Large Amount rule"
        )
    else:
        step_msg = RULE_STEP_MESSAGES[st.session_state.rule_step - 1]
    st.markdown(f"**{step_msg}**")

    ctrl = st.columns([1, 1, 1, 2])
    if ctrl[0].button("▶ Start / Play", use_container_width=True, key="rule_play"):
        st.session_state.rule_playing = True
    if ctrl[1].button("⏸ Pause", use_container_width=True, key="rule_pause"):
        st.session_state.rule_playing = False
    if ctrl[2].button("↻ Reset", use_container_width=True, key="rule_reset"):
        reset_rule_engine()
        st.rerun()
    speed = ctrl[3].select_slider("Speed", options=["Slow", "Normal", "Fast"], value="Normal",
                                   label_visibility="collapsed", key="rule_speed")

    delay = {"Slow": 1.2, "Normal": 0.7, "Fast": 0.3}[speed]

    if not st.session_state.rule_log:
        reset_rule_engine()

    if st.session_state.rule_playing and st.session_state.rule_step < 9:
        time.sleep(delay)
        advance_rule_step()
        if st.session_state.rule_step >= 9:
            st.session_state.rule_playing = False
        st.rerun()


# ===================================================================
# PAGE: FRAUD DETECTION
# ===================================================================

def page_fraud_detection():
    st.title("Fraud Detection")
    st.caption("Actual Phase 1 detection results from the transaction dataset.")

    c1, c2, c3 = st.columns(3)
    stat_card(c1, len(ALL_TXNS), "Transactions Scanned")
    stat_card(c2, len(DATA["large_amount_transactions"]), "Large Amount Flags")
    stat_card(c3, len(DATA["structuring_accounts"]), "Structuring Accounts")

    st.markdown("### 🔍 How Phase 1 Detection Works")
    st.caption("The dataset is processed using the actual Phase 1 fraud-detection functions.")
    steps = st.columns(4)
    for col, (num, text) in zip(steps, [("①", "Transactions"), ("②", "Apply Rules"),
                                         ("③", "Check Patterns"), ("④", "Flag Activity")]):
        with col:
            st.markdown(f"<div style='text-align:center;border:1px solid #ddd;border-radius:10px;"
                        f"padding:10px;'><b>{num}</b><br>{text}</div>", unsafe_allow_html=True)

    left, right = st.columns(2)

    with left:
        st.markdown("#### 💰 Large Amount Detection")
        st.code("Rule: Amount > ₹50,000", language=None)
        if DATA["large_amount_transactions"]:
            for txn in DATA["large_amount_transactions"]:
                with st.container(border=True):
                    a, b = st.columns(2)
                    a.markdown(f"**T{txn.txn_id}**")
                    b.markdown(f"**₹{txn.amount:,.2f}**")
                    st.caption(f"{txn.from_acc}  →  {txn.to_acc}")
            example = DATA["large_amount_transactions"][0]
            st.code(f"₹{example.amount:,.2f}  >  ₹50,000", language=None)
            st.error("🚨 LARGE AMOUNT FLAGGED")
            st.caption(
                "The transaction is flagged because its amount exceeds the ₹50,000 threshold. "
                "Both the sender and the receiver get marked as suspicious accounts for this reason "
                "(see Risk Classification)."
            )
        else:
            st.success("✓ No transaction exceeded ₹50,000.")

    with right:
        st.markdown("#### 🔄 Structuring Detection")
        st.code("Rule: Multiple senders → same account", language=None)
        if DATA["structuring_accounts"]:
            for account in DATA["structuring_accounts"]:
                matching = [t for t in ALL_TXNS if t.to_acc == account]
                total_amount = sum(t.amount for t in matching)
                sender_count = len(set(t.from_acc for t in matching))

                with st.container(border=True):
                    st.markdown(f"**Receiving Account**  \n`{account}`")
                    for txn in matching:
                        st.caption(f"T{txn.txn_id}   {txn.from_acc}  →  {account}")
                    a, b = st.columns(2)
                    a.markdown(f"**{sender_count} different senders**")
                    b.markdown(f"**Total: ₹{total_amount:,.2f}**")
                    st.caption("Multiple senders + total activity meets the ₹50,000 threshold")
                    st.error("🚨 STRUCTURING DETECTED")
                    st.caption("The algorithm identifies multiple different senders transferring "
                               "money to the same account.")
        else:
            st.success("✓ No structuring pattern detected.")


# ===================================================================
# PAGE: REVIEW QUEUE
# ===================================================================

def page_review_queue():
    st.title("Investigator Review Queue")
    st.caption("Pending fraud cases are reviewed in FIFO order.")

    queue: ReviewQueue = st.session_state.review_queue
    items = queue.show_all()

    c1, c2, c3 = st.columns(3)
    stat_card(c1, len(items), "Pending Reviews")
    stat_card(c2, sum(1 for i in items if i.rule_triggered == "Large Amount"), "Large Amount Cases")
    stat_card(c3, sum(1 for i in items if i.rule_triggered == "Structuring Pattern"), "Structuring Cases")

    st.markdown("### 📥 FIFO Review Process")
    st.caption("Newly flagged cases enter at the REAR. The investigator reviews the case at the FRONT first.")

    left, right = st.columns([3, 2])

    with left:
        st.markdown("#### Queue Structure  \n*FRONT → ... → REAR*")
        with st.container(border=True, height=380):
            if not items:
                st.success("✓ No pending investigations — the review queue is empty.")
            else:
                for i, item in enumerate(items):
                    txn = item.transaction
                    a, b, c, d = st.columns([1, 1, 2, 1])
                    a.markdown(f"**{i + 1}**")
                    b.markdown(f"**T{txn.txn_id}**")
                    c.write(item.rule_triggered)
                    d.markdown(f"**₹{txn.amount:,.2f}**")

    with right:
        st.markdown("#### 🔍 Current Case")
        with st.container(border=True):
            if items:
                item = items[0]
                txn = item.transaction
                st.markdown(f"### T{txn.txn_id}")
                st.markdown(f"**{item.rule_triggered}**")
                st.code(
                    f"Amount: ₹{txn.amount:,.2f}\nFrom: {txn.from_acc}\nTo: {txn.to_acc}\nDate: {txn.date}",
                    language=None,
                )
            else:
                st.caption("No case waiting for review.")

        st.markdown("#### ⚙ Queue Operations")
        b1, b2 = st.columns(2)
        if b1.button("👁 Peek Front", use_container_width=True, disabled=not items):
            if items:
                item = items[0]
                txn = item.transaction
                st.session_state.queue_log.append(
                    f"PEEK → T{txn.txn_id} | Reason → {item.rule_triggered} | Amount → ₹{txn.amount:,.2f}"
                )
            else:
                st.session_state.queue_log.append("PEEK → Queue is empty. Nothing to peek.")
            st.rerun()

        if b2.button("✓ Dequeue / Review", use_container_width=True, disabled=not items):
            if not items:
                # Guard: finguard.py's ReviewQueue.dequeue() does items.pop(0) with
                # no empty-check, so it raises IndexError if called on an empty
                # queue. We check first, here, instead of touching finguard.py.
                st.session_state.queue_log.append("DEQUEUE → Queue is empty. Nothing to review.")
            else:
                item = queue.dequeue()
                txn = item.transaction
                remaining = len(queue.show_all())
                st.session_state.queue_log.append(
                    f"DEQUEUE → T{txn.txn_id} | Reviewed → {item.rule_triggered} | "
                    f"Amount → ₹{txn.amount:,.2f}"
                )
                st.session_state.queue_log.append(f"Remaining → {remaining} cases")
                # Remember it so the investigator can undo an accidental dequeue.
                st.session_state.queue_undo_stack.append(item)
            st.rerun()

        undo_available = bool(st.session_state.queue_undo_stack)
        if st.button("↩ Undo Last Dequeue", use_container_width=True, disabled=not undo_available):
            item = st.session_state.queue_undo_stack.pop()
            txn = item.transaction
            # Put it back at the FRONT of the queue (it was the most recently
            # reviewed case) — this reaches into ReviewQueue's own `items` list
            # rather than adding a method to finguard.py.
            queue.items.insert(0, item)
            st.session_state.queue_log.append(
                f"UNDO → T{txn.txn_id} restored to front of queue | Reason → {item.rule_triggered}"
            )
            st.rerun()

        st.markdown("**Operation Log**")
        log_text = "\n".join(
            ["REVIEW QUEUE INITIALIZED", "────────────────────────",
             f"Pending cases: {len(items)}", "FIFO processing ready.", ""]
            + st.session_state.queue_log
        )
        st.code(log_text, language=None)


# ===================================================================
# PAGE: TRANSACTION GRAPH
# ===================================================================

def get_risk_color(risk):
    return {
        "Critical": "#ef4444",   # red
        "High": "#f97316",       # orange
        "Medium": "#eab308",     # yellow
        "Low": "#22c55e",        # green
    }.get(risk, "#94a3b8")       # gray fallback


def graphviz_size_attr(node_count, min_w=6.0, min_h=4.0, per_node_w=0.85, per_node_h=0.42, max_w=18.0, max_h=13.0):
    """A `size="W,H"` Graphviz attribute that SCALES WITH node count,
    instead of one fixed box for every diagram. Graphviz's `size=` only
    ever shrinks a drawing to fit inside that box — it never enlarges a
    small one — so a fixed small cap looks fine for a 2-node graph but
    crushes a 20-node graph's font down to unreadable. Scaling the cap by
    node_count keeps small clusters compact and large ones legible,
    while max_w/max_h still stop a very large cluster from running away
    to an unusably huge size."""
    width = min(max(node_count * per_node_w, min_w), max_w)
    height = min(max(node_count * per_node_h, min_h), max_h)
    return f'  size="{width:.1f},{height:.1f}"; ratio=compress;'


def get_graph_components(graph):
    """Group accounts into connected clusters (edge direction ignored).
    Biggest cluster first, then alphabetical, so the order is stable
    across reruns."""
    undirected = {}
    for account, neighbors in graph.adjacency.items():
        undirected.setdefault(account, set())
        for neighbor, _amount, _txn in neighbors:
            undirected[account].add(neighbor)
            undirected.setdefault(neighbor, set()).add(account)

    seen, components = set(), []
    for start in sorted(undirected):
        if start in seen:
            continue
        comp, stack = set(), [start]
        while stack:
            node = stack.pop()
            if node in comp:
                continue
            comp.add(node)
            stack.extend(undirected[node] - comp)
        seen |= comp
        components.append(comp)

    components.sort(key=lambda c: (-len(c), min(c)))
    return components


def build_graph_dot(graph, profiles, tree, nodes):
    """Build a Graphviz DOT string for the given set of accounts.
    Node color = risk level from the decision tree. Hovering a node or
    edge shows a tooltip with its details."""
    lines = [
        "digraph G {",
        '  rankdir=TB; bgcolor="transparent"; nodesep=0.45; ranksep=0.8; pad=0.3;',
        '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=12,'
        '        fontcolor="#0e1117", color="#0e1117", margin="0.12,0.06"];',
        '  edge [color="#9ca3af", arrowsize=0.8, penwidth=1.3];',
    ]

    for account in sorted(nodes):
        flags = profiles.get(account, {"suspicious": False, "high_amount": False, "reasons": set()})
        risk = classify_risk(tree, flags)
        lines.append(
            f'  "{account}" [fillcolor="{get_risk_color(risk)}", tooltip="{account} | {risk} risk"];'
        )

    for account, neighbors in graph.adjacency.items():
        if account not in nodes:
            continue
        for neighbor, amount, txn in neighbors:
            lines.append(
                f'  "{account}" -> "{neighbor}" [tooltip="T{txn.txn_id} | ₹{amount:,.0f}"];'
            )

    lines.append("}")
    return "\n".join(lines)


# ===================================================================
# BINARY TREE OF REAL ACCOUNTS — the real transaction graph has cycles
# and accounts with 0, 1, or many outgoing transactions, so Pre/In/Post
# order (which strictly require two children per node) can't run on it
# directly. Fix: build a DFS spanning forest over the real accounts
# (same DFS idea as find_circular_transfers), then binarize it with the
# standard "first-child / next-sibling" technique, so every node ends up
# with at most two children — a genuine binary tree, built entirely out
# of real accounts, that Pre/In/Post-order can legitimately walk.
# ===================================================================

class AccountBinNode:
    """One real account, placed in the derived binary structure.
    left  = this account's FIRST outgoing transaction (go deeper)
    right = the NEXT account at this same level (another child of the
            same parent), or — for a top-level account — the next
            cluster's starting account."""
    def __init__(self, account):
        self.account = account
        self.left = None
        self.right = None


def build_account_binary_tree(graph, component_nodes):
    """Returns the single root AccountBinNode for this cluster (possibly
    several disconnected DFS trees inside it, chained together as
    top-level siblings via .right, exactly like a forest)."""
    children = {acc: [] for acc in component_nodes}
    visited = set()
    roots = []

    def dfs(current):
        for neighbor, amount, txn in graph.get_neighbors(current):
            if neighbor in component_nodes and neighbor not in visited:
                visited.add(neighbor)
                children[current].append(neighbor)
                dfs(neighbor)

    for acc in sorted(component_nodes):
        if acc not in visited:
            visited.add(acc)
            roots.append(acc)
            dfs(acc)

    bin_nodes = {acc: AccountBinNode(acc) for acc in component_nodes}

    def link(acc):
        kids = children[acc]
        if kids:
            bin_nodes[acc].left = bin_nodes[kids[0]]
            for i in range(len(kids) - 1):
                bin_nodes[kids[i]].right = bin_nodes[kids[i + 1]]
        for k in kids:
            link(k)

    for r in roots:
        link(r)
    for i in range(len(roots) - 1):
        bin_nodes[roots[i]].right = bin_nodes[roots[i + 1]]

    return bin_nodes[roots[0]] if roots else None


def bin_visit_order(node, mode):
    """Same Pre/In/Post-order recursion as the abstract decision tree,
    just applied to AccountBinNode's left/right instead of no/yes."""
    if node is None:
        return []
    left_part = bin_visit_order(node.left, mode)
    right_part = bin_visit_order(node.right, mode)
    if mode == "Pre-order":
        return [node] + left_part + right_part
    if mode == "In-order":
        return left_part + [node] + right_part
    return left_part + right_part + [node]  # Post-order


def build_account_binary_dot(root, order, idx, completed, profiles, tree):
    """Draws the derived binary tree itself — boxes are real account IDs,
    not questions — colored grey (not yet) / gold (visiting now) / its
    real risk color (classified).

    IMPORTANT: always draws starting from `root` (the tree's actual top),
    never from order[0]. order[0] is only the ROOT for Pre-order — for
    In-order and Post-order, order[0] is a node buried deep in the tree,
    so starting the drawing there would only render a small fragment.
    `order` is used purely to look up each node's coloring step."""
    position = {id(n): i for i, n in enumerate(order)}
    NOT_YET = "#374151"
    CURRENT = "#facc15"

    def state(node):
        if completed:
            return "visited"
        pos = position[id(node)]
        if pos < idx - 1:
            return "visited"
        if pos == idx - 1:
            return "current"
        return "pending"

    lines = [
        "digraph T {",
        '  rankdir=TB; bgcolor="transparent"; ordering=out; nodesep=0.5; ranksep=0.6; pad=0.2;',
        graphviz_size_attr(len(order)),
        '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=12,'
        '        margin="0.14,0.08"];',
        '  edge [color="#9ca3af", fontname="Helvetica", fontsize=11, fontcolor="#e5e7eb", penwidth=1.3];',
    ]

    def walk(node):
        if node is None:
            return
        nid = f"n{position[id(node)]}"
        st_ = state(node)
        if st_ == "pending":
            fill, border, pw = NOT_YET, "#0e1117", 1
        else:
            flags = profiles.get(node.account, {"suspicious": False, "high_amount": False, "reasons": set()})
            risk = classify_risk(tree, flags)
            fill = get_risk_color(risk)
            border = "#facc15" if st_ == "current" else "#0e1117"
            pw = 3.5 if st_ == "current" else 1.3
        fontcolor = "#0e1117" if fill != NOT_YET else "#d1d5db"
        lines.append(
            f'  {nid} [label="{node.account}", fillcolor="{fill}", color="{border}", '
            f'penwidth={pw}, fontcolor="{fontcolor}"];'
        )
        walk(node.left)
        walk(node.right)
        if node.left is not None:
            lines.append(f'  {nid} -> n{position[id(node.left)]} [label="  deeper  "];')
        if node.right is not None:
            lines.append(f'  {nid} -> n{position[id(node.right)]} [label="  next  ", style=dashed];')

    walk(root)
    lines.append("}")
    return "\n".join(lines)


def account_binary_log(order, profiles, tree):
    """One description line per account, in the chosen traversal's order —
    this is where the live rule-check genuinely happens, per account."""
    lines = []
    for node in order:
        flags = profiles.get(node.account, {"suspicious": False, "high_amount": False, "reasons": set()})
        risk = classify_risk(tree, flags)
        susp = flags.get("suspicious", False)
        high = flags.get("high_amount", False)
        lines.append(
            f"Visiting {node.account} -> checking rules: Suspicious={susp}, High Amount={high} "
            f"-> CLASSIFIED: {risk.upper()} RISK"
        )
    return lines


def page_transaction_graph():
    st.title("Transaction Graph")
    st.caption("Representing accounts as vertices and transactions as directed edges.")

    graph = DATA["graph"]
    c1, c2, c3 = st.columns(3)
    stat_card(c1, len(graph.adjacency), "Account Nodes")
    stat_card(c2, len(ALL_TXNS), "Transaction Edges")
    stat_card(c3, len(graph.adjacency), "Graph Vertices")

    st.markdown("### 🕸 How the Transaction Graph Works")
    st.write(
        "Each account is stored as a graph vertex. Every transaction creates a directed edge "
        "from the sender account to the receiver account."
    )

    st.markdown("#### Network View")
    st.caption(
        "Accounts are arranged top-to-bottom by money flow. Node color = risk level from the "
        "decision tree. Hover over a node or an arrow to see its details (risk level, or "
        "transaction ID and amount). Use the selector to focus on a single cluster of "
        "connected accounts."
    )

    legend = " &nbsp;&nbsp; ".join(
        f"<span style='color:{c}; font-size:18px;'>●</span> {label}"
        for label, c in [("Critical", get_risk_color("Critical")), ("High", get_risk_color("High")),
                          ("Medium", get_risk_color("Medium")), ("Low", get_risk_color("Low"))]
    )
    st.markdown(legend, unsafe_allow_html=True)

    components = get_graph_components(graph)
    options = ["All clusters"] + [
        f"Cluster {i + 1} ({len(c)} accounts)" for i, c in enumerate(components)
    ]
    choice = st.selectbox("View", options)

    if choice == "All clusters":
        nodes = set().union(*components) if components else set()
    else:
        nodes = components[options.index(choice) - 1]

    dot = build_graph_dot(graph, DATA["profiles"], DATA["tree"], nodes)
    if choice == "All clusters":
        # Whole graph is wide, so let it fill the page.
        st.graphviz_chart(dot, use_container_width=True)
    else:
        # A single cluster is small. Stretching it to full page width blows it
        # up, so draw it at its natural size instead.
        st.graphviz_chart(dot, use_container_width=False)

    with st.expander("📋 Detailed Adjacency List (Account → Transaction → Account)"):
        for account, neighbors in graph.adjacency.items():
            flags = DATA["profiles"].get(account, {"suspicious": False, "high_amount": False, "reasons": set()})
            risk = classify_risk(DATA["tree"], flags)
            with st.container(border=True):
                a, b = st.columns([1, 4])
                a.markdown(
                    f"<span style='color:{get_risk_color(risk)};font-weight:bold;'>● {account}</span><br>"
                    f"<span style='font-size:11px;color:{get_risk_color(risk)};'>{risk} risk</span>",
                    unsafe_allow_html=True,
                )
                if neighbors:
                    with b:
                        for neighbor, amount, txn in neighbors:
                            st.caption(f"→ {neighbor}   |   T{txn.txn_id}   |   ₹{amount:,.0f}")
                else:
                    b.caption("No outgoing transactions")


# ===================================================================
# PAGE: DFS ANALYSIS
# ===================================================================

def build_dfs_trace(graph, start_account, max_depth=6):
    """Mirrors find_circular_transfers()'s internal dfs() function exactly —
    same recursion, same conditions — but records every step (visit, push,
    pop/backtrack, skip, cycle found) so it can be replayed on screen.
    This is purely a UI-side trace; finguard_phase_2.py is untouched."""

    trace = []
    path = [start_account]

    def dfs(current, depth):
        trace.append({"action": "visit", "node": current, "path": list(path), "depth": depth})

        if depth > max_depth:
            trace.append({"action": "depth_limit", "node": current, "path": list(path)})
            return

        neighbors = graph.get_neighbors(current)
        if not neighbors:
            trace.append({"action": "dead_end", "node": current, "path": list(path)})
            return

        for neighbor, amount, txn in neighbors:
            if neighbor == start_account and len(path) > 1:
                trace.append({
                    "action": "cycle_found", "node": neighbor, "via": current,
                    "amount": amount, "txn_id": txn.txn_id, "path": list(path) + [neighbor],
                })
            elif neighbor not in path:
                path.append(neighbor)
                trace.append({
                    "action": "push", "node": neighbor, "via": current,
                    "amount": amount, "txn_id": txn.txn_id, "path": list(path),
                })
                dfs(neighbor, depth + 1)
                popped = path.pop()
                trace.append({"action": "pop", "node": popped, "path": list(path)})
            else:
                trace.append({
                    "action": "skip_visited", "node": neighbor, "via": current, "path": list(path),
                })

    dfs(start_account, 0)
    trace.append({"action": "done", "path": list(path)})
    return trace


def build_dfs_graph_dot(graph, profiles, tree, start_account, current_path, step_entry):
    """
    Draws the connected cluster containing start_account as a real graph
    (boxes + arrows), with the live DFS state overlaid:
      - nodes currently on the recursion stack -> gold border
      - the node the DFS is standing on right now -> thicker gold border
      - edges already taken (consecutive pairs in current_path)         -> bold red
      - the edge being evaluated THIS step, if it's a skip or a cycle   -> highlighted specially
    Node fill color still comes from the decision-tree risk level, same
    as the Transaction Graph page, so risk stays visible throughout.
    """
    components = get_graph_components(graph)
    nodes = next((c for c in components if start_account in c), set(graph.adjacency.keys()))

    path_set = set(current_path)
    current_node = current_path[-1] if current_path else start_account
    path_edges = set(zip(current_path, current_path[1:]))  # edges already on the stack

    # The specific edge this exact trace step is looking at, if any.
    step_edge = None
    step_kind = None
    if step_entry is not None:
        action = step_entry.get("action")
        if action in ("push", "skip_visited", "cycle_found"):
            step_edge = (step_entry.get("via"), step_entry.get("node"))
            step_kind = action

    lines = [
        "digraph G {",
        '  rankdir=TB; bgcolor="transparent"; nodesep=0.35; ranksep=0.5; pad=0.2;',
        graphviz_size_attr(len(nodes)),
        '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=12,'
        '        fontcolor="#0e1117", margin="0.10,0.06"];',
        '  edge [color="#9ca3af", arrowsize=0.7, penwidth=1.1];',
    ]

    for account in sorted(nodes):
        flags = profiles.get(account, {"suspicious": False, "high_amount": False, "reasons": set()})
        risk = classify_risk(tree, flags)
        fill = get_risk_color(risk)

        if account == current_node:
            # Node the DFS is standing on right now.
            border, penwidth = "#facc15", 4
        elif account in path_set:
            # Still on the recursion stack, but not the current node.
            border, penwidth = "#facc15", 2.5
        else:
            border, penwidth = "#0e1117", 1

        label = ("▶ " if account == current_node else "") + account
        lines.append(
            f'  "{account}" [label="{label}", fillcolor="{fill}", color="{border}", '
            f'penwidth={penwidth}, tooltip="{account} | {risk} risk"];'
        )

    for account, neighbors in graph.adjacency.items():
        if account not in nodes:
            continue
        for neighbor, amount, txn in neighbors:
            edge = (account, neighbor)
            if step_edge == edge and step_kind == "cycle_found":
                lines.append(
                    f'  "{account}" -> "{neighbor}" [color="#22c55e", penwidth=3.5, '
                    f'label="CYCLE", fontcolor="#22c55e", '
                    f'tooltip="T{txn.txn_id} | Rs {amount:,.0f} | closes the loop"];'
                )
            elif step_edge == edge and step_kind == "skip_visited":
                lines.append(
                    f'  "{account}" -> "{neighbor}" [color="#f97316", penwidth=2, style=dashed, '
                    f'label="skip", fontcolor="#f97316", '
                    f'tooltip="T{txn.txn_id} | already on path"];'
                )
            elif edge in path_edges:
                lines.append(
                    f'  "{account}" -> "{neighbor}" [color="#ef4444", penwidth=2.8, '
                    f'tooltip="T{txn.txn_id} | Rs {amount:,.0f} | on current path"];'
                )
            else:
                lines.append(
                    f'  "{account}" -> "{neighbor}" [tooltip="T{txn.txn_id} | Rs {amount:,.0f}"];'
                )

    lines.append("}")
    return "\n".join(lines)


def dfs_step_message(entry):
    action = entry["action"]
    if action == "visit":
        return f"Visiting {entry['node']} (depth {entry['depth']}) — checking its outgoing transactions."
    if action == "dead_end":
        return f"{entry['node']} has no outgoing transactions → dead end, backtrack."
    if action == "depth_limit":
        return f"Reached the max search depth at {entry['node']} → stop exploring this branch."
    if action == "push":
        return (f"{entry['via']} → {entry['node']} (T{entry['txn_id']}, ₹{entry['amount']:,.0f}) — "
                f"not on the current path yet → PUSH and recurse deeper.")
    if action == "pop":
        return f"Finished exploring from {entry['node']} → POP, backtrack to the previous account."
    if action == "skip_visited":
        return (f"{entry['via']} → {entry['node']} — already on the current path → "
                f"skip it (keeps this a simple path, no re-visits).")
    if action == "cycle_found":
        return (f"{entry['via']} → {entry['node']} (T{entry['txn_id']}, ₹{entry['amount']:,.0f}) — "
                f"that's the STARTING account again → CIRCULAR TRANSFER FOUND!")
    if action == "done":
        return "DFS from this starting account is complete."
    return ""


def page_dfs_analysis():
    st.title("DFS Analysis — Circular Transfers")
    st.caption("Depth First Search is used to identify circular transaction paths.")

    cycles = DATA["cycles"]
    graph = DATA["graph"]
    c1, c2, c3 = st.columns(3)
    stat_card(c1, len(cycles), "Circular Patterns")
    stat_card(c2, len(graph.adjacency), "Accounts Analysed")
    stat_card(c3, "DFS", "Search Method")

    st.markdown("### 🔄 How DFS Detects Circular Transfers")
    st.write(
        "DFS starts from an account and recursively explores connected accounts. "
        "If the search reaches the starting account again, a circular transfer path "
        "has been detected. Pick a starting account below and step through exactly "
        "how the recursion visits, backtracks, and — if one exists — finds a loop."
    )

    st.markdown("### ▶️ Watch DFS Traverse")

    accounts = list(graph.adjacency.keys())
    # Default to an account that's actually part of a cycle, so the demo
    # shows something happening rather than a dead end.
    default_start = cycles[0][0] if cycles else (accounts[0] if accounts else None)

    if "dfs_start" not in st.session_state or st.session_state.dfs_start not in accounts:
        st.session_state.dfs_start = default_start

    chosen = st.selectbox(
        "Starting account",
        options=accounts,
        index=accounts.index(st.session_state.dfs_start) if st.session_state.dfs_start in accounts else 0,
    )

    if chosen != st.session_state.dfs_start or "dfs_trace" not in st.session_state:
        st.session_state.dfs_start = chosen
        st.session_state.dfs_trace = build_dfs_trace(graph, chosen)
        st.session_state.dfs_step_index = 0
        st.session_state.dfs_playing = False

    trace = st.session_state.dfs_trace
    idx = st.session_state.dfs_step_index
    total_steps = len(trace)
    completed = idx >= total_steps

    # The recursion stack (list of accounts) at THIS step, and the trace
    # entry for the step just taken (None before the first step).
    current_path = trace[idx - 1]["path"] if idx > 0 else [chosen]
    current_step_entry = trace[idx - 1] if idx > 0 else None

    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Graph View — live DFS state**")
        st.caption(
            "🟨 gold border = on the recursion stack now &nbsp;•&nbsp; "
            "🔴 red arrow = edge already taken &nbsp;•&nbsp; "
            "🟠 orange dashed = skipped (already on path) &nbsp;•&nbsp; "
            "🟢 green = cycle-closing edge"
        )
        dfs_dot = build_dfs_graph_dot(
            graph, DATA["profiles"], DATA["tree"], chosen, current_path, current_step_entry
        )
        # use_container_width=False: this cluster is usually just a
        # handful of nodes, so stretching it to the full page width
        # (like Transaction Graph's "All clusters" view does) blows the
        # height up too. The `size=` cap in build_dfs_graph_dot() plus
        # natural sizing here keeps it compact and on-screen.
        st.graphviz_chart(dfs_dot, use_container_width=False)
        st.caption("Current path: " + "  →  ".join(current_path))

    with right:
        st.markdown("**Operation Log**")
        log_lines = [f"{'🚨' if e['action'] == 'cycle_found' else '•'} {dfs_step_message(e)}"
                     for e in trace[:idx]]
        st.code("\n".join(log_lines) if log_lines else "Press START to begin the DFS trace.", language=None)

    if completed:
        # Explicit conclusion either way — don't leave a non-circular
        # account with just a flat "finished" line and nothing else.
        cycle_entries = [e for e in trace if e["action"] == "cycle_found"]
        if cycle_entries:
            st.error(
                f"🚨 DFS from {chosen} finished after {total_steps} steps — "
                f"found {len(cycle_entries)} circular transfer path(s) back to {chosen}."
            )
            for e in cycle_entries:
                st.code("  →  ".join(e["path"]), language=None)
        else:
            st.success(
                f"✓ DFS from {chosen} finished after {total_steps} steps — no circular transfer "
                f"found. Every reachable account was explored without the path ever returning to {chosen}."
            )
    elif idx > 0:
        last = trace[idx - 1]
        (st.error if last["action"] == "cycle_found" else st.info)(dfs_step_message(last))
    else:
        st.info("Press START to begin tracing DFS step by step.")

    ctrl = st.columns([1, 1, 1, 2])
    if ctrl[0].button("▶ Start / Play", use_container_width=True, key="dfs_play"):
        st.session_state.dfs_playing = True
    if ctrl[1].button("⏸ Pause", use_container_width=True, key="dfs_pause"):
        st.session_state.dfs_playing = False
    if ctrl[2].button("↻ Reset", use_container_width=True, key="dfs_reset"):
        st.session_state.dfs_step_index = 0
        st.session_state.dfs_playing = False
        st.rerun()
    speed = ctrl[3].select_slider("Speed", options=["Slow", "Normal", "Fast"], value="Normal",
                                   label_visibility="collapsed", key="dfs_speed")

    delay = {"Slow": 1.0, "Normal": 0.5, "Fast": 0.2}[speed]

    if st.session_state.dfs_playing and not completed:
        time.sleep(delay)
        st.session_state.dfs_step_index += 1
        if st.session_state.dfs_step_index >= total_steps:
            st.session_state.dfs_playing = False
        st.rerun()

    st.markdown("#### Detected Circular Transfer Paths (across every starting account)")
    if not cycles:
        st.success("✓ No circular transfer patterns were detected by the DFS analysis.")
    else:
        for i, cycle in enumerate(cycles):
            with st.container(border=True):
                st.markdown(f"**Cycle {i + 1}**")
                st.code("  →  ".join(cycle), language=None)
                st.error("🚨 Circular transaction pattern detected")


# ===================================================================
# PAGE: RISK CLASSIFICATION (Decision Tree)
# ===================================================================

TRAVERSAL_INFO = {
    "Pre-order": {
        "rule": "Node → No side → Yes side",
        "func": traverse_tree_preorder,
        "explain": "Visit the node FIRST, then everything down its No side, then everything down its Yes side.",
    },
    "In-order": {
        "rule": "No side → Node → Yes side",
        "func": traverse_tree_inorder,
        "explain": "Finish the entire No side FIRST, then visit the node, then go down the Yes side.",
    },
    "Post-order": {
        "rule": "No side → Yes side → Node",
        "func": traverse_tree_postorder,
        "explain": "Visit both sides FIRST — a node is only visited after all of its children.",
    },
}


def get_visit_order(node, mode):
    """Returns the tree's nodes as a list in the order the chosen traversal
    visits them. Used only to number the diagram; the printed output comes
    from the real traverse_tree_* functions in finguard_phase_2.py."""
    if node is None:
        return []
    if node.is_leaf:
        return [node]
    no_side = get_visit_order(node.no_branch, mode)
    yes_side = get_visit_order(node.yes_branch, mode)
    if mode == "Pre-order":
        return [node] + no_side + yes_side
    if mode == "In-order":
        return no_side + [node] + yes_side
    return no_side + yes_side + [node]  # Post-order


def build_tree_dot_animated(tree, order, idx, completed):
    """Same tree layout as the static version, but every box is colored by
    its STATE in the animation rather than numbered:
      - not yet reached by the traversal -> grey
      - the exact node the traversal is on RIGHT NOW (step idx)  -> gold
      - already visited earlier in this run                     -> green
    `order` is the traversal's visit sequence (from get_visit_order),
    `idx` is how many steps have been taken so far (0 = nothing visited).
    """
    position = {id(n): i for i, n in enumerate(order)}

    NOT_YET = "#374151"   # slate grey
    CURRENT = "#facc15"   # gold
    VISITED = "#22c55e"   # green

    def state_color(node):
        if completed:
            return VISITED
        pos = position[id(node)]
        if pos < idx - 1:
            return VISITED
        if pos == idx - 1:
            return CURRENT
        return NOT_YET

    lines = [
        "digraph T {",
        '  rankdir=TB; bgcolor="transparent"; ordering=out; nodesep=0.8; ranksep=0.6; pad=0.2;',
        '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=13,'
        '        margin="0.25,0.12", color="#0e1117"];',
        '  edge [color="#9ca3af", fontname="Helvetica", fontsize=12, fontcolor="#e5e7eb", penwidth=1.5];',
    ]

    def walk(node):
        nid = f"n{position[id(node)]}"
        color = state_color(node)
        fontcolor = "#0e1117" if color != NOT_YET else "#d1d5db"
        if node.is_leaf:
            label = f"{node.risk_label.upper()} RISK"
        else:
            label = node.question.replace("_", " ").upper() + "?"
        lines.append(f'  {nid} [label="{label}", fillcolor="{color}", fontcolor="{fontcolor}"];')
        if node.is_leaf:
            return
        walk(node.no_branch)
        walk(node.yes_branch)
        lines.append(f'  {nid} -> n{position[id(node.no_branch)]} [label="  No  "];')
        lines.append(f'  {nid} -> n{position[id(node.yes_branch)]} [label="  Yes  "];')

    walk(tree)
    lines.append("}")
    return "\n".join(lines)


def page_risk_classification():
    st.title("Risk Classification Tree")
    st.caption("A binary decision tree classifies suspicious accounts into Low, Medium and Critical risk.")

    risk_counts = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    classified = []
    for account, flags in DATA["profiles"].items():
        risk = classify_risk(DATA["tree"], flags)
        risk_counts[risk] = risk_counts.get(risk, 0) + 1
        classified.append((account, risk, sorted(flags["reasons"])))

    # Real accounts grouped by the leaf they land on — used below to reveal
    # "who actually lives here" the moment a leaf is reached during the
    # traversal animation.
    leaf_accounts = {}
    for account, risk, _reasons in classified:
        leaf_accounts.setdefault(risk, []).append(account)

    c1, c2, c3, c4 = st.columns(4)
    stat_card(c1, risk_counts.get("Low", 0), "Low Risk")
    stat_card(c2, risk_counts.get("Medium", 0), "Medium Risk")
    stat_card(c3, risk_counts.get("High", 0), "High Risk")
    stat_card(c4, risk_counts.get("Critical", 0), "Critical Risk")

    # ---------------------------------------------------------------
    # Tree traversal — LIVE SIMULATION. Same Step/Play/Pause/Reset
    # pattern as the DFS and Linked List pages: each click advances one
    # node in the chosen traversal's visit order, and the diagram
    # recolors to show grey (not yet) -> gold (current) -> green (done).
    # ---------------------------------------------------------------
    st.markdown("### 🌳 Decision Tree Traversal — Live Simulation")
    mode = st.radio(
        "Traversal type",
        options=list(TRAVERSAL_INFO.keys()),
        horizontal=True,
        key="tree_traversal_mode",
    )
    info = TRAVERSAL_INFO[mode]
    st.caption(f"**{mode}:** {info['rule']}. {info['explain']}")

    order = get_visit_order(DATA["tree"], mode)
    raw_lines = info["func"](DATA["tree"])  # one description line per node, same order as `order`
    total_steps = len(order)

    # Switching traversal type restarts the animation from scratch.
    if st.session_state.get("tree_anim_mode") != mode:
        st.session_state.tree_anim_mode = mode
        st.session_state.tree_anim_step = 0
        st.session_state.tree_anim_playing = False

    idx = st.session_state.tree_anim_step
    completed = idx >= total_steps

    dot = build_tree_dot_animated(DATA["tree"], order, idx, completed)

    tree_col, log_col = st.columns([3, 2])
    with tree_col:
        with st.container(border=True):
            st.graphviz_chart(dot, use_container_width=False)
            st.caption(
                "⬜ grey = not yet visited &nbsp;•&nbsp; 🟨 gold = visiting now &nbsp;•&nbsp; "
                "🟩 green = already visited",
                unsafe_allow_html=False,
            )
    with log_col:
        st.markdown("**Traversal Log**")
        st.caption(f"Step {min(idx, total_steps)} of {total_steps}")
        with st.container(border=True, height=260):
            log_text = "\n".join(raw_lines[:idx]) if idx > 0 else "Press START to begin the traversal."
            st.code(log_text, language=None)

        # The moment the animation lands ON a leaf, show the real accounts
        # that actually classify to it — not just the abstract label.
        current_node = order[idx - 1] if idx > 0 else None
        if current_node is not None and current_node.is_leaf:
            leaf_accts = leaf_accounts.get(current_node.risk_label, [])
            with st.container(border=True):
                st.caption(
                    f"📂 Reached a **{current_node.risk_label.upper()}** leaf — "
                    f"{len(leaf_accts)} real account(s) land here:"
                )
                st.code(
                    ", ".join(leaf_accts) if leaf_accts else "No accounts currently classified here.",
                    language=None,
                )

        if completed:
            st.success(f"✓ {mode} traversal complete — every node visited.")

    ctrl = st.columns([1, 1, 1, 2])
    if ctrl[0].button("▶ Start / Play", use_container_width=True, key="treeanim_play"):
        st.session_state.tree_anim_playing = True
    if ctrl[1].button("⏸ Pause", use_container_width=True, key="treeanim_pause"):
        st.session_state.tree_anim_playing = False
    if ctrl[2].button("↻ Reset", use_container_width=True, key="treeanim_reset"):
        st.session_state.tree_anim_step = 0
        st.session_state.tree_anim_playing = False
        st.rerun()
    speed = ctrl[3].select_slider(
        "Speed", options=["Slow", "Normal", "Fast"], value="Normal",
        label_visibility="collapsed", key="treeanim_speed",
    )
    delay = {"Slow": 1.0, "Normal": 0.5, "Fast": 0.2}[speed]

    if st.session_state.tree_anim_playing and not completed:
        time.sleep(delay)
        st.session_state.tree_anim_step += 1
        if st.session_state.tree_anim_step >= total_steps:
            st.session_state.tree_anim_playing = False
        st.rerun()

    # ---------------------------------------------------------------
    # BINARY TRAVERSAL OF THE REAL ACCOUNT GRAPH — its OWN independent
    # Start/Play button, separate from the abstract tree above. Pre/In/
    # Post-order walk through REAL accounts one at a time (not a batch
    # reveal), and each visit triggers a live rule-check that decides
    # that account's final color on the spot.
    # ---------------------------------------------------------------
    st.markdown("### 🔀 Binary Traversal of the Real Account Graph")
    st.caption(
        "The raw transaction graph has cycles and accounts with any number of outgoing "
        "transactions, so Pre/In/Post-order (which need exactly two children per node) can't "
        "run on it directly. This section first builds a DFS spanning tree over the real "
        "accounts, then binarizes it (first outgoing transaction = **left / go deeper**, the "
        "next account at the same level = **right / move sideways**) — a genuine binary tree "
        "made of real accounts, which the traversal below walks for real."
    )

    txn_graph = DATA["graph"]
    components = get_graph_components(txn_graph)
    cluster_options = [f"Cluster {i + 1} ({len(c)} accounts)" for i, c in enumerate(components)]
    acct_cluster_choice = st.selectbox("Cluster to traverse", cluster_options, key="acct_bin_cluster_choice")
    cluster_nodes = components[cluster_options.index(acct_cluster_choice)]

    acct_mode = st.radio(
        "Traversal type", options=list(TRAVERSAL_INFO.keys()), horizontal=True, key="acct_bin_mode",
    )
    acct_info = TRAVERSAL_INFO[acct_mode]
    st.caption(f"**{acct_mode}:** {acct_info['rule'].replace('No side', 'deeper').replace('Yes side', 'next')}.")

    bin_root = build_account_binary_tree(txn_graph, cluster_nodes)
    acct_order = bin_visit_order(bin_root, acct_mode)
    acct_log_lines = account_binary_log(acct_order, DATA["profiles"], DATA["tree"])
    acct_total_steps = len(acct_order)

    if (
        st.session_state.get("acct_bin_cluster_prev") != acct_cluster_choice
        or st.session_state.get("acct_bin_mode_prev") != acct_mode
    ):
        st.session_state.acct_bin_cluster_prev = acct_cluster_choice
        st.session_state.acct_bin_mode_prev = acct_mode
        st.session_state.acct_bin_step = 0
        st.session_state.acct_bin_playing = False

    a_idx = st.session_state.get("acct_bin_step", 0)
    a_completed = a_idx >= acct_total_steps

    acct_dot = build_account_binary_dot(
        bin_root, acct_order, a_idx, a_completed, DATA["profiles"], DATA["tree"]
    )

    abin_tree_col, abin_log_col = st.columns([3, 2])
    with abin_tree_col:
        with st.container(border=True):
            st.graphviz_chart(acct_dot, use_container_width=False)
            st.caption(
                "⬜ grey = not yet visited &nbsp;•&nbsp; 🟨 gold = visiting now &nbsp;•&nbsp; "
                "colored = classified (its real risk color) &nbsp;•&nbsp; "
                "solid arrow = deeper &nbsp;•&nbsp; dashed arrow = next"
            )
    with abin_log_col:
        st.markdown("**Rule-Check Log**")
        st.caption(f"Step {min(a_idx, acct_total_steps)} of {acct_total_steps}")
        with st.container(border=True, height=260):
            a_log_text = (
                "\n".join(acct_log_lines[:a_idx]) if a_idx > 0 else "Press START to begin the traversal."
            )
            st.code(a_log_text, language=None)
        if a_completed:
            st.success(f"✓ {acct_mode} traversal of this cluster complete — every account classified.")

    actrl2 = st.columns([1, 1, 1, 2])
    if actrl2[0].button("▶ Start / Play", use_container_width=True, key="acctbin_play"):
        st.session_state.acct_bin_playing = True
    if actrl2[1].button("⏸ Pause", use_container_width=True, key="acctbin_pause"):
        st.session_state.acct_bin_playing = False
    if actrl2[2].button("↻ Reset", use_container_width=True, key="acctbin_reset"):
        st.session_state.acct_bin_step = 0
        st.session_state.acct_bin_playing = False
        st.rerun()
    a_speed = actrl2[3].select_slider(
        "Speed", options=["Slow", "Normal", "Fast"], value="Normal",
        label_visibility="collapsed", key="acctbin_speed",
    )
    a_delay = {"Slow": 1.0, "Normal": 0.5, "Fast": 0.2}[a_speed]

    if st.session_state.get("acct_bin_playing") and not a_completed:
        time.sleep(a_delay)
        st.session_state.acct_bin_step = a_idx + 1
        if st.session_state.acct_bin_step >= acct_total_steps:
            st.session_state.acct_bin_playing = False
        st.rerun()

    st.markdown("### Account Risk Classification")
    st.caption(
        f"Accounts are grouped by risk leaf, in the order the **{mode}** traversal reaches "
        "that leaf in the tree above. One flagged transaction touches two accounts — the "
        "sender and the receiver — so it's normal to see the same reason (e.g. Large Amount) "
        "attached to two different accounts."
    )

    leaf_rank = {}  # risk label -> position among leaves, for the CHOSEN traversal
    for n in order:
        if n.is_leaf and n.risk_label not in leaf_rank:
            leaf_rank[n.risk_label] = len(leaf_rank)

    classified.sort(key=lambda item: (leaf_rank.get(item[1], 99), item[0]))

    risk_levels_present = [r for r in leaf_rank if risk_counts.get(r, 0) > 0]
    f1, f2 = st.columns([2, 1])
    risk_filter = f1.radio(
        "Filter by risk", options=["All"] + risk_levels_present, horizontal=True,
        key="risk_class_filter",
    )
    search_term = f2.text_input(
        "Search account ID", placeholder="e.g. C3733497277", key="risk_class_search_account_id"
    )

    filtered = [
        item for item in classified
        if (risk_filter == "All" or item[1] == risk_filter)
        and (search_term.strip().upper() in item[0].upper() if search_term.strip() else True)
    ]
    st.caption(f"Showing {len(filtered)} of {len(classified)} accounts")

    with st.container(border=True, height=420):
        if not filtered:
            st.caption("No accounts match this filter/search.")
        for account, risk, reasons in filtered:
            a, b, c = st.columns([2, 1, 3])
            a.markdown(f"`{account}`")
            b.markdown(
                f"<span style='background:{get_risk_color(risk)}22;color:{get_risk_color(risk)};"
                f"border:1px solid {get_risk_color(risk)};border-radius:12px;padding:2px 10px;"
                f"font-weight:bold;font-size:12px;'>{risk.upper()}</span>",
                unsafe_allow_html=True,
            )
            c.caption(", ".join(reasons) if reasons else "No suspicious indicators")


# ===================================================================
# PAGE: ACCOUNT LOOKUP (BST)
# ===================================================================

def build_bst_search_trace(bst: AccountBST, account_id: str):
    """Read-only walk of the BST, recording each comparison (mirrors the
    original UI-only trace helper — does not mutate the BST)."""
    trace = []
    current = bst.root
    step = 1
    while current is not None:
        current_id = current.account_id
        entry = {"step": step, "current": current_id, "comparison": "", "direction": "", "next_node": None}

        if account_id == current_id:
            entry["comparison"] = f"{account_id} = {current_id}"
            entry["direction"] = "FOUND"
            trace.append(entry)
            break
        elif account_id < current_id:
            entry["comparison"] = f"{account_id} < {current_id}"
            entry["direction"] = "LEFT"
            if current.left is not None:
                entry["next_node"] = current.left.account_id
            trace.append(entry)
            current = current.left
        else:
            entry["comparison"] = f"{account_id} > {current_id}"
            entry["direction"] = "RIGHT"
            if current.right is not None:
                entry["next_node"] = current.right.account_id
            trace.append(entry)
            current = current.right
        step += 1

    return trace


def build_bst_full_dot(root, trace, idx, completed, result_found):
    """Draws the WHOLE BST (every real account, not just the search path),
    so the evaluator sees the search cut through a larger structure:
      - not yet touched by this search -> grey
      - the node being compared RIGHT NOW (step idx)   -> gold
      - compared earlier in this same search            -> blue
      - the node actually FOUND, once the search ends   -> green (gold ring)
    If the account isn't in the tree, a dashed "NOT FOUND HERE" box is
    attached where the search would have continued, once it's done.
    """
    NOT_YET = "#374151"
    CURRENT = "#facc15"
    VISITED = "#60a5fa"
    FOUND = "#22c55e"

    visited_ids = [item["current"] for item in trace]
    current_id = visited_ids[idx - 1] if idx > 0 else None
    passed_ids = set(visited_ids[: idx - 1]) if idx > 0 else set()

    def count_nodes(n):
        return 0 if n is None else 1 + count_nodes(n.left) + count_nodes(n.right)

    def tree_depth(n):
        return 0 if n is None else 1 + max(tree_depth(n.left), tree_depth(n.right))

    # A BST here can be SKEWED (it doesn't self-balance), so the real
    # bottleneck is often DEPTH (how tall it is), not total node count —
    # sizing by node count alone under-estimates the height a skewed tree
    # needs, which is what was still squashing the font. Size width by
    # node count, height by actual depth, each with a generous cap.
    node_count = count_nodes(root)
    depth = tree_depth(root)
    bst_width = min(max(node_count * 1.0, 8.0), 22.0)
    bst_height = min(max(depth * 1.3, 6.0), 30.0)

    lines = [
        "digraph B {",
        '  rankdir=TB; bgcolor="transparent"; ordering=out; nodesep=0.6; ranksep=0.75; pad=0.2;',
        f'  size="{bst_width:.1f},{bst_height:.1f}"; ratio=compress;',
        '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=12,'
        '        margin="0.12,0.07"];',
        '  edge [color="#9ca3af", fontname="Helvetica", fontsize=11, fontcolor="#e5e7eb", penwidth=1.2];',
    ]
    node_by_account = {}

    def node_id(n):
        return f"n{id(n)}"

    def state_of(account_id):
        if completed:
            if account_id in visited_ids:
                if result_found and account_id == visited_ids[-1]:
                    return "found"
                return "visited"
            return "pending"
        if account_id == current_id:
            return "current"
        if account_id in passed_ids:
            return "visited"
        return "pending"

    def walk(node):
        if node is None:
            return
        node_by_account[node.account_id] = node
        nid = node_id(node)
        st_ = state_of(node.account_id)
        if st_ == "pending":
            fill, border, pw = NOT_YET, "#0e1117", 1
        elif st_ == "current":
            fill, border, pw = CURRENT, "#facc15", 3.5
        elif st_ == "found":
            fill, border, pw = FOUND, "#facc15", 4
        else:
            fill, border, pw = VISITED, "#0e1117", 1.5
        fontcolor = "#0e1117" if fill != NOT_YET else "#d1d5db"
        lines.append(
            f'  {nid} [label="{node.account_id}", fillcolor="{fill}", color="{border}", '
            f'penwidth={pw}, fontcolor="{fontcolor}"];'
        )
        walk(node.left)
        walk(node.right)
        if node.left is not None:
            lines.append(f'  {nid} -> {node_id(node.left)} [label="  <  "];')
        if node.right is not None:
            lines.append(f'  {nid} -> {node_id(node.right)} [label="  >  "];')

    walk(root)

    if completed and not result_found and trace:
        last = trace[-1]
        last_node = node_by_account.get(last["current"])
        if last_node is not None and last["direction"] in ("LEFT", "RIGHT") and last["next_node"] is None:
            arrow_label = "<" if last["direction"] == "LEFT" else ">"
            lines.append(
                '  ghost_not_found [label="✕ NOT FOUND HERE", shape=box, style="dashed,filled", '
                'fillcolor="#1f2937", color="#ef4444", fontcolor="#ef4444"];'
            )
            lines.append(
                f'  {node_id(last_node)} -> ghost_not_found [style=dashed, color="#ef4444", '
                f'label="  {arrow_label}  "];'
            )

    lines.append("}")
    return "\n".join(lines)


def page_account_lookup():
    st.title("Account Lookup — Binary Search Tree")
    st.caption("Search account risk profiles using the Binary Search Tree keyed by Account ID.")

    bst = DATA["bst"]
    all_accounts = sorted(DATA["profiles"].keys())
    sample_accounts = all_accounts[:5]

    st.markdown("### 🔎 Search Account")

    # Two ways in: pick from a searchable dropdown of accounts that actually
    # exist, or type any ID freehand (useful for demonstrating NOT FOUND).
    d1, d2 = st.columns([3, 1])
    dropdown_choice = d1.selectbox(
        "Pick an account",
        options=["— choose an account —"] + all_accounts,
        label_visibility="collapsed",
    )
    dropdown_clicked = d2.button("🔎 Search BST", use_container_width=True, key="dropdown_search")

    with st.expander("Or type an Account ID by hand (e.g. to test a non-existent one)"):
        t1, t2 = st.columns([3, 1])
        typed_id = t1.text_input("Account ID", placeholder="Enter Account ID, e.g. C3733497277",
                                  label_visibility="collapsed", key="account_search_box")
        typed_clicked = t2.button("🔎 Search BST", use_container_width=True, key="typed_search")

    st.caption("Try an account:")
    quick_cols = st.columns(len(sample_accounts) if sample_accounts else 1)
    quick_pick = None
    for col, acc in zip(quick_cols, sample_accounts):
        if col.button(acc, key=f"quick_{acc}"):
            quick_pick = acc

    # Resolve this run's target, then persist it — this is what keeps the
    # result on screen after navigating to another page and back.
    if quick_pick:
        st.session_state.bst_target = quick_pick
    elif dropdown_clicked and dropdown_choice != "— choose an account —":
        st.session_state.bst_target = dropdown_choice
    elif typed_clicked and typed_id.strip():
        st.session_state.bst_target = typed_id.strip()

    target = st.session_state.bst_target

    st.markdown("### BST Search — Live Simulation")

    if not target:
        st.info(
            "Pick an account from the dropdown (or type one, or click a quick sample) "
            "and click SEARCH BST.\n\n"
            "The search will traverse the Binary Search Tree using Account ID comparisons."
        )
        return

    if st.button("✕ Clear search"):
        st.session_state.bst_target = None
        st.rerun()

    result = bst.search(target)
    trace = build_bst_search_trace(bst, target)
    total_steps = len(trace)

    with st.container(border=True):
        st.markdown("**TARGET ACCOUNT**")
        st.markdown(f"### `{target}`")

    # Switching target restarts the animation from scratch.
    if st.session_state.get("bst_anim_target") != target:
        st.session_state.bst_anim_target = target
        st.session_state.bst_anim_step = 0
        st.session_state.bst_anim_playing = False

    idx = st.session_state.get("bst_anim_step", 0)
    completed = idx >= total_steps

    bst_dot = build_bst_full_dot(bst.root, trace, idx, completed, result is not None)

    # FULL PAGE WIDTH for the diagram — this tree can be deep and wide
    # (every real account, always), so squeezing it into a side-by-side
    # column (as DFS/Risk Classification do for their smaller clusters)
    # was what was actually crushing it, regardless of the Graphviz size
    # cap. use_container_width=True here stretches it to fill that full
    # width rather than sitting at a constrained "natural" size.
    with st.container(border=True):
        st.graphviz_chart(bst_dot, use_container_width=True)
        st.caption(
            "⬜ grey = not touched &nbsp;•&nbsp; 🟨 gold = comparing now &nbsp;•&nbsp; "
            "🟦 blue = already compared &nbsp;•&nbsp; 🟩 green = FOUND"
        )

    st.markdown("**Comparison Log**")
    st.caption(f"Step {min(idx, total_steps)} of {total_steps}")
    with st.container(border=True, height=220):
        if idx == 0:
            st.code("Press START to begin the search.", language=None)
        else:
            for i, item in enumerate(trace[:idx]):
                reason = (
                    "Search starts at the ROOT" if item["step"] == 1
                    else f"{trace[i - 1]['direction']} child selected from the previous comparison"
                )
                lines_block = [f"STEP {item['step']} — Current Node: {item['current']}", reason, item["comparison"]]
                if item["direction"] == "FOUND":
                    lines_block.append("-> ACCOUNT FOUND")
                elif item["direction"] in ("LEFT", "RIGHT"):
                    arrow = "<" if item["direction"] == "LEFT" else ">"
                    if item["next_node"] is not None:
                        lines_block.append(f"-> MOVE {item['direction']} ({arrow}) to {item['next_node']}")
                    else:
                        lines_block.append(f"-> MOVE {item['direction']} ({arrow}) — no child there, search ends")
                st.code("\n".join(lines_block), language=None)
    if completed:
        status = "FOUND" if result is not None else "NOT FOUND"
        (st.success if result is not None else st.error)(
            f"✓ Search complete — {target} {status} after {total_steps} comparison(s)."
        )

    ctrl = st.columns([1, 1, 1, 2])
    if ctrl[0].button("▶ Start / Play", use_container_width=True, key="bstanim_play"):
        st.session_state.bst_anim_playing = True
    if ctrl[1].button("⏸ Pause", use_container_width=True, key="bstanim_pause"):
        st.session_state.bst_anim_playing = False
    if ctrl[2].button("↻ Reset", use_container_width=True, key="bstanim_reset"):
        st.session_state.bst_anim_step = 0
        st.session_state.bst_anim_playing = False
        st.rerun()
    speed = ctrl[3].select_slider(
        "Speed", options=["Slow", "Normal", "Fast"], value="Normal",
        label_visibility="collapsed", key="bstanim_speed",
    )
    delay = {"Slow": 1.0, "Normal": 0.5, "Fast": 0.2}[speed]

    if st.session_state.get("bst_anim_playing") and not completed:
        time.sleep(delay)
        st.session_state.bst_anim_step = idx + 1
        if st.session_state.bst_anim_step >= total_steps:
            st.session_state.bst_anim_playing = False
        st.rerun()

    if not completed:
        return

    with st.container(border=True):
        st.markdown("**SEARCH SUMMARY**")
        result_status = "FOUND" if result is not None else "NOT FOUND"
        st.code(
            f"Target Account : {target}\n"
            f"Nodes Checked  : {len(trace)}\n"
            f"Result         : {result_status}\n"
            f"Method         : Binary Search Tree",
            language=None,
        )

    if result is None:
        st.error("✕ ACCOUNT NOT FOUND")
        st.write(f"No account profile for '{target}' was found in the Binary Search Tree.")
        return

    st.markdown("#### ACCOUNT DETAILS")
    d1, d2 = st.columns(2)
    with d1:
        with st.container(border=True):
            st.caption("RISK LEVEL")
            st.markdown(f"### {result['risk'].upper()}")
    with d2:
        with st.container(border=True):
            st.caption("RISK REASONS")
            reasons = result.get("reasons", [])
            if reasons:
                for r in reasons:
                    st.write(f"• {r}")
            else:
                st.write("• No suspicious indicators")

    st.caption(
        "BST uses Account ID as the search key. Starting from the ROOT, the target is compared "
        "with the current node. If the target is smaller, the search moves LEFT. If the target "
        "is larger, the search moves RIGHT. The selected child then becomes the next current node."
    )


# ===================================================================
# PHASE 3 — DATA PROCESSING (cleaning, analytics dashboard, merge sort,
# searches, heap). All logic lives in finguard_phase_3.py; this is only
# the interface.
# ===================================================================

RAW_CSV_NAME = "transactions_raw.csv"   # the messy batch, placed next to this file
RISK_ORDER = ["Critical", "Medium", "Low"]
RISK_SCALE = alt.Scale(domain=RISK_ORDER, range=[get_risk_color(r) for r in RISK_ORDER])


def get_phase3_data():
    """Main dataset (live list) + the cleaned raw batch, merged into one
    list of dict rows. Recomputed every run — the data is tiny."""
    main_rows = []
    for t in ALL_TXNS:
        date_text = str(t.date)
        main_rows.append({
            "txn_id": t.txn_id, "from_acc": t.from_acc, "to_acc": t.to_acc,
            "amount": float(t.amount), "date": normalize_date(date_text) or date_text,
            "txn_type": t.txn_type, "source": "main",
        })

    raw_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), RAW_CSV_NAME)
    result = {"main_rows": main_rows, "rows": list(main_rows), "raw_rows": None,
              "cleaning": None, "error": None, "raw_path": raw_path}

    if not os.path.exists(raw_path):
        result["error"] = f"'{RAW_CSV_NAME}' was not found next to the app, so only the main dataset is used."
        return result
    try:
        raw_rows = read_raw_csv(raw_path)
    except ValueError as exc:
        result["error"] = str(exc)
        return result

    cleaning = clean_transactions(raw_rows, existing_ids={r["txn_id"] for r in main_rows})
    result["raw_rows"] = raw_rows
    result["cleaning"] = cleaning
    for row in cleaning["accepted"]:
        result["rows"].append({
            "txn_id": row["txn_id"], "from_acc": row["from_acc"], "to_acc": row["to_acc"],
            "amount": row["amount"], "date": row["date"], "txn_type": row["txn_type"],
            "source": f"new batch ({row['status']})",
        })
    return result


def rows_to_table(rows, limit=None):
    shown = rows[:limit] if limit else rows
    return pd.DataFrame([{
        "ID": r["txn_id"], "Date": r["date"], "From": r["from_acc"], "To": r["to_acc"],
        "Amount": r["amount"], "Type": r["txn_type"], "Source": r.get("source", ""),
    } for r in shown])


def account_risk(account):
    """Risk level of an account from the Phase 2 decision tree. Accounts the
    Phase 2 graph has never seen (new in the batch) count as Low."""
    flags = DATA["profiles"].get(account)
    return classify_risk(DATA["tree"], flags) if flags else "Low"


def forget_if_invalid(key, is_valid):
    """Drops a stored widget value that no longer fits the data, so editing
    the CSV and re-running can never crash a slicer."""
    if key in st.session_state and not is_valid(st.session_state[key]):
        del st.session_state[key]


def play_controls(prefix, last_step):
    """Play / Pause / Next / Reset + speed for an animation whose current
    step lives in st.session_state[f'{prefix}_step'] (0..last_step). Call it
    AFTER drawing the current frame."""
    step_key, playing_key = f"{prefix}_step", f"{prefix}_playing"
    step = st.session_state.get(step_key, 0)
    ctrl = st.columns([1, 1, 1, 1, 2])
    if ctrl[0].button("▶ Play", use_container_width=True, key=f"{prefix}_play"):
        if step >= last_step:
            st.session_state[step_key] = 0
        st.session_state[playing_key] = True
        st.rerun()
    if ctrl[1].button("⏸ Pause", use_container_width=True, key=f"{prefix}_pause"):
        st.session_state[playing_key] = False
        st.rerun()
    if ctrl[2].button("⏭ Next step", use_container_width=True, key=f"{prefix}_next"):
        st.session_state[step_key] = min(step + 1, last_step)
        st.session_state[playing_key] = False
        st.rerun()
    if ctrl[3].button("↻ Reset", use_container_width=True, key=f"{prefix}_reset"):
        st.session_state[step_key] = 0
        st.session_state[playing_key] = False
        st.rerun()
    speed = ctrl[4].select_slider("Speed", options=["Slow", "Normal", "Fast"], value="Normal",
                                  label_visibility="collapsed", key=f"{prefix}_speed")
    delay = {"Slow": 1.2, "Normal": 0.7, "Fast": 0.25}[speed]
    if st.session_state.get(playing_key) and step < last_step:
        time.sleep(delay)
        st.session_state[step_key] = step + 1
        if st.session_state[step_key] >= last_step:
            st.session_state[playing_key] = False
        st.rerun()


# ---------------------------------------------------------------
# PAGE: DATA CLEANING
# ---------------------------------------------------------------

def page_data_cleaning():
    st.title("Investigator Workflow — Data Cleaning")
    st.caption(
        "A new batch of raw transactions arrives for the investigator. It is cleaned and merged with "
        "the main dataset; the next pages sort, search and analyse the result."
    )

    steps = st.columns(5)
    for col, (num, text) in zip(steps, [("①", "Load raw batch"), ("②", "Clean"), ("③", "Merge"),
                                         ("④", "Sort & search"), ("⑤", "Analyse")]):
        with col:
            st.markdown(f"<div style='text-align:center;border:1px solid #ddd;border-radius:10px;"
                        f"padding:10px;'><b>{num}</b><br>{text}</div>", unsafe_allow_html=True)

    data = get_phase3_data()
    cleaning = data["cleaning"]
    if data["error"]:
        st.warning(data["error"])
    if cleaning is None:
        return
    report = cleaning["report"]

    st.markdown("### ① Raw batch (exactly as received)")
    st.dataframe(pd.DataFrame([{
        "Line": r["_line"], "ID": r["txn_id"], "Date": r["date"], "From": r["from_acc"],
        "To": r["to_acc"], "Amount": r["amount"], "Type": r["txn_type"],
    } for r in data["raw_rows"]]), use_container_width=True, hide_index=True, height=260)

    st.markdown("### ② Cleaning report")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Rows received", report["rows_in"])
    m2.metric("Clean (untouched)", report["clean"])
    m3.metric("Auto-fixed", report["fixed"])
    m4.metric("Rejected", report["rejected"])

    outcome = pd.DataFrame({"Outcome": ["Clean", "Fixed", "Rejected"],
                            "Rows": [report["clean"], report["fixed"], report["rejected"]]})
    st.altair_chart(
        alt.Chart(outcome).mark_bar().encode(
            x=alt.X("Rows:Q", stack="zero", title=f"Where did the {report['rows_in']} received rows go?"),
            color=alt.Color("Outcome:N", sort=["Clean", "Fixed", "Rejected"],
                            scale=alt.Scale(domain=["Clean", "Fixed", "Rejected"],
                                            range=["#22c55e", "#60a5fa", "#ef4444"]),
                            legend=alt.Legend(title=None, orient="bottom")),
            tooltip=["Outcome", "Rows"],
        ).properties(height=90),
        use_container_width=True,
    )
    st.caption(
        "Safe problems are FIXED (extra whitespace trimmed, dates rewritten as YYYY-MM-DD — slash dates "
        "are read day-first, so 10/08/2026 = 10 August). Anything that would need a guess is REJECTED to "
        "quarantine instead of being repaired: missing, negative or zero amount, missing fields, duplicate "
        "IDs, sender = receiver."
    )

    left, right = st.columns(2)
    with left:
        st.markdown("**Auto-fixed rows**")
        fixed_rows = [
            {"Line": a["line"], "ID": a["txn_id"], "What was fixed": " | ".join(d for _, d in a["fixes"])}
            for a in cleaning["accepted"] if a["status"] == "fixed"
        ]
        if fixed_rows:
            st.dataframe(pd.DataFrame(fixed_rows), use_container_width=True, hide_index=True)
        else:
            st.success("Nothing needed fixing.")
    with right:
        st.markdown("**Rejected rows (quarantine)**")
        if cleaning["rejected"]:
            st.dataframe(pd.DataFrame([
                {"Line": r["line"], "ID": r["txn_id"] or "—", "Why rejected": "; ".join(r["reasons"])}
                for r in cleaning["rejected"]
            ]), use_container_width=True, hide_index=True)
        else:
            st.success("No rows rejected.")

    st.markdown("### ③ Merge")
    st.info(
        f"{len(data['main_rows'])} main transactions + {len(cleaning['accepted'])} accepted from the new "
        f"batch = {len(data['rows'])} transactions. Open **Analytics Dashboard** to analyse them, or "
        f"**Search & Sort** to watch the algorithms work."
    )


# ---------------------------------------------------------------
# PAGE: ANALYTICS DASHBOARD  (Power BI style: slicers + visuals)
# ---------------------------------------------------------------

def page_analytics_dashboard():
    st.title("Investigator Analytics Dashboard")
    st.caption("Use the slicers — every card and chart below recalculates from the filtered transactions.")

    data = get_phase3_data()
    if data["error"]:
        st.warning(data["error"])

    base = []
    for r in data["rows"]:
        try:
            day = _dt.date.fromisoformat(str(r["date"]))
        except ValueError:
            day = None
        base.append({**r, "day": day,
                     "risk": worst_risk(account_risk(r["from_acc"]), account_risk(r["to_acc"])),
                     "origin": "Main dataset" if r["source"] == "main" else "New batch"})
    if not base:
        st.info("No transactions to analyse.")
        return

    days = [r["day"] for r in base if r["day"] is not None]
    types = sorted({r["txn_type"] for r in base})
    origins = [o for o in ["Main dataset", "New batch"] if any(r["origin"] == o for r in base)]
    amount_cap = max(100, int(math.ceil(max(r["amount"] for r in base) / 100.0)) * 100)

    # ---------------- slicers ----------------
    forget_if_invalid("p3d_type_pick", lambda v: all(x in types for x in v))
    forget_if_invalid("p3d_risk_pick", lambda v: all(x in RISK_ORDER for x in v))
    forget_if_invalid("p3d_origin_pick", lambda v: all(x in origins for x in v))
    forget_if_invalid("p3d_amount", lambda v: len(v) == 2 and 0 <= v[0] <= v[1] <= amount_cap)
    if days:
        d_min, d_max = min(days), max(days)
        forget_if_invalid("p3d_dates", lambda v: all(isinstance(x, _dt.date) and d_min <= x <= d_max for x in v))

    with st.container(border=True):
        st.markdown("**Slicers**")
        c1, c2, c3, c4, c5 = st.columns([2, 2, 2, 2, 1.5])
        if days:
            date_val = c1.date_input("Date range", value=(d_min, d_max), min_value=d_min, max_value=d_max,
                                     key="p3d_dates")
        else:
            date_val = None
        sel_types = c2.multiselect("Transaction type", types, key="p3d_type_pick",
                                   placeholder="All", max_selections=3)
        amt_lo, amt_hi = c3.slider("Amount (₹)", 0, amount_cap, (0, amount_cap), step=100, key="p3d_amount")
        sel_risk = c4.multiselect("Risk level", RISK_ORDER, key="p3d_risk_pick",
                                  placeholder="All", max_selections=3)
        sel_origin = c5.multiselect("Source", origins, key="p3d_origin_pick",
                                    placeholder="All", max_selections=3)
        st.caption("Slicers start on All (nothing filtered). Pick up to 3 options in a slicer to narrow the "
                   "charts; clear them to go back to All.")
        if st.button("↻ Reset slicers", key="p3d_reset"):
            for k in ("p3d_dates", "p3d_type_pick", "p3d_amount", "p3d_risk_pick", "p3d_origin_pick",
                      "p3d_threshold"):
                st.session_state.pop(k, None)
            st.rerun()

    if days and isinstance(date_val, (tuple, list)) and len(date_val) == 2:
        day_lo, day_hi = date_val
    else:
        day_lo = day_hi = None

    rows = [
        r for r in base
        if (not sel_types or r["txn_type"] in sel_types) and amt_lo <= r["amount"] <= amt_hi
        and (not sel_risk or r["risk"] in sel_risk) and (not sel_origin or r["origin"] in sel_origin)
        and (day_lo is None or r["day"] is None or day_lo <= r["day"] <= day_hi)
    ]
    if not rows:
        st.info("No transactions match these slicers — widen the filters or press Reset.")
        return

    # ---------------- KPI cards ----------------
    total_value = sum(r["amount"] for r in rows)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Transactions", len(rows))
    k2.metric("Total value", f"₹{total_value:,.0f}")
    k3.metric("Average amount", f"₹{total_value / len(rows):,.0f}")
    k4.metric("Largest transaction", f"₹{max(r['amount'] for r in rows):,.0f}")
    st.caption(f"Showing {len(rows)} of {len(base)} transactions.")

    sorted_rows, _ = merge_sort(rows, key=lambda r: r["amount"])      # one merge sort feeds Q1

    top_l, top_r = st.columns(2)

    # ---- Q1: how many above a threshold (merge sort + binary search) ----
    with top_l:
        with st.container(border=True):
            st.markdown("**Q1 · How many transactions are above a threshold?**")
            thr_cap = max(100, int(math.ceil(sorted_rows[-1]["amount"] / 100.0)) * 100)
            forget_if_invalid("p3d_threshold", lambda v: 0 <= v <= thr_cap)
            threshold = st.slider("Threshold (₹)", 0, thr_cap, min(RULE_THRESHOLD, thr_cap), step=100,
                                  key="p3d_threshold")
            first_above, bs_cmps = first_index_greater(sorted_rows, threshold, key=lambda r: r["amount"])
            above = len(sorted_rows) - first_above
            st.markdown(f"### {above} of {len(sorted_rows)} transactions are above ₹{threshold:,}")
            df1 = pd.DataFrame({
                "Rank": list(range(1, len(sorted_rows) + 1)),
                "Amount": [r["amount"] for r in sorted_rows],
                "Side": ["Above" if r["amount"] > threshold else "At or below" for r in sorted_rows],
            })
            bars = alt.Chart(df1).mark_bar().encode(
                x=alt.X("Rank:O", title="Transactions, smallest to largest", axis=alt.Axis(labels=False, ticks=False)),
                y=alt.Y("Amount:Q", title="Amount (₹)"),
                color=alt.Color("Side:N", scale=alt.Scale(domain=["Above", "At or below"],
                                                          range=["#ef4444", "#60a5fa"]),
                                legend=alt.Legend(title=None, orient="bottom")),
                tooltip=["Rank", "Amount", "Side"],
            )
            rule = alt.Chart(pd.DataFrame({"t": [threshold]})).mark_rule(
                strokeDash=[6, 4], color="#facc15", strokeWidth=2).encode(y="t:Q")
            st.altair_chart((bars + rule).properties(height=260), use_container_width=True)
            st.caption(
                f"Merge sort ordered the amounts, then binary search found the cut-off in {bs_cmps} "
                f"comparisons (scanning every row would take {len(sorted_rows)})."
            )

    # ---- Q2: top accounts by money moved (merge sort) ----
    with top_r:
        with st.container(border=True):
            st.markdown("**Q2 · Which accounts move the most money?**")
            ranked, _ = merge_sort(account_volume(rows), key=lambda a: a["total"], reverse=True)
            df2 = pd.DataFrame([{
                "Account": a["account"], "Money moved (₹)": a["total"],
                "Transactions": a["count"], "Account risk": account_risk(a["account"]),
            } for a in ranked[:10]])
            st.altair_chart(
                alt.Chart(df2).mark_bar().encode(
                    x=alt.X("Money moved (₹):Q", title="Money sent + received (₹)"),
                    y=alt.Y("Account:N", sort="-x", title=None),
                    color=alt.Color("Account risk:N", scale=RISK_SCALE,
                                    legend=alt.Legend(title="Account risk", orient="bottom")),
                    tooltip=["Account", "Money moved (₹)", "Transactions", "Account risk"],
                ).properties(height=340),
                use_container_width=True,
            )
            st.caption("Top 10 accounts, ranked with merge sort. Colour = the account's Phase 2 risk level.")

    bot_l, bot_r = st.columns(2)

    # ---- Q3: risk breakdown ----
    with bot_l:
        with st.container(border=True):
            st.markdown("**Q3 · How much activity touches risky accounts?**")
            df3 = pd.DataFrame([{
                "Risk": lvl,
                "Transactions": sum(1 for r in rows if r["risk"] == lvl),
                "Value (₹)": sum(r["amount"] for r in rows if r["risk"] == lvl),
            } for lvl in RISK_ORDER])
            df3["Share"] = df3["Transactions"] / len(rows)
            st.altair_chart(
                alt.Chart(df3).mark_bar().encode(
                    x=alt.X("Transactions:Q", title="Number of transactions"),
                    y=alt.Y("Risk:N", sort=RISK_ORDER, title=None),
                    color=alt.Color("Risk:N", scale=RISK_SCALE, legend=None),
                    tooltip=["Risk", "Transactions", alt.Tooltip("Value (₹):Q", format=",.0f"),
                             alt.Tooltip("Share:Q", format=".0%")],
                ).properties(height=200),
                use_container_width=True,
            )
            risky = int(df3.loc[df3["Risk"] != "Low", "Transactions"].sum())
            st.caption(
                f"{risky} of {len(rows)} transactions ({risky / len(rows):.0%}) touch a Critical or Medium "
                f"account. A transaction takes the risk of its riskier account; accounts new to Phase 2 count as Low."
            )

    # ---- Q4: activity over time ----
    with bot_r:
        with st.container(border=True):
            st.markdown("**Q4 · When does activity spike?**")
            daily = [d for d in daily_activity(rows)]
            df4 = pd.DataFrame([{"Day": d["date"], "Transactions": d["count"], "Value (₹)": d["value"]}
                                for d in daily])
            df4["Day"] = pd.to_datetime(df4["Day"], errors="coerce")
            df4 = df4.dropna(subset=["Day"])
            if df4.empty:
                st.info("No valid dates to chart.")
            else:
                st.altair_chart(
                    alt.Chart(df4).mark_line(point=True, color="#60a5fa").encode(
                        x=alt.X("Day:T", title="Day"),
                        y=alt.Y("Transactions:Q", title="Transactions per day"),
                        tooltip=[alt.Tooltip("Day:T", format="%d %b %Y"), "Transactions",
                                 alt.Tooltip("Value (₹):Q", format=",.0f")],
                    ).properties(height=200),
                    use_container_width=True,
                )
                busiest, _ = merge_sort(daily, key=lambda d: d["count"], reverse=True)
                st.caption(f"Busiest day: {busiest[0]['date']} with {busiest[0]['count']} transactions "
                           f"(₹{busiest[0]['value']:,.0f}), found by sorting the days with merge sort.")

    review_ids = recommended_actions_panel(rows)

    # ---------------- detail table ----------------
    st.markdown("**Transaction details**")
    t1, t2 = st.columns([2, 2])
    sort_label = t1.selectbox("Sort the table by", ["Amount", "Date", "Transaction ID", "Risk"], key="p3d_sort")
    desc = t2.radio("Order", ["Largest first", "Smallest first"], horizontal=True, key="p3d_sort_order") == "Largest first"
    keyfn = {"Amount": lambda r: r["amount"], "Date": lambda r: r["date"],
             "Transaction ID": lambda r: r["txn_id"], "Risk": lambda r: RISK_RANK[r["risk"]]}[sort_label]
    table_rows, _ = merge_sort(rows, key=keyfn, reverse=desc)
    st.dataframe(pd.DataFrame([{
        "ID": r["txn_id"], "Date": r["date"], "From": r["from_acc"], "To": r["to_acc"],
        "Amount": r["amount"], "Type": r["txn_type"], "Risk": r["risk"], "Source": r["origin"],
        "Review plan": "✔ Review" if r["txn_id"] in review_ids else "",
    } for r in table_rows]), use_container_width=True, hide_index=True, height=300)
    st.caption("“✔ Review” marks the transactions chosen by the Recommended action plan above.")


# ---------------------------------------------------------------
# PAGE: SEARCH & SORT  (real data + animations)
# ---------------------------------------------------------------

MERGE_STATE_COLORS = {
    "Waiting": "#6b7280", "Left half": "#60a5fa", "Right half": "#fb923c",
    "Just merged": "#facc15", "Sorted group": "#22c55e",
}
RACE_COLORS = {   # state: (box colour, text colour)
    "Not checked yet": ("#6b7280", "#0e1117"), "Still possible": ("#60a5fa", "#0e1117"),
    "Checking now": ("#facc15", "#0e1117"), "Ruled out": ("#1e293b", "#e5e7eb"),
    "Found it": ("#22c55e", "#0e1117"),
}


def amount_bars(values, title):
    df = pd.DataFrame({"Position": list(range(1, len(values) + 1)), "Amount": values})
    return alt.Chart(df).mark_bar(color="#60a5fa").encode(
        x=alt.X("Position:O", title="Transaction (position in the list)", axis=alt.Axis(labels=False, ticks=False)),
        y=alt.Y("Amount:Q", title="Amount (₹)"),
        tooltip=["Position", "Amount"],
    ).properties(title=title, height=260)


def merge_frame_chart(frame, y_max):
    arr, lo, mid, hi = frame["array"], frame["lo"], frame["mid"], frame["hi"]
    groups = [r for r in frame["done_ranges"] if r[1] > r[0]]
    records = []
    for i, v in enumerate(arr):
        if frame["phase"] == "done":
            state = "Sorted group"
        elif frame["phase"] == "merge" and lo <= i <= hi:
            state = "Just merged"
        elif frame["phase"] == "split" and lo <= i <= mid:
            state = "Left half"
        elif frame["phase"] == "split" and mid < i <= hi:
            state = "Right half"
        elif any(a <= i <= b for a, b in groups):
            state = "Sorted group"
        else:
            state = "Waiting"
        records.append({"Position": i + 1, "Amount": v, "State": state})
    df = pd.DataFrame(records)
    y_scale = alt.Scale(domain=[0, y_max])
    base = alt.Chart(df).encode(x=alt.X("Position:O", title="Position in the list", axis=alt.Axis(labelAngle=0)))
    bars = base.mark_bar().encode(
        y=alt.Y("Amount:Q", title="Amount (₹)", scale=y_scale),
        color=alt.Color("State:N", scale=alt.Scale(domain=list(MERGE_STATE_COLORS),
                                                   range=list(MERGE_STATE_COLORS.values())),
                        legend=alt.Legend(title=None, orient="bottom")),
        tooltip=["Position", "Amount", "State"],
    )
    labels = base.mark_text(dy=-8, fontSize=12, color="#9ca3af").encode(
        y=alt.Y("Amount:Q", scale=y_scale), text=alt.Text("Amount:Q", format=",.0f"))
    return (bars + labels).properties(height=300)


def race_frame_df(vals, lin_idx, lin_cmps, trace, bin_idx, bin_cmps, step):
    records = []

    def add(algo, i, state):
        records.append({"Algorithm": algo, "pos": i, "value": vals[i], "label": f"{vals[i]:,.0f}",
                        "state": state, "text_color": RACE_COLORS[state][1]})

    for i in range(len(vals)):                                   # linear search
        if step == 0:
            state = "Not checked yet"
        elif step <= lin_cmps:
            state = "Ruled out" if i < step - 1 else ("Checking now" if i == step - 1 else "Not checked yet")
        else:
            if lin_idx != -1:
                state = "Found it" if i == lin_idx else ("Ruled out" if i < lin_idx else "Not checked yet")
            else:
                state = "Ruled out"
        add("Linear search", i, state)

    for i in range(len(vals)):                                   # binary search
        if step == 0:
            state = "Not checked yet"
        elif step <= bin_cmps:
            t = trace[step - 1]
            if i < t["low"] or i > t["high"]:
                state = "Ruled out"
            else:
                state = "Checking now" if i == t["mid"] else "Still possible"
        else:
            if bin_idx != -1:
                last = trace[-1]
                if i == bin_idx:
                    state = "Found it"
                else:
                    state = "Ruled out" if (i < last["low"] or i > last["high"]) else "Still possible"
            else:
                state = "Ruled out"
        add("Binary search", i, state)
    return pd.DataFrame(records)


def race_chart(df):
    algos = ["Linear search", "Binary search"]
    base = alt.Chart(df).encode(x=alt.X("pos:O", axis=None), y=alt.Y("Algorithm:N", title=None, sort=algos))
    boxes = base.mark_rect(stroke="#0e1117", strokeWidth=3).encode(
        color=alt.Color("state:N", scale=alt.Scale(domain=list(RACE_COLORS),
                                                   range=[c[0] for c in RACE_COLORS.values()]),
                        legend=alt.Legend(title=None, orient="bottom")),
        tooltip=["Algorithm", "value", "state"],
    )
    texts = base.mark_text(fontSize=12).encode(text="label:N", color=alt.Color("text_color:N", scale=None))
    return (boxes + texts).properties(height=150)


def race_message(step, vals, target, lin_idx, lin_cmps, trace, bin_idx, bin_cmps):
    if step == 0:
        return f"Looking for ₹{target:,.0f} among {len(vals)} sorted amounts. Press Play or Next step."
    if step <= lin_cmps:
        v = vals[step - 1]
        lin = f"Linear: box {step} holds ₹{v:,.0f} → " + ("FOUND it." if step - 1 == lin_idx else "not it, move to the next box.")
    else:
        lin = "Linear: finished — " + (f"found after {lin_cmps} checks." if lin_idx != -1 else f"not found after {lin_cmps} checks.")
    if step <= bin_cmps:
        t = trace[step - 1]
        binm = (f"Binary: middle of boxes {t['low'] + 1}–{t['high'] + 1} holds ₹{t['value at mid']:,.0f} → "
                f"{t['decision']}.")
    else:
        binm = "Binary: finished — " + (f"found after {bin_cmps} checks." if bin_idx != -1 else f"not found after {bin_cmps} checks.")
    done = ""
    if step > max(lin_cmps, bin_cmps):
        done = f"  RESULT: linear needed {lin_cmps} checks, binary needed {bin_cmps}."
    return lin + "  |  " + binm + done


def merge_sort_section(rows):
    st.markdown("### Merge sort on the real transactions")
    descending = st.radio("Order", ["Ascending", "Descending"], horizontal=True, key="p3_sort_order") == "Descending"
    sorted_rows, sort_cmps = merge_sort(rows, key=lambda r: r["amount"], reverse=descending)
    m1, m2, m3 = st.columns(3)
    m1.metric("Records sorted", len(rows))
    m2.metric("Comparisons made", sort_cmps)
    m3.metric("Worst case (n·log₂n)", int(len(rows) * max(len(rows), 2).bit_length()))

    cap = 300
    a, b = st.columns(2)
    with a:
        st.altair_chart(amount_bars([r["amount"] for r in rows[:cap]], "Before: original order"),
                        use_container_width=True)
    with b:
        st.altair_chart(amount_bars([r["amount"] for r in sorted_rows[:cap]],
                                    f"After: merge sorted ({'largest' if descending else 'smallest'} first)"),
                        use_container_width=True)
    with st.expander("Show the first 8 rows before and after"):
        e1, e2 = st.columns(2)
        e1.dataframe(rows_to_table(rows, 8), use_container_width=True, hide_index=True)
        e2.dataframe(rows_to_table(sorted_rows, 8), use_container_width=True, hide_index=True)

    st.markdown("### Watch merge sort work, step by step")
    n_demo = st.slider("How many transactions to sort in the demo", 4, 12, 8, key="p3_demo_n")
    values = [int(round(r["amount"])) for r in rows[:n_demo]]
    frames, demo_cmps = merge_sort_frames(values)
    sig = (n_demo, tuple(values))
    if st.session_state.get("p3_ms_sig") != sig:
        st.session_state.p3_ms_sig = sig
        st.session_state.p3_ms_step = 0
        st.session_state.p3_ms_playing = False
    last = len(frames) - 1
    step = min(st.session_state.get("p3_ms_step", 0), last)
    st.altair_chart(merge_frame_chart(frames[step], max(values) * 1.2 if values else 1),
                    use_container_width=True)
    st.info(f"Step {step} of {last} — {frames[step]['message']}")
    play_controls("p3_ms", last)
    st.caption(
        "Blue and orange = the two halves about to be merged · gold = the merged result · green = groups "
        "that are already sorted. Merge sort keeps merging neighbouring groups until the whole list is one "
        f"sorted group ({demo_cmps} comparisons for these {n_demo} values)."
    )


def search_section(rows):
    st.markdown("### Linear search vs binary search on the real transactions")
    search_label = st.radio("Search by", ["Transaction ID", "Amount"], horizontal=True, key="p3_search_field")
    is_id = search_label == "Transaction ID"
    key_fn = (lambda r: r["txn_id"]) if is_id else (lambda r: round(r["amount"], 2))
    by_key = {}
    for r in rows:
        by_key.setdefault(key_fn(r), r)
    existing, _ = merge_sort(list(by_key))               # unique values, smallest first
    type_own = "__type_my_own__"

    def option_label(v):
        if v == type_own:
            return "✏ Type my own value…"
        r = by_key[v]
        return f"{v}  ·  ₹{r['amount']:,.0f}  ·  {r['txn_type']}" if is_id else f"₹{v:,.2f}  ·  T{r['txn_id']}"

    kind = "id" if is_id else "amount"
    pick = st.selectbox(
        f"{search_label} to find — pick one from your data, or choose “Type my own value”",
        existing + [type_own], index=len(existing) // 2, format_func=option_label, key=f"p3_search_pick_{kind}",
    )
    if pick == type_own:
        target_text = st.text_input("Type the value (one that is not in the data shows the “not found” case)",
                                    key=f"p3_search_typed_{kind}")
        if not target_text.strip():
            st.info("Type a value above to search.")
            return
        try:
            target = int(target_text) if is_id else round(float(target_text.replace(",", "")), 2)
        except ValueError:
            st.error(f"'{target_text}' is not a valid {search_label.lower()}.")
            return
    else:
        target = pick
        target_text = str(target) if is_id else f"₹{target:,.2f}"

    lin_idx, lin_cmps = linear_search(rows, target, key=key_fn)
    sorted_for_search, prep_cmps = merge_sort(rows, key=key_fn)
    bin_idx, bin_cmps, trace = binary_search(sorted_for_search, target, key=key_fn)

    k1, k2, k3 = st.columns(3)
    k1.metric("Linear search comparisons", lin_cmps)
    k2.metric("Binary search comparisons", bin_cmps)
    k3.metric("One-time sort before binary search", prep_cmps)

    if lin_idx == -1:
        st.error(f"{search_label} {target_text} was not found (both searches agree).")
    else:
        st.success(f"Found {search_label.lower()} {target_text}.")
        r1, r2 = st.columns(2)
        with r1:
            st.caption(f"Linear search found it at position {lin_idx + 1} of the unsorted list")
            st.dataframe(rows_to_table([rows[lin_idx]]), use_container_width=True, hide_index=True)
        with r2:
            st.caption(f"Binary search found it at position {bin_idx + 1} of the sorted list")
            st.dataframe(rows_to_table([sorted_for_search[bin_idx]]), use_container_width=True, hide_index=True)
        if not is_id:
            st.caption("Several transactions can share an amount, so the two searches may land on different matching rows.")

    cmp_df = pd.DataFrame({"Search": ["Linear search", "Binary search"], "Comparisons": [lin_cmps, bin_cmps]})
    x_scale = alt.Scale(domain=[0, max(lin_cmps, bin_cmps, 1) * 1.15])
    order = ["Linear search", "Binary search"]
    bars = alt.Chart(cmp_df).mark_bar().encode(
        x=alt.X("Comparisons:Q", title="Comparisons needed", scale=x_scale),
        y=alt.Y("Search:N", title=None, sort=order),
        color=alt.Color("Search:N", scale=alt.Scale(domain=order, range=["#fb923c", "#22c55e"]), legend=None))
    labels = alt.Chart(cmp_df).mark_text(align="left", dx=5, fontSize=14, color="#9ca3af").encode(
        x=alt.X("Comparisons:Q", scale=x_scale), y=alt.Y("Search:N", sort=order), text="Comparisons:Q")
    st.altair_chart((bars + labels).properties(height=120), use_container_width=True)
    with st.expander("Binary search, step by step (low / high / mid)"):
        st.dataframe(pd.DataFrame(trace), use_container_width=True, hide_index=True)
    st.caption(
        "Binary search only works on SORTED data, which is why the list is merge-sorted first (paid once). "
        "After that every step throws away half of what is left, so it needs about log₂(n) comparisons "
        "instead of up to n."
    )

    # ---------------- the race ----------------
    st.markdown("### Watch the two searches race")
    by_amount, _ = merge_sort(rows, key=lambda r: round(r["amount"], 2))
    n = len(by_amount)
    count = min(16, n)
    picks = [round(i * (n - 1) / max(count - 1, 1)) for i in range(count)]
    vals = [round(by_amount[i]["amount"], 2) for i in picks]
    labels_ = [f"₹{v:,.0f}" for v in vals] + ["a value that is NOT in the list"]
    target_label = st.selectbox(f"Amount to find in these {count} sorted amounts (taken evenly from your data)",
                                labels_, index=min(11, len(vals) - 1), key="p3_race_target")
    race_target = vals[labels_.index(target_label)] if target_label != labels_[-1] else max(vals) + 1
    lin_i, lin_c = linear_search(vals, race_target)
    bin_i, bin_c, race_trace = binary_search(vals, race_target)
    total_steps = max(lin_c, bin_c) + 1

    sig = (tuple(vals), race_target)
    if st.session_state.get("p3_race_sig") != sig:
        st.session_state.p3_race_sig = sig
        st.session_state.p3_race_step = 0
        st.session_state.p3_race_playing = False
    step = min(st.session_state.get("p3_race_step", 0), total_steps)
    st.altair_chart(race_chart(race_frame_df(vals, lin_i, lin_c, race_trace, bin_i, bin_c, step)),
                    use_container_width=True)
    st.info(race_message(step, vals, race_target, lin_i, lin_c, race_trace, bin_i, bin_c))
    play_controls("p3_race", total_steps)


def page_search_sort():
    st.title("Searching & Sorting")
    data = get_phase3_data()
    rows = data["rows"]
    if data["error"]:
        st.warning(data["error"])
    if not rows:
        st.info("No transactions to work with.")
        return
    st.caption(f"Working on {len(rows)} transactions (main dataset + cleaned new batch).")
    section = st.radio("Section", ["🔀 Merge Sort", "🔍 Searching"], horizontal=True,
                       key="p3_section", label_visibility="collapsed")
    if section == "🔀 Merge Sort":
        merge_sort_section(rows)
    else:
        search_section(rows)


# ---------------------------------------------------------------
# PAGE: PRIORITY REVIEW (HEAP)
# ---------------------------------------------------------------

def build_heap_dot(heap_items):
    """Draws the heap as a tree. heap_items = [(priority, FlaggedItem)] in
    array order: node i has children 2i+1 and 2i+2."""
    lines = [
        "digraph H {",
        '  rankdir=TB; bgcolor="transparent"; nodesep=0.5; ranksep=0.6; pad=0.2;',
        '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=12,'
        '        margin="0.14,0.08", fontcolor="#0e1117"];',
        '  edge [color="#9ca3af", penwidth=1.3];',
    ]
    for i, (priority, item) in enumerate(heap_items):
        txn = item.transaction
        fill = get_risk_color("Critical") if priority[0] >= 2 else (
            get_risk_color("Medium") if priority[0] == 1 else "#94a3b8")
        prefix = "NEXT\\n" if i == 0 else ""
        border, pw = ("#facc15", 4) if i == 0 else ("#0e1117", 1)
        lines.append(
            f'  h{i} [label="{prefix}T{txn.txn_id}\\n{item.rule_triggered}\\n₹{txn.amount:,.0f}", '
            f'fillcolor="{fill}", color="{border}", penwidth={pw}];'
        )
    for i in range(len(heap_items)):
        for child in (2 * i + 1, 2 * i + 2):
            if child < len(heap_items):
                lines.append(f"  h{i} -> h{child};")
    lines.append("}")
    return "\n".join(lines)


def page_priority_review():
    st.title("Priority Review — Heap-Based Queue")
    st.caption(
        "The normal Review Queue is first-come-first-served. A max-heap lets the investigator "
        "always pull the most urgent case first: Large Amount cases before Structuring cases, "
        "bigger amounts first, ties in arrival order."
    )

    items = st.session_state.review_queue.show_all()      # read only — the real queue is not changed
    if not items:
        st.info("The review queue is empty — nothing to prioritise.")
        return

    def fresh_heap():
        h = MaxHeap()
        for it in items:
            h.push(review_priority(it.rule_triggered, it.transaction.amount), it)
        return h

    all_heap = fresh_heap()
    priority_order = []
    while len(all_heap):
        priority_order.append(all_heap.pop()[1])

    if "p3_heap_pops" not in st.session_state:
        st.session_state.p3_heap_pops = 0
    pops = min(st.session_state.p3_heap_pops, len(items))

    heap = fresh_heap()
    extracted = [heap.pop()[1] for _ in range(pops)]

    c1, c2, c3 = st.columns(3)
    c1.metric("Cases waiting", len(items))
    c2.metric("FIFO would review first", f"T{items[0].transaction.txn_id}")
    c3.metric("Heap reviews first", f"T{priority_order[0].transaction.txn_id}")

    def table(case_list):
        return pd.DataFrame([{
            "#": n + 1, "Case": f"T{it.transaction.txn_id}", "Rule": it.rule_triggered,
            "Amount": it.transaction.amount,
        } for n, it in enumerate(case_list)])

    t1, t2 = st.columns(2)
    with t1:
        st.markdown("**FIFO order (current Review Queue)**")
        st.dataframe(table(items), use_container_width=True, hide_index=True)
    with t2:
        st.markdown("**Priority order (heap)**")
        st.dataframe(table(priority_order), use_container_width=True, hide_index=True)

    st.markdown("### 🌳 The heap, as a tree")
    st.caption(
        "Every parent has a priority at least as high as its children, so the root is always the "
        "next case to review. Removing the root moves the last case up and sifts it down — O(log n)."
    )
    b1, b2, b3 = st.columns([1, 1, 2])
    if b1.button("⬇ Extract highest priority", use_container_width=True, key="p3_heap_extract",
                 disabled=pops >= len(items)):
        st.session_state.p3_heap_pops = pops + 1
        st.rerun()
    if b2.button("↻ Reset", use_container_width=True, key="p3_heap_reset"):
        st.session_state.p3_heap_pops = 0
        st.rerun()

    if len(heap):
        with st.container(border=True):
            st.graphviz_chart(build_heap_dot(heap.as_list()), use_container_width=len(heap) >= 7)
        st.code("heap array: [" + ", ".join(f"T{it.transaction.txn_id}" for _, it in heap.as_list()) + "]",
                language=None)
    else:
        st.success("Heap is empty — every case has been reviewed.")

    if extracted:
        st.markdown("**Reviewed so far (in the order they were extracted)**")
        st.dataframe(table(extracted), use_container_width=True, hide_index=True)


# ===================================================================
# PHASE 4 — DECISION SUPPORT (dynamic programming)
# All logic lives in finguard_phase_4.py; this is only the interface.
# ===================================================================

def rows_with_risk(rows):
    """Adds each transaction's risk: the riskier of its two accounts (Phase 2)."""
    return [{**r, "risk": worst_risk(account_risk(r["from_acc"]), account_risk(r["to_acc"]))} for r in rows]


def build_review_cases(rows, max_cases, critical_minutes, medium_minutes):
    """Open cases = transactions touching a Critical or Medium account.
    value = amount at stake; minutes = an assumption based on the risk."""
    cases = [{
        "id": r["txn_id"], "value": r["amount"], "risk": r["risk"],
        "minutes": critical_minutes if r["risk"] == "Critical" else medium_minutes,
        "from": r["from_acc"], "to": r["to_acc"],
    } for r in rows if r["risk"] in ("Critical", "Medium")]
    ranked, _ = merge_sort(cases, key=lambda c: c["value"], reverse=True)
    return ranked[:max_cases], len(cases)


def cases_table(cases):
    return pd.DataFrame([{
        "Case": f"T{c['id']}", "Risk": c["risk"], "From": c["from"], "To": c["to"],
        "Amount at stake (₹)": c["value"], "Review minutes": c["minutes"],
    } for c in cases])


def reset_animation_if_changed(prefix, signature):
    if st.session_state.get(f"{prefix}_sig") != signature:
        st.session_state[f"{prefix}_sig"] = signature
        st.session_state[f"{prefix}_step"] = 0
        st.session_state[f"{prefix}_playing"] = False


def plan_decision_card(plan, cases, budget):
    total = sum(c["value"] for c in cases)
    chosen = plan["chosen"]
    st.success(
        f"✅ **Decision:** review {len(chosen)} of the {len(cases)} open cases — {plan['used']} of {budget} "
        f"minutes — covering ₹{plan['value']:,.0f}, which is {plan['value'] / total:.0%} of the ₹{total:,.0f} "
        f"at stake. No other plan within {budget} minutes covers more."
    )
    if chosen:
        st.dataframe(cases_table(chosen), use_container_width=True, hide_index=True)


def dp_frame_chart(cases, plan, rows_filled, show_path):
    table, unit, cap = plan["table"], plan["unit"], plan["cap"]
    row_labels = ["no cases"] + [f"T{c['id']}" for c in cases]
    minutes = [w * unit for w in range(cap + 1)]
    max_value = max((v for row in table for v in row), default=1) or 1
    grid, filled = [], []
    for i in range(len(cases) + 1):
        for w in range(cap + 1):
            grid.append({"Row": row_labels[i], "Minutes": w * unit})
            if i <= rows_filled:
                v = table[i][w]
                filled.append({"Row": row_labels[i], "Minutes": w * unit, "Best value (₹)": v,
                               "label": f"{v / 1000:.0f}k"})
    x = alt.X("Minutes:O", sort=minutes, title="Time available (minutes)", axis=alt.Axis(labelAngle=0))
    y = alt.Y("Row:N", sort=row_labels, title="Cases considered so far")
    layers = [alt.Chart(pd.DataFrame(grid)).mark_rect(color="#1f2937", stroke="#0e1117", strokeWidth=1).encode(x=x, y=y)]
    heat_df = pd.DataFrame(filled)
    layers.append(alt.Chart(heat_df).mark_rect(stroke="#0e1117", strokeWidth=1).encode(
        x=x, y=y,
        color=alt.Color("Best value (₹):Q", scale=alt.Scale(domain=[0, max_value], range=["#1f2937", "#22c55e"]),
                        legend=None),
        tooltip=["Row", "Minutes", alt.Tooltip("Best value (₹):Q", format=",.0f")],
    ))
    layers.append(alt.Chart(heat_df).mark_text(fontSize=11, color="#e5e7eb").encode(x=x, y=y, text="label:N"))
    if show_path:
        path_df = pd.DataFrame([{"Row": row_labels[i], "Minutes": w * unit} for i, w in plan["path"]])
        layers.append(alt.Chart(path_df).mark_rect(fillOpacity=0, stroke="#facc15", strokeWidth=3).encode(x=x, y=y))
    chart = layers[0]
    for layer in layers[1:]:
        chart = chart + layer
    return chart.properties(height=30 * (len(cases) + 1) + 50)


def dp_message(cases, plan, step):
    n = len(cases)
    if step == 0:
        return "Row 'no cases': with nothing to choose from, the best value is ₹0 at every time budget. Press Play or Next step."
    if step <= n:
        c = cases[step - 1]
        return (f"Row T{c['id']}: for every time budget, the best value is the better of SKIP it (copy the cell above) "
                f"or TAKE it (₹{c['value']:,.0f} + the best value with {c['minutes']} fewer minutes).")
    return (f"Traceback: start at the bottom-right cell and follow where the value changed. That shows which cases "
            f"to take: {len(plan['chosen'])} cases worth ₹{plan['value']:,.0f} (the gold outline is the path).")


def page_decision_support():
    st.title("Decision Support — Optimal Review Plan")
    st.caption("An investigator has limited time and a pile of flagged transactions. Dynamic programming decides "
               "which cases to review so the most value is covered.")
    data = get_phase3_data()
    if data["error"]:
        st.warning(data["error"])
    rows = rows_with_risk(data["rows"])

    with st.expander("Why dynamic programming?"):
        st.markdown(
            "- **The problem:** choose cases to review so the total amount at stake is as large as possible, without "
            "going over the time limit. Each case is taken whole or not at all (a 0/1 knapsack problem).\n"
            "- **Dynamic programming** solves small versions first (fewer cases, less time), stores every answer in "
            "a table and builds the final answer from them. It always finds the **best** plan.\n"
            "- It is fast: about *cases × time units* steps. Checking every combination of cases would take 2ⁿ steps, "
            "and a quick 'best value per minute first' rule can miss the best combination."
        )

    with st.container(border=True):
        st.markdown("**The problem:** a shift has limited minutes. Each open case is worth the amount at stake and "
                    "takes time to review. Which cases should be reviewed?")
        s1, s2 = st.columns(2)
        budget = s1.slider("Time budget for the shift (minutes)", 60, 360, 180, step=15, key="p4_budget")
        n_cases = s2.slider("Open cases to choose from (largest first)", 6, 12, 10, key="p4_n_cases")
        with st.expander("Assumptions: minutes needed to review one case"):
            a1, a2 = st.columns(2)
            critical_min = a1.number_input("Critical case (minutes)", 15, 120, 45, step=15, key="p4_crit_min")
            medium_min = a2.number_input("Medium case (minutes)", 15, 120, 30, step=15, key="p4_med_min")
            st.caption("Review time is not part of the transaction data, so these are assumptions you can change. "
                       "Open cases = transactions touching a Critical or Medium account (Phase 2 risk).")
    cases, total_open = build_review_cases(rows, n_cases, critical_min, medium_min)
    if not cases:
        st.info("There are no Critical or Medium cases to plan.")
        return
    with st.expander(f"The {len(cases)} cases being planned (largest of {total_open} open cases)"):
        st.dataframe(cases_table(cases), use_container_width=True, hide_index=True)

    plan = knapsack_review_plan(cases, budget)
    last = len(cases) + 1
    reset_animation_if_changed("p4_dp", ("dp", budget, tuple((c["id"], c["minutes"]) for c in cases)))
    step = min(st.session_state.get("p4_dp_step", 0), last)

    st.markdown("### The table, filled step by step")
    st.altair_chart(dp_frame_chart(cases, plan, min(step, len(cases)), step > len(cases)), use_container_width=True)
    st.info(dp_message(cases, plan, step))
    play_controls("p4_dp", last)
    st.caption("Each cell shows the best value (₹ thousands) reachable with the cases in its row and the time in its "
               "column. The bottom-right cell is the answer.")
    if step >= last:
        plan_decision_card(plan, cases, budget)


def recommended_actions_panel(rows):
    """Decision/result display on the dashboard: the optimal review plan
    (dynamic programming) for the transactions currently shown by the slicers.
    Returns the set of transaction IDs that are in the plan."""
    with st.container(border=True):
        st.markdown("**Recommended action** — optimal review plan (dynamic programming) for the filtered transactions")
        cases, _ = build_review_cases(rows, 10, 45, 30)
        if not cases:
            st.caption("No Critical or Medium cases in the current selection, so there is nothing to plan.")
            return set()
        shift = 180
        plan = knapsack_review_plan(cases, shift)
        chosen_ids = {c["id"] for c in plan["chosen"]}
        total = sum(c["value"] for c in cases)

        left, right = st.columns([3, 2])
        with left:
            df = pd.DataFrame([{
                "Case": f"T{c['id']}", "Amount at stake (₹)": c["value"], "Minutes": c["minutes"],
                "Decision": "Review" if c["id"] in chosen_ids else "Left out (no time)",
            } for c in cases])
            st.altair_chart(
                alt.Chart(df).mark_bar().encode(
                    x=alt.X("Amount at stake (₹):Q", title="Amount at stake (₹)"),
                    y=alt.Y("Case:N", sort=[f"T{c['id']}" for c in cases], title=None),
                    color=alt.Color("Decision:N", scale=alt.Scale(domain=["Review", "Left out (no time)"],
                                                                  range=["#22c55e", "#6b7280"]),
                                    legend=alt.Legend(title=None, orient="bottom")),
                    tooltip=["Case", alt.Tooltip("Amount at stake (₹):Q", format=",.0f"), "Minutes", "Decision"],
                ).properties(height=28 * len(cases) + 60),
                use_container_width=True,
            )
        with right:
            st.metric("Cases to review", f"{len(plan['chosen'])} of {len(cases)}")
            st.metric("Money covered", f"₹{plan['value']:,.0f}")
            st.caption(f"{plan['value'] / total:.0%} of the ₹{total:,.0f} at stake in these {len(cases)} open cases.")
            st.progress(min(plan["used"] / shift, 1.0))
            st.caption(f"{plan['used']} of {shift} shift minutes used.")
        if len(plan["chosen"]) == len(cases):
            st.caption("Every open case fits in the shift, so all of them are reviewed. Widen the slicers to see the "
                       "algorithm have to choose between cases.")
        else:
            st.caption("Green = review, grey = left out because the shift runs out of time. Open Decision Support to "
                       "see how the plan is found.")
    return chosen_ids


# ===================================================================
# ROUTER
# ===================================================================

PAGES = {
    "Dashboard": page_dashboard,
    "Transactions": page_transactions,
    "Rule Engine": page_rule_engine,
    "Fraud Detection": page_fraud_detection,
    "Review Queue": page_review_queue,
    "Transaction Graph": page_transaction_graph,
    "DFS Analysis": page_dfs_analysis,
    "Risk Classification": page_risk_classification,
    "Account Lookup": page_account_lookup,
    "Data Cleaning": page_data_cleaning,
    "Analytics Dashboard": page_analytics_dashboard,
    "Search & Sort": page_search_sort,
    "Priority Review": page_priority_review,
    "Decision Support": page_decision_support,
}

PAGES.get(page, page_dashboard)()