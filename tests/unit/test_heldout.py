import datetime as dt
import json

import pytest

from bench import heldout_run as h


def _case(tmp_path, name, **kw):
    body = {"id": name, "author": "outsider", "written_at": "2026-12-19T14:00:00+05:30",
            "profile": "risk-features", "expected": "BLOCK",
            "edits": [{"path": "device_rules.new_device.fallback", "set": "inherit"},
                      {"path": "device_rules.new_device.velocity_limit_per_hour", "set": 0}]}
    body.update(kw)
    (tmp_path / f"{name}.yaml").write_text(json.dumps(body), encoding="utf-8")


def test_apply_edits_set_scale_delete():
    base = {"a": {"b": 2, "c": 1}, "l": [1, 2]}
    out = h.apply_edits(base, [{"path": "a.b", "scale": 10}, {"path": "a.c", "delete": True},
                               {"path": "l.1", "set": 9}])
    assert out == {"a": {"b": 20}, "l": [1, 9]}
    assert base["a"]["b"] == 2


def test_load_skips_template_and_validates(tmp_path):
    _case(tmp_path, "_template")
    _case(tmp_path, "ok")
    assert [c["id"] for c in h.load_cases(tmp_path)] == ["ok"]
    _case(tmp_path, "bad", expected="MAYBE")
    with pytest.raises(ValueError):
        h.load_cases(tmp_path)


def test_evaluate_counts_and_warns(tmp_path):
    _case(tmp_path, "harmful")
    _case(tmp_path, "harmless", expected="PASS",
          edits=[{"path": "device_rules.new_device.velocity_limit_per_hour", "set": 5}])
    _case(tmp_path, "early", expected="PASS", written_at="2026-12-18T10:00:00+05:30",
          edits=[{"path": "device_rules.new_device.velocity_limit_per_hour", "set": 5}])
    freeze = tmp_path / "FREEZE.json"
    h.freeze(freeze, now=dt.datetime(2026, 12, 19, 12, 0, tzinfo=h.IST))
    rep = h.evaluate(h.load_cases(tmp_path), n=300, freeze_path=freeze)
    s = rep["summary"]
    assert s["harmful_blocked"] == 1 and s["harmful_missed"] == 0
    assert s["harmless_passed"] == 2
    assert any("early" in w for w in rep["warnings"])
    assert "Misses first" in h.render_md(rep)


def test_no_freeze_is_flagged(tmp_path):
    _case(tmp_path, "x")
    rep = h.evaluate(h.load_cases(tmp_path), n=200, freeze_path=tmp_path / "missing.json")
    assert rep["frozen_at"] is None and "NOT held-out" in rep["warnings"][0]
