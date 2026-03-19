# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
#     "rich>=13.0.0",
# ]
# ///
"""
URPE P1 tests: planning_units and research_plan generation should be
driven by structured URPE artifacts and include extended sections.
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
        self.id = "fake-interaction-urpe-p1"
        self.status = "completed"
        self.outputs = [
            FakeOutput("Thinking..."),
            FakeOutput(
                "# Deep Research Report\n\n"
                "## 研究方向一：因果机制\n\n"
                "指南与共识提示存在稳定关联，但不同研究结果存在争议与异质性。\n\n"
                "证据缺口：缺乏外部验证与机制层因果证据。\n\n"
                "关键问题：是否存在可推广的预测模型与可解释机制？\n\n"
                "我们提出假设：该关联可能由炎症-代谢通路介导。\n"
            ),
        ]


class FakeInteractionsAPI:
    def __init__(self) -> None:
        self._interaction = FakeInteraction()

    def create(self, *args, **kwargs) -> FakeInteraction:
        return self._interaction

    def get(self, interaction_id: str) -> FakeInteraction:
        return self._interaction


class FakeClient:
    def __init__(self) -> None:
        self.interactions = FakeInteractionsAPI()


_results: list[tuple[str, bool, str]] = []


def run_test(func):
    name = func.__name__
    try:
        func()
        _results.append((name, True, ""))
        print(f"  PASS  {name}")
    except Exception as exc:
        tb = traceback.format_exc()
        _results.append((name, False, tb))
        print(f"  FAIL  {name}")
        print(f"        {exc}")
    return func


def _run_start_with_fake_client(args_list: list[str]) -> Path:
    parser = research.build_parser()
    args = parser.parse_args(args_list)
    setattr(args, "no_cache", True)

    orig_get_client = research.get_client
    research.get_client = lambda: FakeClient()  # type: ignore[assignment]
    try:
        research.cmd_start(args)
    finally:
        research.get_client = orig_get_client  # type: ignore[assignment]

    output_dir = Path(args.output_dir)
    research_dirs = [p for p in output_dir.iterdir() if p.is_dir() and p.name.startswith("research-")]
    assert len(research_dirs) == 1
    return research_dirs[0]


@run_test
def test_urpe_p1_planning_units_and_plan_markdown():
    with tempfile.TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        research_dir = _run_start_with_fake_client(
            [
                "start",
                "URPE P1 planning generation test",
                "--mode",
                "research_planning",
                "--output-dir",
                str(tmpdir),
            ]
        )

        planning_units = json.loads((research_dir / "planning_units.json").read_text(encoding="utf-8"))
        units = planning_units.get("units") or []
        assert units, "planning_units should not be empty"
        assert any(u.get("source_refs") for u in units), "URPE-driven units should carry source_refs"
        assert any(u.get("group_id") for u in units), "URPE P1 should generate grouped units"

        plan_text = (research_dir / "research_plan.md").read_text(encoding="utf-8")
        assert "## 8. 分方向研究规划" in plan_text
        assert "## 9. 数据需求" in plan_text
        assert "## 10. 可行性" in plan_text
        assert "## 11. 风险与预期成果" in plan_text


if __name__ == "__main__":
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

