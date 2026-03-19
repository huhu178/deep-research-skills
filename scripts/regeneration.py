"""
Targeted regeneration utilities.

ISDoc:
- 功能: 承载候选筛选、修复、重试策略与修复摘要渲染
- 目标: 从 research.py 拆分 P2.5/P2.6 修复流程，保持外部契约不变
"""
from __future__ import annotations

from typing import Callable


def select_regeneration_candidates(
    planning_units: dict,
    *,
    status_threshold: str = "blocked",
    failed_only: bool = True,
    max_attempts: int = 1,
) -> list[dict]:
    """
    ISDoc:
    - 功能: 按规则筛选 targeted regeneration 候选单元（P2.5）
    """
    units = planning_units.get("units") or []
    candidates: list[dict] = []
    for unit in units:
        if unit.get("type") != "path":
            continue
        lint = unit.get("methodology_lint") or {}
        status = lint.get("status")
        regen = unit.get("regeneration") or {}
        attempt_count = int(regen.get("attempt_count") or 0)
        if attempt_count >= max_attempts:
            continue
        if failed_only:
            if status == "blocked":
                candidates.append(unit)
        else:
            if status_threshold == "needs_review":
                if status in {"blocked", "needs_review"}:
                    candidates.append(unit)
            elif status == "blocked":
                candidates.append(unit)
    return candidates


def build_targeted_regeneration_prompt(
    unit: dict,
    evidence_map: dict,
    trace: dict,
    *,
    remaining_missing_only: bool = False,
) -> str:
    """
    ISDoc:
    - 功能: 构建单项定向修复 prompt（P2.5）
    """
    _ = trace
    lint = unit.get("methodology_lint") or {}
    remaining_missing = (lint.get("critical_missing") or []) + (lint.get("minor_missing") or [])
    completed_items = lint.get("fixed_missing") or []
    mode_hint = "仅补全剩余缺失项" if remaining_missing_only else "优先补全全部缺失项"
    return (
        "你是科研方法学修复器。请仅修复当前研究设计的缺失项，不要换题。\n\n"
        f"主题: {evidence_map.get('topic') or '未指定'}\n"
        f"标题: {unit.get('title') or '未命名'}\n"
        f"原内容:\n{unit.get('content') or ''}\n\n"
        f"修复模式: {mode_hint}\n"
        f"剩余缺失项: {', '.join(remaining_missing) if remaining_missing else '无'}\n"
        f"已修复项: {', '.join(completed_items) if completed_items else '无'}\n"
        f"修复建议: {'; '.join(lint.get('repair_suggestions') or [])}\n\n"
        "要求:\n"
        "1) 保持研究问题不变；\n"
        "2) 仅补全方法学缺失字段，不要覆盖已通过部分；\n"
        "3) 输出结构化 JSON 字段: analysis_method/population/outcome/sample_size_estimate。\n"
    )


def study_design_struct_from_path_unit(unit: dict) -> dict:
    """
    ISDoc:
    - 功能: 从 path unit 读取可 lint 的 study_design_struct
    """
    sd = unit.get("study_design_struct")
    if isinstance(sd, dict):
        return sd
    return {
        "design_type": unit.get("title") or "unknown",
        "population": "需进一步补充",
        "sample_size_estimate": "需进一步补充",
        "exposure": "需进一步补充",
        "outcome": "需进一步补充",
        "covariates": [],
        "analysis_method": unit.get("content") or "",
    }


def detect_unit_drift(original_unit: dict, repaired_unit: dict) -> dict:
    """
    ISDoc:
    - 功能: 检测修复前后关键字段漂移，防止越界改题
    """
    immutable_fields = ["title", "type", "research_question", "core_hypothesis", "topic", "path_id"]
    drift_fields: list[str] = []
    for field in immutable_fields:
        if field in original_unit and field in repaired_unit:
            if original_unit.get(field) != repaired_unit.get(field):
                drift_fields.append(field)
    return {
        "drift_detected": len(drift_fields) > 0,
        "drift_fields": drift_fields,
        "severity": "high" if drift_fields else "none",
    }


def merge_repaired_unit_with_whitelist(
    original_unit: dict,
    repaired_unit: dict,
    allowed_fields: list[str],
) -> tuple[dict, list[str]]:
    """
    ISDoc:
    - 功能: 白名单字段 patch，防止修复结果越界覆盖
    """
    merged = dict(original_unit)
    applied_fields: list[str] = []
    for field in allowed_fields:
        if field in repaired_unit:
            merged[field] = repaired_unit[field]
            applied_fields.append(field)
    return merged, applied_fields


