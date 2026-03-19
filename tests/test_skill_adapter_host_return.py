from __future__ import annotations

import json
from pathlib import Path


def test_build_host_return_from_run_dir_smoke(tmp_path: Path) -> None:
    """
    ISDoc:
    - 功能: 宿主回传结构契约的最小稳定性测试（不触发真实 API）
    """
    run_dir = tmp_path / "research-abc123"
    run_dir.mkdir(parents=True, exist_ok=True)

    (run_dir / "artifact_manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "opnclaw-artifact-manifest.v1",
                "artifact_root": str(run_dir),
                "artifact_root_relative": run_dir.name,
                "artifacts": [
                    {
                        "name": "research_plan.md",
                        "relative_path": "research_plan.md",
                        "size_bytes": 10,
                        "kind": "plan",
                        "mime": "text/markdown",
                    }
                ],
                "summary": {"artifact_count": 1, "has_research_plan": True, "has_p3_gate_artifacts": False},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    (run_dir / "metadata.json").write_text(
        json.dumps({"usage": {"estimated_cost_usd": 0.01}, "duration_seconds": 3}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (run_dir / "research_trace.json").write_text(
        json.dumps(
            {
                "plan_status": {"status": "pass", "summary": {"pass_path_units": 1}},
                "methodology_lint": {"status": "pass", "checks": [{"status": "pass"}]},
                "p3_gate": {"status": "pass", "summary": {}},
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    from scripts.skill_adapter import build_host_return_from_run_dir

    payload = build_host_return_from_run_dir(run_dir, workspace_dir=tmp_path)

    assert payload["schema_version"] == "opnclaw-skill-host-return.v1"
    assert payload["status"] == "pass"
    assert payload["artifacts"]["artifact_root_relative"] == run_dir.name
    assert payload["artifacts"]["artifact_count"] == 1
    assert payload["trace"]["artifact_manifest_file"] == "artifact_manifest.json"
    assert payload["trace"]["urpe_summary_file"] == "urpe_summary.json"
    assert (run_dir / "urpe_summary.json").exists()
    assert payload["artifacts"]["items"][0]["relative_path"] == "research_plan.md"

