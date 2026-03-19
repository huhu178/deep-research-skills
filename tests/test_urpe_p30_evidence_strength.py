# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
#     "rich>=13.0.0",
# ]
# ///
"""
URPE P3.0 evidence strength tests:
- claim grading contract
- gating on main plan admission
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
os.environ.setdefault("PROJECT_DIR", str(PROJECT_DIR))
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import scripts.p3_gate as p3_gate  # type: ignore[import]
import scripts.research as research  # type: ignore[import]

_results: list[tuple[str, bool, str]] = []


def run_test(func):
    name = func.__name__
    try:
        func()
        _results.append((name, True, ""))
        print(f"  PASS  {name}")
    except Exception as exc:
        tb = traceback.format_exc()
        _results.append((name, False, tb))
        print(f"  FAIL  {name}")
        print(f"        {exc}")
    return func


@run_test
def test_evidence_strength_schema_and_gate():
    planning_units = {
        "units": [
            {"id": "path_01", "type": "path", "title": "路径1", "research_question": "问题1"},
            {"id": "path_02", "type": "path", "title": "路径2", "research_question": "问题2"},
        ]
    }
    report_text = "指南 与 系统综述 支持该方向，另有 cohort 数据。"
    ev = p3_gate.run_evidence_strength(planning_units, report_text=report_text)
    assert ev["schema_version"] == "urpe-evidence-strength.v1"
    assert "claims" in ev and len(ev["claims"]) == 2
    c0 = ev["claims"][0]
    assert set(c0.keys()) >= {
        "claim_id",
        "unit_id",
        "claim",
        "source_types",
        "evidence_level",
        "consistency",
        "translation_readiness",
        "allow_in_main_plan",
    }
    triage = {
        "items": [
            {"unit_id": "path_01", "decision": "go", "reasons": []},
            {"unit_id": "path_02", "decision": "drop", "reasons": []},
        ]
    }
    updated, gate_summary = p3_gate.apply_p3_gate(planning_units, triage, ev)
    assert "main_allow_unit_ids" in gate_summary
    assert "drop_unit_ids" in gate_summary
    assert any(u.get("p3_gate") for u in updated["units"] if u.get("type") == "path")
    filtered = p3_gate.filter_planning_units_for_main_plan(updated)
    kept_ids = [u.get("id") for u in filtered["units"] if u.get("type") == "path"]
    assert "path_02" not in kept_ids


class FakeOutput:
    def __init__(self, text: str) -> None:
        self.text = text


class FakeInteraction:
    def __init__(self) -> None:
        self.id = "fake-interaction-urpe-p30"
        self.status = "completed"
        self.outputs = [
            FakeOutput("Thinking..."),
            FakeOutput(
                "# Deep Research Report\n\n"
                "指南和系统综述提示关联存在，但证据仍有争议。"
            ),
        ]


class FakeInteractionsAPI:
    def __init__(self) -> None:
        self._interaction = FakeInteraction()

    def create(self, *args, **kwargs) -> FakeInteraction:
        return self._interaction

    def get(self, interaction_id: str) -> FakeInteraction:
        return self._interaction


class FakeClient:
    def __init__(self) -> None:
        self.interactions = FakeInteractionsAPI()


@run_test
def test_p30_outputs_written_and_traced():
    with tempfile.TemporaryDirectory() as tmpdir_str:
        parser = research.build_parser()
        args = parser.parse_args(
            ["start", "URPE P3 test", "--mode", "research_planning", "--output-dir", tmpdir_str]
        )
        setattr(args, "no_cache", True)
        orig_get_client = research.get_client
        research.get_client = lambda: FakeClient()  # type: ignore[assignment]
        try:
            research.cmd_start(args)
        finally:
            research.get_client = orig_get_client  # type: ignore[assignment]

        output_dir = Path(tmpdir_str)
        research_dirs = [p for p in output_dir.iterdir() if p.is_dir() and p.name.startswith("research-")]
        assert len(research_dirs) == 1
        rd = research_dirs[0]
        assert (rd / "topic_triage.json").is_file()
        assert (rd / "evidence_strength.json").is_file()
        trace = json.loads((rd / "research_trace.json").read_text(encoding="utf-8"))
        assert "topic_triage" in trace
        assert "evidence_strength" in trace
        assert "p3_gate" in trace
        plan_text = (rd / "research_plan.md").read_text(encoding="utf-8")
        assert "## 选题筛选摘要" in plan_text
        assert "## 证据强度摘要" in plan_text


if __name__ == "__main__":
    total = len(_results)
    failed = [r for r in _results if not r[1]]
    print()
    print(f"Total tests: {total}, Failed: {len(failed)}")
    if failed:
        print("Failed tests:")
        for name, ok, tb in failed:
            if not ok:
                print(f"- {name}")
                print(tb)
        sys.exit(1)
    sys.exit(0)
