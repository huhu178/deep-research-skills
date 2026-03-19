"""
Context store helpers (upload/cleanup).

ISDoc:
- 功能: 负责 --context 目录/文件的安全收集、MIME 判定、hash smart-sync、上传到 file search store、清理 store
- 约束: 作为 research.py 的“可抽离能力模块”，不改变外部行为；由 orchestrator 注入 console/state
"""
from __future__ import annotations

import hashlib
import mimetypes
import sys
import time
from pathlib import Path
from typing import Any, Callable


def resolve_mime(
    filepath: Path,
    *,
    validated_mime: dict[str, str],
    text_fallback_extensions: set[str],
    binary_extensions: set[str],
) -> str | None:
    """
    ISDoc:
    - 功能: 返回文件 MIME；不支持的二进制返回 None
    """
    ext = filepath.suffix.lower()
    name_lower = filepath.name.lower()
    if name_lower in (
        ".gitignore",
        ".gitattributes",
        ".dockerignore",
        ".editorconfig",
        ".prettierrc",
        ".eslintrc",
        ".babelrc",
        ".npmrc",
        ".env",
    ):
        return validated_mime.get(name_lower, "text/plain")
    if ext in validated_mime:
        return validated_mime[ext]
    if ext in text_fallback_extensions:
        return "text/plain"
    if ext in binary_extensions:
        return None
    guessed, _ = mimetypes.guess_type(str(filepath))
    if guessed and guessed.startswith("text/"):
        return "text/plain"
    return None


def file_hash(filepath: Path) -> str:
    """
    ISDoc:
    - 功能: 计算文件 SHA-256，用于 smart-sync
    """
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def is_sensitive_file(filepath: Path) -> bool:
    """
    ISDoc:
    - 功能: 基于文件名/后缀做保守的敏感文件拦截（避免误上传 secrets）
    """
    sensitive_patterns: set[str] = {
        ".env",
        ".env.local",
        ".env.production",
        ".env.development",
        ".env.staging",
        ".env.test",
        ".env.example",
        "credentials.json",
        "service-account.json",
        "serviceaccount.json",
        "secrets.json",
        "secrets.yaml",
        "secrets.yml",
        ".npmrc",
        ".pypirc",
        ".netrc",
        ".pgpass",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
        "id_dsa",
        ".pem",
        ".key",
        ".p12",
        ".pfx",
        ".keystore",
    }
    sensitive_extensions: set[str] = {".pem", ".key", ".p12", ".pfx", ".keystore", ".jks"}
    name_lower = filepath.name.lower()
    if name_lower in sensitive_patterns:
        return True
    if filepath.suffix.lower() in sensitive_extensions:
        return True
    if name_lower.startswith(".env"):
        return True
    return False


def collect_files(
    root: Path,
    *,
    extensions: set[str] | None,
    skip_dirs: set[str],
    resolve_mime_fn: Callable[[Path], str | None],
    console: Any,
) -> list[Path]:
    """
    ISDoc:
    - 功能: 递归收集可上传文件（过滤敏感文件与常见构建目录）
    """
    files: list[Path] = []
    skipped_sensitive: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in skip_dirs for part in p.parts):
            continue
        if extensions and p.suffix.lower() not in extensions:
            continue
        if is_sensitive_file(p):
            skipped_sensitive.append(p.name)
            continue
        if resolve_mime_fn(p) is not None:
            files.append(p)
    if skipped_sensitive:
        console.print(
            f"[yellow]Skipped {len(skipped_sensitive)} sensitive file(s):[/yellow] "
            f"{', '.join(skipped_sensitive[:5])}"
            f"{'...' if len(skipped_sensitive) > 5 else ''}"
        )
    return files


