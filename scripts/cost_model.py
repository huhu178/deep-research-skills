"""
Pricing / cost estimation model (heuristic).

ISDoc:
- 功能: 提供 context upload 成本估算、research 成本估算、post-run usage 估算
- 约束: 不改变 research.py 现有估算逻辑与输出字段，仅做模块抽离以瘦身 orchestrator
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable


PRICE_ESTIMATES: dict[str, float] = {
    "embedding_per_1m_tokens": 0.15,  # gemini-embedding-001
    "pro_input_per_1m_tokens": 2.00,  # Gemini Pro <=200k context
    "pro_output_per_1m_tokens": 12.00,  # Gemini Pro <=200k context
    "chars_per_token": 4,  # rough estimate for English text
    "research_base_input_tokens": 250_000,
    "research_base_output_tokens": 60_000,
    "research_grounded_multiplier": 1.3,
}


def percentile(sorted_values: list[float], p: float) -> float:
    """
    ISDoc:
    - 功能: 计算 p 分位数（0-100）
    """
    if not sorted_values:
        return 0.0
    k = (len(sorted_values) - 1) * (p / 100.0)
    f = int(k)
    c = f + 1
    if c >= len(sorted_values):
        return sorted_values[-1]
    return sorted_values[f] + (k - f) * (sorted_values[c] - sorted_values[f])


def estimate_context_cost(
    context_path: Path,
    extensions: set[str] | None,
    *,
    resolve_mime_fn: Callable[[Path], str | None],
    collect_files_fn: Callable[[Path, set[str] | None], list[Path]],
    price_estimates: dict[str, float] | None = None,
) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 估算上传 context 文件的成本
    """
    P = price_estimates or PRICE_ESTIMATES
    if context_path.is_file():
        files = [context_path] if resolve_mime_fn(context_path) else []
    elif context_path.is_dir():
        files = collect_files_fn(context_path, extensions)
    else:
        return {"files": 0, "total_bytes": 0, "estimated_tokens": 0, "estimated_cost_usd": 0.0}

    total_bytes = sum(f.stat().st_size for f in files)
    estimated_tokens = int(total_bytes // int(P["chars_per_token"]))
    cost = (estimated_tokens / 1_000_000) * float(P["embedding_per_1m_tokens"])
    return {
        "files": len(files),
        "total_bytes": total_bytes,
        "estimated_tokens": estimated_tokens,
        "estimated_cost_usd": round(cost, 4),
    }


def estimate_research_cost(
    grounded: bool,
    history: list[dict] | None,
    *,
    price_estimates: dict[str, float] | None = None,
) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 估算一次 research 的成本（基于历史或默认值）
    """
    P = price_estimates or PRICE_ESTIMATES
    basis = "default_estimate"
    input_tokens = int(P["research_base_input_tokens"])
    output_tokens = int(P["research_base_output_tokens"])

    if history:
        matching = [
            e
            for e in history
            if e.get("grounded", False) == grounded and isinstance(e.get("duration_seconds"), (int, float))
        ]
        if len(matching) >= 3:
            avg_duration = sum(float(e["duration_seconds"]) for e in matching) / len(matching)
            scale = max(0.5, avg_duration / 120.0)
            input_tokens = int(float(P["research_base_input_tokens"]) * scale)
            output_tokens = int(float(P["research_base_output_tokens"]) * scale)
            basis = "historical_average"

    if grounded:
        input_tokens = int(input_tokens * float(P["research_grounded_multiplier"]))

    input_cost = (input_tokens / 1_000_000) * float(P["pro_input_per_1m_tokens"])
    output_cost = (output_tokens / 1_000_000) * float(P["pro_output_per_1m_tokens"])

    return {
        "estimated_input_tokens": input_tokens,
        "estimated_output_tokens": output_tokens,
        "estimated_cost_usd": round(input_cost + output_cost, 4),
        "basis": basis,
    }


def estimate_usage_from_output(
    report_text: str,
    duration_seconds: int,
    grounded: bool,
    *,
    context_files: int = 0,
    context_bytes: int = 0,
    source_count: int = 0,
    price_estimates: dict[str, float] | None = None,
) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 从实际输出数据构造 usage（估算 tokens/cost）
    """
    P = price_estimates or PRICE_ESTIMATES
    output_bytes = len(report_text.encode("utf-8"))
    estimated_output_tokens = int(output_bytes // int(P["chars_per_token"]))

    # Estimate input tokens from duration (same heuristic as dry-run)
    scale = max(0.5, duration_seconds / 120.0)
    estimated_input_tokens = int(float(P["research_base_input_tokens"]) * scale)
    if grounded:
        estimated_input_tokens = int(estimated_input_tokens * float(P["research_grounded_multiplier"]))

    input_cost = (estimated_input_tokens / 1_000_000) * float(P["pro_input_per_1m_tokens"])
    output_cost = (estimated_output_tokens / 1_000_000) * float(P["pro_output_per_1m_tokens"])
    context_tokens = int(context_bytes // int(P["chars_per_token"]))
    context_cost = (context_tokens / 1_000_000) * float(P["embedding_per_1m_tokens"])
    total_cost = input_cost + output_cost + context_cost

    # 保持 research.py 原 usage 契约键名（tests/test_cost_estimation.py 依赖）
    return {
        "disclaimer": "Estimates based on output size and pricing heuristics. Actual billing may differ.",
        "output_bytes": int(output_bytes),
        "estimated_output_tokens": int(estimated_output_tokens),
        "estimated_input_tokens": int(estimated_input_tokens),
        "estimated_cost_usd": round(total_cost, 4),
        "context_files_uploaded": int(context_files),
        "context_bytes_uploaded": int(context_bytes),
        "source_urls_found": int(source_count),
        # 额外字段（宿主可选消费，不影响旧契约）
        "grounded": bool(grounded),
        "duration_seconds": int(duration_seconds),
        "estimated_context_tokens": int(context_tokens),
    }

