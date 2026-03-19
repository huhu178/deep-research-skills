"""
Research state adapters.

ISDoc:
- 功能: 封装 research 专用 state 文件名与 state_store 调用
- 目标: 让入口脚本只注入状态函数，不内联状态持久化细节
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

_STATE_FILENAME = ".gemini-research.json"


def get_state_path(*, get_state_path_fn: Callable[[str], Path]) -> Path:
    """
    ISDoc:
    - 功能: 获取 research state 文件路径
    """
    return get_state_path_fn(_STATE_FILENAME)


def load_state(*, load_state_fn: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 读取 research state
    """
    return load_state_fn(_STATE_FILENAME)


def save_state(
    state: dict[str, Any],
    *,
    save_state_fn: Callable[[dict[str, Any], str], None],
) -> None:
    """
    ISDoc:
    - 功能: 持久化 research state
    """
    return save_state_fn(state, _STATE_FILENAME)


def add_research_id(
    interaction_id: str,
    *,
    add_research_id_fn: Callable[[str, str], None],
) -> None:
    """
    ISDoc:
    - 功能: 记录 interaction_id 到 research state
    """
    return add_research_id_fn(interaction_id, _STATE_FILENAME)


def record_research_completion(
    interaction_id: str,
    duration: int,
    grounded: bool,
    *,
    record_research_completion_fn: Callable[[str, int, bool, str], None],
) -> None:
    """
    ISDoc:
    - 功能: 记录一次研究完成信息（供自适应轮询统计）
    """
    return record_research_completion_fn(interaction_id, duration, grounded, _STATE_FILENAME)
