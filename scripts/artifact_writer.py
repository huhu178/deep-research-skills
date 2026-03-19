"""
Artifact writing helpers (OpenClaw host-friendly).

ISDoc:
- 功能: 统一 JSON 写盘与 artifact manifest 生成
- 约束: 不改变外部输出契约；仅做模块拆分以减轻输出层复杂度
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_json_utf8(path: Path, data: dict[str, Any]) -> None:
    """
    ISDoc:
    - 功能: 统一 JSON UTF-8 写盘，避免本地默认编码导致乱码
    """
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )


def build_artifact_manifest(research_dir: Path) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 生成宿主可索引的 artifact manifest（OpenClaw workspace 友好）
    """

    def _guess_kind(name: str) -> str:
        if name in {"metadata.json", "artifact_manifest.json"}:
            return "index"
        if name in {"interaction.json", "interaction_final.json"}:
            return "interaction"
        if name.endswith(".md") and name.startswith("report"):
            return "report"
        if name.endswith(".md") and name.startswith("research_plan"):
            return "plan"
        if name.endswith(".html") and name.startswith("research_plan"):
            return "plan"
        if name.endswith(".json") and name.endswith("_trace.json"):
            return "trace"
        if name in {"research_trace.json", "research_plan_trace.json"}:
            return "trace"
        if name in {"planning_units.json", "evidence_map.json", "hypotheses.json", "study_designs.json"}:
            return "artifact"
        if name in {"topic_triage.json", "evidence_strength.json", "targeted_regeneration.json"}:
            return "artifact"
        if name.endswith(".pdf"):
            return "report"
        return "file"

    def _guess_mime(name: str) -> str:
        if name.endswith(".json"):
            return "application/json"
        if name.endswith(".md"):
            return "text/markdown"
        if name.endswith(".html"):
            return "text/html"
        if name.endswith(".pdf"):
            return "application/pdf"
        if name.endswith(".txt"):
            return "text/plain"
        return "application/octet-stream"

    ordered_files = [
        "report.md",
        "report.html",
        "report.pdf",
        "sources.json",
        "metadata.json",
        "interaction.json",
        "interaction_final.json",
        "research_plan.md",
        "research_plan.html",
        "research_plan_trace.json",
        "planning_units.json",
        "evidence_map.json",
        "hypotheses.json",
        "study_designs.json",
        "research_trace.json",
        "topic_triage.json",
        "evidence_strength.json",
        "targeted_regeneration.json",
        "run_config.json",
        "input_query.txt",
        "final_query.txt",
        "timeline.json",
        "context_manifest.json",
        "urpe_summary.json",
    ]

    artifacts: list[dict[str, Any]] = []
    for rel in ordered_files:
        p = research_dir / rel
        if p.exists() and p.is_file():
            artifacts.append(
                {
                    "name": rel,
                    "relative_path": rel,
                    # 绝对路径仅用于调试；宿主消费应优先使用 relative_path
                    "absolute_path": str(p),
                    "size_bytes": p.stat().st_size,
                    "kind": _guess_kind(rel),
                    "mime": _guess_mime(rel),
                }
            )

    return {
        "schema_version": "opnclaw-artifact-manifest.v1",
        "artifact_root": str(research_dir),
        "artifact_root_relative": research_dir.name,
        "artifact_parent": str(research_dir.parent),
        "artifacts": artifacts,
        "summary": {
            "artifact_count": len(artifacts),
            "has_research_plan": any(a["name"] == "research_plan.md" for a in artifacts),
            "has_p3_gate_artifacts": any(
                a["name"] in {"topic_triage.json", "evidence_strength.json"} for a in artifacts
            ),
        },
    }

