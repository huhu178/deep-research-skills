# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
#     "rich>=13.0.0",
# ]
# ///
"""
URPE P3.0 topic triage tests:
- go/hold/drop decision contract
- triage schema stability
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
os.environ.setdefault("PROJECT_DIR", str(PROJECT_DIR))
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import scripts.p3_gate as p3_gate  # type: ignore[import]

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
def test_topic_triage_go_hold_drop_contract():
    planning_units = {
        "units": [
            {
                "id": "path_go",
                "type": "path",
                "title": "心血管死亡风险队列研究",
                "content": "基于 UK Biobank cohort 进行 validation 与外部验证",
                "study_design_struct": {
                    "population": "成人队列",
                    "outcome": "心血管死亡",
                },
                "methodology_lint": {"status": "pass", "critical_missing": [], "minor_missing": []},
            },
            {
                "id": "path_hold",
                "type": "path",
                "title": "机制假设探索",
                "content": "存在 gap 但 deliverable 尚不明确",
                "study_design_struct": {
                    "population": "需进一步补充",
                    "outcome": "需进一步补充",
                },
                "methodology_lint": {"status": "needs_review", "critical_missing": [], "minor_missing": ["population"]},
            },
            {
                "id": "path_drop",
                "type": "path",
                "title": "全球首个颠覆性核武器级方向",
                "content": "强叙事但无 cohort、无明确终点",
                "study_design_struct": {
                    "population": "需进一步补充",
                    "outcome": "需进一步补充",
                },
                "methodology_lint": {"status": "blocked", "critical_missing": ["outcome"], "minor_missing": ["population"]},
            },
        ]
    }
    triage = p3_gate.run_topic_triage(planning_units)
    assert triage["schema_version"] == "urpe-topic-triage.v1"
    items = triage["items"]
    assert len(items) == 3
    decisions = {x["unit_id"]: x["decision"] for x in items}
    assert decisions["path_go"] in {"go", "hold"}
    assert decisions["path_hold"] in {"hold", "drop"}
    assert decisions["path_drop"] in {"hold", "drop"}
    assert "summary" in triage
    assert set(triage["summary"].keys()) >= {"go_count", "hold_count", "drop_count", "status"}


@run_test
def test_topic_triage_item_fields_complete():
    triage = p3_gate.run_topic_triage({"units": [{"id": "p1", "type": "path", "title": "test", "content": "test"}]})
    item = triage["items"][0]
    required = {
        "unit_id",
        "title",
        "problem_importance",
        "evidence_gap_reality",
        "data_readiness",
        "novelty_substance",
        "deliverable_clarity",
        "total_score",
        "decision",
        "reasons",
        "blocking_issues",
    }
    assert required.issubset(set(item.keys()))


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