def should_retry_regeneration(
    unit: dict,
    previous_attempt: dict | None,
    max_attempts: int,
) -> tuple[bool, str]:
    """
    ISDoc:
    - 功能: 统一二轮触发/终止判定（P2.6）
    """
    regen = unit.get("regeneration") or {}
    lint = unit.get("methodology_lint") or {}
    attempts = int(regen.get("attempt_count") or 0)
    status = lint.get("status") or "needs_review"

    if attempts >= int(max_attempts):
        return False, "max_attempts_reached"
    if status not in {"blocked", "needs_review"}:
        return False, "status_already_pass"
    if previous_attempt and previous_attempt.get("drift_detected"):
        return False, "drift_detected"
    if previous_attempt and previous_attempt.get("invalid_repair_output"):
        return False, "invalid_repair_output"

    auto_missing = lint.get("auto_repairable_missing") or []
    manual_missing = lint.get("manual_review_required") or []
    if not auto_missing and manual_missing:
        return False, "manual_only_remaining"
    if not auto_missing and not manual_missing:
        return False, "no_remaining_missing"

    if previous_attempt:
        improved = bool(previous_attempt.get("meaningful_improvement"))
        if not improved:
            return False, "no_improvement"

    if status == "needs_review":
        return True, "status_improved_but_not_pass"
    return True, "auto_repairable_missing_remaining"


def regenerate_planning_unit(unit: dict, prompt: str) -> dict:
    """
    ISDoc:
    - 功能: 单项局部修复（P2.5 第一版：规则驱动、无全文重写）
    """
    _ = prompt
    lint = unit.get("methodology_lint") or {}
    missing = (lint.get("critical_missing") or []) + (lint.get("minor_missing") or [])

    repaired = dict(unit)
    sd = dict(study_design_struct_from_path_unit(unit))
    analysis = sd.get("analysis_method") or ""
    population = sd.get("population") or ""
    outcome = sd.get("outcome") or ""
    sample = sd.get("sample_size_estimate") or ""

    if "population" in missing and ("需进一步补充" in population or not population):
        population = "成人目标人群，明确纳入/排除标准与基线分层。"
    if "outcome" in missing and ("需进一步补充" in outcome or not outcome):
        outcome = "预定义主要结局（事件发生/生存终点）并统一测量口径。"
    if "validation" in missing and "validation" not in analysis.lower() and "验证" not in analysis:
        analysis += " + internal validation + external validation"
    if "IV selection" in missing and "iv" not in analysis.lower() and "工具变量" not in analysis:
        analysis += " + IV selection with strength/independence constraints"
    if "pleiotropy test" in missing and "pleiotropy" not in analysis.lower():
        analysis += " + pleiotropy test (MR-Egger)"
    if "sensitivity analysis" in missing and "sensitivity" not in analysis.lower() and "敏感性" not in analysis:
        analysis += " + sensitivity analysis"
    if "time zero" in missing and "time zero" not in analysis.lower():
        analysis += " + time zero definition"
    if "treatment strategy" in missing and "treatment strategy" not in analysis.lower():
        analysis += " + treatment strategy definition"
    if "follow-up" in missing and "follow-up" not in analysis.lower() and "随访" not in analysis:
        analysis += " + follow-up window"
    if "time zero" in missing or "follow-up" in missing:
        if "需进一步补充" in sample or not sample:
            sample = "按事件率估算样本量，并定义随访起止与删失规则。"

    sd["analysis_method"] = analysis.strip()
    sd["population"] = population
    sd["outcome"] = outcome
    sd["sample_size_estimate"] = sample

    repaired["study_design_struct"] = sd
    repaired["content"] = (
        f"设计类型：{sd.get('design_type')}\n"
        f"分析方法：{sd.get('analysis_method')}\n"
        f"人群：{sd.get('population')}\n"
        f"样本量估计：{sd.get('sample_size_estimate')}\n"
        f"结局：{sd.get('outcome')}"
    )
    return repaired


