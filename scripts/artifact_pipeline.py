"""
Artifact pipeline (postprocess + persist).

ISDoc:
- 功能: 承载 write_output_dir_flow 的重逻辑（URPE 拼装、质控、门控、落盘）
- 约束: 不改变对外函数签名与输出契约；仅做模块拆分以瘦身 research_output.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

try:
    from scripts.artifact_writer import build_artifact_manifest, write_json_utf8  # type: ignore[no-redef]
except ImportError:
    from artifact_writer import build_artifact_manifest, write_json_utf8  # type: ignore[no-redef]

try:
    from scripts.source_extractor import extract_sources_data  # type: ignore[no-redef]
except ImportError:
    from source_extractor import extract_sources_data  # type: ignore[no-redef]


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
    - 功能: _write_output_dir 的输出层实现（重逻辑版本）
    """
    base = Path(output_dir)
    research_dir = base / f"research-{interaction_id[:12]}"
    research_dir.mkdir(parents=True, exist_ok=True)

    report_path = research_dir / "report.md"
    report_path.write_text(report_text, encoding="utf-8")

    planning_units: dict | None = None
    planning_stats: dict | None = None
    planning_warnings: list[str] = []
    urpe_artifacts: dict | None = None
    plan_status_obj: dict | None = None
    topic_triage_obj: dict | None = None
    evidence_strength_obj: dict | None = None
    p3_gate_summary: dict | None = None
    question_text = ""
    research_plan_file = None
    research_plan_trace = None

    if research_plan_enabled:
        try:
            input_query_path = research_dir / "input_query.txt"
            final_query_path = research_dir / "final_query.txt"
            if input_query_path.exists():
                question_text = input_query_path.read_text(encoding="utf-8").strip()
            elif final_query_path.exists():
                question_text = final_query_path.read_text(encoding="utf-8").strip()
        except Exception:
            question_text = ""

        try:
            urpe_artifacts = build_urpe_p0_artifacts_fn(
                report_text=report_text,
                topic=question_text or "未指定主题",
                field="general",
            )
            methodology_lint = run_methodology_lint_fn(urpe_artifacts["study_designs"])
            urpe_artifacts["research_trace"]["methodology_lint"] = methodology_lint
            if methodology_lint.get("status") in {"needs_review", "blocked"}:
                urpe_artifacts["research_trace"]["status"] = methodology_lint.get("status")
            if "plan_status" not in urpe_artifacts["research_trace"]:
                check_statuses = [
                    "blocked"
                    if (c.get("critical_missing") or [])
                    else ("pass" if c.get("status") == "pass" else "needs_review")
                    for c in (methodology_lint.get("checks") or [])
                ]
                urpe_artifacts["research_trace"]["plan_status"] = {
                    "status": methodology_lint.get("status", "needs_review"),
                    "summary": {
                        "total_path_units": len(check_statuses),
                        "blocked_path_units": sum(1 for s in check_statuses if s == "blocked"),
                        "needs_review_path_units": sum(1 for s in check_statuses if s == "needs_review"),
                        "pass_path_units": sum(1 for s in check_statuses if s == "pass"),
                    },
                }

            planning_units = build_planning_units_from_urpe_fn(
                question=question_text,
                urpe_artifacts=urpe_artifacts,
            )
            planning_units = apply_methodology_lint_to_planning_units_fn(planning_units, methodology_lint)
            regeneration_policy = {
                "enabled": bool(enable_targeted_regeneration),
                "status_threshold": regeneration_status_threshold,
                "max_attempts": max(1, int(max_regeneration_attempts)),
                "regenerate_failed_only": bool(regenerate_failed_only),
                "replacement_mode": "whitelist_patch",
            }
            urpe_artifacts["research_trace"]["regeneration_policy"] = regeneration_policy
            if enable_targeted_regeneration:
                planning_units, regeneration_report, post_lint = apply_targeted_regeneration_fn(
                    planning_units=planning_units,
                    evidence_map=urpe_artifacts.get("evidence_map") or {},
                    trace=urpe_artifacts.get("research_trace") or {},
                    policy=regeneration_policy,
                )
            else:
                regeneration_report = {
                    "policy": regeneration_policy,
                    "summary": {
                        "eligible_units": 0,
                        "attempted_units": 0,
                        "total_attempt_rounds": 0,
                        "second_pass_triggered": 0,
                        "improved_units": 0,
                        "unchanged_units": 0,
                        "failed_units": 0,
                    },
                    "items": [],
                }
                path_units = [u for u in (planning_units.get("units") or []) if u.get("type") == "path"]
                post_lint = run_methodology_lint_fn(
                    {"study_designs": [u.get("study_design_struct") or {} for u in path_units]}
                )
            urpe_artifacts["research_trace"]["targeted_regeneration"] = regeneration_report
            urpe_artifacts["research_trace"]["methodology_lint"] = post_lint
            plan_status_obj = compute_plan_status_from_units_fn(planning_units)
            urpe_artifacts["research_trace"]["plan_status"] = plan_status_obj
            urpe_artifacts["research_trace"]["status"] = plan_status_obj.get("status", "needs_review")
            topic_triage_obj = run_topic_triage_fn(
                planning_units,
                evidence_map=urpe_artifacts.get("evidence_map"),
                research_trace=urpe_artifacts.get("research_trace"),
            )
            evidence_strength_obj = run_evidence_strength_fn(
                planning_units,
                report_text=report_text,
                sources_data=None,
            )
            planning_units, p3_gate_summary = apply_p3_gate_fn(
                planning_units,
                topic_triage=topic_triage_obj,
                evidence_strength=evidence_strength_obj,
            )
            urpe_artifacts["research_trace"]["topic_triage"] = topic_triage_obj
            urpe_artifacts["research_trace"]["evidence_strength"] = evidence_strength_obj
            urpe_artifacts["research_trace"]["p3_gate"] = p3_gate_summary
            if p3_gate_summary.get("status") == "blocked":
                urpe_artifacts["research_trace"]["status"] = "blocked"
            elif p3_gate_summary.get("status") == "needs_review" and urpe_artifacts["research_trace"].get("status") != "blocked":
                urpe_artifacts["research_trace"]["status"] = "needs_review"
        except Exception as exc:
            console.print(f"[yellow]Warning:[/yellow] Failed to build URPE-driven planning units: {exc}")
            planning_units = None

        if planning_units is not None:
            planning_warnings = validate_planning_units_fn(planning_units)
            planning_stats = collect_planning_stats_fn(planning_units)
            (research_dir / "planning_units.json").write_text(
                json.dumps(planning_units, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        else:
            planning_stats = None
            planning_warnings = []

        research_plan_md: str | None = None
        research_plan_trace = None
        try:
            if planning_units is not None:
                planning_units_for_main = filter_planning_units_for_main_plan_fn(planning_units)
                research_plan_md = build_research_plan_markdown_from_units_fn(planning_units_for_main)
                research_plan_trace = {
                    "source_report": "report.md",
                    "note": "Generated from planning_units.json (URPE-driven P1 pipeline)",
                    "unit_count": len(planning_units_for_main.get("units") or []),
                }
            else:
                raise RuntimeError("planning_units not available; falling back to legacy builder")
        except Exception:
            research_plan_result = build_research_plan_markdown_legacy_fn(report_text)
            if isinstance(research_plan_result, tuple):
                research_plan_md, research_plan_trace = research_plan_result
            else:
                research_plan_md = research_plan_result
                research_plan_trace = {
                    "source_report": "report.md",
                    "note": "Legacy version without trace",
                }

        if research_plan_md and urpe_artifacts is not None:
            try:
                if plan_status_obj is None and planning_units is not None:
                    plan_status_obj = compute_plan_status_from_units_fn(planning_units)
                    urpe_artifacts["research_trace"]["plan_status"] = plan_status_obj
                research_plan_md, research_plan_trace = compose_research_plan_document_fn(
                    research_plan_md=research_plan_md,
                    research_plan_trace=research_plan_trace,
                    urpe_artifacts=urpe_artifacts,
                    planning_units=planning_units,
                    plan_status_obj=plan_status_obj,
                    topic_triage_obj=topic_triage_obj,
                    evidence_strength_obj=evidence_strength_obj,
                    p3_gate_summary=p3_gate_summary,
                )
            except Exception as exc:
                console.print(f"[yellow]Warning:[/yellow] Failed to append methodology lint section: {exc}")

        if research_plan_md:
            research_plan_path = research_dir / "research_plan.md"
            research_plan_path.write_text(research_plan_md, encoding="utf-8")
            research_plan_file = str(research_plan_path)
            try:
                research_plan_html_path = research_dir / "research_plan.html"
                research_plan_html_path.write_text(
                    research_plan_md_to_html_fn(research_plan_md),
                    encoding="utf-8",
                )
            except Exception as exc:
                console.print(f"[yellow]Warning:[/yellow] Failed to write research_plan.html: {exc}")
            if research_plan_trace:
                trace_path = research_dir / "research_plan_trace.json"
                trace_path.write_text(
                    json.dumps(research_plan_trace, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )

    if fmt != "md":
        converted_name = f"report.{fmt}"
        convert_report_fn(report_text, fmt, str(research_dir / converted_name))

    outputs_data = []
    sources: list[str] = []
    if interaction.outputs:
        for i, output in enumerate(interaction.outputs):
            text = getattr(output, "text", None)
            entry: dict = {"index": i, "text": text}
            outputs_data.append(entry)
            if text:
                urls = re.findall(r'https?://[^\s\)>\]"\']+', text)
                sources.extend(urls)

    interaction_data = {
        "id": interaction_id,
        "status": getattr(interaction, "status", "unknown"),
        "outputCount": len(outputs_data),
        "outputs": outputs_data,
    }
    write_json_utf8(research_dir / "interaction.json", interaction_data)

    sources_data = extract_sources_data(report_text or "")
    write_json_utf8(research_dir / "sources.json", sources_data)

    if research_plan_enabled:
        try:
            urpe_artifacts = write_urpe_artifacts_outputs_fn(
                research_dir=research_dir,
                urpe_artifacts=urpe_artifacts,
                report_text=report_text,
                question_text=question_text,
            )
        except Exception as exc:
            console.print(f"[yellow]Warning:[/yellow] Failed to build URPE artifacts: {exc}")

    metadata = {
        "id": interaction_id,
        "status": getattr(interaction, "status", "unknown"),
        "report_file": str(report_path),
        "report_size_bytes": len(report_text.encode("utf-8")),
        "output_count": len(outputs_data),
        "source_count": sources_data["summary"]["total_references"],
        "research_plan_enabled": bool(research_plan_enabled),
        "research_plan_file": research_plan_file,
    }
    if planning_stats is not None:
        metadata["planning_stats"] = planning_stats
    if planning_warnings:
        metadata["planning_warnings"] = planning_warnings
    metadata = merge_urpe_metadata_fn(metadata, urpe_artifacts)
    if duration_seconds is not None:
        metadata["duration_seconds"] = duration_seconds
    if usage is not None:
        metadata["usage"] = usage
    artifact_manifest = build_artifact_manifest(research_dir)
    write_json_utf8(research_dir / "artifact_manifest.json", artifact_manifest)

    metadata["artifact_manifest_file"] = str(research_dir / "artifact_manifest.json")
    metadata["artifact_count"] = artifact_manifest["summary"]["artifact_count"]
    write_json_utf8(research_dir / "metadata.json", metadata)

    summary_text = report_text[:200].replace("\n", " ").strip()
    if len(report_text) > 200:
        summary_text += "..."
    compact = {
        "id": interaction_id,
        "status": getattr(interaction, "status", "unknown"),
        "output_dir": str(research_dir),
        "report_file": str(report_path),
        "report_size_bytes": len(report_text.encode("utf-8")),
        "summary": summary_text,
        "artifact_manifest_file": str(research_dir / "artifact_manifest.json"),
        "artifact_count": artifact_manifest["summary"]["artifact_count"],
    }
    if duration_seconds is not None:
        compact["duration_seconds"] = duration_seconds
    if usage is not None and "estimated_cost_usd" in usage:
        compact["estimated_cost_usd"] = usage["estimated_cost_usd"]
    return compact

