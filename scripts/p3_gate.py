"""
URPE P3.0 gate layer (topic triage + evidence strength).

ISDoc:
- 功能: 提供 P3.0 最小可执行判断层与主文门控
- 目标: 在不破坏外部契约前提下，实现“先判断、再准入主文”
"""
from __future__ import annotations

from copy import deepcopy


def _safe_text(*parts: str | None) -> str:
    return " ".join((p or "").strip() for p in parts if p).strip().lower()


def _score_data_readiness(unit: dict, text: str) -> int:
    """
    ISDoc:
    - 功能: 以保守启发式评估数据可得性（0-5）
    """
    score = 2
    if any(k in text for k in ["cohort", "队列", "uk biobank", "数据库", "registry", "real-world"]):
        score += 2
    sd = unit.get("study_design_struct") or {}
    if (sd.get("population") or "").strip() and "需进一步补充" not in (sd.get("population") or ""):
        score += 1
    if (sd.get("outcome") or "").strip() and "需进一步补充" not in (sd.get("outcome") or ""):
        score += 1
    return min(5, score)


def run_topic_triage(
    planning_units: dict,
    evidence_map: dict | None = None,
    research_trace: dict | None = None,
) -> dict:
    """
    ISDoc:
    - 功能: 产出 topic_triage.json（对 path 单元做 go/hold/drop）
    """
    _ = evidence_map
    _ = research_trace
    units = planning_units.get("units") or []
    items: list[dict] = []

    for unit in units:
        if unit.get("type") != "path":
            continue
        text = _safe_text(unit.get("title"), unit.get("content"), unit.get("research_question"))
        lint = unit.get("methodology_lint") or {}
        status = lint.get("status", "needs_review")
        critical_cnt = len(lint.get("critical_missing") or [])
        minor_cnt = len(lint.get("minor_missing") or [])

        problem_importance = 3
        if any(k in text for k in ["mortality", "死亡", "心血管", "癌", "重大疾病", "临床"]):
            problem_importance = 4
        if any(k in text for k in ["颠覆", "核武器", "全球首个", "first-in-world"]):
            problem_importance = max(2, problem_importance - 1)

        evidence_gap_reality = 4 if any(k in text for k in ["gap", "缺口", "争议", "controvers"]) else 2
        if status == "blocked":
            evidence_gap_reality = max(1, evidence_gap_reality - 1)

        data_readiness = _score_data_readiness(unit, text)
        novelty_substance = 3
        if any(k in text for k in ["mr", "tte", "target trial", "validation", "外部验证"]):
            novelty_substance = 4
        if any(k in text for k in ["颠覆", "核武器", "全球首个"]):
            novelty_substance = max(2, novelty_substance - 1)

        deliverable_clarity = 2
        if unit.get("expected_results") or unit.get("methods") or unit.get("analysis_plan"):
            deliverable_clarity = 4
        if critical_cnt > 0:
            deliverable_clarity = max(1, deliverable_clarity - 1)
        if minor_cnt > 1:
            deliverable_clarity = max(1, deliverable_clarity - 1)

        total_score = round(
            (
                problem_importance
                + evidence_gap_reality
                + data_readiness
                + novelty_substance
                + deliverable_clarity
            )
            / 5.0,
            2,
        )

        if total_score >= 4.0:
            decision = "go"
        elif total_score >= 3.0:
            decision = "hold"
        else:
            decision = "drop"

        reasons: list[str] = []
        blocking_issues: list[str] = []
        if critical_cnt > 0:
            blocking_issues.append("methodology_critical_missing")
        if data_readiness <= 2:
            blocking_issues.append("data_readiness_low")
        if deliverable_clarity <= 2:
            blocking_issues.append("deliverable_unclear")
        if decision == "go":
            reasons.append("评分达标，可进入主文候选")
        elif decision == "hold":
            reasons.append("存在短板，建议人工复核后再入主文")
        else:
            reasons.append("当前价值/可行性不足，不建议进入主文")

        items.append(
            {
                "unit_id": unit.get("id"),
                "title": unit.get("title") or "",
                "problem_importance": problem_importance,
                "evidence_gap_reality": evidence_gap_reality,
                "data_readiness": data_readiness,
                "novelty_substance": novelty_substance,
                "deliverable_clarity": deliverable_clarity,
                "total_score": total_score,
                "decision": decision,
                "reasons": reasons,
                "blocking_issues": blocking_issues,
            }
        )

    go_count = sum(1 for x in items if x["decision"] == "go")
    hold_count = sum(1 for x in items if x["decision"] == "hold")
    drop_count = sum(1 for x in items if x["decision"] == "drop")
    return {
        "schema_version": "urpe-topic-triage.v1",
        "items": items,
        "summary": {
            "go_count": go_count,
            "hold_count": hold_count,
            "drop_count": drop_count,
            "status": "pass" if drop_count == 0 else "needs_review",
        },
    }


