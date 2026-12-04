"""Offline action-item lab: fixture retrieval, approval, and restart recovery."""

import argparse
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

DOCS = (
    ("checklist-v1", "demo", False, "登录回归：检查旧账号"),
    ("checklist-v2", "demo", True, "登录回归：覆盖密码过期"),
    ("private-v3", "other", True, "登录回归：另一项目的规则"),
    ("handoff-v1", "demo", True, "登录交接：记录测试人"),
)
KEYWORD = {"登录": ("handoff-v1", "checklist-v1", "checklist-v2"), "过期凭据": ()}
SEMANTIC = {"登录": ("private-v3", "checklist-v2"), "过期凭据": ("checklist-v2",)}
RERANK = {"checklist-v2": 2, "handoff-v1": 1}


def retrieve(query, *, hybrid=False, retry=False, budget=2):
    """Rank fixtures, never exposing another project's evidence to the consumer."""
    attempts = []
    for term in [query, "过期凭据"] if retry and query == "凭据失效" else [query]:
        if len(attempts) >= budget:
            return {"attempts": attempts, "citation": None, "status": "budget_stopped"}
        attempts.append(term)
        ids = KEYWORD.get(term, ())
        if hybrid:
            ids += SEMANTIC.get(term, ())
        allowed = {
            doc_id: text
            for doc_id, project, active, text in DOCS
            if project == "demo" and active and doc_id in ids
        }
        ranked = [doc_id for doc_id in dict.fromkeys(ids) if doc_id in allowed]
        if hybrid:
            ranked.sort(key=RERANK.get, reverse=True)
        if ranked:
            first = ranked[0]
            return {"attempts": attempts, "citation": first, "evidence": allowed[first], "status": "found"}
    return {"attempts": attempts, "citation": None, "status": "no_evidence"}


@contextmanager
def database(path):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS workflow (
                id TEXT PRIMARY KEY, candidate TEXT, version INTEGER,
                approved_version INTEGER, phase TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS saved (
                task_id TEXT PRIMARY KEY, version INTEGER, body TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS preferences (
                owner TEXT PRIMARY KEY, sort_order TEXT)""")
            yield db


def workflow(path, task_id, operation, *, text=None, version=None, lose_receipt=False):
    with database(path) as db:
        # Acquire the write lock before reading state, so concurrent calls cannot use stale approval.
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT candidate, version, approved_version, phase FROM workflow WHERE id = ?", (task_id,)
        ).fetchone()
        if operation == "draft":
            if row and row[3] != "pending":
                return "already_executing"
            if not text or not text.strip():
                return "empty_candidate"
            revision = row[1] + 1 if row else 1
            db.execute("REPLACE INTO workflow VALUES (?, ?, ?, NULL, 'pending')", (task_id, text, revision))
            return revision
        if row is None:
            return "missing_task"
        candidate, revision, approved, phase = row
        if operation == "approve":
            if version != revision or phase != "pending":
                return "approval_rejected"
            db.execute("UPDATE workflow SET approved_version = ? WHERE id = ?", (version, task_id))
            return "approved"
        if operation != "resume":
            raise ValueError("Unknown workflow operation")
        if approved != revision:
            return "needs_approval"
        saved = db.execute("SELECT version, body FROM saved WHERE task_id = ?", (task_id,)).fetchone()
        if phase != "pending":
            if saved != (revision, candidate):
                return "result_unknown"
            db.execute("UPDATE workflow SET phase = 'done' WHERE id = ?", (task_id,))
            return "reconciled" if phase == "in_flight" else "already_saved"
        db.execute("INSERT INTO saved VALUES (?, ?, ?)", (task_id, revision, candidate))
        db.execute("UPDATE workflow SET phase = 'in_flight' WHERE id = ?", (task_id,))
    if lose_receipt:
        return "receipt_lost"
    return workflow(path, task_id, "resume")


def preference(path, owner, operation, value=None):
    with database(path) as db:
        if operation == "set" and value in {"deadline", "created"}:
            db.execute("REPLACE INTO preferences VALUES (?, ?)", (owner, value))
        elif operation == "delete":
            db.execute("DELETE FROM preferences WHERE owner = ?", (owner,))
        elif operation != "get":
            raise ValueError("Unknown preference or operation")
        row = db.execute("SELECT sort_order FROM preferences WHERE owner = ?", (owner,)).fetchone()
        return row[0] if row else None


def review(text, evidence):
    """Two fixture roles: extract a date claim and compare it to independent evidence."""
    claim = text.get("date")
    if claim is None or evidence.get("date") != claim or not text.get("speaker_known"):
        return {"status": "needs_review", "candidate": text, "evidence": evidence}
    return {"status": "ready_for_confirmation", "candidate": text, "evidence": evidence}


def overdue(intent, start, end, now):
    """Run one allowed query against a throwaway fixture, not arbitrary model SQL."""
    if intent != "count_overdue":
        return {"status": "unsupported_intent"}
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE tasks (due INTEGER, done INTEGER)")
        db.executemany("INSERT INTO tasks VALUES (?, ?)", [(9, 0), (10, 0), (11, 1), (12, 0), (13, 0)])
        count = db.execute(
            "SELECT COUNT(*) FROM tasks WHERE done = 0 AND due >= ? AND due < ? AND due < ?",
            (start, end, now),
        ).fetchone()[0]
    return {"status": "ok", "count": count}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["all", "retrieval", "workflow", "extensions"], default="all", nargs="?")
    scenario = parser.parse_args().scenario
    with TemporaryDirectory() as directory:
        path = Path(directory) / "ai-app.sqlite3"
        results = {}
        if scenario in {"all", "retrieval"}:
            results["retrieval"] = {
                "baseline": retrieve("登录"),
                "hybrid": retrieve("登录", hybrid=True),
                "bounded_retry": retrieve("凭据失效", hybrid=True, retry=True),
                "budget_stop": retrieve("凭据失效", hybrid=True, retry=True, budget=1),
            }
        if scenario in {"all", "workflow"}:
            results["workflow"] = {
                "task_id": "t1",
                "draft": workflow(path, "t1", "draft", text="检查登录"),
                "before_approval": workflow(path, "t1", "resume"),
                "approval": workflow(path, "t1", "approve", version=1),
                "write": workflow(path, "t1", "resume", lose_receipt=True),
                "recover": workflow(path, "t1", "resume"),
                "repeat": workflow(path, "t1", "resume"),
            }
        if scenario in {"all", "extensions"}:
            results["extensions"] = {
                "remember": preference(path, "alice", "set", "deadline"),
                "new_session": preference(path, "alice", "get"),
                "other_user": preference(path, "bob", "get"),
                "forget": preference(path, "alice", "delete"),
                "media_and_roles": review(
                    {"source": "transcript:00:12", "date": "Friday", "speaker_known": False},
                    {"source": "whiteboard:row-2", "date": "Thursday"},
                ),
                "analytics": overdue("count_overdue", 10, 13, 12),
            }
        print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
