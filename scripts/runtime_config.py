"""
Runtime configuration helpers.

ISDoc:
- 功能: 统一加载运行时配置（环境变量）
- 目标: 为服务器部署提供集中配置入口，避免参数散落
"""
from __future__ import annotations

import os
from dataclasses import dataclass

_DEFAULT_CACHE_TTL_SECONDS = 7 * 86400
_DEFAULT_API_KEY_ENV_VARS = (
    "GEMINI_DEEP_RESEARCH_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
)


@dataclass(frozen=True)
class RuntimeConfig:
    """
    ISDoc:
    - 功能: 承载 research 脚本运行时配置
    """
    state_backend: str
    state_filename: str
    cache_ttl_seconds: int
    api_key_env_vars: tuple[str, ...]
    structured_logs_enabled: bool
    poll_error_max_retries: int
    poll_retry_base_seconds: float
    poll_retry_max_seconds: float
    max_concurrent_global: int
    max_concurrent_per_tenant: int
    tenant_id: str
    create_error_max_retries: int
    create_retry_base_seconds: float
    create_retry_max_seconds: float


def _parse_positive_int(raw: str | None, default_value: int) -> int:
    """
    ISDoc:
    - 功能: 解析正整数配置；非法值回退默认值
    """
    if not raw:
        return default_value
    try:
        value = int(raw)
    except ValueError:
        return default_value
    return value if value > 0 else default_value


def _parse_non_negative_int(raw: str | None, default_value: int) -> int:
    """
    ISDoc:
    - 功能: 解析非负整数配置；非法值回退默认值
    """
    if not raw:
        return default_value
    try:
        value = int(raw)
    except ValueError:
        return default_value
    return value if value >= 0 else default_value


def _parse_positive_float(raw: str | None, default_value: float) -> float:
    """
    ISDoc:
    - 功能: 解析正浮点配置；非法值回退默认值
    """
    if not raw:
        return default_value
    try:
        value = float(raw)
    except ValueError:
        return default_value
    return value if value > 0 else default_value


def _parse_bool(raw: str | None, default_value: bool) -> bool:
    """
    ISDoc:
    - 功能: 解析布尔配置（1/true/yes/on）
    """
    if raw is None:
        return default_value
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    return default_value


def _parse_csv_env_list(raw: str | None, default_values: tuple[str, ...]) -> tuple[str, ...]:
    """
    ISDoc:
    - 功能: 解析逗号分隔环境变量列表；为空时回退默认值
    """
    if not raw:
        return default_values
    items = tuple(part.strip() for part in raw.split(",") if part.strip())
    return items if items else default_values


def load_runtime_config() -> RuntimeConfig:
    """
    ISDoc:
    - 功能: 从环境变量加载 runtime 配置
    """
    state_backend = os.environ.get("GEMINI_DEEP_RESEARCH_STATE_BACKEND", "file").strip().lower()
    state_filename = os.environ.get("GEMINI_DEEP_RESEARCH_STATE_FILE", ".gemini-research.json").strip()
    if not state_filename:
        state_filename = ".gemini-research.json"
    cache_ttl_seconds = _parse_positive_int(
        os.environ.get("GEMINI_DEEP_RESEARCH_CACHE_TTL_SECONDS"),
        _DEFAULT_CACHE_TTL_SECONDS,
    )
    api_key_env_vars = _parse_csv_env_list(
        os.environ.get("GEMINI_DEEP_RESEARCH_API_KEY_VARS"),
        _DEFAULT_API_KEY_ENV_VARS,
    )
    structured_logs_enabled = _parse_bool(
        os.environ.get("GEMINI_DEEP_RESEARCH_STRUCTURED_LOGS"),
        False,
    )
    poll_error_max_retries = _parse_non_negative_int(
        os.environ.get("GEMINI_DEEP_RESEARCH_POLL_ERROR_MAX_RETRIES"),
        0,
    )
    poll_retry_base_seconds = _parse_positive_float(
        os.environ.get("GEMINI_DEEP_RESEARCH_POLL_RETRY_BASE_SECONDS"),
        1.0,
    )
    poll_retry_max_seconds = _parse_positive_float(
        os.environ.get("GEMINI_DEEP_RESEARCH_POLL_RETRY_MAX_SECONDS"),
        30.0,
    )
    max_concurrent_global = _parse_non_negative_int(
        os.environ.get("GEMINI_DEEP_RESEARCH_MAX_CONCURRENT_GLOBAL"),
        0,
    )
    max_concurrent_per_tenant = _parse_non_negative_int(
        os.environ.get("GEMINI_DEEP_RESEARCH_MAX_CONCURRENT_PER_TENANT"),
        0,
    )
    tenant_id = os.environ.get("GEMINI_DEEP_RESEARCH_TENANT_ID", "default").strip() or "default"
    create_error_max_retries = _parse_non_negative_int(
        os.environ.get("GEMINI_DEEP_RESEARCH_CREATE_ERROR_MAX_RETRIES"),
        0,
    )
    create_retry_base_seconds = _parse_positive_float(
        os.environ.get("GEMINI_DEEP_RESEARCH_CREATE_RETRY_BASE_SECONDS"),
        1.0,
    )
    create_retry_max_seconds = _parse_positive_float(
        os.environ.get("GEMINI_DEEP_RESEARCH_CREATE_RETRY_MAX_SECONDS"),
        30.0,
    )
    return RuntimeConfig(
        state_backend=state_backend,
        state_filename=state_filename,
        cache_ttl_seconds=cache_ttl_seconds,
        api_key_env_vars=api_key_env_vars,
        structured_logs_enabled=structured_logs_enabled,
        poll_error_max_retries=poll_error_max_retries,
        poll_retry_base_seconds=poll_retry_base_seconds,
        poll_retry_max_seconds=poll_retry_max_seconds,
        max_concurrent_global=max_concurrent_global,
        max_concurrent_per_tenant=max_concurrent_per_tenant,
        tenant_id=tenant_id,
        create_error_max_retries=create_error_max_retries,
        create_retry_base_seconds=create_retry_base_seconds,
        create_retry_max_seconds=create_retry_max_seconds,
    )
