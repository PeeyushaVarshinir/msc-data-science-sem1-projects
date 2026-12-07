"""
FinGuard — Phase 2: Structured Data Representation
=====================================================
Goal: classify accounts by risk (decision tree), enable fast account
lookup (BST), model the transaction network (graph), and detect
circular transfers using DFS.

This builds on Phase 1's data (same transactions.csv) — nothing here
replaces Phase 1, it adds a new layer on top of the same dataset.
"""
import os
from finguard import (
    load_transactions_from_csv,
    check_large_amount_rule,
    detect_structuring,
)


# ---------------------------------------------------------------
# 1. GRAPH — accounts as nodes, transactions as edges
# ---------------------------------------------------------------

class TransactionGraph:
    """Adjacency list: each account maps to a list of (to_account, amount, txn)."""
    def __init__(self):
        self.adjacency = {}

    def add_account(self, account):
        if account not in self.adjacency:
            self.adjacency[account] = []

    def add_transaction(self, txn):
        self.add_account(txn.from_acc)
        self.add_account(txn.to_acc)
        self.adjacency[txn.from_acc].append((txn.to_acc, txn.amount, txn))

    def get_neighbors(self, account):
        return self.adjacency.get(account, [])

    def build_from_transactions(self, transactions):
        for txn in transactions:
            self.add_transaction(txn)


# ---------------------------------------------------------------
# 2. DFS — circular transfer detection
# ---------------------------------------------------------------

def find_circular_transfers(graph, start_account, max_depth=6):
    """
    DFS from start_account. If we ever come back to start_account
    through a chain of transfers, that's a circular transfer.
    Returns a list of cycles, each cycle is a list of accounts
    forming the loop (e.g. [A, B, C, A]).
    """
    cycles_found = []

    def dfs(current, path, depth):
        if depth > max_depth:
            return
        for neighbor, amount, txn in graph.get_neighbors(current):
            if neighbor == start_account and len(path) > 1:
                cycles_found.append(path + [neighbor])
            elif neighbor not in path:  # avoid re-visiting (keeps this a simple path search)
                dfs(neighbor, path + [neighbor], depth + 1)

    dfs(start_account, [start_account], 0)
    return cycles_found


def find_all_circular_transfers(graph):
    """Runs DFS from every account, returns unique cycles found (regardless of rotation)."""
    all_cycles = []
    seen = set()
    for account in graph.adjacency:
        cycles = find_circular_transfers(graph, account)
        for cycle in cycles:
            key = tuple(sorted(set(cycle)))  # unique accounts only, ignores rotation/start point
            if key not in seen:
                seen.add(key)
                all_cycles.append(cycle)
    return all_cycles


# ---------------------------------------------------------------
# 3. DECISION TREE — risk classification
# ---------------------------------------------------------------

class DecisionNode:
    """A question node. is_leaf=True means this node IS the answer (a risk label)."""
    def __init__(self, question=None, yes_branch=None, no_branch=None,
                 is_leaf=False, risk_label=None):
        self.question = question
        self.yes_branch = yes_branch
        self.no_branch = no_branch
        self.is_leaf = is_leaf
        self.risk_label = risk_label


def build_risk_decision_tree():
    """
    Fixed decision tree structure:

              Suspicious?
              /        \\
            No          Yes
            |            |
           Low      High Amount?
                     /        \\
                   No          Yes
                    |            |
                 Medium    Critical/High
    """
    high_amount_node = DecisionNode(
        question="high_amount",
        yes_branch=DecisionNode(is_leaf=True, risk_label="Critical"),
        no_branch=DecisionNode(is_leaf=True, risk_label="Medium"),
    )
    root = DecisionNode(
        question="suspicious",
        yes_branch=high_amount_node,
        no_branch=DecisionNode(is_leaf=True, risk_label="Low"),
    )
    return root


def classify_risk(tree_root, account_flags):
    """
    account_flags is a dict like {"suspicious": True, "high_amount": False}
    Walks the tree by answering each question until a leaf is reached.
    NOTE: this only follows ONE path (one account's answers) - it is
    classification, not a traversal. See the traverse_tree_* functions
    below for the actual "visit every node" tree traversals.
    """
    node = tree_root
    while not node.is_leaf:
        answer = account_flags.get(node.question, False)
        node = node.yes_branch if answer else node.no_branch
    return node.risk_label


