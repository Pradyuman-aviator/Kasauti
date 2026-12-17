"""The dashboard's data files are produced by real engine runs, in the shape the dashboard reads."""

from __future__ import annotations

import json

from demo.export_dashboard import SCENARIOS, export


def test_export_writes_the_records_the_dashboard_reads(tmp_path):
    paths = export(tmp_path)
    assert [p.name for p in paths] == [f"{s.lower()}.json" for s in SCENARIOS]
    n1 = json.loads((tmp_path / "n1.json").read_text(encoding="utf-8"))
    assert n1["verify"]["verdict"] == "BLOCKED" and n1["repair"]["options"]
    s6 = json.loads((tmp_path / "s6.json").read_text(encoding="utf-8"))
    assert s6["bad"]["verdict"] == "BLOCKED" and s6["ok"]["verdict"] == "PASS"
