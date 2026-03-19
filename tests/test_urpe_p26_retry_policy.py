# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
#     "rich>=13.0.0",
# ]
# ///
"""
URPE P2.6 retry policy tests:
- second pass gating
- no-improvement stop
- attempt history contract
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


def _make_path_unit(
    *,
    status: str = "blocked",
    critical: list[str] | None = None,
    minor: list[str] | None = None,
    auto_missing: list[str] | None = None,
    manual_missing: list[str] | None = None,
    attempts: int = 0,
) -> dict:
    return {
        "id": "path_01",
        "type": "path",
        "title": "TTE 路径",
        "research_question": "某暴露是否影响结局",
        "content": "设计类型：TTE\n分析方法：baseline\n人群：需进一步补充\n样本量估计：需进一步补充\n结局：需进一步补充",
        "study_design_struct": {
            "design_type": "TTE",
            "population": "需进一步补充",
            "sample_size_estimate": "需进一步补充",
            "exposure": "x",
            "outcome": "需进一步补充",
            "covariates": [],
            "analysis_method": "baseline",
        },
        "methodology_lint": {
            "status": status,
            "critical_missing": critical or ["time zero", "treatment strategy"],
            "minor_missing": minor or ["follow-up"],
            "auto_repairable_missing": auto_missing if auto_missing is not None else ["time zero", "treatment strategy", "follow-up"],
            "manual_review_required": manual_missing or [],
            "repair_suggestions": ["定义目标试验起始时点"],
        },
        "regeneration": {
            "eligible": True,
            "attempted": True,
            "attempt_count": attempts,
            "last_status": status,
            "last_error": None,
            "retry_allowed": True,
            "retry_reason": "auto_repairable_missing_remaining",
            "attempt_history": [],
            "source_unit_id": "path_01",
        },
    }


@run_test
def test_should_retry_when_auto_missing_remaining():
    unit = _make_path_unit(attempts=1)
    ok, reason = research._should_retry_regeneration(
        unit,
        {
            "attempt": 1,
            "meaningful_improvement": True,
            "drift_detected": False,
            "invalid_repair_output": False,
        },
        2,
    )
    assert ok is True
    assert reason in {"auto_repairable_missing_remaining", "status_improved_but_not_pass"}


@run_test
def test_should_not_retry_when_manual_only():
    unit = _make_path_unit(
        auto_missing=[],
        manual_missing=["sample size justification"],
        attempts=1,
    )
    ok, reason = research._should_retry_regeneration(unit, None, 2)
    assert ok is False
    assert reason == "manual_only_remaining"


@run_test
def test_should_not_retry_when_no_improvement():
    unit = _make_path_unit(attempts=1)
    ok, reason = research._should_retry_regeneration(
        unit,
        {
            "attempt": 1,
            "meaningful_improvement": False,
            "drift_detected": False,
            "invalid_repair_output": False,
        },
        2,
    )
    assert ok is False
    assert reason == "no_improvement"


@run_test
def test_should_not_retry_when_max_attempts_reached():
    unit = _make_path_unit(attempts=2)
    ok, reason = research._should_retry_regeneration(unit, None, 2)
    assert ok is False
    assert reason == "max_attempts_reached"


@run_test
def test_second_prompt_only_contains_remaining_missing():
    unit = _make_path_unit()
    prompt = research._build_targeted_regeneration_prompt(
        unit,
        {"topic": "test"},
        {"status": "needs_review"},
        remaining_missing_only=True,
    )
    assert "仅补全剩余缺失项" in prompt
    assert "剩余缺失项" in prompt


@run_test
def test_two_attempts_improve_on_second_try():
    unit = _make_path_unit()
    planning_units = {"units": [unit]}
    policy = {
        "enabled": True,
        "status_threshold": "blocked",
        "max_attempts": 2,
        "regenerate_failed_only": True,
        "replacement_mode": "whitelist_patch",
    }

    call_state = {"count": 0}
    original_fn = research._regenerate_planning_unit

    def _fake_regenerate(u: dict, prompt: str) -> dict:
        call_state["count"] += 1
        repaired = dict(u)
        sd = dict(repaired.get("study_design_struct") or {})
        if call_state["count"] == 1:
            # 第一轮仅补 follow-up，不改善 blocked
            sd["analysis_method"] = (sd.get("analysis_method") or "") + " + follow-up window"
        else:
            # 第二轮补 time zero + treatment strategy，触发状态提升
            sd["analysis_method"] = (
                (sd.get("analysis_method") or "")
                + " + time zero definition + treatment strategy definition"
            )
            sd["outcome"] = "预定义主要结局"
        repaired["study_design_struct"] = sd
        repaired["content"] = f"分析方法：{sd.get('analysis_method')}"
        return repaired

    research._regenerate_planning_unit = _fake_regenerate  # type: ignore[assignment]
    try:
        updated, regen_report, _ = research._apply_targeted_regeneration(
            planning_units, {"topic": "test"}, {"status": "blocked"}, policy
        )
    finally:
        research._regenerate_planning_unit = original_fn  # type: ignore[assignment]

    item = regen_report["items"][0]
    assert item["attempt_count"] == 2
    assert len(item["attempt_history"]) == 2
    assert item["replaced"] is True
    assert updated["units"][0]["regeneration"]["attempt_count"] == 2


@run_test
def test_two_attempts_no_improvement_then_stop():
    unit = _make_path_unit()
    planning_units = {"units": [unit]}
    policy = {
        "enabled": True,
        "status_threshold": "blocked",
        "max_attempts": 2,
        "regenerate_failed_only": True,
        "replacement_mode": "whitelist_patch",
    }

    original_fn = research._regenerate_planning_unit

    def _no_effect(u: dict, prompt: str) -> dict:
        return dict(u)

    research._regenerate_planning_unit = _no_effect  # type: ignore[assignment]
    try:
        _, regen_report, _ = research._apply_targeted_regeneration(
            planning_units, {"topic": "test"}, {"status": "blocked"}, policy
        )
    finally:
        research._regenerate_planning_unit = original_fn  # type: ignore[assignment]

    item = regen_report["items"][0]
    assert item["attempt_count"] == 1
    assert item["retry_allowed"] is False
    assert item["retry_reason"] == "no_improvement"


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