def _detect_source_types(report_text: str) -> list[str]:
    text = (report_text or "").lower()
    source_types: list[str] = []
    if any(k in text for k in ["guideline", "指南", "共识"]):
        source_types.append("guideline")
    if any(k in text for k in ["meta-analysis", "systematic review", "系统综述", "荟萃"]):
        source_types.append("systematic_review_meta")
    if "rct" in text or "randomized" in text:
        source_types.append("rct")
    if any(k in text for k in ["cohort", "队列", "uk biobank"]):
        source_types.append("cohort")
    if "mr" in text or "mendelian randomization" in text:
        source_types.append("mr")
    if any(k in text for k in ["mechanism", "机制", "omics", "组学"]):
        source_types.append("mechanistic")
    if any(k in text for k in ["preprint", "arxiv", "medrxiv"]):
        source_types.append("preprint_or_secondary")
    if not source_types:
        source_types.append("unknown")
    return source_types


def _grade_evidence_level(source_types: list[str], claim_text: str) -> str:
    text = (claim_text or "").lower()
    if "unknown" in source_types:
        if any(k in text for k in ["可能", "may", "might", "假设", "propose"]):
            return "speculative"
        return "low"
    if any(s in source_types for s in ["guideline", "systematic_review_meta", "rct"]):
        return "high"
    if any(s in source_types for s in ["cohort", "mr", "mechanistic"]):
        return "moderate"
    if "preprint_or_secondary" in source_types:
        return "low"
    return "low"


def run_evidence_strength(
    planning_units: dict,
    report_text: str,
    sources_data: dict | None = None,
) -> dict:
    """
    ISDoc:
    - 功能: 产出 evidence_strength.json（claim 级证据分级）
    """
    _ = sources_data
    units = planning_units.get("units") or []
    source_types = _detect_source_types(report_text)
    claims: list[dict] = []
    for i, unit in enumerate([u for u in units if u.get("type") == "path"], start=1):
        claim_text = (
            unit.get("research_question")
            or unit.get("core_hypothesis")
            or unit.get("title")
            or ""
        )
        level = _grade_evidence_level(source_types, claim_text)
        consistency = "conflicting" if "争议" in report_text or "conflict" in report_text.lower() else "consistent"
        if consistency == "consistent" and level in {"moderate", "high"}:
            translation_readiness = "high"
        elif level == "low":
            translation_readiness = "low"
        else:
            translation_readiness = "medium"
        allow_in_main = level in {"high", "moderate"}
        claims.append(
            {
                "claim_id": f"claim_{i:02d}",
                "unit_id": unit.get("id"),
                "claim": claim_text,
                "source_types": source_types,
                "evidence_level": level,
                "consistency": consistency,
                "translation_readiness": translation_readiness,
                "main_gaps": [],
                "allow_in_main_plan": allow_in_main,
            }
        )

    summary = {
        "high": sum(1 for c in claims if c["evidence_level"] == "high"),
        "moderate": sum(1 for c in claims if c["evidence_level"] == "moderate"),
        "low": sum(1 for c in claims if c["evidence_level"] == "low"),
        "speculative": sum(1 for c in claims if c["evidence_level"] == "speculative"),
    }
    summary["status"] = "pass" if (summary["low"] + summary["speculative"]) == 0 else "needs_review"
    return {
        "schema_version": "urpe-evidence-strength.v1",
        "claims": claims,
        "summary": summary,
    }


