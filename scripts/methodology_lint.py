"""
Methodology lint and plan status utilities.

ISDoc:
- 功能: 承载方法学 lint、状态聚合与渲染逻辑
- 目标: 从 research.py 拆分纯规则/纯函数逻辑，降低单文件复杂度
"""
from __future__ import annotations

try:
    from scripts.methodology_rules import (  # type: ignore[no-redef]
        SUGGESTION_MAP,
        classify_missing_items,
        evaluate_design_missing,
    )
except ImportError:
    from methodology_rules import (  # type: ignore[no-redef]
        SUGGESTION_MAP,
        classify_missing_items,
        evaluate_design_missing,
    )


def run_methodology_lint(study_designs_obj: dict) -> dict:
    """
    ISDoc:
    - 功能: 方法学 lint（P2）
    """
    designs = study_designs_obj.get("study_designs") or []
    checks: list[dict] = []
    overall_status = "pass"

    for idx, d in enumerate(designs, start=1):
        eval_result = evaluate_design_missing(d)
        missing = eval_result["missing_items"]
        critical_missing = eval_result["critical_missing"]
        minor_missing = eval_result["minor_missing"]
        applied_rules = eval_result["rules_applied"]

        status = "pass" if not missing else "fail"
        if critical_missing:
            overall_status = "blocked"
        elif status == "fail" and overall_status != "blocked":
            overall_status = "needs_review"

        repair_suggestions = [SUGGESTION_MAP[m] for m in missing if m in SUGGESTION_MAP]
        missing_cls = classify_missing_items(d.get("design_type") or "", missing)

        checks.append(
            {
                "index": idx,
                "design_type": d.get("design_type") or "",
                "rules_applied": applied_rules,
                "status": status,
                "missing_items": missing,
                "critical_missing": critical_missing,
                "minor_missing": minor_missing,
                "repair_suggestions": repair_suggestions,
                "auto_repairable_missing": missing_cls["auto_repairable_missing"],
                "manual_review_required": missing_cls["manual_review_required"],
            }
        )

    passed_count = sum(1 for c in checks if c.get("status") == "pass")
    failed_count = len(checks) - passed_count
    all_critical: list[str] = []
    for c in checks:
        for item in c.get("critical_missing") or []:
            if item not in all_critical:
                all_critical.append(item)

    return {
        "status": overall_status,
        "summary": {
            "total_designs": len(checks),
            "passed_designs": passed_count,
            "failed_designs": failed_count,
            "high_risk_missing": all_critical,
        },
        "checks": checks,
    }


def has_meaningful_improvement(
    old_status: str,
    new_status: str,
    old_missing: list[str],
    new_missing: list[str],
    applied_fields: list[str],
) -> bool:
    """
    ISDoc:
    - 功能: 判定修复是否有实质改善（P2.6）
    """
    rank = {"blocked": 0, "needs_review": 1, "pass": 2}
    if rank.get(new_status, -1) > rank.get(old_status, -1):
        return True
    if len(new_missing) < len(old_missing):
        return True
    if set(new_missing) != set(old_missing) and len(applied_fields) > 0:
        return True
    return False


def compute_plan_status_from_units(planning_units: dict) -> dict:
    """
    ISDoc:
    - 功能: 基于 path 单元聚合得到 plan 级状态（pass/needs_review/blocked）
    """
    units = planning_units.get("units") or []
    path_units = [u for u in units if u.get("type") == "path"]
    statuses = [(u.get("methodology_lint") or {}).get("status", "needs_review") for u in path_units]

    blocked = sum(1 for s in statuses if s == "blocked")
    needs_review = sum(1 for s in statuses if s == "needs_review")
    passed = sum(1 for s in statuses if s == "pass")
    total = len(path_units)

    if blocked > 0:
        plan_status = "blocked"
    elif needs_review > 0:
        plan_status = "needs_review"
    else:
        plan_status = "pass" if total > 0 else "needs_review"

    return {
        "status": plan_status,
        "summary": {
            "total_path_units": total,
            "blocked_path_units": blocked,
            "needs_review_path_units": needs_review,
            "pass_path_units": passed,
        },
    }


