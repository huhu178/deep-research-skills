"""
Research output persistence helpers.

ISDoc:
- 功能: 将 URPE artifacts 落盘与 metadata 汇总从 orchestrator 剥离
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

try:
    from scripts.artifact_writer import build_artifact_manifest, write_json_utf8  # type: ignore[no-redef]
except ImportError:
    from artifact_writer import build_artifact_manifest, write_json_utf8  # type: ignore[no-redef]

try:
    from scripts.artifact_pipeline import write_output_dir_flow as _write_output_dir_flow_impl  # type: ignore[no-redef]
except ImportError:
    from artifact_pipeline import write_output_dir_flow as _write_output_dir_flow_impl  # type: ignore[no-redef]

try:
    from scripts.source_extractor import extract_sources_data  # type: ignore[no-redef]
except ImportError:
    from source_extractor import extract_sources_data  # type: ignore[no-redef]

_write_json_utf8 = write_json_utf8
_build_artifact_manifest = build_artifact_manifest


def write_urpe_artifacts_outputs(
    research_dir: Path,
    urpe_artifacts: dict | None,
    report_text: str,
    question_text: str,
    *,
    build_urpe_p0_artifacts_fn: Callable[..., dict],
    run_methodology_lint_fn: Callable[[dict], dict],
) -> dict:
    """
    ISDoc:
    - 功能: 输出 URPE 相关 JSON 工件（含 P3.0 产物）
    """
    artifacts = urpe_artifacts
    if artifacts is None:
        artifacts = build_urpe_p0_artifacts_fn(
            report_text=report_text,
            topic=question_text or "未指定主题",
            field="general",
        )

    methodology_lint = run_methodology_lint_fn(artifacts["study_designs"])
    artifacts["research_trace"]["methodology_lint"] = methodology_lint
    if methodology_lint.get("status") in {"needs_review", "blocked"}:
        artifacts["research_trace"]["status"] = methodology_lint.get("status")

    def _write(name: str, data: dict) -> None:
        (research_dir / name).write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    _write("evidence_map.json", artifacts["evidence_map"])
    _write("hypotheses.json", artifacts["hypotheses"])
    _write("study_designs.json", artifacts["study_designs"])
    _write("research_trace.json", artifacts["research_trace"])

    trace = artifacts["research_trace"]
    if trace.get("topic_triage") is not None:
        _write("topic_triage.json", trace["topic_triage"])
    if trace.get("evidence_strength") is not None:
        _write("evidence_strength.json", trace["evidence_strength"])
    if trace.get("targeted_regeneration") is not None:
        _write("targeted_regeneration.json", trace["targeted_regeneration"])

    return artifacts


def merge_urpe_metadata(metadata: dict, urpe_artifacts: dict | None) -> dict:
    """
    ISDoc:
    - 功能: 将 URPE 摘要字段合并进 metadata
    """
    if urpe_artifacts is None:
        return metadata

    trace = urpe_artifacts["research_trace"]
    metadata["urpe"] = {
        "enabled": True,
        "status": trace["status"],
        "quality_control": trace["quality_control"],
    }
    if "methodology_lint" in trace:
        metadata["urpe"]["methodology_lint"] = trace["methodology_lint"]
    if "plan_status" in trace:
        metadata["urpe"]["plan_status"] = trace["plan_status"]
    if "topic_triage" in trace:
        metadata["urpe"]["topic_triage"] = trace["topic_triage"].get("summary")
    if "evidence_strength" in trace:
        metadata["urpe"]["evidence_strength"] = trace["evidence_strength"].get("summary")
    if "p3_gate" in trace:
        metadata["urpe"]["p3_gate"] = trace["p3_gate"]
    if "targeted_regeneration" in trace:
        metadata["urpe"]["targeted_regeneration"] = (
            trace["targeted_regeneration"].get("summary")
            if isinstance(trace["targeted_regeneration"], dict)
            else trace["targeted_regeneration"]
        )
    return metadata


def write_output_dir_flow(
    output_dir: str,
    interaction_id: str,
    interaction: object,
    report_text: str,
    duration_seconds: int | None = None,
    usage: dict | None = None,
    fmt: str = "md",
    research_plan_enabled: bool = False,
    enable_targeted_regeneration: bool = True,
    regenerate_failed_only: bool = True,
    max_regeneration_attempts: int = 1,
    regeneration_status_threshold: str = "blocked",
    *,
    console: Any,
    build_urpe_p0_artifacts_fn: Callable[..., dict],
    run_methodology_lint_fn: Callable[[dict], dict],
    build_planning_units_from_urpe_fn: Callable[[str, dict], dict],
    apply_methodology_lint_to_planning_units_fn: Callable[[dict, dict], dict],
    apply_targeted_regeneration_fn: Callable[..., tuple[dict, dict, dict]],
    compute_plan_status_from_units_fn: Callable[[dict], dict],
    run_topic_triage_fn: Callable[..., dict],
    run_evidence_strength_fn: Callable[..., dict],
    apply_p3_gate_fn: Callable[[dict, dict, dict], tuple[dict, dict]],
    validate_planning_units_fn: Callable[[dict], list[str]],
    collect_planning_stats_fn: Callable[[dict], dict],
    filter_planning_units_for_main_plan_fn: Callable[[dict], dict],
    build_research_plan_markdown_from_units_fn: Callable[[dict], str],
    build_research_plan_markdown_legacy_fn: Callable[[str], Any],
    compose_research_plan_document_fn: Callable[..., tuple[str, dict | None]],
    research_plan_md_to_html_fn: Callable[[str], str],
    write_urpe_artifacts_outputs_fn: Callable[..., dict],
    merge_urpe_metadata_fn: Callable[[dict, dict | None], dict],
    convert_report_fn: Callable[[str, str, str], None],
) -> dict:
    """
    ISDoc:
    - 功能: _write_output_dir 的输出层实现
    """
    return _write_output_dir_flow_impl(
        output_dir,
        interaction_id,
        interaction,
        report_text,
        duration_seconds=duration_seconds,
        usage=usage,
        fmt=fmt,
        research_plan_enabled=research_plan_enabled,
        enable_targeted_regeneration=enable_targeted_regeneration,
        regenerate_failed_only=regenerate_failed_only,
        max_regeneration_attempts=max_regeneration_attempts,
        regeneration_status_threshold=regeneration_status_threshold,
        console=console,
        build_urpe_p0_artifacts_fn=build_urpe_p0_artifacts_fn,
        run_methodology_lint_fn=run_methodology_lint_fn,
        build_planning_units_from_urpe_fn=build_planning_units_from_urpe_fn,
        apply_methodology_lint_to_planning_units_fn=apply_methodology_lint_to_planning_units_fn,
        apply_targeted_regeneration_fn=apply_targeted_regeneration_fn,
        compute_plan_status_from_units_fn=compute_plan_status_from_units_fn,
        run_topic_triage_fn=run_topic_triage_fn,
        run_evidence_strength_fn=run_evidence_strength_fn,
        apply_p3_gate_fn=apply_p3_gate_fn,
        validate_planning_units_fn=validate_planning_units_fn,
        collect_planning_stats_fn=collect_planning_stats_fn,
        filter_planning_units_for_main_plan_fn=filter_planning_units_for_main_plan_fn,
        build_research_plan_markdown_from_units_fn=build_research_plan_markdown_from_units_fn,
        build_research_plan_markdown_legacy_fn=build_research_plan_markdown_legacy_fn,
        compose_research_plan_document_fn=compose_research_plan_document_fn,
        research_plan_md_to_html_fn=research_plan_md_to_html_fn,
        write_urpe_artifacts_outputs_fn=write_urpe_artifacts_outputs_fn,
        merge_urpe_metadata_fn=merge_urpe_metadata_fn,
        convert_report_fn=convert_report_fn,
    )
