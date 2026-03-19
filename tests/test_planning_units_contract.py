# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
# ]
# ///
"""
Contract tests for planning_units.json and planning-related metadata.

Goal: verify that when running in `research_planning` mode with --output-dir,
the planner emits a stable JSON shape that downstream tools can rely on.
Uses a fake client; no real API calls are made.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
import traceback

PROJECT_DIR = Path(__file__).resolve().parent.parent
os.environ.setdefault("PROJECT_DIR", str(PROJECT_DIR))
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import scripts.research as research  # type: ignore[import]


class FakeOutput:
    def __init__(self, text: str) -> None:
        self.text = text


class FakeInteraction:
    def __init__(self) -> None:
        self.id = "fake-interaction-456"
        self.status = "completed"
        # Include a simple report with headings and keywords so the planner
        # can extract at least one unit and one section.
        self.outputs = [
            FakeOutput("Thinking..."),
            FakeOutput(
                "# Deep Research Report\n\n"
                "## 研究方向一：测试方向\n\n"
                "本段描述一个证据缺口和风险：这是一个明显的证据缺口，同时存在重要风险，需要优先考虑。\n\n"
                "## 研究方向二：全局方法\n\n"
                "这里描述一个研究路径和资源：可利用现有队列和实验室资源设计前瞻性队列研究。"
            ),
        ]


class FakeInteractionsAPI:
    def __init__(self) -> None:
        self._interaction = FakeInteraction()

    def create(self, *args, **kwargs) -> FakeInteraction:  # noqa: D401
        """Simulate creating a background interaction."""
        return self._interaction

    def get(self, interaction_id: str) -> FakeInteraction:  # noqa: D401
        """Return the same completed interaction regardless of ID."""
        return self._interaction


class FakeClient:
    def __init__(self) -> None:
        self.interactions = FakeInteractionsAPI()


_results: list[tuple[str, bool, str]] = []


def run_test(func):
    """Decorator that runs a test function and records pass/fail."""
    name = func.__name__
    try:
        func()
        _results.append((name, True, ""))
        print(f"  PASS  {name}")
    except Exception as exc:  # pragma: no cover - simple harness
        tb = traceback.format_exc()
        _results.append((name, False, tb))
        print(f"  FAIL  {name}")
        print(f"        {exc}")
    return func


def _run_start_with_fake_client(args_list: list[str]) -> Path:
    """Run `research.py start ...` with a fake client and return research dir."""
    parser = research.build_parser()
    args = parser.parse_args(args_list)

    # Disable cache so we always produce a fresh research-* directory.
    setattr(args, "no_cache", True)

    orig_get_client = research.get_client
    research.get_client = lambda: FakeClient()  # type: ignore[assignment]
    try:
        research.cmd_start(args)
    finally:
        research.get_client = orig_get_client  # type: ignore[assignment]

    output_dir = Path(args.output_dir)
    research_dirs = [
        p for p in output_dir.iterdir() if p.is_dir() and p.name.startswith("research-")
    ]
    assert (
        len(research_dirs) == 1
    ), f"Expected exactly one research-* dir under {output_dir}, found {len(research_dirs)}"
    return research_dirs[0]


@run_test
def test_planning_units_and_metadata_contract():
    """research_planning mode should emit planning_units.json and planning_stats."""
    with tempfile.TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        research_dir = _run_start_with_fake_client(
            [
                "start",
                "Test question for planning units contract",
                "--mode",
                "research_planning",
                "--output-dir",
                str(tmpdir),
            ]
        )

        # planning_units.json must exist and have the basic shape
        planning_path = research_dir / "planning_units.json"
        assert planning_path.is_file(), "planning_units.json not found"
        planning = json.loads(planning_path.read_text(encoding="utf-8"))

        assert planning.get("mode") == "research_planning"
        units = planning.get("units")
        assert isinstance(units, list) and units, "planning units list is empty"

        sample = units[0]
        for key in ("type", "title", "content", "group_id", "group_title", "planning_tags"):
            assert key in sample, f"Missing key {key} in planning unit"

        # metadata.json should contain planning_stats with grouping metrics
        metadata = json.loads((research_dir / "metadata.json").read_text(encoding="utf-8"))
        assert "planning_stats" in metadata
        stats = metadata["planning_stats"]
        assert "group_count" in stats
        assert "ungrouped_unit_count" in stats


if __name__ == "__main__":  # pragma: no cover - manual runner summary
    total = len(_results)
    failed = [r for r in _results if not r[1]]
    print()
    print(f"Total tests: {total}, Failed: {len(failed)}")
    if failed:
        print("Failed tests:")
        for name, ok, tb in failed:
            if not ok:
                print(f"- {name}")
                print(tb)
        sys.exit(1)
    sys.exit(0)


