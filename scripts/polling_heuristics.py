"""
Polling heuristics (adaptive interval + progress estimate).

ISDoc:
- 功能: 抽离轮询间隔与进度估算启发式，减少 orchestrator 体积
- 约束: 保持 research.py 原逻辑与边界不变（<3 history -> fallback；interval clamp；progress 文案）
"""
from __future__ import annotations

from typing import Callable


def get_adaptive_poll_interval(
    elapsed: float,
    history: list[dict],
    grounded: bool,
    *,
    percentile_fn: Callable[[list[float], float], float],
    fallback_poll_interval_fn: Callable[[float], float],
) -> float:
    """
    ISDoc:
    - 功能: 基于历史完成时长分布估计轮询间隔
    """
    durations = sorted(
        entry["duration_seconds"]
        for entry in history
        if entry.get("grounded", False) == grounded
        and isinstance(entry.get("duration_seconds"), (int, float))
    )

    if len(durations) < 3:
        return fallback_poll_interval_fn(elapsed)

    min_d = float(durations[0])
    p25 = float(percentile_fn([float(x) for x in durations], 25))
    p75 = float(percentile_fn([float(x) for x in durations], 75))
    max_d = float(durations[-1])

    if elapsed < min_d:
        interval = 30.0
    elif elapsed < p25:
        interval = 15.0
    elif elapsed <= p75:
        interval = 5.0
    elif elapsed <= max_d:
        interval = 15.0
    elif elapsed <= max_d * 1.5:
        interval = 30.0
    else:
        interval = 60.0

    return max(2.0, min(120.0, interval))


def estimate_progress(elapsed: float, history: list[dict], grounded: bool, *, percentile_fn: Callable[[list[float], float], float]) -> str:
    """
    ISDoc:
    - 功能: 基于历史完成时长估计进度文本
    """
    durations = sorted(
        entry["duration_seconds"]
        for entry in history
        if entry.get("grounded", False) == grounded
        and isinstance(entry.get("duration_seconds"), (int, float))
    )
    if len(durations) < 3:
        return f"{int(elapsed)}s elapsed"

    d = [float(x) for x in durations]
    p25 = float(percentile_fn(d, 25))
    p50 = float(percentile_fn(d, 50))
    p75 = float(percentile_fn(d, 75))

    if elapsed < max(1.0, p25):
        pct = int((elapsed / max(1.0, p25)) * 25)
        return f"~{pct}% (early stage, {int(elapsed)}s)"
    if elapsed <= p75:
        span = max(1.0, p75 - p25)
        pct = 25 + int(((elapsed - p25) / span) * 50)
        pct = min(pct, 90)
        return f"~{pct}% ({int(elapsed)}s, median {int(p50)}s)"
    return f"~90%+ (finishing up, {int(elapsed)}s)"

