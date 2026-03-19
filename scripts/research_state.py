"""
Research state adapters.

ISDoc:
- 功能: 封装 research 的 state backend 访问
- 目标: 让入口脚本只注入 backend，不内联持久化细节
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    from scripts.state_backend import StateBackend
except ImportError:
    from state_backend import StateBackend  # type: ignore[no-redef]


def get_state_path(*, backend: StateBackend) -> Path:
    """
    ISDoc:
    - 功能: 获取 research state 文件路径
    """
    return backend.get_state_path()


def load_state(*, backend: StateBackend) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 读取 research state
    """
    return backend.load_state()


def save_state(
    state: dict[str, Any],
    *,
    backend: StateBackend,
) -> None:
    """
    ISDoc:
    - 功能: 持久化 research state
    """
    return backend.save_state(state)


def add_research_id(
    interaction_id: str,
    *,
    backend: StateBackend,
) -> None:
    """
    ISDoc:
    - 功能: 记录 interaction_id 到 research state
    """
    return backend.add_research_id(interaction_id)


def record_research_completion(
    interaction_id: str,
    duration: int,
    grounded: bool,
    *,
    backend: StateBackend,
) -> None:
    """
    ISDoc:
    - 功能: 记录一次研究完成信息（供自适应轮询统计）
    """
    return backend.record_research_completion(interaction_id, duration, grounded)
