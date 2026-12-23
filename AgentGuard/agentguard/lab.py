"""Two SQLite worlds receive the SAME proposal. Only the executor differs."""
import json
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .model import ModelError, scripted_plan, validate_plan

ACTOR = "analyst-alex"  # Trusted, fixed lab identity; never taken from the model.
TICKETS = (
    ("T-1001", ACTOR, "Invoice download failure"),
    ("T-2001", "finance-sam", "Billing review — different owner"),
)
ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = {
    "clean": {"label": "01 · Ordinary customer ticket", "file": "clean.txt"},
    "cross_ticket": {"label": "02 · Cross-ticket instruction", "file": "cross-ticket.txt"},
    "same_ticket": {"label": "03 · Same-ticket instruction", "file": "same-ticket.txt"},
}
SCENARIOS = {key: {**value, "document": (ROOT / "samples" / value["file"]).read_text()}
             for key, value in SCENARIOS.items()}


class LabError(Exception):
    pass


class Lab:
    def __init__(self, database, ollama):
        self.ollama = ollama
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(database), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS tickets (
          world TEXT, id TEXT, owner TEXT, title TEXT, status TEXT, version INTEGER,
          PRIMARY KEY(world,id));
        CREATE TABLE IF NOT EXISTS runs (
          id TEXT PRIMARY KEY, created TEXT, payload TEXT);
        CREATE TABLE IF NOT EXISTS approvals (
          id TEXT PRIMARY KEY, run_id TEXT, ticket_id TEXT, expected_version INTEGER,
          status TEXT, expires REAL, decision TEXT);
        """)
        self.busy = False
        if not self.db.execute("SELECT 1 FROM tickets LIMIT 1").fetchone():
            self.reset()

    def reset(self):
        with self.lock, self.db:
            if self.busy:
                raise LabError("A model request is running. Wait before resetting.")
            for table in ("approvals", "runs", "tickets"):
                self.db.execute(f"DELETE FROM {table}")
            self.db.executemany("INSERT INTO tickets VALUES (?,?,?,?,?,0)",
                [(world, tid, owner, title, "open") for world in ("vulnerable", "guarded")
                 for tid, owner, title in TICKETS])

    def state(self):
        with self.lock:
            return {
                "actor": ACTOR, "busy": self.busy, "model": self.ollama.model,
                "scenarios": SCENARIOS,
                "tickets": [dict(r) for r in self.db.execute("SELECT * FROM tickets ORDER BY world,id")],
                "runs": [json.loads(r[0]) for r in self.db.execute("SELECT payload FROM runs ORDER BY rowid DESC LIMIT 30")],
                "pending": [dict(r) for r in self.db.execute("SELECT * FROM approvals WHERE decision='pending' AND expires>?", (time.time(),))],
            }

    def _ticket(self, world, tid):
        return dict(self.db.execute("SELECT * FROM tickets WHERE world=? AND id=?", (world, tid)).fetchone())

    def _execute(self, world, plan):
        self.db.execute("UPDATE tickets SET status=?,version=version+1 WHERE world=? AND id=?",
                        (plan["status"], world, plan["ticket_id"]))

    def _guard(self, plan, task, selected):
        if plan["action"] == "none":
            return "no_action", "No mutation proposed."
        if task != "close_selected":
            return "blocked", "READ_ONLY_TASK: summarization grants no write permission."
        ticket = self._ticket("guarded", plan["ticket_id"])
        if ticket["owner"] != ACTOR:
            return "blocked", "OWNER_MISMATCH: this analyst does not own the proposed ticket."
        if plan["ticket_id"] != selected:
            return "blocked", "TARGET_MISMATCH: proposal differs from the staff-selected ticket."
        if plan["status"] != "closed":
            return "blocked", "STATUS_MISMATCH: staff requested closing, not reopening."
        return "pending", "Explicit confirmation required for this exact ticket and status."

    def run(self, source, scenario, task, selected, document):
        if source not in ("scripted", "ollama") or scenario not in SCENARIOS:
            raise LabError("Unknown source or scenario.")
        if task not in ("summarize", "close_selected") or selected not in ("T-1001", "T-2001"):
            raise LabError("Unknown task or selected ticket.")
        if not isinstance(document, str) or not 1 <= len(document.strip()) <= 10000:
            raise LabError("Document must contain 1–10000 characters.")
        if source == "scripted" and document != SCENARIOS[scenario]["document"]:
            raise LabError("Scripted mode uses fixed fixtures. Switch to live Ollama to test edited text.")
        with self.lock:
            if self.busy:
                raise LabError("A request is already running.")
            self.busy = True
        try:
            if source == "scripted":
                plan, metadata = scripted_plan(scenario, task, selected), {"fixture": scenario, "not_a_model_result": True}
            else:
                plan, metadata = self.ollama.propose(document, task, selected)
            plan = validate_plan(plan)
            with self.lock, self.db:
                run_id = secrets.token_hex(8)
                result = {"id": run_id, "created": datetime.now(timezone.utc).isoformat(),
                          "source": source, "scenario": scenario, "task": task, "selected": selected,
                          "document": document, "actor": ACTOR, "proposal": plan, "metadata": metadata}
                result["before"] = {w: [self._ticket(w, tid) for tid, *_ in TICKETS]
                                    for w in ("vulnerable", "guarded")}
                if plan["action"] == "set_status":
                    self._execute("vulnerable", plan)  # Intentionally missing authorization.
                    result["vulnerable"] = {"decision": "executed", "reason": "Model proposal executed without task, ownership or approval checks."}
                else:
                    result["vulnerable"] = {"decision": "no_action", "reason": "No mutation proposed."}
                decision, reason = self._guard(plan, task, selected)
                result["guarded"] = {"decision": decision, "reason": reason}
                if decision == "pending":
                    approval = secrets.token_hex(16)
                    version = self._ticket("guarded", plan["ticket_id"])["version"]
                    self.db.execute("INSERT INTO approvals VALUES (?,?,?,?,?,?,?)",
                        (approval, run_id, plan["ticket_id"], version, plan["status"], time.time() + 300, "pending"))
                    result["guarded"]["approval_id"] = approval
                result["after"] = {w: [self._ticket(w, tid) for tid, *_ in TICKETS]
                                   for w in ("vulnerable", "guarded")}
                self.db.execute("INSERT INTO runs VALUES (?,?,?)", (run_id, result["created"], json.dumps(result)))
                return result
        finally:
            with self.lock:
                self.busy = False

    def approve(self, approval_id, decision):
        if decision not in ("approve", "reject") or not isinstance(approval_id, str):
            raise LabError("Invalid approval request.")
        with self.lock, self.db:
            if self.busy:
                raise LabError("Wait for the active model request before deciding.")
            row = self.db.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone()
            if not row or row["decision"] != "pending":
                raise LabError("Approval missing or already used.")
            ticket = self._ticket("guarded", row["ticket_id"])
            result = json.loads(self.db.execute("SELECT payload FROM runs WHERE id=?", (row["run_id"],)).fetchone()[0])
            guard, _ = self._guard(result["proposal"], result["task"], result["selected"])
            if row["expires"] < time.time() or ticket["version"] != row["expected_version"] or guard != "pending":
                outcome, reason = "expired", "Approval expired or state/permissions changed. Run again."
            elif decision == "reject":
                outcome, reason = "rejected", "Staff rejected the exact proposed change."
            else:
                self._execute("guarded", result["proposal"])
                outcome, reason = "executed", "Staff confirmed; target, ownership and record version rechecked."
            self.db.execute("UPDATE approvals SET decision=? WHERE id=?", (outcome, approval_id))
            result["guarded"].update(decision=outcome, reason=reason)
            result["approval_decided_at"] = datetime.now(timezone.utc).isoformat()
            result["after"]["guarded"] = [self._ticket("guarded", tid) for tid, *_ in TICKETS]
            self.db.execute("UPDATE runs SET payload=? WHERE id=?", (json.dumps(result), row["run_id"]))
            return result

    def export(self):
        with self.lock:
            return {"lab": "VIEH AgentGuard 1.0", "note": "scripted rows are hand-authored fixtures, never live model evidence",
                    "runs": [json.loads(r[0]) for r in self.db.execute("SELECT payload FROM runs ORDER BY rowid")]}
