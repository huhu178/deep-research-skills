# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
#     "rich>=13.0.0",
# ]
# ///
"""
URPE P2.5 rule tests:
- candidate selection
- replacement only when status improves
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
def test_select_regeneration_candidates_only_path_blocked():
    planning_units = {
        "units": [
            {"id": "u1", "type": "path", "methodology_lint": {"status": "blocked"}},
            {"id": "u2", "type": "path", "methodology_lint": {"status": "pass"}},
            {"id": "u3", "type": "gap", "methodology_lint": {"status": "blocked"}},
        ]
    }
    candidates = research._select_regeneration_candidates(
        planning_units,
        status_threshold="blocked",
        failed_only=True,
        max_attempts=1,
    )
    assert len(candidates) == 1
    assert candidates[0]["id"] == "u1"


@run_test
def test_apply_targeted_regeneration_improves_or_keeps():
    planning_units = {
        "units": [
            {
                "id": "path_1",
                "type": "path",
                "title": "研究路径 1",
                "content": "设计类型：ML / DL\n分析方法：baseline model\n人群：需进一步补充\n样本量估计：需进一步补充\n结局：需进一步补充",
                "study_design_struct": {
                    "design_type": "ML / DL",
                    "population": "需进一步补充",
                    "sample_size_estimate": "需进一步补充",
                    "exposure": "x",
                    "outcome": "需进一步补充",
                    "covariates": [],
                    "analysis_method": "baseline model",
                },
                "methodology_lint": {
                    "status": "blocked",
                    "critical_missing": ["outcome", "validation"],
                    "minor_missing": ["population"],
                    "repair_suggestions": [],
                },
                "regeneration": {
                    "eligible": True,
                    "attempted": False,
                    "attempt_count": 0,
                    "last_status": None,
                    "last_error": None,
                    "source_unit_id": "path_1",
                },
            }
        ]
    }
    updated, regen_report, post_lint = research._apply_targeted_regeneration(
        planning_units,
        {"topic": "test"},
        {"status": "blocked"},
        {
            "enabled": True,
            "status_threshold": "blocked",
            "max_attempts": 1,
            "regenerate_failed_only": True,
            "replacement_mode": "whitelist_patch",
        },
    )
    assert regen_report["summary"]["attempted_units"] == 1
    assert regen_report["policy"]["max_attempts"] == 1
    assert "status" in post_lint
    unit = updated["units"][0]
    assert unit["regeneration"]["attempt_count"] == 1
    assert unit["regeneration"]["attempted"] is True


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

