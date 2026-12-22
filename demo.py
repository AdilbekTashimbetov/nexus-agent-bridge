"""Run two local stand-ins and validate their reports without calling a model."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PYTHON = sys.executable


def demo():
    with tempfile.TemporaryDirectory() as tmp:
        def call(*args):
            cmd = [PYTHON, str(HERE / "bridge.py"), "--db", str(Path(tmp) / "demo.db")]
            proc = subprocess.run(cmd + list(args), capture_output=True)
            if proc.returncode:
                raise SystemExit((proc.stderr or proc.stdout).decode())
            row = json.loads(proc.stdout)
            print(f"#{row['id']} {row['recipient']:<8} {row['state']:<10} {(row['result'] or '').strip()}")

        def cycle(task, agent, role):
            call("run", task, agent, "--", PYTHON, __file__, role)
            call("verify", task, "tests", "--", PYTHON, __file__, "check-" + role)

        call("send", "owner", "claude", "Count rows in this JSON array\n[1,2,3]")
        cycle("1", "claude", "count")
        call("send", "owner", "codex", "Double the reported count", "--after", "1")
        cycle("2", "codex", "double")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        demo()
    else:
        mode = sys.argv[1]
        data = sys.stdin.buffer.read().decode()
        if mode == "count":
            print(len(json.loads(data.splitlines()[-1])))
        elif mode == "double":
            print(2 * int(json.loads(data.splitlines()[-1])))
        else:
            sys.exit(0 if data.strip() == {"check-count": "3", "check-double": "6"}[mode] else 1)
