"""
Context manifest + snapshot writer.

ISDoc:
- 功能: 将 context 文件清单落盘为 context_manifest.json，并可选复制 snapshot（目录模式）
- 约束: 保持 research_flow.py 现有行为与输出契约不变，仅做逻辑抽离
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def save_context_manifest_and_snapshot(
    *,
    research_dir: Path,
    context_path: Path,
    context_store_name: str | None,
    context_file_manifest: list[dict],
    console: Any,
) -> None:
    """
    ISDoc:
    - 功能: 保存 context_manifest.json，并在 context_path 为目录时复制 snapshot
    """
    context_manifest = {
        "context_path": str(context_path),
        "context_store_name": context_store_name,
        "file_count": len(context_file_manifest),
        "total_bytes": sum(int(f.get("size_bytes") or 0) for f in context_file_manifest),
        "files": context_file_manifest,
    }
    (research_dir / "context_manifest.json").write_text(
        json.dumps(context_manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    if context_path.is_dir():
        snapshot_dir = research_dir / "context_snapshot"
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        for file_info in context_file_manifest:
            src_path = Path(str(file_info.get("path") or ""))
            if not src_path.exists():
                continue
            rel_path = file_info.get("relative_path", src_path.name)
            dst_path = snapshot_dir / str(rel_path)
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                import shutil

                shutil.copy2(src_path, dst_path)
            except Exception as e:
                console.print(f"[yellow]Warning:[/yellow] Failed to copy {src_path} to snapshot: {e}")