# ---- Tree traversals -----------------------------------------
# All three visit EVERY node in the decision tree. The only difference
# is WHEN the current node is "visited" (recorded) relative to its
# children. Here "left" = the No branch and "right" = the Yes branch.
#
#   Pre-order  : Node -> Left (No)  -> Right (Yes)
#   In-order   : Left (No) -> Node  -> Right (Yes)
#   Post-order : Left (No) -> Right (Yes) -> Node
#
# Each function returns a list of strings, indented by depth so the
# tree shape is visible.

def _describe_node(node, indent, path_so_far):
    """Formats one node as a line of text (shared by all three traversals)."""
    if node.is_leaf:
        return (f"{indent}-> LEAF: {node.risk_label}  "
                f"(reached via: {path_so_far or 'root'})")
    return f"{indent}Question: '{node.question}'?"


def traverse_tree_preorder(node, depth=0, path_so_far=""):
    """
    Pre-order: visit the current node FIRST, then the no-branch,
    then the yes-branch.
    """
    lines = []
    indent = "  " * depth

    # 1. Visit the current node
    lines.append(_describe_node(node, indent, path_so_far))
    if node.is_leaf:
        return lines

    # 2. Left (No), then 3. Right (Yes)
    lines.extend(traverse_tree_preorder(
        node.no_branch, depth + 1, path_so_far + f"{node.question}=No, "))
    lines.extend(traverse_tree_preorder(
        node.yes_branch, depth + 1, path_so_far + f"{node.question}=Yes, "))
    return lines


def traverse_tree_inorder(node, depth=0, path_so_far=""):
    """
    In-order: visit the no-branch FIRST, then the current node,
    then the yes-branch.
    """
    lines = []
    indent = "  " * depth

    if node.is_leaf:
        lines.append(_describe_node(node, indent, path_so_far))
        return lines

    # 1. Left (No)
    lines.extend(traverse_tree_inorder(
        node.no_branch, depth + 1, path_so_far + f"{node.question}=No, "))
    # 2. Visit the current node (in the middle)
    lines.append(_describe_node(node, indent, path_so_far))
    # 3. Right (Yes)
    lines.extend(traverse_tree_inorder(
        node.yes_branch, depth + 1, path_so_far + f"{node.question}=Yes, "))
    return lines


def traverse_tree_postorder(node, depth=0, path_so_far=""):
    """
    Post-order: visit the no-branch, then the yes-branch, and the
    current node LAST (children always come before their parent).
    """
    lines = []
    indent = "  " * depth

    if node.is_leaf:
        lines.append(_describe_node(node, indent, path_so_far))
        return lines

    # 1. Left (No), then 2. Right (Yes)
    lines.extend(traverse_tree_postorder(
        node.no_branch, depth + 1, path_so_far + f"{node.question}=No, "))
    lines.extend(traverse_tree_postorder(
        node.yes_branch, depth + 1, path_so_far + f"{node.question}=Yes, "))
    # 3. Visit the current node (last)
    lines.append(_describe_node(node, indent, path_so_far))
    return lines


# ---------------------------------------------------------------
# 4. BST — fast account lookup by account ID
# ---------------------------------------------------------------

class BSTNode:
    def __init__(self, account_id, data):
        self.account_id = account_id
        self.data = data  # dict: risk label, flags, etc.
        self.left = None
        self.right = None


class AccountBST:
    def __init__(self):
        self.root = None

    def insert(self, account_id, data):
        self.root = self._insert(self.root, account_id, data)

    def _insert(self, node, account_id, data):
        if node is None:
            return BSTNode(account_id, data)
        if account_id < node.account_id:
            node.left = self._insert(node.left, account_id, data)
        elif account_id > node.account_id:
            node.right = self._insert(node.right, account_id, data)
        else:
            node.data = data  # update if already exists
        return node

    def search(self, account_id):
        current = self.root
        while current is not None:
            if account_id == current.account_id:
                return current.data
            current = current.left if account_id < current.account_id else current.right
        return None


# ---------------------------------------------------------------
# BUILD ACCOUNT RISK PROFILES (ties Phase 1 + Phase 2 together)
# ---------------------------------------------------------------

