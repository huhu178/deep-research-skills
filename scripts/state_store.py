"""
Workspace state persistence helpers.

ISDoc:
- 功能: 统一管理 .gemini-research.json 的读写、ID 记录、history 记录
- 约束: 不改变 research.py 现有行为；通过 thin wrapper 方式被 orchestrator 调用
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def get_state_path(filename: str = ".gemini-research.json") -> Path:
    """
    ISDoc:
    - 功能: 返回 workspace state 文件路径
    """
    return Path(filename)


def load_state(filename: str = ".gemini-research.json") -> dict[str, Any]:
    """
    ISDoc:
    - 功能: 读取 workspace state（不存在/损坏则返回默认结构）
    """
    path = get_state_path(filename)
    if not path.exists():
        return {"researchIds": [], "fileSearchStores": {}, "uploadOperations": {}}
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return {"researchIds": [], "fileSearchStores": {}, "uploadOperations": {}}


def save_state(state: dict[str, Any], filename: str = ".gemini-research.json") -> None:
    """
    ISDoc:
    - 功能: 写入 workspace state（json）
    """
    get_state_path(filename).write_text(json.dumps(state, indent=2) + "\n")


def add_research_id(interaction_id: str, filename: str = ".gemini-research.json") -> None:
    """
    ISDoc:
    - 功能: 将 interaction_id 记录到 state
    """
    state = load_state(filename)
    ids = state.setdefault("researchIds", [])
    if interaction_id not in ids:
        ids.append(interaction_id)
        save_state(state, filename)


def record_research_completion(
    interaction_id: str,
    duration: int,
    grounded: bool,
    filename: str = ".gemini-research.json",
) -> None:
    """
    ISDoc:
    - 功能: 记录一次完成的研究（用于自适应轮询估计）
    """
    state = load_state(filename)
    history = state.setdefault("researchHistory", [])
    history.append(
        {
            "id": interaction_id,
            "duration_seconds": duration,
            "grounded": grounded,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    )
    state["researchHistory"] = history[-50:]
    save_state(state, filename)

