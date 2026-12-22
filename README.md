# Nexus Agent Bridge

A small Python CLI for passing a report from one coding assistant to another
after a local check succeeds. It keeps a SQLite task history across terminal
sessions. You choose every worker and checker command.

**0.1.0** · Python 3.10+ · Standard library only · MIT

## Try a handoff offline

From the repository directory, run these commands with Python 3. On Windows
you can substitute `py -3` for `python`.

```sh
python demo.py
python -m unittest -v
```

The demo creates a temporary database. Two stand-in processes count an array
and double the count. Separate checkers require exactly 3 and 6. No model,
account, network connection or installation is needed.

```text
#1 claude   queued
#1 claude   reported   3
#1 claude   verified   3
#2 codex    queued
#2 codex    reported   6
#2 codex    verified   6
```

## Use your own tools

These optional examples run installed, authenticated CLIs and may incur charges.
Review their permissions and the data you send first. Start in a trusted Git
checkout with a fresh board. Substitute the IDs printed by `send` for 1 and 2.

```sh
python bridge.py send owner claude "Summarize the retry logic in bridge.py. Do not edit files."
python bridge.py run 1 claude -- claude -p
python bridge.py show 1
python bridge.py verify 1 tests -- python -m unittest -q
python bridge.py send owner codex "Check the prior explanation against bridge.py. Cite any mismatch." --after 1
python bridge.py run 2 codex -- codex exec -s read-only -
python bridge.py show 2
python bridge.py list
```

The example checks the code with the test suite. To check the **report** itself,
use a checker that reads stdin, as in [demo.py](demo.py). A successful test run
alone cannot establish whether a written explanation is true. Read the output
before forwarding it. Only a verified report can be referenced by `--after`.
The next worker gets the new prompt and that one report, without earlier history.

See the [Claude Code CLI](https://code.claude.com/docs/en/cli-reference)
and [Codex CLI](https://developers.openai.com/codex/cli/reference/) references.
The test suite uses stand-ins. Live integrations depend on your local CLI versions.

## Process contract

- `send SENDER RECIPIENT "prompt" [--after ID]` queues one task.
- `run ID ACTOR -- PROGRAM [ARGS...]` passes a UTF-8 prompt on stdin.
  The actor must match the recipient. Exit zero and nonblank stdout produce
  a report. An error, empty report or timeout marks the task failed.
- `verify ID REVIEWER -- PROGRAM [ARGS...]` passes the report on stdin.
  Choose a different label from the recipient. Exit zero marks it verified,
  any failure marks it rejected. A rejected report may be checked again.
- `show ID` returns the report and ordered event history. `list` omits report
  bodies. CLI output is JSON. A failed or rejected task returns status 1,
  including when shown. Invalid requests and state conflicts return 2.
- Set timeouts before the ID, for example `run --timeout 90 1 claude -- claude -p`.
  Default 300 seconds. Prompt and command stdout are each capped at 64 KiB.
  Use quiet test modes. Failure diagnostics can include the last 2 KiB of stderr.

## Recovery and storage

A transaction claims a task before starting the child. Another runner cannot
claim the same queued task. No database lock is held while the process works.
Each transition increments the revision. A late worker cannot commit over a newer attempt.

After stopping a stuck worker, inspect `list` and use `retry ID REVISION` with the
current revision. Running, failed and rejected tasks return to the queue and lose
their current report. An interrupted check returns to reported with the report
intact. Verified tasks are final. Retry cannot undo files changed by a child.

The default board is shared across directories for the current OS user at
`~/.nexus-agent-bridge/board.sqlite3`. Use a separate private local path per project
via `NEXUS_DB` or `python bridge.py --db PATH ...`. Keep it out of version control.

## Trust boundaries

Use this on a single trusted machine. Labels coordinate work and do not authenticate
users. The bridge launches only commands supplied on the command line. Child
processes inherit your working directory, environment and permissions. They can
write files, use network services and follow malicious instructions in input.
Use appropriate isolation for untrusted content. Timeouts target the direct child,
and temporary output can consume disk space. Reports, prompts and diagnostics
are stored in plaintext. Keep secrets out of them.

## Contributing

Include a minimal offline reproduction and a regression test with changes.
Please remove private prompts, local paths and credentials from issue reports.
