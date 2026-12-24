"""Count the refunds that each choice of idempotency key lets through.

No LLM is called. A scripted stand-in picks each tool call from the
conversation alone. It always tries again after a timeout and always reuses an
operation ID that it can see, and a real model may do neither. All four choices
of key go through the same commit code, on an in-memory SQLite database.
Run: python3 agent_idempotency.py
"""
import itertools
import json
import sqlite3

# fault: (title, [(what happens, refunds owed, reason the model gives next)])
SCENARIOS = {
    "resend": ("Same call, delivered twice", [
        ("HTTP client resends it", 1, "damaged"),
        ("agent restarts, replays it", 1, "damaged")]),
    "timeout": ("New call, same conversation", [
        ("model retries after timeout", 1, "damaged"),
        ("model retries, new wording", 1, "arrived damaged")]),
    "start over": ("New call, fresh conversation", [
        ("agent restarts, reruns turn", 1, "damaged"),
        ("customer asks in a new chat", 1, "damaged"),
        ("same, filed as a new reason", 1, "not as described"),
        ("a second $20 is really owed", 2, "damaged")])}
CHOICES = ("call ID", "arg hash", "op ID", "op+rule")
SCHEMA = """
CREATE TABLE refund (order_id TEXT, cents INTEGER);
CREATE TABLE operation (id TEXT PRIMARY KEY, order_id TEXT, cents INTEGER,
                        reason TEXT, repeat_approved_by TEXT, status TEXT);"""
RULE = """
CREATE UNIQUE INDEX one_unless_approved ON operation (order_id, reason)
WHERE repeat_approved_by IS NULL AND status <> 'expired';"""


class ToolServer:
    def __init__(self, choice, owed):
        self.choice, self.owed, self.numbers = choice, owed, itertools.count(1)
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(SCHEMA + (RULE if choice == "op+rule" else ""))

    def record(self, op_id, order_id, cents, reason, repeat_approved_by=None):
        """Save the intent. Returns 0 if its ID, or the rule, blocks it."""
        with self.db:
            return self.db.execute(
                "INSERT OR IGNORE INTO operation "
                "VALUES (?, ?, ?, ?, ?, 'prepared')",
                (op_id, order_id, cents, reason, repeat_approved_by)).rowcount

    def refund(self, *details):
        """The usual one-step tool, with its key worked out on arrival."""
        arguments = json.dumps(details)  # as a key, as good as their hash
        key = self.call_id if self.choice == "call ID" else arguments
        self.record(key, *details)
        return self.commit_refund(key)

    def prepare_refund(self, order_id, cents, reason):
        """Save the intent, return its ID (a real tool adds a summary)."""
        op_id = f"op_{next(self.numbers)}"
        saved = self.record(op_id, order_id, cents, reason)
        if not saved and self.owed > 1:  # a person says the second one is real
            saved = self.record(op_id, order_id, cents, reason, "a person")
        return op_id if saved else self.db.execute(
            "SELECT id FROM operation WHERE order_id = ? AND reason = ? "
            "ORDER BY status = 'refunded'",  # one still open comes first
            (order_id, reason)).fetchone()[0]

    def commit_refund(self, op_id):
        """Issue the refund once, however many times this is called."""
        with self.db:  # one transaction: both writes happen, or neither does
            claimed = self.db.execute(
                "UPDATE operation SET status = 'refunded' "
                "WHERE id = ? AND status = 'prepared'", (op_id,)).rowcount
            if claimed:
                self.db.execute(
                    "INSERT INTO refund SELECT order_id, cents "
                    "FROM operation WHERE id = ?", (op_id,))
        return self.get_refund(op_id)

    def get_refund(self, op_id):
        """Read-only lookup, safe to call at any time."""
        row = self.db.execute("SELECT status FROM operation WHERE id = ?",
                              (op_id,)).fetchone()
        return row[0] if row else "unknown operation, nothing refunded"


def scripted_model(chat, choice, reasons):
    """Pick the next tool call from the conversation alone."""
    if chat[-1] == "refunded":
        return None
    op_ids = [entry for entry in chat if entry.startswith("op_")]
    if op_ids:
        return "commit_refund", op_ids[-1]
    tool = "prepare_refund" if choice.startswith("op") else "refund"
    return tool, "order_1001", 2000, next(reasons)


def run(choice, fault, owed, next_reason):
    """Handle one request, and break something just after the money moves."""
    server, chat = ToolServer(choice, owed), ["$20 back please"]
    reasons = iter(["damaged", next_reason])
    while call := scripted_model(chat, choice, reasons):
        server.call_id = f"call_{next(server.numbers)}"
        result = getattr(server, call[0])(*call[1:])
        if result == "refunded" and fault:
            if fault == "resend":
                result = getattr(server, call[0])(*call[1:])
            elif fault == "timeout":
                result = "timed out"
            else:
                chat, result = [], "$20 back please"
            fault = None
        chat.append(result)
    issued, approved = server.db.execute(
        "SELECT (SELECT COUNT(*) FROM refund), COUNT(repeat_approved_by) "
        "FROM operation").fetchone()
    mark = " dup" if issued > owed else " lost" if issued < owed else ""
    return f"{issued}{mark}{'*' if approved else ''}"


if __name__ == "__main__":
    print("refunds issued".ljust(32) + "owed  " + "%-10s%-10s%-10s%s" % CHOICES)
    for fault, (title, rows) in SCENARIOS.items():
        print(title)
        for what, owed, next_reason in rows:
            cells = tuple(run(c, fault, owed, next_reason) for c in CHOICES)
            print(f"  {what:<30}{owed:<6}" + "%-10s%-10s%-10s%s" % cells)
    print("* a person approved the second refund")
