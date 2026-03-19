"""
Store name resolver helpers.

ISDoc:
- 功能: 解析 store alias 到真实 resource name
- 目标: 让入口脚本只负责注入 state 依赖
"""
from __future__ import annotations

from typing import Any, Callable


def resolve_store_name(
    name_or_alias: str,
    *,
    load_state_fn: Callable[[], dict[str, Any]],
) -> str:
    """
    ISDoc:
    - 功能: 将用户传入的 store 名称/别名解析为 fileSearchStores resource name
    - 规则: 若已是 resource name（fileSearchStores/ 前缀）则直接透传
    """
    if name_or_alias.startswith("fileSearchStores/"):
        return name_or_alias
    state = load_state_fn()
    stores = state.get("fileSearchStores", {})
    if isinstance(stores, dict) and name_or_alias in stores:
        resolved = stores[name_or_alias]
        if isinstance(resolved, str):
            return resolved
    return name_or_alias
