import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ai_app_lab import database, overdue, preference, retrieve, review, workflow


class AppLabTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "lab.sqlite3"

    def test_retrieval_filters_before_delivering_evidence(self):
        self.assertEqual(retrieve("登录")["citation"], "handoff-v1")
        self.assertEqual(retrieve("登录", hybrid=True)["citation"], "checklist-v2")
        self.assertEqual(retrieve("无资料", hybrid=True)["status"], "no_evidence")

    def test_bounded_retry_and_budget(self):
        self.assertEqual(retrieve("凭据失效", hybrid=True)["status"], "no_evidence")
        result = retrieve("凭据失效", hybrid=True, retry=True)
        self.assertEqual(result["attempts"], ["凭据失效", "过期凭据"])
        self.assertEqual(result["citation"], "checklist-v2")
        self.assertEqual(retrieve("凭据失效", hybrid=True, retry=True, budget=1)["status"], "budget_stopped")

    def test_revision_invalidates_approval(self):
        self.assertEqual(workflow(self.path, "t1", "draft", text="draft"), 1)
        self.assertEqual(workflow(self.path, "t1", "approve", version=1), "approved")
        self.assertEqual(workflow(self.path, "t1", "draft", text="edited"), 2)
        self.assertEqual(workflow(self.path, "t1", "approve", version=1), "approval_rejected")
        self.assertEqual(workflow(self.path, "t1", "resume"), "needs_approval")
        with database(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM saved").fetchone()[0], 0)

    def test_process_restart_after_lost_receipt(self):
        workflow(self.path, "t1", "draft", text="confirmed item")
        workflow(self.path, "t1", "approve", version=1)
        self.assertEqual(workflow(self.path, "t1", "resume", lose_receipt=True), "receipt_lost")
        result = subprocess.check_output(
            [sys.executable, "-B", "-c", "import sys; from ai_app_lab import workflow; "
             "print(workflow(sys.argv[1], 't1', 'resume'))", str(self.path)],
            cwd=Path(__file__).resolve().parent,
            text=True,
        )
        self.assertEqual(result.strip(), "reconciled")
        self.assertEqual(workflow(self.path, "t1", "resume"), "already_saved")
        with database(self.path) as db:
            self.assertEqual(db.execute("SELECT task_id, body FROM saved").fetchall(), [("t1", "confirmed item")])

    def test_missing_receipt_evidence_stops(self):
        workflow(self.path, "t1", "draft", text="confirmed item")
        workflow(self.path, "t1", "approve", version=1)
        workflow(self.path, "t1", "resume", lose_receipt=True)
        with database(self.path) as db:
            db.execute("DELETE FROM saved WHERE task_id = ?", ("t1",))
        self.assertEqual(workflow(self.path, "t1", "resume"), "result_unknown")
        with database(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM saved").fetchone()[0], 0)

    def test_preference_isolation_and_removal(self):
        preference(self.path, "alice", "set", "deadline")
        self.assertEqual(preference(self.path, "alice", "get"), "deadline")
        self.assertIsNone(preference(self.path, "bob", "get"))
        preference(self.path, "alice", "set", "created")
        self.assertEqual(preference(self.path, "alice", "get"), "created")
        preference(self.path, "alice", "delete")
        self.assertIsNone(preference(self.path, "alice", "get"))

    def test_review_does_not_hide_conflicts(self):
        first = {"source": "transcript:00:12", "date": "Friday", "speaker_known": True}
        second = {"source": "whiteboard:row-2", "date": "Thursday"}
        self.assertEqual(review(first, second), {"status": "needs_review", "candidate": first, "evidence": second})
        self.assertEqual(review(dict(first, date="Thursday"), second)["status"], "ready_for_confirmation")
        self.assertEqual(review(dict(first, date="Thursday", speaker_known=False), second)["status"], "needs_review")

    def test_query_boundary_and_unknown_intent(self):
        self.assertEqual(overdue("count_overdue", 10, 13, 12)["count"], 1)
        self.assertEqual(overdue("count_overdue", 13, 14, 13)["count"], 0)
        self.assertEqual(overdue("list_all", 10, 13, 12)["status"], "unsupported_intent")

    def test_cli_emits_all_scenarios(self):
        result = subprocess.check_output(
            [sys.executable, "-X", "utf8", "-B", str(Path(__file__).with_name("ai_app_lab.py"))], encoding="utf-8"
        )
        self.assertEqual(set(json.loads(result)), {"retrieval", "workflow", "extensions"})
