"""
FinGuard — Phase 1: Core Data Handling using Linear Structures
"""
import csv
import os


class Transaction:
    def __init__(self, txn_id, from_acc, to_acc, amount, date, txn_type):
        self.txn_id = txn_id
        self.from_acc = from_acc
        self.to_acc = to_acc
        self.amount = amount
        self.date = date
        self.txn_type = txn_type

    def __repr__(self):
        return (f"T{self.txn_id}: {self.from_acc} -> {self.to_acc} "
                f"| Rs.{self.amount} | {self.date} | {self.txn_type}")


class Node:
    def __init__(self, transaction):
        self.transaction = transaction
        self.next = None


class TransactionLinkedList:
    def __init__(self):
        self.head = None
        self.tail = None

    def append(self, transaction):
        new_node = Node(transaction)
        if self.head is None:
            self.head = new_node
            self.tail = new_node
        else:
            self.tail.next = new_node
            self.tail = new_node

    def delete(self, txn_id):
        """
        Removes the node whose transaction has this txn_id.
        Returns True if something was removed, False if not found.
        """
        prev = None
        current = self.head
        while current is not None:
            if current.transaction.txn_id == txn_id:
                if prev is None:
                    self.head = current.next
                else:
                    prev.next = current.next
                if current is self.tail:
                    self.tail = prev
                return True
            prev = current
            current = current.next
        return False

    def traverse_iterative(self):
        result = []
        current = self.head
        while current is not None:
            result.append(current.transaction)
            current = current.next
        return result

    def traverse_recursive(self, node=None, result=None):
        if result is None:
            result = []
            node = self.head
        if node is None:
            return result
        result.append(node.transaction)
        return self.traverse_recursive(node.next, result)


class Stack:
    def __init__(self):
        self.items = []

    def push(self, item):
        self.items.append(item)

    def pop(self):
        return self.items.pop()

    def peek(self):
        return self.items[-1]

    def is_empty(self):
        return len(self.items) == 0


PRECEDENCE = {'>': 3, '<': 3, '=': 3, 'AND': 2, 'OR': 1}


def infix_to_postfix(tokens):
    output = []
    op_stack = Stack()
    for token in tokens:
        if token in PRECEDENCE:
            while (not op_stack.is_empty() and
                   PRECEDENCE.get(op_stack.peek(), 0) >= PRECEDENCE[token]):
                output.append(op_stack.pop())
            op_stack.push(token)
        else:
            output.append(token)
    while not op_stack.is_empty():
        output.append(op_stack.pop())
    return output


def evaluate_postfix(postfix_tokens, transaction):
    eval_stack = Stack()
    for token in postfix_tokens:
        if token in PRECEDENCE:
            right = eval_stack.pop()
            left = eval_stack.pop()
            left_val = transaction.amount if left == 'Amount' else left
            right_val = float(right) if str(right).replace('.', '', 1).isdigit() else right
            if token == '>':
                result = left_val > right_val
            elif token == '<':
                result = left_val < right_val
            elif token == '=':
                result = left_val == right_val
            elif token == 'AND':
                result = bool(left) and bool(right)
            elif token == 'OR':
                result = bool(left) or bool(right)
            eval_stack.push(result)
        else:
            eval_stack.push(token)
    return eval_stack.pop()


def check_large_amount_rule(transaction, threshold=50000):
    infix_tokens = ['Amount', '>', str(threshold)]
    postfix_tokens = infix_to_postfix(infix_tokens)
    return evaluate_postfix(postfix_tokens, transaction)


def detect_structuring(all_transactions, sender_count_threshold=3, total_threshold=50000):
    incoming = {}
    for txn in all_transactions:
        incoming.setdefault(txn.to_acc, {})
        incoming[txn.to_acc][txn.from_acc] = incoming[txn.to_acc].get(txn.from_acc, 0) + txn.amount
    flagged_accounts = set()
    for account, senders in incoming.items():
        total = sum(senders.values())
        if len(senders) >= sender_count_threshold and total >= total_threshold:
            flagged_accounts.add(account)
    return flagged_accounts


class ReviewQueue:
    def __init__(self):
        self.items = []

    def enqueue(self, flagged_item):
        self.items.append(flagged_item)

    def dequeue(self):
        return self.items.pop(0)

    def is_empty(self):
        return len(self.items) == 0

    def show_all(self):
        return list(self.items)


class FlaggedItem:
    def __init__(self, transaction, rule_triggered):
        self.transaction = transaction
        self.rule_triggered = rule_triggered

    def __repr__(self):
        return f"[FLAGGED - {self.rule_triggered}] {self.transaction}"


def load_transactions_from_csv(filepath):
    transactions = []
    with open(filepath, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            transactions.append(Transaction(
                txn_id=int(row['TransactionID']),
                from_acc=row['FromAccount'],
                to_acc=row['ToAccount'],
                amount=float(row['Amount']),
                date=row['Date'],
                txn_type=row['TransactionType'],
            ))
    return transactions


# ---------------------------------------------------------------
# LIVE TRANSACTION SIMULATION
# For demonstrating insert/delete on the linked list with a
# realistic story: a new UPI-style payment attempt comes in. Most
# succeed (inserted permanently). Some fail due to a network issue
# (inserted, then immediately deleted - it never really happened).
# ---------------------------------------------------------------

import random
from datetime import date as _date


def generate_new_transaction(next_txn_id):
    """Creates one new, realistic-looking transaction for simulation."""
    sender = "CNEW" + str(random.randint(100000, 999999))
    receiver = "CNEW" + str(random.randint(100000, 999999))
    amount = round(random.uniform(500, 90000), 2)
    txn_type = random.choice(["TRANSFER", "PAYMENT", "CASH_OUT", "DEBIT"])
    today = _date.today().strftime("%Y-%m-%d")
    return Transaction(next_txn_id, sender, receiver, amount, today, txn_type)


def simulate_new_transaction(txn_list, next_txn_id, failure_chance=0.2):
    """
    Simulates one incoming payment attempt:
      1. A new transaction is generated and INSERTED into the linked list.
      2. With `failure_chance` probability, it's treated as a failed
         attempt (e.g. network issue) - it gets DELETED right away,
         since a failed payment never actually happened.
      3. If it succeeds, it stays in the list and gets checked against
         the Large Amount rule immediately.

    Returns a dict describing what happened, so a UI can display it:
      {transaction, success, flagged, reason}
    """
    txn = generate_new_transaction(next_txn_id)
    txn_list.append(txn)

    failed = random.random() < failure_chance

    if failed:
        txn_list.delete(txn.txn_id)
        return {
            "transaction": txn,
            "success": False,
            "flagged": False,
            "reason": "Network issue - payment attempt failed and was removed from the log",
        }

    flagged = check_large_amount_rule(txn)
    return {
        "transaction": txn,
        "success": True,
        "flagged": flagged,
        "reason": "Large Amount" if flagged else None,
    }

if __name__ == "__main__":
    csv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "transactions.csv")
    transactions = load_transactions_from_csv(csv_path)
    txn_list = TransactionLinkedList()
    for txn in transactions:
        txn_list.append(txn)

    print(f"Loaded {len(transactions)} transactions.")
    print("\n--- Testing new simulate_new_transaction ---")
    next_id = max(t.txn_id for t in transactions) + 1
    for i in range(3):
        result = simulate_new_transaction(txn_list, next_id + i)
        print(result)