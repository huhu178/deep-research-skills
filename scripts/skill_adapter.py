"""
OpenClaw skill adapter for deep-research.

ISDoc:
- 功能: 在不破坏现有 CLI 主入口前提下，提供宿主可直接调用的 Python 适配层
- 原则: 并能力、不并壳；宿主 workspace/artifact 优先
"""
from __future__ import annotations

import argparse
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

try:
    from scripts import research as _research  # type: ignore[no-redef]
except ImportError:
    import research as _research  # type: ignore[no-redef]

_STATUS_ORDER = {"pass": 0, "needs_review": 1, "blocked": 2, "unknown": 3}


def _read_json_if_exists(path: Path) -> dict[str, Any] | None:
    """
    ISDoc:
    - 功能: 安全读取 JSON（UTF-8），不存在/解析失败返回 None
    """
    if not path.exists() or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _pick_worst_status(*statuses: str | None) -> str:
    """
    ISDoc:
    - 功能: 选择最坏 status（用于宿主统一状态）
    """
    best = "pass"
    for s in statuses:
        if not s:
            continue
        if _STATUS_ORDER.get(s, 3) > _STATUS_ORDER.get(best, 0):
            best = s
    return best


def _build_urpe_summary(
    metadata: dict[str, Any] | None,
    research_trace: dict[str, Any] | None,
    manifest: dict[str, Any] | None,
) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 统一汇总 URPE 核心状态，供宿主渲染/索引
    - 约束: 不依赖内部对象结构强一致；缺字段时尽量降级可用
    """
    urpe = (research_trace or {}).get("urpe") or {}
    # 兼容两种布局：urpe {...} 或顶层直接有 plan_status/methodology_lint/...
    plan_status_obj = (urpe.get("plan_status") or (research_trace or {}).get("plan_status") or {}) if isinstance(
        (urpe.get("plan_status") or (research_trace or {}).get("plan_status")), dict
    ) else {}
    plan_status = plan_status_obj.get("status") or "unknown"

    methodology_lint = urpe.get("methodology_lint") or (research_trace or {}).get("methodology_lint") or {}
    methodology_status = methodology_lint.get("status") or "unknown"
    checks = methodology_lint.get("checks") or []
    lint_counts = {"pass": 0, "needs_review": 0, "blocked": 0}
    if isinstance(checks, list):
        for c in checks:
            if not isinstance(c, dict):
                continue
            s = c.get("status")
            if s in lint_counts:
                lint_counts[s] += 1

    targeted_regeneration = (
        urpe.get("targeted_regeneration") or (research_trace or {}).get("targeted_regeneration") or {}
    )
    regen_summary = targeted_regeneration.get("summary") if isinstance(targeted_regeneration, dict) else None

    p3_gate = urpe.get("p3_gate") or (research_trace or {}).get("p3_gate") or {}
    p3_status = p3_gate.get("status") or "unknown"

    overall = _pick_worst_status(plan_status, methodology_status, p3_status)

    return {
        "schema_version": "urpe-host-summary.v1",
        "status": overall,
        "plan_status": {"status": plan_status, "detail": plan_status_obj or None},
        "methodology_lint": {
            "status": methodology_status,
            "counts": lint_counts,
            "has_checks": bool(checks),
        },
        "targeted_regeneration": {"summary": regen_summary},
        "p3_gate": {"status": p3_status, "summary": p3_gate or None},
        "artifacts": {
            "artifact_count": int(((manifest or {}).get("summary") or {}).get("artifact_count") or 0),
            "has_research_plan": bool(((manifest or {}).get("summary") or {}).get("has_research_plan")),
            "has_p3_gate_artifacts": bool(((manifest or {}).get("summary") or {}).get("has_p3_gate_artifacts")),
        },
        "usage": (metadata or {}).get("usage"),
        "duration_seconds": (metadata or {}).get("duration_seconds"),
    }


def _detect_latest_run_dir(output_base_dir: Path) -> Path | None:
    """
    ISDoc:
    - 功能: 当 stdout 无法提供 output_dir 时，按时间兜底定位最新 run_dir
    - 约束: 仅作为兼容兜底；不改变原主链行为
    """
    if not output_base_dir.exists() or not output_base_dir.is_dir():
        return None
    candidates: list[Path] = []
    for p in output_base_dir.iterdir():
        if p.is_dir() and p.name.startswith("research-"):
            candidates.append(p)
    if not candidates:
        return None
    candidates.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return candidates[0]


def build_host_return_from_run_dir(
    run_dir: Path,
    *,
    workspace_dir: Path,
) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 基于 run_dir 构建宿主回传结构（可测试、可复用）
    """
    manifest_path = run_dir / "artifact_manifest.json"
    manifest = _read_json_if_exists(manifest_path)
    metadata = _read_json_if_exists(run_dir / "metadata.json")
    research_trace = _read_json_if_exists(run_dir / "research_trace.json")
    urpe_summary = _build_urpe_summary(metadata, research_trace, manifest)

    # 落盘一份稳定 summary，宿主也可直接读
    try:
        (run_dir / "urpe_summary.json").write_text(
            json.dumps(urpe_summary, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    except Exception:
        pass

    artifacts: list[dict[str, Any]] = []
    if isinstance(manifest, dict):
        raw_items = manifest.get("artifacts") or []
        if isinstance(raw_items, list):
            for item in raw_items:
                if isinstance(item, dict):
                    # 宿主消费：只保留稳定字段，避免泄露/依赖本机绝对路径
                    artifacts.append(
                        {
                            "name": item.get("name"),
                            "relative_path": item.get("relative_path"),
                            "size_bytes": item.get("size_bytes"),
                            "kind": item.get("kind"),
                            "mime": item.get("mime"),
                        }
                    )

    artifact_root_relative = run_dir.name
    if isinstance(manifest, dict) and isinstance(manifest.get("artifact_root_relative"), str):
        artifact_root_relative = manifest["artifact_root_relative"]

    def _rel(path: Path) -> str:
        try:
            return str(path.relative_to(run_dir))
        except Exception:
            return path.name

    trace = {
        "artifact_root_relative": artifact_root_relative,
        "artifact_root": str(run_dir),
        "artifact_manifest_file": _rel(manifest_path) if manifest_path.exists() else None,
        "metadata_file": _rel(run_dir / "metadata.json") if (run_dir / "metadata.json").exists() else None,
        "research_trace_file": _rel(run_dir / "research_trace.json") if (run_dir / "research_trace.json").exists() else None,
        "planning_units_file": _rel(run_dir / "planning_units.json") if (run_dir / "planning_units.json").exists() else None,
        "research_plan_file": _rel(run_dir / "research_plan.md") if (run_dir / "research_plan.md").exists() else None,
        "topic_triage_file": _rel(run_dir / "topic_triage.json") if (run_dir / "topic_triage.json").exists() else None,
        "evidence_strength_file": _rel(run_dir / "evidence_strength.json")
        if (run_dir / "evidence_strength.json").exists()
        else None,
        "targeted_regeneration_file": _rel(run_dir / "targeted_regeneration.json")
        if (run_dir / "targeted_regeneration.json").exists()
        else None,
        "urpe_summary_file": _rel(run_dir / "urpe_summary.json") if (run_dir / "urpe_summary.json").exists() else None,
    }

    return {
        "schema_version": "opnclaw-skill-host-return.v1",
        "workspace_dir": str(workspace_dir),
        "status": urpe_summary.get("status", "unknown"),
        "artifacts": {
            "artifact_root": str(run_dir),
            "artifact_root_relative": artifact_root_relative,
            "artifact_manifest_file": _rel(manifest_path) if manifest_path.exists() else None,
            "artifact_count": int(((manifest or {}).get("summary") or {}).get("artifact_count") or 0),
            "items": artifacts,
        },
        "urpe_summary": urpe_summary,
        "trace": trace,
    }


def _namespace_from_request(request: dict[str, Any], workspace_dir: str) -> argparse.Namespace:
    """
    ISDoc:
    - 功能: 将宿主 request 映射为 research.py 可复用参数
    """
    workspace = Path(workspace_dir)
    artifact_base = workspace / "artifacts" / "deep-research"
    default_output_dir = request.get("output_dir") or str(artifact_base)

    return argparse.Namespace(
        command="start",
        query=request.get("query") or "",
        input_file=request.get("input_file"),
        file=request.get("file"),
        use_file_store=bool(request.get("use_file_store", False)),
        store=request.get("store"),
        report_format=request.get("report_format"),
        follow_up=request.get("follow_up"),
        output=request.get("output"),
        no_thoughts=bool(request.get("no_thoughts", True)),
        timeout=int(request.get("timeout", 1800)),
        output_dir=default_output_dir,
        no_adaptive_poll=bool(request.get("no_adaptive_poll", False)),
        context=request.get("context"),
        context_extensions=request.get("context_extensions"),
        keep_context=bool(request.get("keep_context", False)),
        dry_run=bool(request.get("dry_run", False)),
        format=request.get("format", "md"),
        prompt_template=request.get("prompt_template", "auto"),
        depth=request.get("depth", "standard"),
        no_cache=bool(request.get("no_cache", False)),
        mode=request.get("mode", "general"),
        max_cost=request.get("max_cost"),
        enable_targeted_regeneration=bool(request.get("enable_targeted_regeneration", True)),
        regenerate_failed_only=bool(request.get("regenerate_failed_only", True)),
        max_regeneration_attempts=int(request.get("max_regeneration_attempts", 1)),
        regeneration_status_threshold=request.get("regeneration_status_threshold", "blocked"),
    )


def _extract_last_json(stdout_text: str) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 兼容现有 CLI 行为，从 stdout 提取最后一个 JSON 结果
    """
    lines = [line.strip() for line in stdout_text.splitlines() if line.strip()]
    for line in reversed(lines):
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except Exception:
                continue
    return {}


def run_skill_request(request: dict[str, Any], workspace_dir: str) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: OpenClaw 宿主调用入口（包裹式增强）
    - 说明: 复用 research 主链，不重写核心逻辑；回传统一 status + artifacts + urpe_summary + trace
    """
    ws_dir = Path(workspace_dir)
    args = _namespace_from_request(request, workspace_dir)
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            _research.cmd_start(args)
    except SystemExit as exc:
        if getattr(exc, "code", 1) not in (0, None):
            raise RuntimeError(f"research skill failed, exit={exc.code}") from exc

    result = _extract_last_json(out.getvalue())
    run_dir: Path | None = None
    if isinstance(result, dict) and isinstance(result.get("output_dir"), str):
        run_dir = Path(result["output_dir"])
    if run_dir is None:
        base_dir = Path(str(getattr(args, "output_dir", "") or ""))
        run_dir = _detect_latest_run_dir(base_dir)
    if run_dir is None:
        host_payload = {
            "schema_version": "opnclaw-skill-host-return.v1",
            "workspace_dir": str(ws_dir),
            "status": "unknown",
            "artifacts": {
                "artifact_root": None,
                "artifact_root_relative": None,
                "artifact_manifest_file": None,
                "artifact_count": None,
                "items": [],
            },
            "urpe_summary": {"schema_version": "urpe-host-summary.v1", "status": "unknown"},
            "trace": {},
        }
    else:
        host_payload = build_host_return_from_run_dir(run_dir, workspace_dir=ws_dir)

    return {
        "schema_version": "opnclaw-skill-adapter.v1",
        "workspace_dir": str(ws_dir),
        "status": host_payload.get("status", "unknown"),
        "artifacts": host_payload.get("artifacts"),
        "urpe_summary": host_payload.get("urpe_summary"),
        "trace": host_payload.get("trace"),
        "result": result,
    }

