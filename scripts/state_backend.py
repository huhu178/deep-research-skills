"""
State backend abstractions.

ISDoc:
- 功能: 提供 state 持久化后端接口及默认 file 后端实现
- 目标: 让上层流程可无缝切换后端，便于服务器部署扩展
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

try:
    from scripts.state_store import (
        add_research_id as _add_research_id_impl,
        get_state_path as _get_state_path_impl,
        load_state as _load_state_impl,
        record_research_completion as _record_research_completion_impl,
        save_state as _save_state_impl,
    )
except ImportError:
    from state_store import (  # type: ignore[no-redef]
        add_research_id as _add_research_id_impl,
        get_state_path as _get_state_path_impl,
        load_state as _load_state_impl,
        record_research_completion as _record_research_completion_impl,
        save_state as _save_state_impl,
    )


class StateBackend(Protocol):
    """
    ISDoc:
    - 功能: 定义 state 后端最小能力集合
    """

    def get_state_path(self) -> Path:
        ...

    def load_state(self) -> dict[str, Any]:
        ...

    def save_state(self, state: dict[str, Any]) -> None:
        ...

    def add_research_id(self, interaction_id: str) -> None:
        ...

    def record_research_completion(self, interaction_id: str, duration: int, grounded: bool) -> None:
        ...


class FileStateBackend:
    """
    ISDoc:
    - 功能: 基于本地 json 文件的 state 后端实现
    """

    def __init__(self, filename: str = ".gemini-research.json") -> None:
        """
        ISDoc:
        - 功能: 初始化 file backend
        """
        self.filename = filename

    def get_state_path(self) -> Path:
        """
        ISDoc:
        - 功能: 获取 state 文件路径
        """
        return _get_state_path_impl(self.filename)

    def load_state(self) -> dict[str, Any]:
        """
        ISDoc:
        - 功能: 读取 state
        """
        return _load_state_impl(self.filename)

    def save_state(self, state: dict[str, Any]) -> None:
        """
        ISDoc:
        - 功能: 写入 state
        """
        _save_state_impl(state, self.filename)

    def add_research_id(self, interaction_id: str) -> None:
        """
        ISDoc:
        - 功能: 记录 interaction_id
        """
        _add_research_id_impl(interaction_id, self.filename)

    def record_research_completion(self, interaction_id: str, duration: int, grounded: bool) -> None:
        """
        ISDoc:
        - 功能: 记录完成历史
        """
        _record_research_completion_impl(interaction_id, duration, grounded, self.filename)


def create_state_backend(backend_name: str, *, state_filename: str) -> StateBackend:
    """
    ISDoc:
    - 功能: 按名称创建 state backend
    - 规则: 当前支持 file；未知后端抛出 ValueError
    """
    if backend_name == "file":
        return FileStateBackend(filename=state_filename)
    raise ValueError(f"Unsupported state backend: {backend_name}")
