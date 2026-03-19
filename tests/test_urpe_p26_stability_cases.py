# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
#     "rich>=13.0.0",
# ]
# ///
"""
URPE P2.6 stability cases:
- prediction blocked repair stability
- TTE blocked repair stability
- manual-only retry stop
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


def _policy() -> dict:
    return {
        "enabled": True,
        "status_threshold": "needs_review",
        "max_attempts": 2,
        "regenerate_failed_only": False,
        "replacement_mode": "whitelist_patch",
    }


@run_test
def test_prediction_blocked_repair_stability():
    unit = {
        "id": "path_pred_01",
        "type": "path",
        "title": "预测模型路径",
        "topic": "骨-心血管风险预测",
        "research_question": "骨代谢指标能否预测心血管事件",
        "content": "设计类型：ML / DL\n分析方法：baseline model\n人群：需进一步补充\n样本量估计：需进一步补充\n结局：需进一步补充",
        "study_design_struct": {
            "design_type": "ML / DL",
            "population": "需进一步补充",
            "sample_size_estimate": "需进一步补充",
            "exposure": "bone markers",
            "outcome": "需进一步补充",
            "covariates": [],
            "analysis_method": "baseline model",
        },
        "methodology_lint": {
            "status": "blocked",
            "critical_missing": ["outcome", "validation"],
            "minor_missing": ["population"],
            "auto_repairable_missing": ["outcome", "validation", "population"],
            "manual_review_required": [],
            "repair_suggestions": [],
        },
        "regeneration": {"attempt_count": 0},
    }
    planning_units = {"units": [unit]}
    updated, regen_report, _ = research._apply_targeted_regeneration(
        planning_units, {"topic": "test"}, {"status": "blocked"}, _policy()
    )
    path = updated["units"][0]
    assert path["research_question"] == "骨代谢指标能否预测心血管事件"
    assert path["methodology_lint"]["status"] in {"needs_review", "pass"}
    assert regen_report["items"][0]["attempt_count"] >= 1


@run_test
def test_tte_blocked_key_items_repair_stability():
    unit = {
        "id": "path_tte_01",
        "type": "path",
        "title": "TTE 路径",
        "topic": "治疗策略比较",
        "research_question": "策略 A 与 B 对终点影响是否不同",
        "content": "设计类型：TTE\n分析方法：baseline\n人群：成人队列\n样本量估计：需进一步补充\n结局：主要不良事件",
        "study_design_struct": {
            "design_type": "TTE",
            "population": "成人队列",
            "sample_size_estimate": "需进一步补充",
            "exposure": "strategy A vs B",
            "outcome": "主要不良事件",
            "covariates": [],
            "analysis_method": "baseline",
        },
        "methodology_lint": {
            "status": "blocked",
            "critical_missing": ["time zero", "treatment strategy"],
            "minor_missing": ["follow-up"],
            "auto_repairable_missing": ["time zero", "treatment strategy", "follow-up"],
            "manual_review_required": [],
            "repair_suggestions": [],
        },
        "regeneration": {"attempt_count": 0},
    }
    planning_units = {"units": [unit]}
    updated, _, _ = research._apply_targeted_regeneration(
        planning_units, {"topic": "test"}, {"status": "blocked"}, _policy()
    )
    sd = updated["units"][0]["study_design_struct"]
    analysis_text = (sd.get("analysis_method") or "").lower()
    assert "time zero" in analysis_text
    assert "treatment strategy" in analysis_text
    assert "follow-up" in analysis_text


@run_test
def test_manual_only_case_stops_retry():
    unit = {
        "id": "path_manual_01",
        "type": "path",
        "title": "人工评审路径",
        "research_question": "外部可行性是否满足",
        "methodology_lint": {
            "status": "needs_review",
            "critical_missing": [],
            "minor_missing": [],
            "auto_repairable_missing": [],
            "manual_review_required": ["sample size justification"],
            "repair_suggestions": [],
        },
        "regeneration": {"attempt_count": 1},
    }
    ok, reason = research._should_retry_regeneration(
        unit,
        {"meaningful_improvement": True, "drift_detected": False, "invalid_repair_output": False},
        2,
    )
    assert ok is False
    assert reason == "manual_only_remaining"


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
