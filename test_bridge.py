import concurrent.futures
import contextlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

import bridge

PY = sys.executable
ECHO = [PY, "-c", "import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())"]
FAIL = [PY, "-c", "import sys;sys.exit('bad result')"]
PASS = [PY, "-c", "pass"]


class BoardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "queue with spaces.db"
        self.db = bridge.open_board(self.path)
        self.addCleanup(self.db.close)
        bridge.enqueue(self.db, "owner", "claude", "Қазақша мәтін $(echo nope)")

    def work(self, cmd=ECHO, **kw):
        return bridge.execute(self.db, 1, "claude", cmd, **kw)

    def check(self, cmd=PASS):
        return bridge.execute(self.db, 1, "qa", cmd, check=True)

    def test_handoff(self):
        report = self.work()["result"]
        self.assertIn("Қазақша мәтін $(echo nope)", report)
        with self.assertRaises(bridge.Conflict):
            bridge.enqueue(self.db, "owner", "codex", "review", 1)
        self.assertEqual(self.check()["state"], "verified")
        bridge.enqueue(self.db, "owner", "codex", "review", 1)
        follow = bridge.execute(self.db, 2, "codex", ECHO)
        self.assertEqual(json.loads(follow["result"].splitlines()[-1]), report)

    def test_verifier_receives_exact_report(self):
        self.work([PY, "-c", "print(37)"])
        check = [PY, "-c", "import sys;sys.exit(int(sys.stdin.read()) != 37)"]
        self.assertEqual(self.check(check)["state"], "verified")

    def test_wrong_recipient(self):
        with self.assertRaises(bridge.Conflict):
            bridge.execute(self.db, 1, "codex", ECHO)

    def test_no_self_review(self):
        self.work()
        with self.assertRaises(bridge.Conflict):
            bridge.execute(self.db, 1, " CLAUDE ", PASS, check=True)

    def test_verify_before_report(self):
        with self.assertRaises(bridge.Conflict):
            self.check()

    def test_recheck_preserves_report(self):
        report = self.work()["result"]
        self.assertEqual(self.check(FAIL)["state"], "rejected")
        self.assertEqual(self.check()["result"], report)

    def test_failed_worker_can_retry(self):
        failed = self.work(FAIL)
        self.assertEqual(failed["state"], "failed")
        bridge.reset(self.db, 1, failed["revision"])
        self.assertEqual(self.work()["state"], "reported")

    def test_timeout(self):
        row = self.work([PY, "-c", "import time;time.sleep(5)"], timeout=1)
        self.assertEqual(row["state"], "failed")

    def test_empty_output(self):
        self.assertEqual(self.work(PASS)["state"], "failed")

    def test_large_report(self):
        self.assertEqual(self.work([PY, "-c", "print('x'*65537)"])["state"], "failed")

    def test_missing_executable(self):
        self.assertEqual(self.work([str(self.path.parent / "missing")])["state"], "failed")

    def test_invalid_task(self):
        with self.assertRaises(bridge.Conflict):
            bridge.get(self.db, 123)

    def test_persistence(self):
        self.work()
        with contextlib.closing(bridge.open_board(self.path)) as other:
            self.assertEqual(bridge.get(other, 1)["state"], "reported")

    def test_concurrent_claim(self):
        gate = threading.Barrier(2, timeout=10)

        def compete(_):
            with contextlib.closing(bridge.open_board(self.path)) as db:
                gate.wait()
                try:
                    return bridge.execute(db, 1, "claude", ECHO)["state"]
                except bridge.Conflict:
                    return "conflict"

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(compete, range(2)), ["reported", "conflict"])

    def test_late_result_cannot_overwrite(self):
        with bridge.transaction(self.db):
            old = bridge.move(self.db, 1, {"queued"}, "running")
        bridge.reset(self.db, 1, old["revision"])
        with bridge.transaction(self.db):
            bridge.move(self.db, 1, {"queued"}, "running")
        with self.assertRaises(bridge.Conflict), bridge.transaction(self.db):
            bridge.move(self.db, 1, {"running"}, "reported", revision=old["revision"])
        self.assertEqual(bridge.get(self.db, 1)["state"], "running")

    def test_recover_check(self):
        report = self.work()["result"]
        with bridge.transaction(self.db):
            row = bridge.move(self.db, 1, {"reported"}, "checking")
        recovered = bridge.reset(self.db, 1, row["revision"])
        self.assertEqual((recovered["state"], recovered["result"]), ("reported", report))

    def test_cli_history(self):
        self.work(FAIL)
        proc = subprocess.run([PY, bridge.__file__, "--db", str(self.path), "show", "1"],
                              capture_output=True)
        self.assertEqual(proc.returncode, 1)
        history = json.loads(proc.stdout)["history"]
        self.assertEqual([e["state"] for e in history], ["queued", "running", "failed"])
        self.assertIn("bad result", history[-1]["detail"])

    def test_verified_is_final(self):
        self.work()
        row = self.check()
        with self.assertRaises(bridge.Conflict):
            bridge.reset(self.db, 1, row["revision"])


if __name__ == "__main__":
    unittest.main()