def build_account_profiles(transactions, graph):
    """
    For every account, work out:
      - suspicious: did it appear in a Large Amount, Structuring, or
                    Circular Transfer flag?
      - high_amount: was its largest involved transaction over the threshold?
    Returns a dict: account_id -> flags dict
    """
    profiles = {}

    def ensure(acc):
        if acc not in profiles:
            profiles[acc] = {"suspicious": False, "high_amount": False, "reasons": set()}

    # Large Amount (Phase 1 rule, reused here)
    for txn in transactions:
        ensure(txn.from_acc)
        ensure(txn.to_acc)
        if check_large_amount_rule(txn):
            profiles[txn.from_acc]["suspicious"] = True
            profiles[txn.from_acc]["high_amount"] = True
            profiles[txn.from_acc]["reasons"].add("Large Amount")
            profiles[txn.to_acc]["suspicious"] = True
            profiles[txn.to_acc]["high_amount"] = True
            profiles[txn.to_acc]["reasons"].add("Large Amount")

    # Structuring (Phase 1 rule, reused here)
    structuring_accounts = detect_structuring(transactions)
    for acc in structuring_accounts:
        ensure(acc)
        profiles[acc]["suspicious"] = True
        profiles[acc]["reasons"].add("Structuring Pattern")

    # Circular Transfer (Phase 2 — new, via graph + DFS)
    cycles = find_all_circular_transfers(graph)
    for cycle in cycles:
        for acc in cycle:
            ensure(acc)
            profiles[acc]["suspicious"] = True
            profiles[acc]["reasons"].add("Circular Transfer")

    return profiles, cycles


# ---------------------------------------------------------------
# DEMO / MAIN
# ---------------------------------------------------------------

def run_phase2_analysis(csv_path):
    lines = []
    transactions = load_transactions_from_csv(csv_path)

    # Build the graph
    graph = TransactionGraph()
    graph.build_from_transactions(transactions)
    lines.append(f"Graph built: {len(graph.adjacency)} accounts, "
                 f"{len(transactions)} transactions (edges).\n")

    # Build risk profiles (uses Phase 1 rules + new circular detection)
    profiles, cycles = build_account_profiles(transactions, graph)

    lines.append("=== Circular Transfers detected (via DFS) ===")
    if cycles:
        for cycle in cycles:
            lines.append("Loop: " + " -> ".join(cycle))
    else:
        lines.append("None found.")

    # Classify every account using the decision tree
    tree = build_risk_decision_tree()

    lines.append("\n=== Tree Traversal (pre-order) - Node, then No, then Yes ===")
    lines.extend(traverse_tree_preorder(tree))

    lines.append("\n=== Tree Traversal (in-order) - No, then Node, then Yes ===")
    lines.extend(traverse_tree_inorder(tree))

    lines.append("\n=== Tree Traversal (post-order) - No, then Yes, then Node ===")
    lines.extend(traverse_tree_postorder(tree))

    bst = AccountBST()
    for acc, flags in profiles.items():
        risk = classify_risk(tree, flags)
        bst.insert(acc, {"risk": risk, "reasons": sorted(flags["reasons"])})

    lines.append("\n=== Risk classification (via decision tree) ===")
    risk_order = {"Critical": 0, "Medium": 1, "Low": 2}
    for acc in sorted(profiles, key=lambda a: risk_order.get(
            classify_risk(tree, profiles[a]), 3)):
        data = bst.search(acc)
        if data["risk"] != "Low":
            reasons = ", ".join(data["reasons"]) if data["reasons"] else "-"
            lines.append(f"{acc}: {data['risk']}  (reasons: {reasons})")

    # Demo BST lookup
    sample_acc = next(iter(profiles))
    lines.append(f"\n=== BST lookup demo: searching for account {sample_acc} ===")
    result = bst.search(sample_acc)
    reasons_text = ", ".join(result["reasons"]) if result["reasons"] else "none - account is clean"
    lines.append(f"Found -> Risk: {result['risk']} | Reasons: {reasons_text}")

    return "\n".join(lines)


if __name__ == "__main__":
    csv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "transactions.csv")
    print(run_phase2_analysis(csv_path))