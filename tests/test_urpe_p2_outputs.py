# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
#     "rich>=13.0.0",
# ]
# ///
"""
URPE P2 tests:
- research_plan.html should be generated
- research_trace.json should include methodology_lint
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
        self.id = "fake-interaction-urpe-p2"
        self.status = "completed"
        self.outputs = [
            FakeOutput("Thinking..."),
            FakeOutput(
                "# Deep Research Report\n\n"
                "## 研究方向：预测模型与因果推断\n\n"
                "我们提出假设并建议 ML/DL 预测模型与 MR / TTE 进行联合验证。"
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
def test_p2_html_and_methodology_lint():
    with tempfile.TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        research_dir = _run_start_with_fake_client(
            [
                "start",
                "URPE P2 output test",
                "--mode",
                "research_planning",
                "--output-dir",
                str(tmpdir),
            ]
        )

        assert (research_dir / "research_plan.html").is_file()
        html_text = (research_dir / "research_plan.html").read_text(encoding="utf-8")
        assert "<html" in html_text.lower()
        plan_text = (research_dir / "research_plan.md").read_text(encoding="utf-8")
        assert "## 方法学质控摘要" in plan_text
        assert "## 自动修复摘要" in plan_text
        assert "## 方法学质控附录" in plan_text
        assert "| 设计标题 | 设计类型 | 命中规则 | 状态 | 缺失项 | 建议修复 |" in plan_text

        trace = json.loads((research_dir / "research_trace.json").read_text(encoding="utf-8"))
        assert "methodology_lint" in trace
        lint = trace["methodology_lint"]
        assert "status" in lint
        assert lint["status"] in ("pass", "needs_review", "blocked")
        assert "checks" in lint
        assert isinstance(lint["checks"], list)
        assert "plan_status" in trace
        assert trace["plan_status"]["status"] in ("pass", "needs_review", "blocked")
        assert "targeted_regeneration" in trace
        regen_report = trace["targeted_regeneration"]
        assert "policy" in regen_report
        assert "summary" in regen_report
        assert "items" in regen_report
        if regen_report["items"]:
            assert "remaining_missing" in regen_report["items"][0]
        assert (research_dir / "targeted_regeneration.json").is_file()

        planning_units = json.loads((research_dir / "planning_units.json").read_text(encoding="utf-8"))
        path_units = [u for u in (planning_units.get("units") or []) if u.get("type") == "path"]
        assert path_units, "expected path units for methodology lint mapping"
        assert "methodology_lint" in path_units[0]
        assert "regeneration" in path_units[0]
        assert "attempt_count" in path_units[0]["regeneration"]
        assert "retry_allowed" in path_units[0]["regeneration"]
        assert "retry_reason" in path_units[0]["regeneration"]
        assert "attempt_history" in path_units[0]["regeneration"]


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

