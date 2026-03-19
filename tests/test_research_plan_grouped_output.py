# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
# ]
# ///
"""
Contract tests for grouped research_plan.md output.

Goal: ensure that when planning_units are present, research_plan.md contains
the grouped planning sections (global + per-direction).
"""
from __future__ import annotations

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
        self.id = "fake-interaction-789"
        self.status = "completed"
        # Report includes headings and multiple planning signals to exercise grouping.
        self.outputs = [
            FakeOutput("Thinking..."),
            FakeOutput(
                "# Deep Research Report\n\n"
                "## 研究方向一：心血管风险\n\n"
                "这是一个证据缺口，需要优先解决，同时存在重要风险和样本量限制。\n\n"
                "## 研究方向二：长期随访队列\n\n"
                "这里提出一个研究路径，利用现有队列和实验室资源，属于高优先级方向。\n"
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

    # Disable cache so each run creates a new research-* directory.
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
def test_research_plan_contains_grouped_sections():
    """research_plan.md should contain grouped planning sections."""
    with tempfile.TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        research_dir = _run_start_with_fake_client(
            [
                "start",
                "Test question for grouped research plan",
                "--mode",
                "research_planning",
                "--output-dir",
                str(tmpdir),
            ]
        )

        plan_path = research_dir / "research_plan.md"
        assert plan_path.is_file(), "research_plan.md not found"
        text = plan_path.read_text(encoding="utf-8")

        # Should contain the grouped section root
        assert "## 8. 分方向研究规划" in text

        # At least one direction subsection with the expected headings
        assert "### 8.1" in text
        assert "8.1.1 证据缺口" in text
        assert "8.1.2 可检验假设" in text
        assert "8.1.3 候选研究路径" in text
        assert "8.1.4 需人工复核项" in text
        assert "8.1.5 规划标签摘要" in text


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


