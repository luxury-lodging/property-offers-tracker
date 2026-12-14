"""Render a candidate board on stdout. No network calls or file writes.

Pipe a JSON array of verified status-only reports on stdin. Each needs
ts (Unix seconds as text), role (Coordinator or Owners) and text (one
or more complete status lines). The caller must authenticate the source,
reject edits and filter out any discussion before invoking this script.
"""
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
import unittest
from zoneinfo import ZoneInfo

HERE = Path(__file__).parent
BOARD = HERE / "README.md"
SPEC = json.loads((HERE / "tasks.json").read_text())
VALID = {s.lower(): s for s in SPEC["status_values"]}
ROLES = {t["id"]: t["responsible_role"] for t in SPEC["tasks"]}
LINE = re.compile(r"CORA (C0[1-9]|C1[0-4]) (Ready|Active|Waiting|Blocked|Review|Done|Retired)", re.I | re.ASCII)


def render(board, reports):
    latest = {}
    for report in sorted(reports, key=lambda r: Decimal(r["ts"])):
        role = report["role"]
        lines = [LINE.fullmatch(s) for s in report["text"].splitlines()]
        if role not in ("Coordinator", "Owners") or not lines or not all(lines):
            continue
        date = datetime.fromtimestamp(int(Decimal(report["ts"])), ZoneInfo("America/Chicago")).date().isoformat()
        for line in lines:
            key = line[1].upper()
            status = VALID[line[2].lower()]
            if role != "Owners" and (status == "Retired" or (ROLES[key] == "Owners" and status == "Done")):
                continue
            latest[key] = status, date

    rows = board.split("\n")
    seen = set()
    for i, row in enumerate(rows):
        if not re.match(r"^\| C[0-9]", row):
            continue
        prefix, task, old, lead, day = row.split(" | ")
        key = prefix[2:]
        if key in seen or lead != ROLES[key] or old not in VALID.values() or not re.fullmatch(r"\d{4}-\d\d-\d\d \|", day):
            raise ValueError("Unexpected board format")
        seen.add(key)
        if key in latest:
            status, date = latest[key]
            if date >= day[:10]:
                rows[i] = " | ".join((prefix, task, status, lead, date + " |"))
    if seen != set(ROLES):
        raise ValueError("Missing task rows")
    return "\n".join(rows)


def report(body, ts="1700000000.2", role="Coordinator"):
    return dict(text=body, ts=ts, role=role)


class _StatusTest(unittest.TestCase):
    board = BOARD.read_text()

    def test_filter(self):
        for body in ("CORA C01 Active\nprivate notes", "CORA C15 Done", "> CORA C03 Done",
                     "CORA C03 Done today", "CORA C11 Done", "CORA C01 Retired", ""):
            self.assertEqual(self.board, render(self.board, [report(body, "1893456000")]))

    def test_latest_and_replay(self):
        reports = [report("CORA C01 Waiting\ncora c02 active", "1893456000.4"),
                   report("CORA C01 Done", "1893456000.1")]
        result = render(self.board, reports)
        self.assertIn(" | Waiting | Coordinator | 2029-12-31 |", result)
        self.assertIn(" | Active | Coordinator | 2029-12-31 |", result)
        self.assertEqual(result, render(result, reports))
        self.assertEqual(result, render(result, [report("CORA C01 Ready")]))
        self.assertEqual(2, sum(a != b for a, b in zip(self.board.splitlines(), result.splitlines())))

    def test_owner(self):
        result = render(self.board, [report("CORA C13 Done", "1893456000", "Owners")])
        self.assertIn(" | Done | Owners | 2029-12-31 |", result)


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        unittest.main(argv=[sys.argv[0]])
    else:
        sys.stdout.write(render(BOARD.read_text(), json.load(sys.stdin)))
