"""
Research plan markdown composition helpers.

ISDoc:
- 功能: 统一拼装 research_plan 主文顶部摘要与附录
- 目标: 将渲染细节从 orchestrator 中剥离
"""
from __future__ import annotations

from typing import Callable


def compose_research_plan_document(
    research_plan_md: str,
    research_plan_trace: dict | None,
    urpe_artifacts: dict,
    planning_units: dict | None,
    plan_status_obj: dict | None,
    topic_triage_obj: dict | None,
    evidence_strength_obj: dict | None,
    p3_gate_summary: dict | None,
    *,
    run_methodology_lint_fn: Callable[[dict], dict],
    render_topic_triage_summary_fn: Callable[[dict], str],
    render_evidence_strength_summary_fn: Callable[[dict], str],
    render_methodology_lint_summary_fn: Callable[[dict], str],
    render_methodology_lint_appendix_fn: Callable[[dict], str],
    render_plan_status_summary_fn: Callable[[dict], str],
    render_targeted_regeneration_summary_fn: Callable[[dict], str],
) -> tuple[str, dict | None]:
    """
    ISDoc:
    - 功能: 组装 P2/P3 摘要到 research_plan.md，并更新 trace 摘要
    """
    methodology_lint = urpe_artifacts["research_trace"].get("methodology_lint")
    if methodology_lint is None:
        methodology_lint = run_methodology_lint_fn(urpe_artifacts["study_designs"])
    urpe_artifacts["research_trace"]["methodology_lint"] = methodology_lint
    if methodology_lint.get("status") in {"needs_review", "blocked"}:
        urpe_artifacts["research_trace"]["status"] = methodology_lint.get("status")
    if plan_status_obj is None and planning_units is not None:
        # 保持 orchestrator 层传入为主；这里仅兜底保持稳定
        pass

    triage_summary = render_topic_triage_summary_fn(topic_triage_obj) if topic_triage_obj else ""
    evidence_summary = (
        render_evidence_strength_summary_fn(evidence_strength_obj) if evidence_strength_obj else ""
    )
    summary = render_methodology_lint_summary_fn(methodology_lint)
    appendix = render_methodology_lint_appendix_fn(methodology_lint)
    plan_summary = render_plan_status_summary_fn(plan_status_obj) if plan_status_obj else ""
    regen_summary = ""
    if urpe_artifacts["research_trace"].get("targeted_regeneration"):
        regen_summary = render_targeted_regeneration_summary_fn(
            urpe_artifacts["research_trace"]["targeted_regeneration"]
        )

    merged_md = (
        plan_summary
        + "\n"
        + triage_summary
        + "\n"
        + evidence_summary
        + "\n"
        + summary
        + "\n"
        + regen_summary
        + "\n"
        + research_plan_md.rstrip()
        + "\n\n---\n\n"
        + appendix
        + "\n"
    )

    if research_plan_trace is not None:
        research_plan_trace["methodology_lint_status"] = methodology_lint.get("status")
        if plan_status_obj is not None:
            research_plan_trace["plan_status"] = plan_status_obj
        if topic_triage_obj is not None:
            research_plan_trace["topic_triage_summary"] = topic_triage_obj.get("summary")
        if evidence_strength_obj is not None:
            research_plan_trace["evidence_strength_summary"] = evidence_strength_obj.get("summary")
        if p3_gate_summary is not None:
            research_plan_trace["p3_gate"] = p3_gate_summary
        if urpe_artifacts["research_trace"].get("targeted_regeneration"):
            research_plan_trace["targeted_regeneration"] = urpe_artifacts["research_trace"][
                "targeted_regeneration"
            ]["summary"]

    return merged_md, research_plan_trace