def render_plan_status_summary(plan_status_obj: dict) -> str:
    """
    ISDoc:
    - 功能: 渲染 plan 级状态摘要到 research_plan 顶部
    """
    status = plan_status_obj.get("status", "needs_review")
    s = plan_status_obj.get("summary") or {}
    return (
        "## 规划总状态\n\n"
        f"- 总体状态：`{status}`\n"
        f"- 路径总数：{s.get('total_path_units', 0)}\n"
        f"- blocked：{s.get('blocked_path_units', 0)}\n"
        f"- needs_review：{s.get('needs_review_path_units', 0)}\n"
        f"- pass：{s.get('pass_path_units', 0)}\n"
    )


def render_methodology_lint_summary(methodology_lint: dict) -> str:
    """
    ISDoc:
    - 功能: 生成 research_plan 顶部的质控摘要（P2.4）
    """
    summary = methodology_lint.get("summary") or {}
    status = methodology_lint.get("status", "needs_review")
    total = summary.get("total_designs", 0)
    passed = summary.get("passed_designs", 0)
    failed = summary.get("failed_designs", 0)
    high_risk = summary.get("high_risk_missing") or []
    high_risk_text = ", ".join(high_risk) if high_risk else "无"
    return "\n".join(
        [
            "## 方法学质控摘要",
            "",
            f"- 总体状态：`{status}`",
            f"- 总设计数：{total}",
            f"- 通过：{passed}",
            f"- 需修订：{failed}",
            f"- 高风险缺失：{high_risk_text}",
            "",
        ]
    )


def render_methodology_lint_appendix(methodology_lint: dict) -> str:
    """
    ISDoc:
    - 功能: 将方法学 lint 结果渲染为 research_plan.md 附录文本
    """
    lines: list[str] = ["## 方法学质控附录", ""]
    checks = methodology_lint.get("checks") or []
    if not checks:
        lines.append("未检测到可审查的研究设计条目。")
        lines.append("")
        return "\n".join(lines)

    lines.append("| 设计标题 | 设计类型 | 命中规则 | 状态 | 缺失项 | 建议修复 |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for item in checks:
        idx = item.get("index")
        design_type = item.get("design_type") or "unknown"
        rules = ", ".join(item.get("rules_applied") or []) or "none"
        missing = item.get("missing_items") or []
        suggestions = item.get("repair_suggestions") or []
        miss_text = ", ".join(missing) if missing else "无"
        suggest_text = "；".join(suggestions) if suggestions else "无"
        c_status = item.get("status") or "fail"
        lines.append(
            f"| 设计 {idx} | {design_type} | {rules} | {c_status} | {miss_text} | {suggest_text} |"
        )
    lines.append("")
    return "\n".join(lines)


def apply_methodology_lint_to_planning_units(planning_units: dict, methodology_lint: dict) -> dict:
    """
    ISDoc:
    - 功能: 将 lint 结果回流到 planning_units（P2.3）
    """
    units = planning_units.get("units") or []
    checks = methodology_lint.get("checks") or []
    path_units = [u for u in units if u.get("type") == "path"]

    for idx, unit in enumerate(path_units):
        if idx >= len(checks):
            break
        check = checks[idx]
        mapped_status = "pass"
        if check.get("status") != "pass":
            mapped_status = "blocked" if (check.get("critical_missing") or []) else "needs_review"
        unit["methodology_lint"] = {
            "status": mapped_status,
            "critical_missing": check.get("critical_missing") or [],
            "minor_missing": check.get("minor_missing") or [],
            "repair_suggestions": check.get("repair_suggestions") or [],
            "auto_repairable_missing": check.get("auto_repairable_missing") or [],
            "manual_review_required": check.get("manual_review_required") or [],
        }
        unit.setdefault(
            "regeneration",
            {
                "eligible": mapped_status in {"blocked", "needs_review"},
                "attempted": False,
                "attempt_count": 0,
                "last_status": None,
                "last_error": None,
                "retry_allowed": True,
                "retry_reason": "not_attempted",
                "attempt_history": [],
                "source_unit_id": unit.get("id"),
            },
        )
    planning_units["units"] = units
    return planning_units