def apply_p3_gate(
    planning_units: dict,
    topic_triage: dict,
    evidence_strength: dict,
) -> tuple[dict, dict]:
    """
    ISDoc:
    - 功能: 将 triage + evidence 结果回流到 planning_units，并给出门控摘要
    """
    triage_map = {x.get("unit_id"): x for x in (topic_triage.get("items") or [])}
    claim_map = {x.get("unit_id"): x for x in (evidence_strength.get("claims") or [])}
    updated = deepcopy(planning_units)
    units = updated.get("units") or []

    main_allow_ids: list[str] = []
    hold_ids: list[str] = []
    drop_ids: list[str] = []
    for unit in units:
        if unit.get("type") != "path":
            continue
        uid = unit.get("id")
        triage = triage_map.get(uid) or {}
        claim = claim_map.get(uid) or {}
        triage_decision = triage.get("decision", "hold")
        ev_level = claim.get("evidence_level", "speculative")

        if triage_decision == "drop":
            gate_decision = "drop"
        elif triage_decision == "hold":
            gate_decision = "hold"
        elif ev_level in {"low", "speculative"}:
            gate_decision = "hold"
        else:
            gate_decision = "go"

        allow_in_main = gate_decision == "go"
        unit["p3_gate"] = {
            "triage_decision": triage_decision,
            "evidence_level": ev_level,
            "allow_in_main_plan": allow_in_main,
            "gate_decision": gate_decision,
            "reasons": triage.get("reasons") or [],
        }
        if gate_decision == "go":
            main_allow_ids.append(uid)
        elif gate_decision == "hold":
            hold_ids.append(uid)
        else:
            drop_ids.append(uid)

    updated["units"] = units
    gate_summary = {
        "main_allow_unit_ids": main_allow_ids,
        "hold_unit_ids": hold_ids,
        "drop_unit_ids": drop_ids,
        "status": "blocked" if len(main_allow_ids) == 0 else ("needs_review" if hold_ids or drop_ids else "pass"),
    }
    return updated, gate_summary


def filter_planning_units_for_main_plan(planning_units: dict) -> dict:
    """
    ISDoc:
    - 功能: 仅保留可进入主文的 path 单元，其余非 path 单元原样保留
    """
    cloned = deepcopy(planning_units)
    units = cloned.get("units") or []
    filtered: list[dict] = []
    for unit in units:
        if unit.get("type") != "path":
            filtered.append(unit)
            continue
        gate = unit.get("p3_gate") or {}
        if gate.get("allow_in_main_plan"):
            filtered.append(unit)
    cloned["units"] = filtered
    return cloned


def render_topic_triage_summary(topic_triage: dict) -> str:
    """
    ISDoc:
    - 功能: 渲染 topic triage 摘要到主文顶部
    """
    s = topic_triage.get("summary") or {}
    return (
        "## 选题筛选摘要\n\n"
        f"- go：{s.get('go_count', 0)}\n"
        f"- hold：{s.get('hold_count', 0)}\n"
        f"- drop：{s.get('drop_count', 0)}\n"
    )


def render_evidence_strength_summary(evidence_strength: dict) -> str:
    """
    ISDoc:
    - 功能: 渲染 evidence strength 摘要到主文顶部
    """
    s = evidence_strength.get("summary") or {}
    return (
        "## 证据强度摘要\n\n"
        f"- high：{s.get('high', 0)}\n"
        f"- moderate：{s.get('moderate', 0)}\n"
        f"- low：{s.get('low', 0)}\n"
        f"- speculative：{s.get('speculative', 0)}\n"
    )