def upload_context_files(
    client: Any,
    context_path: Path,
    extensions: set[str] | None = None,
    *,
    console: Any,
    skip_dirs: set[str],
    resolve_mime_fn: Callable[[Path], str | None],
    file_hash_fn: Callable[[Path], str],
    load_state_fn: Callable[[], dict],
    save_state_fn: Callable[[dict], None],
) -> tuple[str, int, int, list[dict]]:
    """
    ISDoc:
    - 功能: 创建临时 store 并上传 context 文件，返回 (store_name, file_count, total_bytes, file_manifest)
    """
    path_hash = hashlib.sha256(str(context_path.resolve()).encode()).hexdigest()[:12]
    ts = int(time.time())
    display_name = f"context-{path_hash}-{ts}"

    store = client.file_search_stores.create(config={"display_name": display_name})
    store_name: str = store.name
    console.print(f"Created context store: [bold]{display_name}[/bold]")

    if context_path.is_file():
        if resolve_mime_fn(context_path) is None:
            console.print(f"[red]Error:[/red] Unsupported file type: {context_path.suffix}")
            sys.exit(1)
        files = [context_path]
    elif context_path.is_dir():
        files = collect_files(
            context_path,
            extensions=extensions,
            skip_dirs=skip_dirs,
            resolve_mime_fn=resolve_mime_fn,
            console=console,
        )
        if not files:
            console.print("[yellow]No uploadable files found in context path.[/yellow]")
            try:
                client.file_search_stores.delete(name=store_name)
            except Exception:
                pass
            sys.exit(1)
    else:
        console.print(f"[red]Error:[/red] Context path is not a file or directory: {context_path}")
        sys.exit(1)

    console.print(f"Uploading [bold]{len(files)}[/bold] file(s) to context store...")

    state = load_state_fn()
    hash_cache: dict[str, str] = state.get("_hashCache", {}).get(store_name, {})

    uploaded = 0
    skipped = 0
    file_manifest: list[dict] = []

    for filepath in files:
        rel = str(filepath)
        current_hash = file_hash_fn(filepath)
        file_size = filepath.stat().st_size
        file_mime = resolve_mime_fn(filepath) or "application/octet-stream"

        file_manifest.append(
            {
                "path": str(filepath),
                "relative_path": (
                    str(filepath.relative_to(context_path.resolve())) if context_path.is_dir() else filepath.name
                ),
                "size_bytes": file_size,
                "hash": current_hash,
                "mime": file_mime,
            }
        )

        if hash_cache.get(rel) == current_hash:
            skipped += 1
            continue
        try:
            operation = client.file_search_stores.upload_to_file_search_store(
                file=str(filepath),
                file_search_store_name=store_name,
                config={"display_name": filepath.name},
            )
            while not operation.done:
                time.sleep(2)
                operation = client.operations.get(operation)
            uploaded += 1
            hash_cache[rel] = current_hash
        except Exception as exc:
            console.print(f"[yellow]Warning:[/yellow] Failed to upload {filepath.name}: {exc}")

    state = load_state_fn()
    state.setdefault("_hashCache", {})[store_name] = hash_cache
    save_state_fn(state)

    console.print(f"[green]Context uploaded:[/green] {uploaded} new, {skipped} unchanged")

    total_bytes = sum(f.stat().st_size for f in files)

    state = load_state_fn()
    ctx_stores = state.setdefault("contextStores", {})
    ctx_stores[display_name] = store_name
    state.setdefault("fileSearchStores", {})[display_name] = store_name
    save_state_fn(state)

    return store_name, len(files), total_bytes, file_manifest


def cleanup_context_store(
    client: Any,
    store_name: str,
    *,
    console: Any,
    load_state_fn: Callable[[], dict],
    save_state_fn: Callable[[dict], None],
) -> None:
    """
    ISDoc:
    - 功能: 删除临时 context store 并清理本地 state
    """
    try:
        client.file_search_stores.delete(name=store_name)
    except Exception as exc:
        console.print(f"[yellow]Warning:[/yellow] Failed to delete context store: {exc}")
        return

    state = load_state_fn()
    ctx_stores = state.get("contextStores", {})
    to_remove = [k for k, v in ctx_stores.items() if v == store_name]
    for k in to_remove:
        del ctx_stores[k]
    fs_stores = state.get("fileSearchStores", {})
    to_remove = [k for k, v in fs_stores.items() if v == store_name]
    for k in to_remove:
        del fs_stores[k]
    hc = state.get("_hashCache", {})
    if store_name in hc:
        del hc[store_name]
    save_state_fn(state)
    console.print("[green]Context store cleaned up.[/green]")

