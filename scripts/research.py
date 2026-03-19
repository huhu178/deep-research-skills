# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
#     "rich>=13.0.0",
#     "markdown>=3.5",
# ]
# ///
"""Start, monitor, and save Gemini Deep Research interactions.

Wraps the Gemini Interactions API to launch background deep-research
tasks, poll their status, and export the final report as Markdown.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import time
import uuid
from functools import partial
from pathlib import Path
from typing import Any, Callable, Literal

from google import genai
from google.genai import types
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

try:
    from scripts.research_flow import (
        cmd_report_flow as _cmd_report_flow_impl,
        cmd_status_flow as _cmd_status_flow_impl,
        cmd_start_flow as _cmd_start_flow_impl,
        poll_and_save_flow as _poll_and_save_flow_impl,
    )
    from scripts.report_convert import (
        convert_report as _convert_report_impl,
        md_to_html as _md_to_html_impl,
        research_plan_md_to_html as _research_plan_md_to_html_impl,
    )
    from scripts.research_output import (
        merge_urpe_metadata as _merge_urpe_metadata_impl,
        write_output_dir_flow as _write_output_dir_flow_impl,
        write_urpe_artifacts_outputs as _write_urpe_artifacts_outputs_impl,
    )
    from scripts.research_cache import (
        check_research_cache as _check_research_cache_impl,
        get_cache_key as _get_cache_key_impl,
        save_research_cache as _save_research_cache_impl,
    )
    from scripts.research_state import (
        add_research_id as _add_research_id_adapter,
        get_state_path as _get_state_path_adapter,
        load_state as _load_state_adapter,
        record_research_completion as _record_research_completion_adapter,
        save_state as _save_state_adapter,
    )
    from scripts.concurrency_guard import create_concurrency_guard
    from scripts.runtime_config import load_runtime_config
    from scripts.state_backend import create_state_backend
    from scripts.store_resolver import resolve_store_name as _resolve_store_name_impl
    from scripts.research_plan_renderer import (
        compose_research_plan_document as _compose_research_plan_document_impl,
    )
    from scripts.p3_gate import (
        apply_p3_gate as _apply_p3_gate_impl,
        filter_planning_units_for_main_plan as _filter_planning_units_for_main_plan_impl,
        render_evidence_strength_summary as _render_evidence_strength_summary_impl,
        render_topic_triage_summary as _render_topic_triage_summary_impl,
        run_evidence_strength as _run_evidence_strength_impl,
        run_topic_triage as _run_topic_triage_impl,
    )
    from scripts.methodology_lint import (
        apply_methodology_lint_to_planning_units as _apply_methodology_lint_to_planning_units_impl,
        compute_plan_status_from_units as _compute_plan_status_from_units_impl,
        has_meaningful_improvement as _has_meaningful_improvement_impl,
        render_methodology_lint_appendix as _render_methodology_lint_appendix_impl,
        render_methodology_lint_summary as _render_methodology_lint_summary_impl,
        render_plan_status_summary as _render_plan_status_summary_impl,
        run_methodology_lint as _run_methodology_lint_impl,
    )
    from scripts.methodology_rules import classify_missing_items as _classify_missing_items_impl
    from scripts.regeneration import (
        apply_targeted_regeneration as _apply_targeted_regeneration_impl,
        build_targeted_regeneration_prompt as _build_targeted_regeneration_prompt_impl,
        detect_unit_drift as _detect_unit_drift_impl,
        merge_repaired_unit_with_whitelist as _merge_repaired_unit_with_whitelist_impl,
        regenerate_planning_unit as _regenerate_planning_unit_impl,
        render_targeted_regeneration_summary as _render_targeted_regeneration_summary_impl,
        select_regeneration_candidates as _select_regeneration_candidates_impl,
        should_retry_regeneration as _should_retry_regeneration_impl,
        study_design_struct_from_path_unit as _study_design_struct_from_path_unit_impl,
    )
except ImportError:
    from research_flow import (  # type: ignore[no-redef]
        cmd_report_flow as _cmd_report_flow_impl,
        cmd_status_flow as _cmd_status_flow_impl,
        cmd_start_flow as _cmd_start_flow_impl,
        poll_and_save_flow as _poll_and_save_flow_impl,
    )
    from report_convert import (  # type: ignore[no-redef]
        convert_report as _convert_report_impl,
        md_to_html as _md_to_html_impl,
        research_plan_md_to_html as _research_plan_md_to_html_impl,
    )
    from research_output import (  # type: ignore[no-redef]
        merge_urpe_metadata as _merge_urpe_metadata_impl,
        write_output_dir_flow as _write_output_dir_flow_impl,
        write_urpe_artifacts_outputs as _write_urpe_artifacts_outputs_impl,
    )
    from research_cache import (  # type: ignore[no-redef]
        check_research_cache as _check_research_cache_impl,
        get_cache_key as _get_cache_key_impl,
        save_research_cache as _save_research_cache_impl,
    )
    from research_state import (  # type: ignore[no-redef]
        add_research_id as _add_research_id_adapter,
        get_state_path as _get_state_path_adapter,
        load_state as _load_state_adapter,
        record_research_completion as _record_research_completion_adapter,
        save_state as _save_state_adapter,
    )
    from concurrency_guard import create_concurrency_guard  # type: ignore[no-redef]
    from runtime_config import load_runtime_config  # type: ignore[no-redef]
    from state_backend import create_state_backend  # type: ignore[no-redef]
    from store_resolver import resolve_store_name as _resolve_store_name_impl  # type: ignore[no-redef]
    from research_plan_renderer import (  # type: ignore[no-redef]
        compose_research_plan_document as _compose_research_plan_document_impl,
    )
    from p3_gate import (  # type: ignore[no-redef]
        apply_p3_gate as _apply_p3_gate_impl,
        filter_planning_units_for_main_plan as _filter_planning_units_for_main_plan_impl,
        render_evidence_strength_summary as _render_evidence_strength_summary_impl,
        render_topic_triage_summary as _render_topic_triage_summary_impl,
        run_evidence_strength as _run_evidence_strength_impl,
        run_topic_triage as _run_topic_triage_impl,
    )
    from methodology_lint import (  # type: ignore[no-redef]
        apply_methodology_lint_to_planning_units as _apply_methodology_lint_to_planning_units_impl,
        compute_plan_status_from_units as _compute_plan_status_from_units_impl,
        has_meaningful_improvement as _has_meaningful_improvement_impl,
        render_methodology_lint_appendix as _render_methodology_lint_appendix_impl,
        render_methodology_lint_summary as _render_methodology_lint_summary_impl,
        render_plan_status_summary as _render_plan_status_summary_impl,
        run_methodology_lint as _run_methodology_lint_impl,
    )
    from methodology_rules import classify_missing_items as _classify_missing_items_impl  # type: ignore[no-redef]
    from regeneration import (  # type: ignore[no-redef]
        apply_targeted_regeneration as _apply_targeted_regeneration_impl,
        build_targeted_regeneration_prompt as _build_targeted_regeneration_prompt_impl,
        detect_unit_drift as _detect_unit_drift_impl,
        merge_repaired_unit_with_whitelist as _merge_repaired_unit_with_whitelist_impl,
        regenerate_planning_unit as _regenerate_planning_unit_impl,
        render_targeted_regeneration_summary as _render_targeted_regeneration_summary_impl,
        select_regeneration_candidates as _select_regeneration_candidates_impl,
        should_retry_regeneration as _should_retry_regeneration_impl,
        study_design_struct_from_path_unit as _study_design_struct_from_path_unit_impl,
    )

console = Console(stderr=True)
_RUNTIME_CONFIG = load_runtime_config()
_STATE_BACKEND = create_state_backend(
    _RUNTIME_CONFIG.state_backend,
    state_filename=_RUNTIME_CONFIG.state_filename,
)
_CONCURRENCY_GUARD = create_concurrency_guard(
    max_global=_RUNTIME_CONFIG.max_concurrent_global,
    max_per_tenant=_RUNTIME_CONFIG.max_concurrent_per_tenant,
)


def _emit_structured_log(event: str, payload: dict) -> None:
    """
    ISDoc:
    - 功能: 输出结构化日志（可通过配置开关）
    """
    if not _RUNTIME_CONFIG.structured_logs_enabled:
        return
    data = {"event": event, **payload}
    console.print(f"[dim]{json.dumps(data, ensure_ascii=False)}[/dim]")

DEFAULT_AGENT = os.environ.get(
    "GEMINI_DEEP_RESEARCH_AGENT",
    "deep-research-pro-preview-12-2025",
)

# Run modes: keep backwards compatible while allowing structured planning mode.
RunMode = Literal["general", "research_planning"]

# ---------------------------------------------------------------------------
# MIME type maps (duplicated from upload.py -- PEP 723 standalone scripts)
# ---------------------------------------------------------------------------

VALIDATED_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".xml": "application/xml",
    ".txt": "text/plain",
    ".text": "text/plain",
    ".log": "text/plain",
    ".out": "text/plain",
    ".env": "text/plain",
    ".gitignore": "text/plain",
    ".gitattributes": "text/plain",
    ".dockerignore": "text/plain",
    ".html": "text/html",
    ".htm": "text/html",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".mdown": "text/markdown",
    ".mkd": "text/markdown",
    ".c": "text/x-c",
    ".h": "text/x-c",
    ".java": "text/x-java",
    ".kt": "text/x-kotlin",
    ".kts": "text/x-kotlin",
    ".go": "text/x-go",
    ".py": "text/x-python",
    ".pyw": "text/x-python",
    ".pyx": "text/x-python",
    ".pyi": "text/x-python",
    ".pl": "text/x-perl",
    ".pm": "text/x-perl",
    ".t": "text/x-perl",
    ".pod": "text/x-perl",
    ".lua": "text/x-lua",
    ".erl": "text/x-erlang",
    ".hrl": "text/x-erlang",
    ".tcl": "text/x-tcl",
    ".bib": "text/x-bibtex",
    ".diff": "text/x-diff",
}

TEXT_FALLBACK_EXTENSIONS: set[str] = {
    ".js", ".mjs", ".cjs", ".jsx",
    ".ts", ".mts", ".cts", ".tsx",
    ".json", ".jsonc", ".json5",
    ".css", ".scss", ".sass", ".less", ".styl",
    ".vue", ".svelte", ".astro",
    ".sh", ".bash", ".zsh", ".fish", ".ksh",
    ".bat", ".cmd", ".ps1", ".psm1",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
    ".properties", ".editorconfig", ".prettierrc",
    ".eslintrc", ".babelrc", ".npmrc",
    ".rb", ".php", ".rs", ".swift", ".scala", ".clj",
    ".ex", ".exs", ".hs", ".ml", ".fs", ".fsx",
    ".r", ".jl", ".nim", ".zig", ".dart",
    ".coffee", ".elm", ".v", ".cr", ".groovy",
    ".gradle", ".cmake", ".makefile", ".mk",
    ".dockerfile", ".tf", ".hcl",
    ".sql", ".graphql", ".gql", ".proto",
    ".csv", ".tsv", ".rst", ".adoc", ".tex", ".latex",
    ".sbt", ".pom",
}

BINARY_EXTENSIONS: set[str] = {
    ".exe", ".dll", ".so", ".dylib", ".a", ".lib",
    ".zip", ".tar", ".gz", ".bz2", ".7z", ".rar", ".xz",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg", ".webp",
    ".mp3", ".mp4", ".wav", ".avi", ".mkv", ".mov", ".flac", ".ogg",
    ".class", ".pyc", ".pyo", ".o", ".obj",
    ".wasm", ".bin", ".dat",
    ".ttf", ".otf", ".woff", ".woff2", ".eot",
}

# ---------------------------------------------------------------------------
# Pricing estimates (heuristic -- Gemini API does not return token counts)
# ---------------------------------------------------------------------------

try:
    from scripts.cost_model import PRICE_ESTIMATES as _PRICE_ESTIMATES  # type: ignore[no-redef]
    from scripts.cost_model import estimate_context_cost as _estimate_context_cost_impl  # type: ignore[no-redef]
    from scripts.cost_model import estimate_research_cost as _estimate_research_cost_impl  # type: ignore[no-redef]
    from scripts.cost_model import estimate_usage_from_output as _estimate_usage_from_output_impl  # type: ignore[no-redef]
    from scripts.cost_model import percentile as _percentile_impl  # type: ignore[no-redef]
except ImportError:
    from cost_model import PRICE_ESTIMATES as _PRICE_ESTIMATES  # type: ignore[no-redef]
    from cost_model import estimate_context_cost as _estimate_context_cost_impl  # type: ignore[no-redef]
    from cost_model import estimate_research_cost as _estimate_research_cost_impl  # type: ignore[no-redef]
    from cost_model import estimate_usage_from_output as _estimate_usage_from_output_impl  # type: ignore[no-redef]
    from cost_model import percentile as _percentile_impl  # type: ignore[no-redef]

# ---------------------------------------------------------------------------
# Prompt templates -- concise prefixes for domain-specific research queries
# ---------------------------------------------------------------------------

_PROMPT_TEMPLATES: dict[str, str] = {
    "typescript": (
        "You are analyzing a TypeScript/JavaScript codebase. Focus on: "
        "API patterns and endpoint definitions, type signatures and interfaces, "
        "module structure and import/export graphs, monorepo layout and workspace "
        "configuration, package.json dependencies and scripts, framework-specific "
        "patterns (React components/hooks, Next.js app/pages routing, Express "
        "middleware chains, NestJS modules/providers). Pay attention to tsconfig "
        "paths, barrel exports, and type-level programming. Note any build tools "
        "(webpack, vite, esbuild, turbopack) and testing frameworks in use."
    ),
    "python": (
        "You are analyzing a Python codebase. Focus on: module structure and "
        "package layout, class hierarchies and inheritance patterns, decorator "
        "usage and metaprogramming, dependency management (pyproject.toml, "
        "setup.py, requirements.txt, poetry.lock), framework-specific patterns "
        "(FastAPI routes/dependencies, Django models/views/urls, Flask blueprints, "
        "SQLAlchemy models). Pay attention to type hints, abstract base classes, "
        "entry points, and CLI definitions. Note any build/task tools (setuptools, "
        "hatch, pdm, uv) and testing frameworks (pytest, unittest) in use."
    ),
    "general": "",
    "research_planning": (
        "你正在进行\"临床医学科研规划（课题前期论证）\"方向的深度研究。请注意：\n"
        "1) 基于高质量证据进行分析，区分确定结论和不确定推断；\n"
        "2) 若某部分没有充分证据或未检索到信息，请明确标注\"需进一步补充\"，不要编造；\n"
        "3) 不要输出个体患者诊疗建议（仅讨论研究设计、证据与方法学，不提供临床决策）。\n"
    ),
}

_DEPTH_CONFIGS: dict[str, dict] = {
    "quick": {
        "prefix": (
            "[Research Depth: Quick]\n"
            "Provide a brief, focused answer in 2-3 paragraphs. "
            "Prioritize speed and directness over exhaustive coverage."
        ),
        "default_timeout": 300,
    },
    "standard": {
        "prefix": "",
        "default_timeout": 1800,
    },
    "deep": {
        "prefix": (
            "[Research Depth: Comprehensive]\n"
            "Conduct exhaustive, multi-angle research. Explore contradictions, "
            "provide detailed analysis with extensive citations, consider "
            "counterarguments, and target 3000+ words."
        ),
        "default_timeout": 3600,
    },
}

_TS_JS_EXTENSIONS: set[str] = {".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs"}
_PYTHON_EXTENSIONS: set[str] = {".py", ".pyw", ".pyx", ".pyi"}


_SKIP_DIRS: set[str] = {"__pycache__", "node_modules", ".git", ".tox", ".mypy_cache",
                         ".pytest_cache", "dist", "build", ".next", ".nuxt"}


def _detect_prompt_template(context_path: Path) -> str:
    """Auto-detect the best prompt template by scanning source file extensions."""
    ts_js_count = 0
    python_count = 0
    total = 0
    for p in context_path.rglob("*"):
        if not p.is_file():
            continue
        # Skip common build/cache directories
        if any(part in _SKIP_DIRS for part in p.parts):
            continue
        ext = p.suffix.lower()
        # Skip binary artifacts -- they are not source files
        if ext in BINARY_EXTENSIONS:
            continue
        if ext in _TS_JS_EXTENSIONS:
            ts_js_count += 1
            total += 1
        elif ext in _PYTHON_EXTENSIONS:
            python_count += 1
            total += 1
        elif ext:
            total += 1
    if total == 0:
        return "general"
    if ts_js_count / total > 0.5:
        return "typescript"
    if python_count / total > 0.5:
        return "python"
    return "general"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

try:
    from scripts.context_store import (  # type: ignore[no-redef]
        cleanup_context_store as _cleanup_context_store_impl,
        collect_files as _collect_files_impl,
        file_hash as _file_hash_impl,
        resolve_mime as _resolve_mime_impl,
        upload_context_files as _upload_context_files_impl,
    )
except ImportError:
    from context_store import (  # type: ignore[no-redef]
        cleanup_context_store as _cleanup_context_store_impl,
        collect_files as _collect_files_impl,
        file_hash as _file_hash_impl,
        resolve_mime as _resolve_mime_impl,
        upload_context_files as _upload_context_files_impl,
    )


def _resolve_mime(filepath: Path) -> str | None:
    """Return MIME type for a file, or None if unsupported."""
    return _resolve_mime_impl(
        filepath,
        validated_mime=VALIDATED_MIME,
        text_fallback_extensions=TEXT_FALLBACK_EXTENSIONS,
        binary_extensions=BINARY_EXTENSIONS,
    )


def _file_hash(filepath: Path) -> str:
    """Compute SHA-256 hash of a file for smart-sync."""
    return _file_hash_impl(filepath)


# ---------------------------------------------------------------------------
# Planning units (research_planning mode)
# ---------------------------------------------------------------------------


def normalize_mode(mode: str | None) -> RunMode:
    """Normalize run mode string to an internal RunMode value."""
    if mode == "research_planning":
        return "research_planning"
    return "general"


def _split_paragraphs(text: str) -> list[str]:
    """Very simple paragraph splitter for v0 planning pipeline."""
    parts = [p.strip() for p in text.split("\n\n") if p.strip()]
    return parts


def _normalize_group_title(raw: str) -> str:
    """Normalize a section/group title to a cleaner short label.

    - 去掉 Markdown 标题前缀 (# 号等)
    - 去掉“研究方向一/二/三”等前缀
    - 去掉常见标点
    """
    import re

    text = (raw or "").strip()
    # Remove leading hashes and whitespace
    text = re.sub(r"^[#\s]+", "", text)
    # Remove leading '研究方向一：' / '研究方向1:' / '方向一' 等
    text = re.sub(r"^(研究方向|研究路径|方向)[一二三四五六七八九十\d]+[：:、.\s-]*", "", text)
    text = text.strip()
    return text or "未命名方向"


def _classify_paragraph_for_planning(paragraph: str) -> str | None:
    """Heuristic classification of a paragraph into a planning unit type (v0)."""
    p = paragraph.lower()

    if any(kw in paragraph for kw in ("证据缺口", "evidence gap", "尚缺乏", "仍缺乏", "空白")):
        return "gap"
    if any(kw in paragraph for kw in ("假设", "hypothesis")):
        return "hypothesis"
    if any(kw in p for kw in ("target trial", "tte", "研究路径", "study design", "研究方案")):
        return "path"
    if any(kw in paragraph for kw in ("共识", "consensus")):
        return "consensus"
    if any(kw in paragraph for kw in ("争议", "冲突", "conflict", "矛盾证据")):
        return "conflict"
    if any(kw in paragraph for kw in ("需进一步补充", "尚不确定", "不确定", "uncertain", "uncertainty")):
        return "uncertainty"
    return None


def _detect_planning_tags(paragraph: str) -> list[str]:
    """Detect auxiliary planning tags like risk/resource/priority from a paragraph.

    These tags are intentionally wide and low-precision; they are hints for
    downstream planners, not hard classifications.
    """
    tags: list[str] = []
    p = paragraph.lower()

    # Risk-related hints
    if any(
        kw in paragraph
        for kw in (
            "风险",
            "局限",
            "限制",
            "偏倚",
            "混杂",
            "bias",
            "limitation",
            "risk",
            "confound",
        )
    ):
        tags.append("risk")

    # Resource / feasibility hints
    if any(
        kw in paragraph
        for kw in (
            "队列",
            "样本量",
            "样本数",
            "database",
            "registry",
            "数据集",
            "资源",
            "平台",
            "实验室",
            "实验条件",
            "cohort",
            "biobank",
        )
    ):
        tags.append("resource")

    # Priority / impact hints
    if any(
        kw in paragraph
        for kw in (
            "优先",
            "首要",
            "关键方向",
            "highest priority",
            "high impact",
            "high-impact",
            "primary direction",
        )
    ):
        tags.append("priority")

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique_tags: list[str] = []
    for t in tags:
        if t not in seen:
            seen.add(t)
            unique_tags.append(t)
    return unique_tags


def _make_planning_unit(
    idx: int,
    unit_type: str,
    content: str,
    group_id: str | None = None,
    group_title: str | None = None,
    planning_tags: list[str] | None = None,
) -> dict:
    """Construct a minimal planning unit object (v0 schema)."""
    return {
        "id": f"unit_{idx:03d}",
        "domain": "general",
        "type": unit_type,
        "title": content[:50],
        "content": content,
        "group_id": group_id,
        "group_title": group_title,
        "planning_tags": planning_tags or [],
        "confidence": "medium" if unit_type in {"consensus", "path"} else "low",
        "source_refs": [],
        "needs_manual_review": True,
    }


def build_planning_units(
    *,
    question: str,
    raw_report_text: str,
    interaction_data: dict | None = None,
    sources_data: dict | None = None,
) -> dict:
    """Extract coarse-grained research planning units from the final report text.

    v0 implementation is intentionally heuristic and conservative: it prefers to
    mark items as needs_manual_review rather than over-confident automation.
    """
    text = (raw_report_text or "").strip()
    units: list[dict] = []

    if not text:
        return {
            "version": "0.1",
            "mode": "research_planning",
            "question": question or "",
            "problem_definition": question or "",
            "units": [],
        }

    # 先按行扫描，识别二级标题/研究方向等 section，用于分组
    import re

    lines = text.splitlines()
    sections: list[tuple[str, str]] = []  # (section_id, raw_title)
    current_section_id: str | None = None
    current_title: str | None = None

    section_index = 1
    for line in lines:
        raw = line.strip()
        if not raw:
            continue
        # 粗略识别二级标题： '## 标题...'
        if raw.startswith("##"):
            sec_id = f"section_{section_index:02d}"
            sections.append((sec_id, raw))
            current_section_id = sec_id
            current_title = raw
            section_index += 1

    # 将全文再次按段落切分，并在遍历时基于最近出现的 section 赋 group_id/group_title
    paragraphs = _split_paragraphs(text)

    def _infer_group_for_paragraph(para: str) -> tuple[str | None, str | None]:
        """使用简单的基于位置的策略为段落分配 group_id/group_title.

        当前实现：根据段落在全文中的首次出现位置，匹配它之前最近的 section 标题。
        """
        if not sections:
            return None, None
        # 在原始文本中找到该段落第一次出现的位置
        pos = text.find(para[:40])  # 只用前 40 字符做近似定位
        if pos == -1:
            return None, None
        best_section_id: str | None = None
        best_title: str | None = None
        best_index = -1
        running_index = 0
        cursor = 0
        for sec_id, raw_title in sections:
            idx = text.find(raw_title, cursor)
            if idx == -1:
                continue
            if idx <= pos and idx >= best_index:
                best_index = idx
                best_section_id = sec_id
                best_title = raw_title
            cursor = idx + len(raw_title)
        if best_section_id is None:
            return None, None
        return best_section_id, _normalize_group_title(best_title or "")

    idx = 1
    for para in paragraphs:
        unit_type = _classify_paragraph_for_planning(para)
        if unit_type:
            group_id, group_title = _infer_group_for_paragraph(para)
            tags = _detect_planning_tags(para)
            units.append(_make_planning_unit(idx, unit_type, para, group_id, group_title, tags))
            idx += 1

    # Fallback: if nothing was classified, create a single uncertainty unit
    if not units:
        units.append(
            _make_planning_unit(
                idx,
                "uncertainty",
                "自动抽取规划单元失败，需人工根据报告全文梳理研究方向与证据缺口。",
            )
        )

    return {
        "version": "0.1",
        "mode": "research_planning",
        "question": question or "",
        # v0: 暂时将 problem_definition 复用 question，后续可单独抽取
        "problem_definition": question or "",
        "units": units,
        "interaction_snapshot": {
            "id": interaction_data.get("id") if isinstance(interaction_data, dict) else None,
            "status": interaction_data.get("status") if isinstance(interaction_data, dict) else None,
        }
        if isinstance(interaction_data, dict)
        else None,
        "source_summary": sources_data.get("summary")
        if isinstance(sources_data, dict) and "summary" in sources_data
        else None,
    }


def validate_planning_units(planning_units: dict) -> list[str]:
    """Return a list of soft warnings about the extracted planning units."""
    warnings: list[str] = []
    units = planning_units.get("units") or []
    if not units:
        warnings.append("No planning units extracted from report text.")
        return warnings

    types = {u.get("type") for u in units if isinstance(u, dict)}
    if not (types & {"gap", "hypothesis", "path"}):
        warnings.append("No gap/hypothesis/path units detected; planning coverage may be weak.")
    if "uncertainty" not in types:
        warnings.append("No uncertainty units detected; consider marking unclear areas explicitly.")

    # Track units without any source refs
    units_without_sources = [u for u in units if not u.get("source_refs")]
    if units_without_sources:
        warnings.append(
            f"{len(units_without_sources)} planning units have no source_refs; mark for manual review."
        )
    return warnings


def collect_planning_stats(planning_units: dict) -> dict:
    """Summarize planning unit counts by type for metadata.json."""
    units = planning_units.get("units") or []
    counts: dict[str, int] = {}
    for t in [
        "consensus",
        "conflict",
        "gap",
        "hypothesis",
        "path",
        "uncertainty",
        "priority",
        "risk",
        "resource",
    ]:
        counts[f"{t}_count"] = sum(1 for u in units if u.get("type") == t)

    counts["manual_review_count"] = sum(
        1 for u in units if u.get("needs_manual_review")
    )
    counts["source_count"] = sum(len(u.get("source_refs") or []) for u in units)

    # Simple grouping statistics for debugging / QA
    group_ids = {u.get("group_id") for u in units if u.get("group_id")}
    counts["group_count"] = len(group_ids)
    counts["ungrouped_unit_count"] = sum(1 for u in units if not u.get("group_id"))
    return counts


def _render_units_as_markdown(units: list[dict]) -> list[str]:
    """Utility: render a list of units as bullet markdown lines."""
    lines: list[str] = []
    for u in units:
        title = u.get("title") or ""
        content = u.get("content") or ""
        unit_type = u.get("type") or "unit"
        tags = u.get("planning_tags") or []
        tag_suffix = f"  _(tags: {', '.join(tags)})_" if tags else ""
        lines.append(f"- **[{unit_type}] {title}**{tag_suffix}")
        if content:
            lines.append(f"  {content}")
    if lines:
        lines.append("")
    return lines


def build_narrative_report_from_planning_units(planning_units: dict) -> str:
    """Build a human-readable narrative report from planning units (v0).

    当前版本主要用于未来演进预留接口，暂时不强制覆盖模型原始长文。
    """
    # 简单拼出一个附加在报告前部的“规划单元摘要”
    units = planning_units.get("units") or []
    if not units:
        return ""

    lines: list[str] = []
    lines.append("# Deep Research Report (Planning Summary)\n")
    lines.append("本节为根据最终报告自动抽取的科研规划单元摘要，用于辅助人工审阅与规划优化。\n")

    for unit_type, heading in [
        ("gap", "证据缺口"),
        ("hypothesis", "可检验假设"),
        ("path", "候选研究路径"),
        ("uncertainty", "需进一步补充/不确定点"),
    ]:
        subset = [u for u in units if u.get("type") == unit_type]
        if not subset:
            continue
        lines.append(f"## {heading}")
        lines.extend(_render_units_as_markdown(subset))

    return "\n".join(lines)


def build_research_plan_markdown_from_units(planning_units: dict) -> str:
    """Generate a structured research planning markdown document from units."""
    units = planning_units.get("units") or []

    # 全局单元：未分组或显式标记为全局的单元
    global_units = [u for u in units if not u.get("group_id")]

    def pick(unit_type: str, source_units: list[dict]) -> list[dict]:
        return [u for u in source_units if u.get("type") == unit_type]

    consensus = pick("consensus", global_units)
    conflicts = pick("conflict", global_units)
    gaps = pick("gap", global_units)
    hypotheses = pick("hypothesis", global_units)
    paths = pick("path", global_units)
    uncertainties = pick("uncertainty", global_units)

    lines: list[str] = []
    lines.append("# 科研规划报告")
    lines.append("")
    lines.append("## 1. 问题定义")
    lines.append(planning_units.get("problem_definition") or "待补充：请根据立项需求补充精确的问题定义。")
    lines.append("")

    lines.append("## 2. 当前共识（全局）")
    if consensus:
        lines.extend(_render_units_as_markdown(consensus))
    else:
        lines.append("当前报告中未能稳定抽取到\"共识\"单元，建议人工补充。")
        lines.append("")

    lines.append("## 3. 关键冲突（全局）")
    if conflicts:
        lines.extend(_render_units_as_markdown(conflicts))
    else:
        lines.append("未检测到明确的冲突描述，建议复核是否存在指南不一致、试验结果矛盾等问题。")
        lines.append("")

    lines.append("## 4. 证据缺口（全局）")
    if gaps:
        lines.extend(_render_units_as_markdown(gaps))
    else:
        lines.append("未自动识别到证据缺口条目，建议根据领域经验手动补充。")
        lines.append("")

    lines.append("## 5. 可检验假设（全局）")
    if hypotheses:
        lines.extend(_render_units_as_markdown(hypotheses))
    else:
        lines.append("未自动生成可检验假设，建议从证据缺口中抽象 2–3 条核心假设。")
        lines.append("")

    lines.append("## 6. 候选研究路径（全局）")
    if paths:
        lines.extend(_render_units_as_markdown(paths))
    else:
        lines.append("未检测到清晰的研究路径描述，可结合 TTE、MR、机制实验等框架手动设计。")
        lines.append("")

    lines.append("## 7. 需人工复核项（全局）")
    if uncertainties:
        lines.extend(_render_units_as_markdown(uncertainties))
    else:
        lines.append("当前未标记明确的\"不确定/需补充\"单元，建议在阅读完整报告后补充。")
        lines.append("")

    # 按 group 输出分方向规划
    # group_id -> {title, units}
    grouped: dict[str, dict] = {}
    for u in units:
        gid = u.get("group_id")
        if not gid:
            continue
        group = grouped.setdefault(
            gid,
            {
                "title": u.get("group_title") or "未命名方向",
                "units": [],
            },
        )
        group["units"].append(u)

    if grouped:
        lines.append("## 8. 分方向研究规划")
        lines.append("")
        for idx, (gid, group) in enumerate(sorted(grouped.items()), start=1):
            title = group.get("title") or "未命名方向"
            g_units: list[dict] = group.get("units") or []

            lines.append(f"### 8.{idx} {title}")
            lines.append("")

            g_gaps = pick("gap", g_units)
            g_hypotheses = pick("hypothesis", g_units)
            g_paths = pick("path", g_units)
            g_uncertainties = pick("uncertainty", g_units)

            lines.append("#### 8." f"{idx}.1 证据缺口")
            if g_gaps:
                lines.extend(_render_units_as_markdown(g_gaps))
            else:
                lines.append("当前方向未自动识别到明确的证据缺口，建议人工复核。")
                lines.append("")

            lines.append("#### 8." f"{idx}.2 可检验假设")
            if g_hypotheses:
                lines.extend(_render_units_as_markdown(g_hypotheses))
            else:
                lines.append("当前方向未自动识别到可检验假设，建议从证据缺口中人工抽象。")
                lines.append("")

            lines.append("#### 8." f"{idx}.3 候选研究路径")
            if g_paths:
                lines.extend(_render_units_as_markdown(g_paths))
            else:
                lines.append("当前方向未自动识别到研究路径，可结合 TTE/MR/机制实验等框架补充。")
                lines.append("")

            lines.append("#### 8." f"{idx}.4 需人工复核项")
            if g_uncertainties:
                lines.extend(_render_units_as_markdown(g_uncertainties))
            else:
                lines.append("当前方向未标记\"不确定/需补充\"单元，建议在完整审阅后补充。")
                lines.append("")

            # 简要汇总 planning_tags 视角下的风险/资源/优先级
            tag_buckets = {"risk": [], "resource": [], "priority": []}
            for u in g_units:
                for tag in u.get("planning_tags") or []:
                    if tag in tag_buckets:
                        tag_buckets[tag].append(u)

            lines.append("#### 8." f"{idx}.5 规划标签摘要")
            any_tags = False
            for tag_name, label in [
                ("risk", "风险相关"),
                ("resource", "资源与可行性"),
                ("priority", "优先级与影响力"),
            ]:
                us = tag_buckets[tag_name]
                if not us:
                    continue
                any_tags = True
                lines.append(f"- **{label}**")
                # 为避免喧宾夺主，这里只列出标题摘要
                for u in us[:5]:
                    title = u.get("title") or ""
                    lines.append(f"  - {title}")
            if not any_tags:
                lines.append("当前方向尚未自动识别到风险/资源/优先级标签，建议人工补充。")
            lines.append("")

    # P1：补充更接近 URPE PRD 的后续章节
    all_paths = [u for u in units if u.get("type") == "path"]
    all_risks = [u for u in units if u.get("type") in {"conflict", "uncertainty"}]
    resource_units = [u for u in units if "resource" in (u.get("planning_tags") or [])]

    lines.append("## 9. 数据需求")
    if all_paths:
        for p in all_paths[:6]:
            lines.append(f"- {p.get('title')}: {p.get('content')}")
        lines.append("")
    else:
        lines.append("需进一步补充：建议明确数据来源、变量字典、样本量与随访时间窗。")
        lines.append("")

    lines.append("## 10. 可行性")
    if resource_units:
        lines.extend(_render_units_as_markdown(resource_units[:6]))
    elif all_paths:
        lines.append("基于当前候选研究路径，技术路线具备初步可行性，但需补充数据可得性与资源评估。")
        lines.append("")
    else:
        lines.append("需进一步补充：建议补充团队能力、数据权限与执行周期评估。")
        lines.append("")

    lines.append("## 11. 风险与预期成果")
    if all_risks:
        lines.append("### 11.1 主要风险")
        lines.extend(_render_units_as_markdown(all_risks[:8]))
    else:
        lines.append("### 11.1 主要风险")
        lines.append("当前未自动识别明确风险，请结合偏倚、合规、样本可得性进行人工评估。")
        lines.append("")

    lines.append("### 11.2 预期成果")
    lines.append("- 形成可执行研究问题与假设清单")
    lines.append("- 形成可落地研究设计与分析路径")
    lines.append("- 输出结构化科研规划，可用于后续基金与项目论证")
    lines.append("")

    return "\n".join(lines)


# Sensitive file patterns that should NEVER be uploaded to remote APIs
def _collect_files(
    root: Path,
    extensions: set[str] | None = None,
) -> list[Path]:
    """Recursively collect uploadable files from a directory.

    Filters out sensitive files (credentials, keys, .env) to prevent
    accidental upload of secrets to remote APIs.
    """
    return _collect_files_impl(
        root,
        extensions=extensions,
        skip_dirs=_SKIP_DIRS,
        resolve_mime_fn=_resolve_mime,
        console=console,
    )


def get_api_key() -> str:
    """Resolve the API key from environment variables."""
    for var in _RUNTIME_CONFIG.api_key_env_vars:
        key = os.environ.get(var)
        if key:
            return key
    console.print("[red]Error:[/red] No API key found.")
    console.print(f"Set one of: {', '.join(_RUNTIME_CONFIG.api_key_env_vars)}")
    sys.exit(1)


def get_client() -> genai.Client:
    """Create an authenticated GenAI client."""
    return genai.Client(api_key=get_api_key())


get_state_path = partial(
    _get_state_path_adapter,
    backend=_STATE_BACKEND,
)
load_state = partial(
    _load_state_adapter,
    backend=_STATE_BACKEND,
)
save_state = partial(
    _save_state_adapter,
    backend=_STATE_BACKEND,
)
add_research_id = partial(
    _add_research_id_adapter,
    backend=_STATE_BACKEND,
)
record_research_completion = partial(
    _record_research_completion_adapter,
    backend=_STATE_BACKEND,
)


def _percentile(sorted_values: list[float], p: float) -> float:
    """Compute the p-th percentile (0-100) of a sorted list of values."""
    return _percentile_impl(sorted_values, p)


def _estimate_context_cost(context_path: Path, extensions: set[str] | None = None) -> dict:
    """Estimate the cost of uploading context files."""
    return _estimate_context_cost_impl(
        context_path,
        extensions,
        resolve_mime_fn=_resolve_mime,
        collect_files_fn=_collect_files,
        price_estimates=_PRICE_ESTIMATES,
    )


def _estimate_research_cost(grounded: bool, history: list[dict] | None = None) -> dict:
    """Estimate the cost of a research query based on history or defaults."""
    return _estimate_research_cost_impl(grounded, history, price_estimates=_PRICE_ESTIMATES)


def _estimate_usage_from_output(
    report_text: str,
    duration_seconds: int,
    grounded: bool,
    context_files: int = 0,
    context_bytes: int = 0,
    source_count: int = 0,
) -> dict:
    """Build post-run usage metadata from actual output data."""
    return _estimate_usage_from_output_impl(
        report_text,
        duration_seconds,
        grounded,
        context_files=context_files,
        context_bytes=context_bytes,
        source_count=source_count,
        price_estimates=_PRICE_ESTIMATES,
    )


def _get_adaptive_poll_interval(
    elapsed: float, history: list[dict], grounded: bool,
) -> float:
    """Return poll interval based on historical completion times.

    Adapts the polling frequency so that we poll most aggressively during the
    window where research is most likely to finish (p25-p75 of past durations).
    Falls back to the fixed curve when insufficient history exists (<3 points).
    """
    try:
        from scripts.polling_heuristics import get_adaptive_poll_interval as _impl  # type: ignore[no-redef]
    except ImportError:
        from polling_heuristics import get_adaptive_poll_interval as _impl  # type: ignore[no-redef]
    return _impl(
        elapsed,
        history,
        grounded,
        percentile_fn=_percentile,
        fallback_poll_interval_fn=_get_poll_interval,
    )


def _estimate_progress(elapsed: float, history: list[dict], grounded: bool) -> str:
    """Return a human-readable progress estimate based on historical data."""
    try:
        from scripts.polling_heuristics import estimate_progress as _impl  # type: ignore[no-redef]
    except ImportError:
        from polling_heuristics import estimate_progress as _impl  # type: ignore[no-redef]
    return _impl(elapsed, history, grounded, percentile_fn=_percentile)


def _write_output_dir(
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
) -> dict:
    return _write_output_dir_flow_impl(
        output_dir=output_dir,
        interaction_id=interaction_id,
        interaction=interaction,
        report_text=report_text,
        duration_seconds=duration_seconds,
        usage=usage,
        fmt=fmt,
        research_plan_enabled=research_plan_enabled,
        enable_targeted_regeneration=enable_targeted_regeneration,
        regenerate_failed_only=regenerate_failed_only,
        max_regeneration_attempts=max_regeneration_attempts,
        regeneration_status_threshold=regeneration_status_threshold,
        console=console,
        build_urpe_p0_artifacts_fn=_build_urpe_p0_artifacts,
        run_methodology_lint_fn=_run_methodology_lint,
        build_planning_units_from_urpe_fn=build_planning_units_from_urpe,
        apply_methodology_lint_to_planning_units_fn=_apply_methodology_lint_to_planning_units,
        apply_targeted_regeneration_fn=_apply_targeted_regeneration,
        compute_plan_status_from_units_fn=_compute_plan_status_from_units,
        run_topic_triage_fn=_run_topic_triage,
        run_evidence_strength_fn=_run_evidence_strength,
        apply_p3_gate_fn=_apply_p3_gate,
        validate_planning_units_fn=validate_planning_units,
        collect_planning_stats_fn=collect_planning_stats,
        filter_planning_units_for_main_plan_fn=_filter_planning_units_for_main_plan,
        build_research_plan_markdown_from_units_fn=build_research_plan_markdown_from_units,
        build_research_plan_markdown_legacy_fn=_build_research_plan_markdown,
        compose_research_plan_document_fn=_compose_research_plan_document,
        research_plan_md_to_html_fn=_research_plan_md_to_html,
        write_urpe_artifacts_outputs_fn=_write_urpe_artifacts_outputs,
        merge_urpe_metadata_fn=_merge_urpe_metadata,
        convert_report_fn=_convert_report,
    )


_check_research_cache_bound = partial(
    _check_research_cache_impl,
    load_state_fn=load_state,
    save_state_fn=save_state,
    ttl_seconds=_RUNTIME_CONFIG.cache_ttl_seconds,
)
_save_research_cache_bound = partial(
    _save_research_cache_impl,
    load_state_fn=load_state,
    save_state_fn=save_state,
    ttl_seconds=_RUNTIME_CONFIG.cache_ttl_seconds,
)
_resolve_store_name_bound = partial(
    _resolve_store_name_impl,
    load_state_fn=load_state,
)


# ---------------------------------------------------------------------------
# Report format conversion
# ---------------------------------------------------------------------------


def _md_to_html(report_text: str) -> str:
    """
    ISDoc:
    - 功能: markdown 转 html（委托到 report_convert）
    """
    return _md_to_html_impl(report_text)


def _research_plan_md_to_html(plan_text: str) -> str:
    """
    ISDoc:
    - 功能: research_plan markdown 转 html（委托到 report_convert）
    """
    return _research_plan_md_to_html_impl(plan_text)


def _convert_report(report_text: str, fmt: str, output_path: str) -> None:
    """
    ISDoc:
    - 功能: 按格式输出报告（委托到 report_convert）
    """
    _convert_report_impl(report_text, fmt, output_path)


# ---------------------------------------------------------------------------
# v2: Evidence → Hypothesis → Study Design → Research Plan Pipeline
# ---------------------------------------------------------------------------

def _extract_evidence_units(report: str) -> list[dict[str, str]]:
    """
    从 report 中提取结构化的证据单元（Evidence-Inference-Hypothesis三元组）
    
    返回格式:
    [
      {
        "evidence": "...",
        "inference": "...",
        "hypothesis": "..."
      }
    ]
    """
    import re
    
    units = []
    
    # 方法1: 尝试匹配显式的【证据】【推断】【假设】标记
    pattern1 = r"【证据】(.*?)【推断】(.*?)【假设】(.*?)(?=\n###|\n##|\Z)"
    matches1 = re.findall(pattern1, report, re.S)
    for e, i, h in matches1:
        units.append({
            "evidence": e.strip(),
            "inference": i.strip(),
            "hypothesis": h.strip()
        })
    
    # 方法2: 如果没有显式标记，尝试从段落中提取
    if not units:
        # 查找包含"证据"、"推断"、"假设"关键词的段落
        paragraphs = re.split(r'\n\s*\n+', report)
        current_unit = {"evidence": "", "inference": "", "hypothesis": ""}
        
        for para in paragraphs:
            para_lower = para.lower()
            if any(kw in para_lower for kw in ["证据", "evidence", "研究显示", "结果显示", "guideline", "consensus"]):
                if current_unit["evidence"]:
                    units.append(current_unit.copy())
                    current_unit = {"evidence": "", "inference": "", "hypothesis": ""}
                current_unit["evidence"] += para.strip() + "\n"
            elif any(kw in para_lower for kw in ["推断", "inference", "可能", "suggest", "may", "might"]):
                current_unit["inference"] += para.strip() + "\n"
            elif any(kw in para_lower for kw in ["假设", "hypothesis", "我们提出", "we propose", "we hypothesize"]):
                current_unit["hypothesis"] += para.strip() + "\n"
        
        if any(current_unit.values()):
            units.append(current_unit)
    
    # 方法3: 如果仍然没有，至少提取一些关键段落作为证据
    if not units:
        # 提取包含研究结果、数据、统计的段落作为证据
        evidence_patterns = [
            r'(?:研究|结果|数据|统计|meta-analysis|rct|cohort).{50,500}',
        ]
        for pattern in evidence_patterns:
            matches = re.findall(pattern, report, re.IGNORECASE)
            for match in matches[:3]:  # 最多3个
                units.append({
                    "evidence": match.strip(),
                    "inference": "",
                    "hypothesis": ""
                })
    
    return units


def _detect_evidence_gaps(evidence_units: list[dict[str, str]], report_text: str = "") -> list[str]:
    """
    识别证据缺口
    
    返回格式:
    [
      "机制证据不足",
      "缺乏前瞻性队列验证"
    ]
    """
    gaps = []
    
    # 检查证据单元的质量
    for u in evidence_units:
        evidence = u.get("evidence", "")
        inference = u.get("inference", "")
        hypothesis = u.get("hypothesis", "")
        
        # 证据不足
        if len(evidence) < 100:
            gaps.append("现有证据不足，需要扩大样本或多中心验证")
        
        # 机制层面证据不足
        if "机制" not in inference and "mechanism" not in inference.lower():
            if inference:  # 如果有推断但没有机制
                gaps.append("机制层面证据不足，需要基础研究验证")
        
        # 缺乏假设
        if not hypothesis or len(hypothesis) < 50:
            gaps.append("缺乏明确的可检验假设")
    
    # 从报告文本中提取显式提到的缺口
    import re
    gap_keywords = [
        r"证据缺口[：:]\s*(.{20,200})",
        r"缺乏.*?证据",
        r"尚不明确",
        r"未知",
        r"不清楚",
        r"underexplored",
        r"lack of evidence",
        r"evidence gap",
    ]
    for pattern in gap_keywords:
        matches = re.findall(pattern, report_text, re.IGNORECASE)
        for match in matches:
            if isinstance(match, tuple):
                match = match[0] if match else ""
            if match and len(match.strip()) > 10:
                gaps.append(match.strip())
    
    # 去重并限制数量
    gaps = list(set(gaps))[:10]  # 最多10个
    
    # 如果没有找到缺口，添加默认的
    if not gaps:
        gaps = [
            "需要更大规模的前瞻性队列研究验证",
            "机制层面的因果关联需要实验验证",
            "缺乏多中心、多人群的外部验证"
        ]
    
    return gaps


def _generate_hypotheses(evidence_units: list[dict[str, str]], report_text: str = "") -> list[str]:
    """
    生成可检验假设
    
    返回格式:
    [
      "该因素可能通过炎症或代谢通路影响疾病风险",
      ...
    ]
    """
    hypotheses = []
    
    # 从证据单元中提取假设
    for u in evidence_units:
        h = u.get("hypothesis", "").strip()
        if h and len(h) > 30:
            hypotheses.append(h)
        
        # 如果没有显式假设，从推断中生成
        inference = u.get("inference", "").strip()
        evidence = u.get("evidence", "").strip()
        
        if not h and inference:
            # 基于推断生成假设
            if "可能" in inference or "may" in inference.lower() or "might" in inference.lower():
                hypotheses.append(f"基于现有证据推断：{inference[:200]}")
    
    # 从报告文本中提取假设
    import re
    hypothesis_patterns = [
        r"假设[：:]\s*(.{30,300})",
        r"可检验假设[：:]\s*(.{30,300})",
        r"we hypothesize[：:]\s*(.{30,300})",
        r"我们提出[：:]\s*(.{30,300})",
    ]
    for pattern in hypothesis_patterns:
        matches = re.findall(pattern, report_text, re.IGNORECASE)
        for match in matches:
            if isinstance(match, tuple):
                match = match[0] if match else ""
            if match and len(match.strip()) > 30:
                hypotheses.append(match.strip())
    
    # 去重并限制数量
    hypotheses = list(set(hypotheses))[:5]  # 最多5个
    
    # 如果没有假设，生成默认的
    if not hypotheses:
        hypotheses = [
            "该因素可能通过炎症或代谢通路影响疾病风险",
            "该关联可能由特定的生物标志物介导",
            "该因素可能独立于传统危险因素，具有独立的预测价值"
        ]
    
    return hypotheses


def _generate_study_design(hypotheses: list[str], evidence_units: list[dict[str, str]] = None) -> list[dict[str, str]]:
    """
    根据假设推荐临床研究设计方案（推荐而非强制）
    
    返回格式:
    [
      {
        "design": "prospective cohort",
        "analysis": "Cox proportional hazards",
        "validation": "external cohort validation",
        "hypothesis": "对应的假设",
        "recommendation": "推荐理由"
      }
    ]
    """
    designs = []
    
    # 临床研究设计类型（作为推荐选项）
    design_types = [
        {
            "design": "前瞻性队列研究 (Prospective Cohort Study)",
            "analysis": "Cox比例风险回归模型",
            "validation": "外部队列验证",
            "suitable_for": ["因果关联", "预测", "风险因素"],
            "when_to_use": "适用于探索暴露因素与结局的关联"
        },
        {
            "design": "孟德尔随机化研究 (Mendelian Randomization)",
            "analysis": "两样本MR、多变量MR",
            "validation": "敏感性分析（MR-Egger, Weighted Median）",
            "suitable_for": ["因果推断", "工具变量"],
            "when_to_use": "适用于需要因果推断但无法进行随机对照试验的情况"
        },
        {
            "design": "模拟目标试验 (Target Trial Emulation)",
            "analysis": "逆概率加权(IPW)、克隆截尾",
            "validation": "符合方案分析(PP)、敏感性分析",
            "suitable_for": ["干预效果", "观察性数据"],
            "when_to_use": "适用于利用观察性数据评估干预效果"
        },
        {
            "design": "随机对照试验 (Randomized Controlled Trial)",
            "analysis": "意向治疗分析(ITT)、符合方案分析(PP)",
            "validation": "多中心、盲法",
            "suitable_for": ["干预效果", "临床试验"],
            "when_to_use": "适用于评估干预措施的有效性和安全性"
        },
        {
            "design": "机器学习预测模型",
            "analysis": "深度学习、集成学习、SHAP可解释性分析",
            "validation": "交叉验证、外部验证、时间验证",
            "suitable_for": ["预测", "风险分层", "多模态数据"],
            "when_to_use": "适用于构建预测模型和风险分层"
        }
    ]
    
    # 为每个假设推荐合适的研究设计（不强制匹配）
    for i, hypothesis in enumerate(hypotheses[:3]):  # 最多推荐3个
        h_lower = hypothesis.lower()
        
        # 根据假设内容推荐设计类型（推荐而非强制）
        recommended_designs = []
        
        # 如果假设涉及因果推断，推荐MR
        if any(kw in h_lower for kw in ["因果", "causal", "机制", "mechanism"]):
            recommended_designs.append((design_types[1], "假设涉及因果推断"))
        
        # 如果假设涉及干预，推荐RCT或TTE
        if any(kw in h_lower for kw in ["干预", "治疗", "intervention", "treatment"]):
            if "随机" in h_lower or "randomized" in h_lower:
                recommended_designs.append((design_types[3], "假设涉及随机干预"))
            else:
                recommended_designs.append((design_types[2], "假设涉及干预效果评估"))
        
        # 如果假设涉及预测，推荐ML
        if any(kw in h_lower for kw in ["预测", "模型", "predict", "model", "ai", "机器学习"]):
            recommended_designs.append((design_types[4], "假设涉及预测建模"))
        
        # 如果没有特定匹配，推荐队列研究作为通用选项
        if not recommended_designs:
            recommended_designs.append((design_types[0], "通用队列研究设计"))
        
        # 选择第一个推荐（或允许多个推荐）
        selected_design, reason = recommended_designs[0]
        
        designs.append({
            "design": selected_design["design"],
            "analysis": selected_design["analysis"],
            "validation": selected_design["validation"],
            "hypothesis": hypothesis[:200],  # 截断假设文本
            "recommendation": reason  # 添加推荐理由
        })
    
    # 如果没有假设，不强制提供设计
    # 让后续处理决定是否需要默认设计
    
    return designs


def _build_evidence_map(
    report_text: str,
    *,
    topic: str = "",
    field: str = "",
    evidence_units: list[dict[str, str]] | None = None,
) -> dict:
    """
    ISDoc:
    - 功能: 生成 URPE P0 的 evidence_map 结构
    - 输出字段: topic/field/consensus/conflicts/evidence_gaps/candidate_questions
    - 说明: 采用保守关键词与段落规则，证据不足时补"需进一步补充"
    """
    import re

    text = (report_text or "").strip()
    units = evidence_units or _extract_evidence_units(text)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]

    consensus: list[str] = []
    conflicts: list[str] = []
    evidence_gaps = _detect_evidence_gaps(units, text)
    candidate_questions: list[str] = []

    consensus_keys = [
        "guideline", "consensus", "meta-analysis", "systematic review", "gold standard",
        "指南", "共识", "系统综述", "meta分析", "随机对照", "队列研究", "金标准",
    ]
    conflict_keys = [
        "controvers", "inconsistent", "conflict", "heterogeneity", "uncertain",
        "争议", "不一致", "冲突", "异质性", "尚不明确", "尚不清楚", "矛盾",
    ]
    question_keys = [
        "是否", "能否", "which", "whether", "how", "机制", "causal", "predict",
        "研究问题", "关键问题", "核心问题", "hypothesis",
    ]

    for para in paragraphs:
        lower = para.lower()
        if any(k in lower for k in consensus_keys) and len(consensus) < 8:
            consensus.append(para[:240])
        if any(k in lower for k in conflict_keys) and len(conflicts) < 6:
            conflicts.append(para[:240])
        if any(k in lower for k in question_keys) and len(candidate_questions) < 8:
            candidate_questions.append(para[:200])

    def _dedupe(items: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for item in items:
            key = re.sub(r"\s+", " ", item).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            out.append(key)
        return out

    consensus = _dedupe(consensus)
    conflicts = _dedupe(conflicts)
    evidence_gaps = _dedupe(evidence_gaps)
    candidate_questions = _dedupe(candidate_questions)

    while len(consensus) < 3:
        consensus.append("需进一步补充：当前共识提取不足，建议结合指南/系统综述人工补充。")
    while len(conflicts) < 2:
        conflicts.append("需进一步补充：关键冲突提取不足，建议核对证据不一致来源。")
    while len(evidence_gaps) < 2:
        evidence_gaps.append("需进一步补充：证据缺口信息不足，建议补充人群与机制层面缺口。")

    if not candidate_questions:
        candidate_questions = [
            "现有证据下，核心暴露与关键结局之间是否存在稳定关联？",
            "该关联是否具备可解释机制并可迁移到真实世界场景？",
        ]

    return {
        "topic": topic or "未指定主题",
        "field": field or "general",
        "consensus": consensus[:8],
        "conflicts": conflicts[:6],
        "evidence_gaps": evidence_gaps[:10],
        "candidate_questions": candidate_questions[:8],
    }


def _detect_research_questions(evidence_map: dict) -> dict:
    """
    ISDoc:
    - 功能: 基于 evidence_map 识别研究问题列表（URPE P0）
    - 输出字段: question/population/importance/novelty/feasibility
    """
    gaps = evidence_map.get("evidence_gaps") or []
    candidates = evidence_map.get("candidate_questions") or []

    questions: list[dict[str, str]] = []
    seed_questions = candidates if candidates else gaps

    for idx, raw in enumerate(seed_questions[:4], start=1):
        question = raw
        if len(question) > 180:
            question = question[:180]
        questions.append(
            {
                "question": question,
                "population": "需进一步补充：建议明确目标人群（年龄/性别/疾病分层）。",
                "importance": "high" if idx <= 2 else "medium",
                "novelty": "medium",
                "feasibility": "medium",
            }
        )

    while len(questions) < 2:
        questions.append(
            {
                "question": "需进一步补充：请基于证据缺口定义可执行研究问题。",
                "population": "需进一步补充",
                "importance": "medium",
                "novelty": "medium",
                "feasibility": "low",
            }
        )

    return {"research_questions": questions[:6]}


def _generate_hypotheses_struct(research_questions: dict, report_text: str = "") -> dict:
    """
    ISDoc:
    - 功能: 将 research_questions 映射为结构化 hypotheses（URPE P0）
    - 输出字段: hypothesis/exposure/outcome/direction/rationale
    """
    questions = research_questions.get("research_questions") or []
    report_lower = (report_text or "").lower()

    hypotheses: list[dict[str, str]] = []
    for item in questions[:5]:
        q = (item.get("question") or "").strip()
        direction = "positive_or_negative"
        if any(k in report_lower for k in ["increase", "升高", "风险增加", "higher risk"]):
            direction = "positive"
        elif any(k in report_lower for k in ["protective", "降低", "风险下降", "lower risk"]):
            direction = "negative"

        hypotheses.append(
            {
                "hypothesis": f"假设：{q}" if q else "假设：需进一步补充",
                "exposure": "需进一步补充：核心暴露变量",
                "outcome": "需进一步补充：关键结局指标",
                "direction": direction,
                "rationale": "基于现有证据缺口与候选问题自动生成，需人工复核。",
            }
        )

    while len(hypotheses) < 2:
        hypotheses.append(
            {
                "hypothesis": "需进一步补充：请定义可检验假设。",
                "exposure": "需进一步补充",
                "outcome": "需进一步补充",
                "direction": "unknown",
                "rationale": "自动生成不足。",
            }
        )
    return {"hypotheses": hypotheses[:6]}


def _generate_study_designs_struct(hypotheses_obj: dict) -> dict:
    """
    ISDoc:
    - 功能: 将结构化假设映射为结构化 study_designs（URPE P0）
    - 输出字段: design_type/population/sample_size_estimate/exposure/outcome/covariates/analysis_method
    """
    hypotheses = hypotheses_obj.get("hypotheses") or []
    designs: list[dict] = []

    for h in hypotheses[:4]:
        text = (h.get("hypothesis") or "").lower()
        if any(k in text for k in ["causal", "因果", "机制"]):
            design_type = "MR / TTE"
            analysis_method = "IVW + sensitivity analysis / target trial emulation"
        elif any(k in text for k in ["predict", "预测", "model", "模型"]):
            design_type = "ML / DL"
            analysis_method = "cross-validation + external validation"
        elif any(k in text for k in ["treat", "治疗", "干预"]):
            design_type = "RCT / TTE"
            analysis_method = "ITT / PP + sensitivity analysis"
        else:
            design_type = "prospective cohort"
            analysis_method = "multivariable regression + subgroup analysis"

        designs.append(
            {
                "design_type": design_type,
                "population": "需进一步补充：目标人群定义",
                "sample_size_estimate": "需进一步补充：建议根据事件率与效应量估算",
                "exposure": h.get("exposure") or "需进一步补充",
                "outcome": h.get("outcome") or "需进一步补充",
                "covariates": ["age", "sex", "baseline_risk"],
                "analysis_method": analysis_method,
            }
        )

    if not designs:
        designs.append(
            {
                "design_type": "需进一步补充",
                "population": "需进一步补充",
                "sample_size_estimate": "需进一步补充",
                "exposure": "需进一步补充",
                "outcome": "需进一步补充",
                "covariates": [],
                "analysis_method": "需进一步补充",
            }
        )
    return {"study_designs": designs[:4]}


def _build_urpe_p0_artifacts(
    report_text: str,
    *,
    topic: str = "",
    field: str = "",
) -> dict:
    """
    ISDoc:
    - 功能: 一次性生成 URPE P0 核心产物
    - 产物: evidence_map/research_questions/hypotheses/study_designs/research_trace
    """
    evidence_units = _extract_evidence_units(report_text)
    evidence_map = _build_evidence_map(
        report_text,
        topic=topic,
        field=field,
        evidence_units=evidence_units,
    )
    research_questions = _detect_research_questions(evidence_map)
    hypotheses_obj = _generate_hypotheses_struct(research_questions, report_text=report_text)
    study_designs_obj = _generate_study_designs_struct(hypotheses_obj)

    qc = {
        "consensus": len(evidence_map.get("consensus") or []),
        "conflicts": len(evidence_map.get("conflicts") or []),
        "evidence_gaps": len(evidence_map.get("evidence_gaps") or []),
        "research_questions": len(research_questions.get("research_questions") or []),
        "hypotheses": len(hypotheses_obj.get("hypotheses") or []),
        "study_designs": len(study_designs_obj.get("study_designs") or []),
    }
    status = "ok"
    if (
        qc["consensus"] < 3
        or qc["conflicts"] < 2
        or qc["evidence_gaps"] < 2
        or qc["research_questions"] < 2
        or qc["hypotheses"] < 2
        or qc["study_designs"] < 1
    ):
        status = "needs_review"

    research_trace = {
        "schema_version": "urpe-trace.v1",
        "pipeline": [
            "deep_research_report",
            "evidence_extraction",
            "evidence_map",
            "gap_detection",
            "hypothesis_generation",
            "design_mapping",
        ],
        "quality_control": qc,
        "status": status,
    }

    return {
        "evidence_map": evidence_map,
        "research_questions": research_questions,
        "hypotheses": hypotheses_obj,
        "study_designs": study_designs_obj,
        "research_trace": research_trace,
    }


def _run_methodology_lint(study_designs_obj: dict) -> dict:
    """
    ISDoc:
    - 功能: 方法学 lint（P2）
    - 规则:
      - 预测模型: 必须包含 population/outcome/validation
      - MR: 必须包含 IV selection/pleiotropy test/sensitivity analysis
      - TTE: 必须包含 time zero/treatment strategy/follow-up
    """
    return _run_methodology_lint_impl(study_designs_obj)


def _classify_missing_items(design_type: str, missing_items: list[str]) -> dict:
    """
    ISDoc:
    - 功能: 将缺失项划分为 auto_repairable 与 manual_review_required（P2.6）
    """
    return _classify_missing_items_impl(design_type, missing_items)


def _has_meaningful_improvement(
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
    return _has_meaningful_improvement_impl(
        old_status=old_status,
        new_status=new_status,
        old_missing=old_missing,
        new_missing=new_missing,
        applied_fields=applied_fields,
    )


def _compute_plan_status_from_units(planning_units: dict) -> dict:
    """
    ISDoc:
    - 功能: 基于 path 单元聚合得到 plan 级状态（pass/needs_review/blocked）
    """
    return _compute_plan_status_from_units_impl(planning_units)


def _render_plan_status_summary(plan_status_obj: dict) -> str:
    """
    ISDoc:
    - 功能: 渲染 plan 级状态摘要到 research_plan 顶部
    """
    return _render_plan_status_summary_impl(plan_status_obj)


def _render_methodology_lint_summary(methodology_lint: dict) -> str:
    """
    ISDoc:
    - 功能: 生成 research_plan 顶部的质控摘要（P2.4）
    """
    return _render_methodology_lint_summary_impl(methodology_lint)


def _render_methodology_lint_appendix(methodology_lint: dict) -> str:
    """
    ISDoc:
    - 功能: 将方法学 lint 结果渲染为 research_plan.md 附录文本
    """
    return _render_methodology_lint_appendix_impl(methodology_lint)


def _apply_methodology_lint_to_planning_units(planning_units: dict, methodology_lint: dict) -> dict:
    """
    ISDoc:
    - 功能: 将 lint 结果回流到 planning_units（P2.3）
    """
    return _apply_methodology_lint_to_planning_units_impl(planning_units, methodology_lint)


def _select_regeneration_candidates(
    planning_units: dict,
    *,
    status_threshold: str = "blocked",
    failed_only: bool = True,
    max_attempts: int = 1,
) -> list[dict]:
    """
    ISDoc:
    - 功能: 按规则筛选 targeted regeneration 候选单元（P2.5）
    - 默认: 仅筛选 type=path 且 status=blocked 的单元
    """
    return _select_regeneration_candidates_impl(
        planning_units,
        status_threshold=status_threshold,
        failed_only=failed_only,
        max_attempts=max_attempts,
    )


def _build_targeted_regeneration_prompt(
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
    return _build_targeted_regeneration_prompt_impl(
        unit,
        evidence_map,
        trace,
        remaining_missing_only=remaining_missing_only,
    )


def _study_design_struct_from_path_unit(unit: dict) -> dict:
    """
    ISDoc:
    - 功能: 从 path unit 读取可 lint 的 study_design_struct
    """
    return _study_design_struct_from_path_unit_impl(unit)


def _detect_unit_drift(original_unit: dict, repaired_unit: dict) -> dict:
    """
    ISDoc:
    - 功能: 检测修复前后关键字段漂移，防止越界改题
    """
    return _detect_unit_drift_impl(original_unit, repaired_unit)


def _merge_repaired_unit_with_whitelist(
    original_unit: dict,
    repaired_unit: dict,
    allowed_fields: list[str],
) -> tuple[dict, list[str]]:
    """
    ISDoc:
    - 功能: 白名单字段 patch，防止修复结果越界覆盖
    """
    return _merge_repaired_unit_with_whitelist_impl(original_unit, repaired_unit, allowed_fields)


def _should_retry_regeneration(
    unit: dict,
    previous_attempt: dict | None,
    max_attempts: int,
) -> tuple[bool, str]:
    """
    ISDoc:
    - 功能: 统一二轮触发/终止判定（P2.6）
    """
    return _should_retry_regeneration_impl(unit, previous_attempt, max_attempts)


def _regenerate_planning_unit(unit: dict, prompt: str) -> dict:
    """
    ISDoc:
    - 功能: 单项局部修复（P2.5 第一版：规则驱动、无全文重写）
    - 说明: 第一版先不走远程模型，按缺失项做定向补全，保证稳定性与可测试性
    """
    return _regenerate_planning_unit_impl(unit, prompt)


def _apply_targeted_regeneration(
    planning_units: dict,
    evidence_map: dict,
    trace: dict,
    policy: dict,
) -> tuple[dict, dict, dict]:
    """
    ISDoc:
    - 功能: 执行 P2.6 有限二轮修复闭环
    - 流程: 候选筛选 -> 首轮修复 -> 条件判定 -> 二轮仅修剩余缺失 -> 终止
    """
    return _apply_targeted_regeneration_impl(
        planning_units=planning_units,
        evidence_map=evidence_map,
        trace=trace,
        policy=policy,
        run_methodology_lint_fn=_run_methodology_lint,
        has_meaningful_improvement_fn=_has_meaningful_improvement,
        select_candidates_fn=_select_regeneration_candidates,
        build_prompt_fn=_build_targeted_regeneration_prompt,
        regenerate_unit_fn=_regenerate_planning_unit,
        study_design_from_unit_fn=_study_design_struct_from_path_unit,
        detect_drift_fn=_detect_unit_drift,
        merge_whitelist_fn=_merge_repaired_unit_with_whitelist,
        should_retry_fn=_should_retry_regeneration,
    )


def _render_targeted_regeneration_summary(regeneration_report: dict) -> str:
    """
    ISDoc:
    - 功能: 在 research_plan 顶部输出定点修复摘要
    """
    return _render_targeted_regeneration_summary_impl(regeneration_report)


def _run_topic_triage(
    planning_units: dict,
    evidence_map: dict | None = None,
    research_trace: dict | None = None,
) -> dict:
    """
    ISDoc:
    - 功能: 执行 P3.0 选题筛选
    """
    return _run_topic_triage_impl(planning_units, evidence_map=evidence_map, research_trace=research_trace)


def _run_evidence_strength(
    planning_units: dict,
    report_text: str,
    sources_data: dict | None = None,
) -> dict:
    """
    ISDoc:
    - 功能: 执行 P3.0 证据强度分级
    """
    return _run_evidence_strength_impl(planning_units, report_text=report_text, sources_data=sources_data)


def _apply_p3_gate(
    planning_units: dict,
    topic_triage: dict,
    evidence_strength: dict,
) -> tuple[dict, dict]:
    """
    ISDoc:
    - 功能: 将 P3.0 判定回流并生成门控摘要
    """
    return _apply_p3_gate_impl(planning_units, topic_triage, evidence_strength)


def _filter_planning_units_for_main_plan(planning_units: dict) -> dict:
    """
    ISDoc:
    - 功能: 仅保留允许进入主文的 path 单元
    """
    return _filter_planning_units_for_main_plan_impl(planning_units)


def _render_topic_triage_summary(topic_triage: dict) -> str:
    """
    ISDoc:
    - 功能: 渲染 P3.0 选题筛选摘要
    """
    return _render_topic_triage_summary_impl(topic_triage)


def _render_evidence_strength_summary(evidence_strength: dict) -> str:
    """
    ISDoc:
    - 功能: 渲染 P3.0 证据强度摘要
    """
    return _render_evidence_strength_summary_impl(evidence_strength)


def _compose_research_plan_document(
    research_plan_md: str,
    research_plan_trace: dict | None,
    urpe_artifacts: dict,
    planning_units: dict | None,
    plan_status_obj: dict | None,
    topic_triage_obj: dict | None,
    evidence_strength_obj: dict | None,
    p3_gate_summary: dict | None,
) -> tuple[str, dict | None]:
    """
    ISDoc:
    - 功能: 组装 P2/P3 摘要到 research_plan.md（渲染层委托）
    """
    return _compose_research_plan_document_impl(
        research_plan_md=research_plan_md,
        research_plan_trace=research_plan_trace,
        urpe_artifacts=urpe_artifacts,
        planning_units=planning_units,
        plan_status_obj=plan_status_obj,
        topic_triage_obj=topic_triage_obj,
        evidence_strength_obj=evidence_strength_obj,
        p3_gate_summary=p3_gate_summary,
        run_methodology_lint_fn=_run_methodology_lint,
        render_topic_triage_summary_fn=_render_topic_triage_summary,
        render_evidence_strength_summary_fn=_render_evidence_strength_summary,
        render_methodology_lint_summary_fn=_render_methodology_lint_summary,
        render_methodology_lint_appendix_fn=_render_methodology_lint_appendix,
        render_plan_status_summary_fn=_render_plan_status_summary,
        render_targeted_regeneration_summary_fn=_render_targeted_regeneration_summary,
    )


def _write_urpe_artifacts_outputs(
    research_dir: Path,
    urpe_artifacts: dict | None,
    report_text: str,
    question_text: str,
) -> dict:
    """
    ISDoc:
    - 功能: 落盘 URPE JSON 工件（输出层委托）
    """
    return _write_urpe_artifacts_outputs_impl(
        research_dir=research_dir,
        urpe_artifacts=urpe_artifacts,
        report_text=report_text,
        question_text=question_text,
        build_urpe_p0_artifacts_fn=_build_urpe_p0_artifacts,
        run_methodology_lint_fn=_run_methodology_lint,
    )


def _merge_urpe_metadata(metadata: dict, urpe_artifacts: dict | None) -> dict:
    """
    ISDoc:
    - 功能: 合并 URPE 摘要到 metadata（输出层委托）
    """
    return _merge_urpe_metadata_impl(metadata, urpe_artifacts)


def build_planning_units_from_urpe(question: str, urpe_artifacts: dict) -> dict:
    """
    ISDoc:
    - 功能: 将 URPE 结构化产物转换为 planning_units（P1）
    - 目标: 让 research_plan.md 由结构化对象驱动，而非仅靠长文本启发式抽取
    """
    evidence_map = urpe_artifacts.get("evidence_map") or {}
    hypotheses_obj = urpe_artifacts.get("hypotheses") or {}
    study_designs_obj = urpe_artifacts.get("study_designs") or {}
    qc = (urpe_artifacts.get("research_trace") or {}).get("quality_control") or {}

    units: list[dict] = []
    unit_idx = 1

    def _make_unit(
        *,
        unit_type: str,
        title: str,
        content: str,
        group_id: str | None = None,
        group_title: str | None = None,
        tags: list[str] | None = None,
        source_refs: list[str] | None = None,
    ) -> dict:
        nonlocal unit_idx
        unit = {
            "id": f"unit_{unit_idx:03d}",
            "domain": evidence_map.get("field") or "general",
            "type": unit_type,
            "title": title,
            "content": content,
            "group_id": group_id,
            "group_title": group_title,
            "planning_tags": tags or [],
            "confidence": "medium",
            "source_refs": source_refs or [],
            "needs_manual_review": True,
        }
        unit_idx += 1
        return unit

    # 全局单元：共识/冲突
    for i, item in enumerate((evidence_map.get("consensus") or [])[:6], start=1):
        units.append(
            _make_unit(
                unit_type="consensus",
                title=f"共识 {i}",
                content=item,
                source_refs=[f"evidence_map.consensus[{i - 1}]"],
            )
        )
    for i, item in enumerate((evidence_map.get("conflicts") or [])[:6], start=1):
        units.append(
            _make_unit(
                unit_type="conflict",
                title=f"冲突 {i}",
                content=item,
                tags=["risk"],
                source_refs=[f"evidence_map.conflicts[{i - 1}]"],
            )
        )

    # 分方向单元：gap/hypothesis/path（保证有 group，兼容现有 grouped 输出）
    group_id = "direction_01"
    group_title = "优先研究方向"
    for i, item in enumerate((evidence_map.get("evidence_gaps") or [])[:4], start=1):
        units.append(
            _make_unit(
                unit_type="gap",
                title=f"证据缺口 {i}",
                content=item,
                group_id=group_id,
                group_title=group_title,
                tags=["priority"],
                source_refs=[f"evidence_map.evidence_gaps[{i - 1}]"],
            )
        )

    for i, item in enumerate((hypotheses_obj.get("hypotheses") or [])[:4], start=1):
        hyp = item.get("hypothesis") or "需进一步补充"
        rationale = item.get("rationale") or ""
        units.append(
            _make_unit(
                unit_type="hypothesis",
                title=f"可检验假设 {i}",
                content=f"{hyp}\n\n依据：{rationale}".strip(),
                group_id=group_id,
                group_title=group_title,
                tags=["priority"],
                source_refs=[f"hypotheses.hypotheses[{i - 1}]"],
            )
        )

    for i, item in enumerate((study_designs_obj.get("study_designs") or [])[:4], start=1):
        design_type = item.get("design_type") or "需进一步补充"
        method = item.get("analysis_method") or "需进一步补充"
        content = (
            f"设计类型：{design_type}\n"
            f"分析方法：{method}\n"
            f"人群：{item.get('population') or '需进一步补充'}\n"
            f"样本量估计：{item.get('sample_size_estimate') or '需进一步补充'}"
        )
        units.append(
            _make_unit(
                unit_type="path",
                title=f"研究路径 {i}",
                content=content,
                group_id=group_id,
                group_title=group_title,
                tags=["resource", "priority"],
                source_refs=[f"study_designs.study_designs[{i - 1}]"],
            )
        )
        units[-1]["study_design_struct"] = item

    # 不确定项：当 QC 显示任何维度不足时明确落一个 uncertainty
    if (
        qc.get("consensus", 0) < 3
        or qc.get("conflicts", 0) < 2
        or qc.get("evidence_gaps", 0) < 2
        or qc.get("hypotheses", 0) < 2
        or qc.get("study_designs", 0) < 1
    ):
        units.append(
            _make_unit(
                unit_type="uncertainty",
                title="质量控制提示",
                content="当前自动规划未完全满足最小质量门槛，需人工复核后再用于正式立项。",
                tags=["risk"],
                source_refs=["research_trace.quality_control"],
            )
        )

    return {
        "version": "0.2-urpe-p1",
        "mode": "research_planning",
        "question": question or "",
        "problem_definition": question or "需进一步补充：请明确研究问题边界。",
        "units": units,
    }


def _build_research_plan_markdown(report_text: str) -> tuple[str, dict]:
    """
    ISDoc:
    - 功能: 基于最终 report_text 生成"科研规划报告"固定结构的 Markdown (v2.3)
    - 流程: Evidence Extraction → Gap Detection → Hypothesis Generation → Study Design → Research Plan
    - 约束（极简化版）:
      - Deep Research 层：只要求基于高质量证据，区分确定结论和不确定推断，证据不足时标注"需进一步补充"
      - Research Plan 层：结构化整理，但减少限制
      - 研究设计：仅在报告明确涉及研究设计时生成（可选）
      - 三分法：仅对"现有证据总结"、"关键冲突与局限"、"证据缺口"、"可检验假设"四个章节使用
      - 增加证据引用：从 report_text 中提取引用信息
    - 说明: v2.3 版本采用"极简化"策略，减少限制，保留核心能力
    """
    import re

    text_raw = (report_text or "").strip()
    
    # ========== v2 核心流程：Evidence → Hypothesis → Study Design ==========
    console.print("[dim]Running v2 pipeline: Evidence Extraction → Gap Detection → Hypothesis → Study Design...[/dim]")
    
    # 1. 证据抽取
    evidence_units = _extract_evidence_units(text_raw)
    console.print(f"[dim]Extracted {len(evidence_units)} evidence units[/dim]")
    
    # 2. 证据缺口识别
    gaps = _detect_evidence_gaps(evidence_units, text_raw)
    console.print(f"[dim]Detected {len(gaps)} evidence gaps[/dim]")
    
    # 3. 假设生成
    hypotheses = _generate_hypotheses(evidence_units, text_raw)
    console.print(f"[dim]Generated {len(hypotheses)} hypotheses[/dim]")
    
    # 4. 研究设计生成（可选：仅在报告明确涉及研究设计时生成）
    study_designs = []
    design_keywords = [
        "研究设计", "研究方案", "trial", "cohort", "randomized", "intervention",
        "干预", "治疗", "hypothesis", "假设", "研究路径", "study design"
    ]
    if any(kw in text_raw.lower() for kw in design_keywords):
        study_designs = _generate_study_design(hypotheses, evidence_units)
        console.print(f"[dim]Generated {len(study_designs)} study designs[/dim]")
    else:
        console.print("[dim]No study design keywords found, skipping design generation[/dim]")
    
    # ========== 保留 v1.2 的辅助函数 ==========
    
    def _extract_citations(text: str) -> list[str]:
        """从 report_text 中提取引用信息（UK Biobank, GWAS, Nature/Lancet等）"""
        citations = []
        # 提取 UK Biobank
        if re.search(r'UK\s+Biobank|UKB', text, re.IGNORECASE):
            citations.append("UK Biobank")
        # 提取 GWAS
        if re.search(r'GWAS|genome-wide\s+association', text, re.IGNORECASE):
            citations.append("GWAS")
        # 提取期刊名称
        journal_patterns = [
            (r'Nature\s+(?:Medicine|Genetics|Biotechnology|Methods|Communications)?', 'Nature'),
            (r'Lancet', 'Lancet'),
            (r'New\s+England\s+Journal\s+of\s+Medicine|NEJM', 'NEJM'),
            (r'JAMA|Journal\s+of\s+the\s+American\s+Medical\s+Association', 'JAMA'),
            (r'Cell|Science|PNAS', 'High-impact journals'),
        ]
        for pattern, label in journal_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                citations.append(label)
        # 提取 PMID/DOI
        pmids = re.findall(r'PMID[:\s]*(\d+)', text, re.IGNORECASE)
        dois = re.findall(r'DOI[:\s]*([0-9.]+/[^\s\)]+)', text, re.IGNORECASE)
        if pmids:
            citations.extend([f"PMID:{pmid}" for pmid in pmids[:3]])  # 最多3个
        if dois:
            citations.extend([f"DOI:{doi}" for doi in dois[:3]])  # 最多3个
        return list(set(citations))  # 去重
    
    def _cluster_research_directions(text: str) -> tuple[list[str], list[str]]:
        """从报告文本中提取临床主题（疾病、结局、机制、干预），聚类为最多2个核心研究方向"""
        import re
        
        core_directions = []
        extended_directions = []
        
        # 提取研究方向（通过"方向"关键词）
        directions = []
        direction_patterns = [
            r'方向[一二三四五六七八九十\d]+[：:]\s*([^\n]+)',
            r'研究[方向路径][：:]\s*([^\n]+)',
        ]
        for pattern in direction_patterns:
            matches = re.findall(pattern, text)
            directions.extend(matches)
        
        # 提取临床主题：疾病、结局、机制、干预
        clinical_themes = []
        
        # 1. 提取疾病名称（常见疾病关键词）
        disease_keywords = [
            r'(?:疾病|病|症|综合征|disorder|disease|syndrome)[：:]\s*([^\n，,。]+)',
            r'(?:糖尿病|心血管|肿瘤|癌症|心衰|心梗|卒中|痴呆|COPD|CKD|T2DM|CVD|MACE)',
        ]
        for pattern in disease_keywords:
            matches = re.findall(pattern, text, re.IGNORECASE)
            clinical_themes.extend([m.strip() for m in matches if len(m.strip()) > 2])
        
        # 2. 提取结局指标
        outcome_keywords = [
            r'(?:结局|终点|outcome|endpoint)[：:]\s*([^\n，,。]+)',
            r'(?:死亡|生存|复发|进展|缓解|remission|survival|mortality|morbidity)',
        ]
        for pattern in outcome_keywords:
            matches = re.findall(pattern, text, re.IGNORECASE)
            clinical_themes.extend([m.strip() for m in matches if len(m.strip()) > 2])
        
        # 3. 提取机制/通路
        mechanism_keywords = [
            r'(?:机制|通路|pathway|mechanism)[：:]\s*([^\n，,。]+)',
            r'(?:炎症|代谢|免疫|信号|inflammation|metabolism|immune|signaling)',
        ]
        for pattern in mechanism_keywords:
            matches = re.findall(pattern, text, re.IGNORECASE)
            clinical_themes.extend([m.strip() for m in matches if len(m.strip()) > 2])
        
        # 4. 提取干预措施
        intervention_keywords = [
            r'(?:干预|治疗|therapy|intervention|treatment)[：:]\s*([^\n，,。]+)',
            r'(?:药物|手术|手术|药物|drug|surgery|medication)',
        ]
        for pattern in intervention_keywords:
            matches = re.findall(pattern, text, re.IGNORECASE)
            clinical_themes.extend([m.strip() for m in matches if len(m.strip()) > 2])
        
        # 合并所有提取的方向和主题
        all_themes = list(set(directions + clinical_themes))
        
        # 聚类：优先总结1-2个核心方向，必要时保留扩展方向
        # 策略：优先选择包含疾病/结局的主题作为核心
        disease_outcome_themes = [
            t for t in all_themes 
            if any(kw in t.lower() for kw in ['疾病', '病', '结局', '终点', 'disease', 'outcome', 'endpoint'])
        ]
        
        if disease_outcome_themes:
            # 优先选择1-2个核心方向
            core_directions = disease_outcome_themes[:2]
        else:
            # 如果没有明确的疾病/结局主题，选择前1-2个最相关的主题
            core_directions = sorted(all_themes, key=len, reverse=True)[:2] if all_themes else []
        
        # 其他主题归入扩展方向（不强制限制数量，保留探索性）
        extended_directions = [t for t in all_themes if t not in core_directions]
        
        # 如果核心方向太多，只保留前2个，其余归入扩展
        if len(core_directions) > 2:
            extended_directions.extend(core_directions[2:])
            core_directions = core_directions[:2]
        
        return core_directions, extended_directions  # 不强制限制扩展方向数量
    
    def _generate_missing_section(section_title: str, report_text: str, existing_content: dict[str, list[str]]) -> str:
        """使用 LLM 生成缺失章节的内容"""
        # 检查 API key 是否可用
        api_key_available = any(
            os.environ.get(var) for var in 
            _RUNTIME_CONFIG.api_key_env_vars
        )
        
        if not api_key_available:
            # API key 不可用，返回简单提示
            return "需进一步补充：建议结合原始报告和具体研究问题补充本节。"
        
        try:
            client = get_client()
            
            # 构建提示词
            section_prompts = {
                "## 5. 证据缺口": (
                    "根据以下研究报告，总结当前研究缺乏什么证据。"
                    "要求：尽量列出2-3条具体的证据缺口，基于报告内容，不要编造。"
                    "若信息不足，可简要说明需要补充的方向。"
                ),
                "## 6. 可检验假设": (
                    "根据以下研究报告中的证据和推断，生成可检验假设。"
                    "要求：尽量提出2-3条假设，每条假设清晰、可验证。"
                    "若证据不足，可说明需要进一步研究的方向。"
                ),
                "## 7. 候选研究路径": (
                    "根据以下研究报告，生成研究路径。"
                    "要求：尽量体现\"证据缺口 -> 假设 -> 方法 -> 验证\"的逻辑链条。"
                    "根据研究问题推荐适合的步骤，不强制所有步骤都必须出现。"
                ),
                "## 9. 方法与统计建议": (
                    "根据以下研究报告，补充方法与统计建议。"
                    "要求：根据研究问题类型推荐适合的方法，如队列分析、Cox回归、Mendelian Randomization、Target Trial Emulation、机器学习等。"
                    "不强制所有方法都必须出现，只推荐与研究问题相关的方法。"
                ),
                "## 11. 风险、伦理与合规边界": (
                    "根据以下研究报告，补充风险、伦理与合规边界。"
                    "要求：考虑数据隐私、因果推断局限、伦理审查要求等。"
                    "根据研究类型和设计，识别相关的风险和合规要求。"
                ),
            }
            
            prompt_template = section_prompts.get(section_title, "根据以下研究报告，补充相关内容，尽量完整。")
            
            # 提取相关上下文（从已有内容中）
            context_parts = []
            for label, items in existing_content.items():
                if items:
                    context_parts.append(f"{label}:\n" + "\n".join(items[:2]))  # 最多取前2条
            
            full_prompt = f"""{prompt_template}

研究报告原文（节选）：
{report_text[:8000]}

已有相关内容：
{chr(10).join(context_parts) if context_parts else "无"}

请生成{section_title}的内容，要求：
1. 必须基于研究报告原文，不要编造
2. 尽量保持【证据】【推断】【假设】的区分
3. 尽量完整，若信息不足可简要说明需要补充的方向
4. 使用中文，格式为Markdown
"""
            
            # 调用 Gemini API
            model = client.models.get("gemini-2.0-flash-exp")
            response = model.generate_content(
                full_prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3,
                    max_output_tokens=2048,
                ),
            )
            
            generated_text = ""
            if response.text:
                generated_text = response.text.strip()
            
            # 如果生成内容较短，添加补充说明（不强制字数）
            if len(generated_text) < 100:
                generated_text += "\n\n（注：以上内容基于研究报告自动生成，建议结合原始报告进一步补充完善。）"
            
            return generated_text
            
        except Exception as e:
            # 如果 LLM 调用失败，返回简单提示
            console.print(f"[yellow]Warning:[/yellow] Failed to generate content for {section_title}: {e}")
            return "需进一步补充：建议结合原始报告和具体研究问题补充本节。"

    def _split_paragraphs(s: str) -> list[str]:
        """
        ISDoc:
        - 策略: 以空行切分为主；同时把过短片段合并，降低噪声
        """
        s = s.replace("\r\n", "\n").replace("\r", "\n")
        chunks = [c.strip() for c in re.split(r"\n\s*\n+", s) if c.strip()]
        paras: list[str] = []
        buf = ""
        for c in chunks:
            # 跳过纯标题/分隔符类片段（仍保留到附录）
            if re.fullmatch(r"#{1,6}\s+.*", c) or c.strip() in {"---", "—", "——"}:
                if buf:
                    paras.append(buf.strip())
                    buf = ""
                continue
            # 合并过短片段
            if len(c) < 120:
                buf = (buf + "\n" + c).strip() if buf else c
                if len(buf) >= 160:
                    paras.append(buf.strip())
                    buf = ""
            else:
                if buf:
                    paras.append(buf.strip())
                    buf = ""
                paras.append(c)
        if buf:
            paras.append(buf.strip())
        # 限制单段长度，避免极端长段撑爆某一节
        return [p[:4000].strip() for p in paras if p.strip()]

    def _norm(s: str) -> str:
        return re.sub(r"\s+", " ", s).strip().lower()

    paragraphs = _split_paragraphs(text_raw)

    # 章节关键词：保守匹配（中英混合），只做“尽量放对位置”
    section_defs: list[tuple[str, list[str]]] = [
        ("## 1. 问题定义", [
            "问题定义", "研究问题", "研究目标", "研究目的", "研究意义", "背景", "aim", "objective", "question", "background",
        ]),
        ("## 2. 检索范围与证据等级说明", [
            "检索", "数据库", "pubmed", "embase", "cochrane", "clinicaltrials", "关键词", "纳入", "排除",
            "证据等级", "证据质量", "grade", "risk of bias", "偏倚", "指南", "共识", "系统综述", "meta-analysis",
        ]),
        ("## 3. 现有证据总结", [
            "证据", "研究显示", "结果显示", "系统综述", "meta-analysis", "randomized", "rct", "trial", "cohort", "队列",
            "指南", "共识", "结论", "outcome", "endpoint", "hazard ratio", "odds ratio", "effect size",
        ]),
        ("## 4. 关键冲突与局限", [
            "争议", "不一致", "矛盾", "冲突", "局限", "限制", "异质性", "heterogeneity", "bias", "confounding", "混杂",
            "样本量不足", "外推", "测量误差", "终点差异", "局部性", "证据不足",
        ]),
        ("## 5. 证据缺口", [
            "缺口", "未知", "不清楚", "尚不明确", "缺乏", "不足", "underexplored", "unclear", "unknown", "lack of evidence", "gap",
        ]),
        ("## 6. 可检验假设", [
            "假设", "可检验", "我们提出", "本研究认为", "可能机制", "mechanism", "hypothesis", "may", "might", "suggest",
        ]),
        ("## 7. 候选研究路径", [
            "研究设计", "试验", "随机", "对照", "rct", "cohort", "prospective", "retrospective", "队列", "病例对照",
            "机制研究", "动物实验", "细胞", "生物标志物", "biomarker", "pathway", "建模", "simulation",
        ]),
        ("## 8. 数据与变量需求", [
            "数据", "变量", "协变量", "covariate", "暴露", "结局", "outcome", "endpoint", "样本量", "事件数", "随访",
            "混杂", "confounder", "测量", "数据字典", "时间窗", "对照组",
        ]),
        ("## 9. 方法与统计建议", [
            "方法", "统计", "模型", "regression", "causal", "倾向评分", "propensity", "工具变量", "instrumental",
            "敏感性分析", "sensitivity", "亚组", "subgroup", "missing", "多重插补", "bootstrap", "validation",
        ]),
        ("## 10. 基金转化建议", [
            "转化", "基金", "标书", "立项", "创新点", "可行性", "预期产出", "论文", "专利", "平台", "落地", "impact",
        ]),
        ("## 11. 风险、伦理与合规边界", [
            "风险", "伦理", "合规", "隐私", "数据安全", "irb", "consent", "知情同意", "监管", "偏倚风险", "不良事件",
        ]),
    ]

    # 证据/推断/假设分类：只做保守提示，不做“强语义理解”
    evidence_keys = [
        "guideline", "consensus", "systematic review", "meta-analysis", "rct", "trial", "cohort",
        "研究显示", "结果显示", "指南", "共识", "系统综述", "随机对照", "队列",
        "pmid", "doi", "hazard ratio", "odds ratio", "effect size", "95% ci",
    ]
    inference_keys = [
        "suggest", "may", "might", "likely", "possible", "推测", "可能", "提示", "表明", "或许", "推断", "机制",
    ]
    hypothesis_keys = [
        "hypothesis", "we hypothesize", "we propose", "假设", "我们提出", "可检验", "研究假设",
    ]

    def _label_paragraph(p: str) -> str:
        """
        ISDoc:
        - 输出: "evidence" | "inference" | "hypothesis"
        - 规则: 只用关键词保守判定；优先 hypothesis，其次 evidence，其次 inference
        """
        pn = _norm(p)
        if any(k in pn for k in hypothesis_keys):
            return "hypothesis"
        if any(k in pn for k in evidence_keys):
            return "evidence"
        if any(k in pn for k in inference_keys):
            return "inference"
        # 默认归入证据（作为“原文摘录”更保守），避免看起来像我们在推理
        return "evidence"

    def _score(p: str, keys: list[str]) -> int:
        pn = _norm(p)
        return sum(1 for k in keys if k in pn)

    # 为每节收集段落（按 evidence/inference/hypothesis 三分）
    buckets: dict[str, dict[str, list[str]]] = {
        title: {"evidence": [], "inference": [], "hypothesis": []}
        for title, _ in section_defs
    }
    used_global: set[str] = set()

    # 允许一个段落进入多个章节，但控制重复：同一段落最多进入 2 个章节
    per_para_assign_limit = 2
    per_section_max = 8  # 每节最多收录段落数（防止爆炸）

    for p in paragraphs:
        pn = _norm(p)
        if not pn:
            continue

        scored: list[tuple[int, str]] = []
        for title, keys in section_defs:
            s = _score(p, keys)
            if s > 0:
                scored.append((s, title))
        if not scored:
            continue

        scored.sort(key=lambda x: x[0], reverse=True)
        label = _label_paragraph(p)

        assigned = 0
        # 先投分最高的章节，再投次高
        for _, title in scored:
            if assigned >= per_para_assign_limit:
                break
            sec = buckets[title][label]
            # 控制每节体量
            total_in_section = sum(len(buckets[title][k]) for k in ("evidence", "inference", "hypothesis"))
            if total_in_section >= per_section_max:
                continue

            # 去重：同一节内不重复；全局也尽量不重复
            key = f"{title}::{pn[:200]}"
            if key in used_global:
                continue
            used_global.add(key)
            sec.append(p.strip())
            assigned += 1

    def _render_section(title: str) -> str:
        def render_list(items: list[str]) -> str:
            if not items:
                return ""
            out: list[str] = []
            for it in items:
                # 用引用块保留原意，避免"改写/编造"的观感
                out.append("> " + it.replace("\n", "\n> "))
                out.append("")
            return "\n".join(out).rstrip() + "\n"
        
        def render_gaps() -> str:
            """渲染证据缺口（第5章）"""
            if not gaps:
                return "（暂无明确证据缺口）\n"
            out = []
            for i, gap in enumerate(gaps, 1):
                out.append(f"{i}. {gap}")
            return "\n".join(out) + "\n"
        
        def render_hypotheses() -> str:
            """渲染可检验假设（第6章）"""
            if not hypotheses:
                return "（暂无明确假设）\n"
            out = []
            for i, hyp in enumerate(hypotheses, 1):
                out.append(f"{i}. {hyp}")
            return "\n".join(out) + "\n"
        
        def render_study_designs() -> str:
            """渲染研究设计（第7章和第10章）"""
            if not study_designs:
                return "（暂无明确研究设计）\n"
            out = []
            for i, design in enumerate(study_designs, 1):
                out.append(f"### 研究设计 {i}")
                out.append(f"**设计类型：** {design['design']}")
                out.append(f"**分析方法：** {design['analysis']}")
                out.append(f"**验证策略：** {design['validation']}")
                if design.get('hypothesis'):
                    out.append(f"**对应假设：** {design['hypothesis']}")
                out.append("")
            return "\n".join(out).rstrip() + "\n"

        sec = buckets[title]
        evidence_text = render_list(sec['evidence'])
        inference_text = render_list(sec['inference'])
        hypothesis_text = render_list(sec['hypothesis'])
        
        # v2: 使用新提取的数据填充特定章节
        if title == "## 5. 证据缺口":
            # 优先使用检测到的缺口
            if gaps:
                gap_content = render_gaps()
                # 合并原有内容和新检测的缺口
                if evidence_text.strip() or inference_text.strip():
                    return (
                        f"{title}\n\n"
                        f"### 证据（原文摘录）\n{evidence_text if evidence_text.strip() else '（无匹配内容）\n'}\n"
                        f"### 推断（原文摘录或保守归类）\n{inference_text if inference_text.strip() else '（无匹配内容）\n'}\n"
                        f"### 检测到的证据缺口\n{gap_content}\n"
                    )
                else:
                    return f"{title}\n\n{gap_content}\n"
        
        elif title == "## 6. 可检验假设":
            # 优先使用生成的假设
            if hypotheses:
                hyp_content = render_hypotheses()
                if hypothesis_text.strip():
                    return (
                        f"{title}\n\n"
                        f"### 假设（原文摘录）\n{hypothesis_text}\n"
                        f"### 生成的可检验假设\n{hyp_content}\n"
                    )
                else:
                    return f"{title}\n\n{hyp_content}\n"
        
        elif title == "## 7. 候选研究路径":
            # 使用研究设计
            if study_designs:
                design_content = render_study_designs()
                return f"{title}\n\n{design_content}\n"
        
        elif title == "## 10. 基金转化建议":
            # 第10章可以包含研究设计信息
            if study_designs:
                design_summary = "\n".join([
                    f"- {d['design']}：适用于{d.get('hypothesis', '相关研究假设')[:100]}"
                    for d in study_designs[:3]
                ])
                if not evidence_text.strip():
                    evidence_text = f"基于生成的研究设计，建议的转化路径：\n{design_summary}\n"
        
        # 检查是否为空章节
        total_content = evidence_text + inference_text + hypothesis_text
        is_empty = not total_content.strip() or "需进一步补充" in total_content
        
        # 如果是空章节且需要补齐，调用 LLM 生成
        sections_need_generation = [
            "## 9. 方法与统计建议",
            "## 11. 风险、伦理与合规边界",
        ]
        
        if is_empty and title in sections_need_generation:
            console.print(f"[dim]Generating content for {title}...[/dim]")
            generated_content = _generate_missing_section(title, text_raw, {
                "evidence": sec['evidence'],
                "inference": sec['inference'],
                "hypothesis": sec['hypothesis'],
            })
            
            # 将生成的内容分配到对应的分类
            if any(k in _norm(generated_content) for k in hypothesis_keys):
                hypothesis_text = generated_content + "\n"
            elif any(k in _norm(generated_content) for k in evidence_keys):
                evidence_text = generated_content + "\n"
            else:
                inference_text = generated_content + "\n"
        
        # v2.3: 只对特定章节使用三分法，其他章节普通文本输出
        sections_with_three_parts = [
            "## 3. 现有证据总结",
            "## 4. 关键冲突与局限",
            "## 5. 证据缺口",
            "## 6. 可检验假设",
        ]
        
        if title in sections_with_three_parts:
            # 使用三分法
            final_content = evidence_text + inference_text + hypothesis_text
            # 不强制字数，但若内容过短（少于50字）且为空，添加提示
            if len(final_content.strip()) < 50 and not final_content.strip():
                if not evidence_text.strip():
                    evidence_text = "（本节内容需进一步补充，建议结合原始报告和领域知识完善。）\n"
                elif not inference_text.strip():
                    inference_text = "（本节推断部分需进一步补充。）\n"
                elif not hypothesis_text.strip():
                    hypothesis_text = "（本节假设部分需进一步补充。）\n"
            
            return (
                f"{title}\n\n"
                f"### 证据（原文摘录）\n{evidence_text if evidence_text.strip() else '（无匹配内容）\n'}\n"
                f"### 推断（原文摘录或保守归类）\n{inference_text if inference_text.strip() else '（无匹配内容）\n'}\n"
                f"### 假设（原文摘录）\n{hypothesis_text if hypothesis_text.strip() else '（无匹配内容）\n'}\n"
            )
        else:
            # 普通文本输出（合并所有内容）
            all_content = evidence_text + inference_text + hypothesis_text
            if not all_content.strip():
                all_content = "需进一步补充：建议结合原始报告和具体研究问题补充本节。\n"
            return f"{title}\n\n{all_content}\n"

    # 提取引用信息
    citations = _extract_citations(text_raw)
    
    parts: list[str] = []
    parts.append("# 科研规划报告\n")
    parts.append(
        "> 说明：v2.3 版本为\"极简化\"版本，减少限制，保留核心能力。\n"
        "> 1) 证据抽取：结构化提取 Evidence-Inference-Hypothesis 三元组；\n"
        "> 2) 缺口识别：自动检测证据缺口；\n"
        "> 3) 假设生成：基于证据生成可检验假设；\n"
        "> 4) 研究设计：仅在报告明确涉及研究设计时生成；\n"
        "> 5) 证据引用：自动提取UK Biobank、GWAS、Nature/Lancet等引用信息；\n"
        "> 6) 内容完整性：尽量完整；若信息不足，允许简短并明确标注\"需进一步补充\"。\n\n"
    )
    
    # 添加引用信息（在第2节之后）
    if citations:
        # 在第2节之后插入引用信息
        parts.append("## 关键证据引用\n\n")
        parts.append("本报告引用了以下关键数据源和文献：\n\n")
        for citation in citations[:10]:  # 最多显示10个
            parts.append(f"- {citation}\n")
        parts.append("\n---\n\n")

    for title, _ in section_defs:
        parts.append(_render_section(title))

    parts.append("\n---\n")
    parts.append("## 附录：原始 Deep Research 报告（只读参考）\n\n")
    parts.append("> 以下为自动附带的原始报告全文，便于核对摘录来源。\n\n")
    parts.append(text_raw + "\n")
    
    # Return both markdown and trace info
    markdown_result = "\n".join(parts)
    trace_info = {
        "source_report": "report.md",
        "evidence_units_count": len(evidence_units),
        "gaps_count": len(gaps),
        "hypotheses_count": len(hypotheses),
        "study_designs_generated": len(study_designs) > 0,
        "study_designs_count": len(study_designs),
    }
    
    return markdown_result, trace_info


# ---------------------------------------------------------------------------
# --context helpers
# ---------------------------------------------------------------------------

def _upload_context_files(
    client: genai.Client,
    context_path: Path,
    extensions: set[str] | None = None,
) -> tuple[str, int, int, list[dict]]:
    """Create an ephemeral store, upload files from *context_path*."""
    return _upload_context_files_impl(
        client,
        context_path,
        extensions,
        console=console,
        skip_dirs=_SKIP_DIRS,
        resolve_mime_fn=_resolve_mime,
        file_hash_fn=_file_hash,
        load_state_fn=load_state,
        save_state_fn=save_state,
    )


def _cleanup_context_store(client: genai.Client, store_name: str) -> None:
    """Delete an ephemeral context store and remove it from state."""
    return _cleanup_context_store_impl(
        client,
        store_name,
        console=console,
        load_state_fn=load_state,
        save_state_fn=save_state,
    )


# ---------------------------------------------------------------------------
# start subcommand
# ---------------------------------------------------------------------------

def cmd_start(args: argparse.Namespace) -> None:
    """Start a new deep research interaction."""
    request_id = uuid.uuid4().hex[:12]
    tenant_id = _RUNTIME_CONFIG.tenant_id
    if not _CONCURRENCY_GUARD.acquire(tenant_id):
        console.print("[red]Error:[/red] Concurrency limit reached. Please retry later.")
        _emit_structured_log(
            "concurrency_rejected",
            {"request_id": request_id, "tenant_id": tenant_id},
        )
        sys.exit(1)
    _emit_structured_log(
        "concurrency_acquired",
        {"request_id": request_id, "tenant_id": tenant_id},
    )
    try:
        _cmd_start_flow_impl(
            args,
            console=console,
            default_agent=DEFAULT_AGENT,
            prompt_templates=_PROMPT_TEMPLATES,
            depth_configs=_DEPTH_CONFIGS,
            get_client_fn=get_client,
            resolve_store_name_fn=_resolve_store_name_bound,
            normalize_mode_fn=normalize_mode,
            get_cache_key_fn=_get_cache_key_impl,
            check_cache_fn=_check_research_cache_bound,
            load_state_fn=load_state,
            save_state_fn=save_state,
            add_research_id_fn=add_research_id,
            estimate_context_cost_fn=_estimate_context_cost,
            estimate_research_cost_fn=_estimate_research_cost,
            detect_prompt_template_fn=_detect_prompt_template,
            upload_context_files_fn=_upload_context_files,
            cleanup_context_store_fn=_cleanup_context_store,
            save_research_cache_fn=_save_research_cache_bound,
            poll_and_save_fn=_poll_and_save,
            request_id=request_id,
            structured_log_fn=_emit_structured_log,
            poll_error_max_retries=_RUNTIME_CONFIG.poll_error_max_retries,
            poll_retry_base_seconds=_RUNTIME_CONFIG.poll_retry_base_seconds,
            poll_retry_max_seconds=_RUNTIME_CONFIG.poll_retry_max_seconds,
            create_error_max_retries=_RUNTIME_CONFIG.create_error_max_retries,
            create_retry_base_seconds=_RUNTIME_CONFIG.create_retry_base_seconds,
            create_retry_max_seconds=_RUNTIME_CONFIG.create_retry_max_seconds,
        )
    finally:
        _CONCURRENCY_GUARD.release(tenant_id)
        _emit_structured_log(
            "concurrency_released",
            {"request_id": request_id, "tenant_id": tenant_id},
        )


def _get_poll_interval(elapsed: float) -> float:
    """Return an adaptive poll interval based on elapsed time."""
    if elapsed < 30:
        return 5
    elif elapsed < 120:
        return 10
    elif elapsed < 600:
        return 30
    else:
        return 60


def _poll_and_save(
    client: genai.Client,
    interaction_id: str,
    output_path: str | None = None,
    output_dir: str | None = None,
    show_thoughts: bool = True,
    timeout: int = 1800,
    grounded: bool = False,
    adaptive_poll: bool = True,
    context_files: int = 0,
    context_bytes: int = 0,
    fmt: str = "md",
    research_plan_enabled: bool = False,
    enable_targeted_regeneration: bool = True,
    regenerate_failed_only: bool = True,
    max_regeneration_attempts: int = 1,
    regeneration_status_threshold: str = "blocked",
    request_id: str | None = None,
    structured_log_fn: Callable[[str, dict[str, Any]], None] | None = None,
    poll_error_max_retries: int = 0,
    poll_retry_base_seconds: float = 1.0,
    poll_retry_max_seconds: float = 30.0,
) -> None:
    """Poll until research completes, then save the report."""
    _poll_and_save_flow_impl(
        client,
        interaction_id,
        output_path=output_path,
        output_dir=output_dir,
        show_thoughts=show_thoughts,
        timeout=timeout,
        grounded=grounded,
        adaptive_poll=adaptive_poll,
        context_files=context_files,
        context_bytes=context_bytes,
        fmt=fmt,
        research_plan_enabled=research_plan_enabled,
        enable_targeted_regeneration=enable_targeted_regeneration,
        regenerate_failed_only=regenerate_failed_only,
        max_regeneration_attempts=max_regeneration_attempts,
        regeneration_status_threshold=regeneration_status_threshold,
        console=console,
        load_state_fn=load_state,
        get_adaptive_poll_interval_fn=_get_adaptive_poll_interval,
        get_poll_interval_fn=_get_poll_interval,
        estimate_progress_fn=_estimate_progress,
        record_research_completion_fn=record_research_completion,
        estimate_usage_from_output_fn=_estimate_usage_from_output,
        write_output_dir_fn=_write_output_dir,
        convert_report_fn=_convert_report,
        request_id=request_id,
        structured_log_fn=structured_log_fn,
        poll_error_max_retries=poll_error_max_retries,
        poll_retry_base_seconds=poll_retry_base_seconds,
        poll_retry_max_seconds=poll_retry_max_seconds,
    )

# ---------------------------------------------------------------------------
# status subcommand
# ---------------------------------------------------------------------------

def cmd_status(args: argparse.Namespace) -> None:
    """Check the status of a research interaction."""
    _cmd_status_flow_impl(
        args,
        console=console,
        get_client_fn=get_client,
    )

# ---------------------------------------------------------------------------
# report subcommand
# ---------------------------------------------------------------------------

def cmd_report(args: argparse.Namespace) -> None:
    """Generate and save a markdown report from a completed interaction."""
    _cmd_report_flow_impl(
        args,
        console=console,
        get_client_fn=get_client,
        write_output_dir_fn=_write_output_dir,
        convert_report_fn=_convert_report,
    )

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="research",
        description="Gemini Deep Research: start, monitor, and save research interactions",
    )
    sub = parser.add_subparsers(dest="command")

    # start (default)
    start_p = sub.add_parser("start", help="Start a new deep research interaction (default)")
    start_p.add_argument("query", nargs="?", help="The research query or instructions")
    start_p.add_argument(
        "--input-file", metavar="PATH",
        help="Read the research query from a file instead of the positional argument",
    )
    start_p.add_argument(
        "--file", metavar="PATH",
        help="Attach a file to the research (inlined or uploaded to store)",
    )
    start_p.add_argument(
        "--use-file-store", action="store_true",
        help="Upload attached file to a file search store for grounding",
    )
    start_p.add_argument(
        "--store", metavar="NAME",
        help="Use a pre-existing file search store for grounding (name or resource ID)",
    )
    start_p.add_argument(
        "--report-format",
        choices=["executive_summary", "detailed_report", "comprehensive"],
        help="Desired report format",
    )
    start_p.add_argument(
        "--follow-up", metavar="ID",
        help="Continue from a previous research interaction",
    )
    start_p.add_argument(
        "--output", "-o", metavar="PATH",
        help="Wait for completion and save report to this path",
    )
    start_p.add_argument(
        "--no-thoughts", action="store_true",
        help="Suppress thinking step display during polling",
    )
    start_p.add_argument(
        "--timeout", type=int, default=1800,
        help="Maximum seconds to wait when --output is used (default: 1800)",
    )
    start_p.add_argument(
        "--output-dir", metavar="DIR",
        help="Wait for completion and save structured results to this directory",
    )
    start_p.add_argument(
        "--no-adaptive-poll", action="store_true",
        help="Disable history-adaptive polling; use fixed interval curve instead",
    )
    start_p.add_argument(
        "--context", metavar="PATH",
        help="Path to file or directory for automatic RAG-grounded research (creates ephemeral store)",
    )
    start_p.add_argument(
        "--context-extensions", nargs="*", metavar="EXT",
        help="Filter context uploads by extension (comma or space separated, e.g. py,md or .py .md)",
    )
    start_p.add_argument(
        "--keep-context", action="store_true",
        help="Keep the ephemeral context store after research completes (default: auto-delete)",
    )
    start_p.add_argument(
        "--dry-run", action="store_true",
        help="Estimate costs without starting research",
    )
    start_p.add_argument(
        "--format", choices=["md", "html", "pdf"], default="md",
        help="Output format for the report (default: md)",
    )
    start_p.add_argument(
        "--prompt-template",
        choices=["typescript", "python", "general", "research_planning", "auto"],
        default="auto",
        help="Prompt template to prepend for domain-specific research (default: auto-detect from --context)",
    )
    start_p.add_argument(
        "--depth", choices=["quick", "standard", "deep"], default="standard",
        help="Research depth: quick (~2-5min), standard (~5-15min), deep (~15-45min)",
    )
    start_p.add_argument(
        "--no-cache", action="store_true",
        help="Skip research cache and force a fresh research run",
    )
    start_p.add_argument(
        "--mode",
        choices=["general", "research_planning"],
        default="general",
        help="Run mode: general deep research or structured research planning.",
    )
    start_p.add_argument(
        "--max-cost", type=float, metavar="USD",
        help="Maximum estimated cost in USD; abort if estimate exceeds this (e.g. --max-cost 3.00)",
    )
    start_p.add_argument(
        "--enable-targeted-regeneration",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable targeted regeneration for failed planning path units (default: enabled)",
    )
    start_p.add_argument(
        "--regenerate-failed-only",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="If enabled, regenerate only blocked units; otherwise include needs_review units",
    )
    start_p.add_argument(
        "--max-regeneration-attempts",
        type=int,
        default=1,
        help="Maximum targeted regeneration attempts per unit (default: 1)",
    )
    start_p.add_argument(
        "--regeneration-status-threshold",
        choices=["blocked", "needs_review"],
        default="blocked",
        help="Minimum methodology status to include in regeneration candidate selection",
    )

    # status
    status_p = sub.add_parser("status", help="Check research interaction status")
    status_p.add_argument("research_id", help="The interaction ID")

    # report
    report_p = sub.add_parser("report", help="Save a markdown report from completed research")
    report_p.add_argument("research_id", help="The interaction ID")
    report_p.add_argument("--output", "-o", metavar="PATH", help="Output file path")
    report_p.add_argument(
        "--output-dir", metavar="DIR",
        help="Save structured results to this directory",
    )
    report_p.add_argument(
        "--format", choices=["md", "html", "pdf"], default="md",
        help="Output format for the report (default: md)",
    )

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    commands = {
        "start": cmd_start,
        "status": cmd_status,
        "report": cmd_report,
    }

    if args.command is None:
        # Default to start if a bare query is provided
        # Re-parse with start as default
        if argv is None:
            argv = sys.argv[1:]
        if argv and not argv[0].startswith("-") and argv[0] not in commands:
            argv = ["start"] + list(argv)
            args = parser.parse_args(argv)

    handler = commands.get(args.command)
    if handler is None:
        parser.print_help()
        sys.exit(1)
    handler(args)


if __name__ == "__main__":
    main()