def apply_targeted_regeneration(
    planning_units: dict,
    evidence_map: dict,
    trace: dict,
    policy: dict,
    *,
    run_methodology_lint_fn: Callable[[dict], dict],
    has_meaningful_improvement_fn: Callable[[str, str, list[str], list[str], list[str]], bool],
    select_candidates_fn: Callable[..., list[dict]] | None = None,
    build_prompt_fn: Callable[..., str] | None = None,
    regenerate_unit_fn: Callable[[dict, str], dict] | None = None,
    study_design_from_unit_fn: Callable[[dict], dict] | None = None,
    detect_drift_fn: Callable[[dict, dict], dict] | None = None,
    merge_whitelist_fn: Callable[[dict, dict, list[str]], tuple[dict, list[str]]] | None = None,
    should_retry_fn: Callable[[dict, dict | None, int], tuple[bool, str]] | None = None,
) -> tuple[dict, dict, dict]:
    """
    ISDoc:
    - 功能: 执行 P2.6 有限二轮修复闭环
    """
    select_candidates_fn = select_candidates_fn or select_regeneration_candidates
    build_prompt_fn = build_prompt_fn or build_targeted_regeneration_prompt
    regenerate_unit_fn = regenerate_unit_fn or regenerate_planning_unit
    study_design_from_unit_fn = study_design_from_unit_fn or study_design_struct_from_path_unit
    detect_drift_fn = detect_drift_fn or detect_unit_drift
    merge_whitelist_fn = merge_whitelist_fn or merge_repaired_unit_with_whitelist
    should_retry_fn = should_retry_fn or should_retry_regeneration

    units = planning_units.get("units") or []
    candidates = select_candidates_fn(
        planning_units,
        status_threshold=policy.get("status_threshold", "blocked"),
        failed_only=bool(policy.get("regenerate_failed_only", True)),
        max_attempts=int(policy.get("max_attempts", 1)),
    )

    items: list[dict] = []
    improved = 0
    unchanged = 0
    failed = 0
    attempted_units = 0
    total_attempt_rounds = 0
    second_pass_triggered = 0

    for candidate in candidates:
        unit_id = candidate.get("id")
        original_lint = candidate.get("methodology_lint") or {}
        original_status = original_lint.get("status", "blocked")
        previous_missing = (original_lint.get("critical_missing") or []) + (original_lint.get("minor_missing") or [])
        regen_state = candidate.setdefault(
            "regeneration",
            {
                "eligible": True,
                "attempted": False,
                "attempt_count": 0,
                "last_status": None,
                "last_error": None,
                "retry_allowed": True,
                "retry_reason": "not_attempted",
                "attempt_history": [],
                "source_unit_id": unit_id,
            },
        )
        regen_state["attempted"] = True
        history = regen_state.setdefault("attempt_history", [])
        start_attempts = int(regen_state.get("attempt_count") or 0)
        max_attempts = int(policy.get("max_attempts", 1))
        used_attempts = 0
        unit_replaced = False
        unit_failed = False
        last_retry_reason = "not_attempted"
        final_status = original_status
        previous_attempt: dict | None = None

        while (start_attempts + used_attempts) < max_attempts:
            attempt_no = start_attempts + used_attempts + 1
            remaining_only = used_attempts > 0
            if remaining_only:
                second_pass_triggered += 1

            lint_before = candidate.get("methodology_lint") or {}
            status_before = lint_before.get("status") or "needs_review"
            missing_before = (lint_before.get("critical_missing") or []) + (lint_before.get("minor_missing") or [])
            prompt = build_prompt_fn(candidate, evidence_map, trace, remaining_missing_only=remaining_only)

            total_attempt_rounds += 1
            used_attempts += 1
            regen_state["attempt_count"] = start_attempts + used_attempts

            try:
                repaired = regenerate_unit_fn(candidate, prompt)
                lint_new = run_methodology_lint_fn(
                    {"study_designs": [study_design_from_unit_fn(repaired)]}
                )
                check = (lint_new.get("checks") or [{}])[0]
                new_status = "blocked" if (check.get("critical_missing") or []) else (
                    "pass" if check.get("status") == "pass" else "needs_review"
                )
                missing_after = (check.get("critical_missing") or []) + (check.get("minor_missing") or [])

                drift = detect_drift_fn(candidate, repaired)
                merged, replacement_applied_fields = merge_whitelist_fn(
                    candidate,
                    repaired,
                    allowed_fields=[
                        "study_design_struct",
                        "content",
                        "methods",
                        "data_requirements",
                        "variables",
                        "analysis_plan",
                        "expected_results",
                        "risks",
                        "methodology_notes",
                    ],
                )

                meaningful_improvement = has_meaningful_improvement_fn(
                    status_before,
                    new_status,
                    missing_before,
                    missing_after,
                    replacement_applied_fields,
                )
                replaced = meaningful_improvement and not drift["drift_detected"]

                fixed_missing = [m for m in missing_before if m not in missing_after]
                if replaced:
                    candidate.update(merged)
                    candidate["methodology_lint"] = {
                        "status": new_status,
                        "critical_missing": check.get("critical_missing") or [],
                        "minor_missing": check.get("minor_missing") or [],
                        "repair_suggestions": check.get("repair_suggestions") or [],
                        "auto_repairable_missing": check.get("auto_repairable_missing") or [],
                        "manual_review_required": check.get("manual_review_required") or [],
                        "fixed_missing": fixed_missing,
                    }
                    final_status = new_status
                    unit_replaced = True
                else:
                    final_status = status_before

                attempt_item = {
                    "attempt": attempt_no,
                    "status_before": status_before,
                    "status_after": final_status,
                    "fixed_missing": fixed_missing if replaced else [],
                    "remaining_missing": missing_after if replaced else missing_before,
                    "drift_detected": drift["drift_detected"],
                    "drift_fields": drift["drift_fields"],
                    "replacement_applied_fields": replacement_applied_fields if replaced else [],
                    "meaningful_improvement": meaningful_improvement,
                    "invalid_repair_output": False,
                }
                history.append(attempt_item)
                previous_attempt = attempt_item
                regen_state["last_status"] = final_status
                regen_state["last_error"] = None

                retry_allowed, retry_reason = should_retry_fn(candidate, previous_attempt, max_attempts)
                regen_state["retry_allowed"] = retry_allowed
                regen_state["retry_reason"] = retry_reason
                last_retry_reason = retry_reason
                if not retry_allowed:
                    break
            except Exception as exc:
                unit_failed = True
                final_status = status_before
                attempt_item = {
                    "attempt": attempt_no,
                    "status_before": status_before,
                    "status_after": status_before,
                    "fixed_missing": [],
                    "remaining_missing": missing_before,
                    "drift_detected": False,
                    "drift_fields": [],
                    "replacement_applied_fields": [],
                    "meaningful_improvement": False,
                    "invalid_repair_output": True,
                    "error": str(exc),
                }
                history.append(attempt_item)
                previous_attempt = attempt_item
                regen_state["last_status"] = status_before
                regen_state["last_error"] = str(exc)
                regen_state["retry_allowed"] = False
                regen_state["retry_reason"] = "invalid_repair_output"
                last_retry_reason = "invalid_repair_output"
                break

        attempted_units += 1
        current_lint = candidate.get("methodology_lint") or {}
        current_missing = (current_lint.get("critical_missing") or []) + (current_lint.get("minor_missing") or [])
        if unit_replaced:
            improved += 1
        elif unit_failed:
            failed += 1
        else:
            unchanged += 1

        items.append(
            {
                "unit_id": unit_id,
                "original_status": original_status,
                "new_status": current_lint.get("status") or final_status,
                "replaced": unit_replaced,
                "attempt_count": regen_state.get("attempt_count", 0),
                "retry_allowed": regen_state.get("retry_allowed", False),
                "retry_reason": regen_state.get("retry_reason", last_retry_reason),
                "missing_before": previous_missing,
                "remaining_missing": current_missing,
                "attempt_history": history,
            }
        )

    path_units = [u for u in units if u.get("type") == "path"]
    post_lint = run_methodology_lint_fn(
        {"study_designs": [study_design_from_unit_fn(u) for u in path_units]}
    )

    report = {
        "policy": {
            "enabled": bool(policy.get("enabled", True)),
            "status_threshold": policy.get("status_threshold", "blocked"),
            "max_attempts": int(policy.get("max_attempts", 1)),
            "regenerate_failed_only": bool(policy.get("regenerate_failed_only", True)),
            "replacement_mode": policy.get("replacement_mode", "whitelist_patch"),
        },
        "summary": {
            "eligible_units": len(candidates),
            "attempted_units": attempted_units,
            "total_attempt_rounds": total_attempt_rounds,
            "second_pass_triggered": second_pass_triggered,
            "improved_units": improved,
            "unchanged_units": unchanged,
            "failed_units": failed,
        },
        "items": items,
    }
    planning_units["units"] = units
    return planning_units, report, post_lint


def render_targeted_regeneration_summary(regeneration_report: dict) -> str:
    """
    ISDoc:
    - 功能: 在 research_plan 顶部输出定点修复摘要
    """
    s = regeneration_report.get("summary") or {}
    return (
        "## 自动修复摘要\n\n"
        f"- 自动修复候选单元：{s.get('eligible_units', 0)}\n"
        f"- 实际修复尝试：{s.get('total_attempt_rounds', 0)} 轮\n"
        f"- 二轮修复触发：{s.get('second_pass_triggered', 0)} 项\n"
        f"- 状态改善：{s.get('improved_units', 0)} 项\n"
        f"- 仍需人工修订：{s.get('unchanged_units', 0)} 项\n"
        f"- 失败：{s.get('failed_units', 0)} 项\n"
    )
