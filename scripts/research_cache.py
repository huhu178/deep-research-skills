"""
Research cache helpers.

ISDoc:
- 功能: 提供 researchCache 的 check/save/prune 统一实现
- 目标: 让入口脚本只负责注入 load/save state 依赖
"""
from __future__ import annotations

import hashlib
import time
from typing import Any, Callable

_DEFAULT_CACHE_TTL_SECONDS = 7 * 86400


def get_cache_key(
    query: str,
    grounded: bool,
    depth: str,
    *,
    store_names: list[str] | None = None,
    context_path: str | None = None,
) -> str:
    """
    ISDoc:
    - 功能: 生成研究查询的稳定缓存键（内容寻址）
    - 规则: 包含 grounded/depth/store/context，避免不同数据源发生碰撞
    """
    parts = [query, f"grounded={grounded}", f"depth={depth}"]
    if store_names:
        parts.append(f"stores={','.join(sorted(store_names))}")
    if context_path:
        parts.append(f"context={context_path}")
    content = "|".join(parts)
    return hashlib.sha256(content.encode()).hexdigest()[:16]


def prune_research_cache(
    cache: dict[str, dict[str, Any]],
    *,
    ttl_seconds: int = _DEFAULT_CACHE_TTL_SECONDS,
    now_ts: float | None = None,
) -> dict[str, dict[str, Any]]:
    """
    ISDoc:
    - 功能: 过滤并返回未过期的缓存条目
    - 规则: 条目 timestamp 超过 ttl_seconds 视为过期
    """
    now = now_ts if now_ts is not None else time.time()
    cutoff = now - ttl_seconds
    return {k: v for k, v in cache.items() if v.get("timestamp", 0) > cutoff}


def check_research_cache(
    cache_key: str,
    *,
    load_state_fn: Callable[[], dict[str, Any]],
    save_state_fn: Callable[[dict[str, Any]], None],
    ttl_seconds: int = _DEFAULT_CACHE_TTL_SECONDS,
) -> dict[str, Any] | None:
    """
    ISDoc:
    - 功能: 检查缓存命中；若命中条目过期则删除并持久化
    """
    state = load_state_fn()
    cache_raw = state.get("researchCache", {})
    if not isinstance(cache_raw, dict):
        return None
    entry = cache_raw.get(cache_key)
    if entry is None:
        return None
    if not isinstance(entry, dict):
        return None

    pruned_cache = prune_research_cache(cache_raw, ttl_seconds=ttl_seconds)
    if len(pruned_cache) != len(cache_raw):
        state["researchCache"] = pruned_cache
        save_state_fn(state)
    return pruned_cache.get(cache_key)


def save_research_cache(
    cache_key: str,
    interaction_id: str,
    grounded: bool,
    depth: str,
    *,
    load_state_fn: Callable[[], dict[str, Any]],
    save_state_fn: Callable[[dict[str, Any]], None],
    ttl_seconds: int = _DEFAULT_CACHE_TTL_SECONDS,
) -> None:
    """
    ISDoc:
    - 功能: 写入缓存并执行过期清理，然后持久化 state
    """
    state = load_state_fn()
    cache_raw = state.setdefault("researchCache", {})
    cache: dict[str, dict[str, Any]]
    if isinstance(cache_raw, dict):
        cache = cache_raw
    else:
        cache = {}

    cache[cache_key] = {
        "interaction_id": interaction_id,
        "grounded": grounded,
        "depth": depth,
        "timestamp": time.time(),
    }

    state["researchCache"] = prune_research_cache(cache, ttl_seconds=ttl_seconds)
    save_state_fn(state)
