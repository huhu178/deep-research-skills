"""
In-process concurrency guard.

ISDoc:
- 功能: 提供进程内全局/租户并发限制
- 目标: 在服务器集成场景下避免瞬时并发压垮下游 API
"""
from __future__ import annotations

import threading
from collections import defaultdict


class InProcessConcurrencyGuard:
    """
    ISDoc:
    - 功能: 维护进程内活动任务计数并执行并发准入判断
    """

    def __init__(self, max_global: int = 0, max_per_tenant: int = 0) -> None:
        """
        ISDoc:
        - 功能: 初始化并发限制
        - 约定: 0 表示不限制
        """
        self._max_global = max_global
        self._max_per_tenant = max_per_tenant
        self._active_global = 0
        self._active_per_tenant: defaultdict[str, int] = defaultdict(int)
        self._lock = threading.Lock()

    def acquire(self, tenant_id: str) -> bool:
        """
        ISDoc:
        - 功能: 尝试获取并发配额，成功返回 True
        """
        key = tenant_id or "default"
        with self._lock:
            if self._max_global > 0 and self._active_global >= self._max_global:
                return False
            if self._max_per_tenant > 0 and self._active_per_tenant[key] >= self._max_per_tenant:
                return False
            self._active_global += 1
            self._active_per_tenant[key] += 1
            return True

    def release(self, tenant_id: str) -> None:
        """
        ISDoc:
        - 功能: 释放并发配额（防御式处理，避免负数）
        """
        key = tenant_id or "default"
        with self._lock:
            if self._active_global > 0:
                self._active_global -= 1
            if self._active_per_tenant[key] > 0:
                self._active_per_tenant[key] -= 1
            if self._active_per_tenant[key] == 0:
                self._active_per_tenant.pop(key, None)


def create_concurrency_guard(max_global: int = 0, max_per_tenant: int = 0) -> InProcessConcurrencyGuard:
    """
    ISDoc:
    - 功能: 创建并发守卫实例
    """
    return InProcessConcurrencyGuard(max_global=max_global, max_per_tenant=max_per_tenant)
