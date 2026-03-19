# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
#     "rich>=13.0.0",
# ]
# ///
"""
URPE P0 contract tests.

Goal: verify research_planning mode emits P0 artifacts:
- evidence_map.json
- hypotheses.json
- study_designs.json
- research_trace.json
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
        self.id = "fake-interaction-urpe-p0"
        self.status = "completed"
        self.outputs = [
            FakeOutput("Thinking..."),
            FakeOutput(
                "# Deep Research Report\n\n"
                "## 研究方向一：骨-心血管轴\n\n"
                "指南与系统综述提示骨健康与心血管风险存在相关性，但不同队列结果存在异质性。\n\n"
                "现有证据仍存在争议，机制层面尚不明确，缺乏前瞻性队列外部验证。\n\n"
                "关键问题：是否可通过多模态变量构建可解释预测模型？\n\n"
                "## 研究方向二：机制验证\n\n"
                "我们提出假设：炎症-代谢通路可能介导该关联，需要因果推断与敏感性分析支持。"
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
def test_urpe_p0_artifacts_exist_and_valid():
    with tempfile.TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        research_dir = _run_start_with_fake_client(
            [
                "start",
                "URPE P0 contract test question",
                "--mode",
                "research_planning",
                "--output-dir",
                str(tmpdir),
            ]
        )

        evidence_map_path = research_dir / "evidence_map.json"
        hypotheses_path = research_dir / "hypotheses.json"
        designs_path = research_dir / "study_designs.json"
        trace_path = research_dir / "research_trace.json"

        assert evidence_map_path.is_file()
        assert hypotheses_path.is_file()
        assert designs_path.is_file()
        assert trace_path.is_file()

        evidence_map = json.loads(evidence_map_path.read_text(encoding="utf-8"))
        hypotheses = json.loads(hypotheses_path.read_text(encoding="utf-8"))
        designs = json.loads(designs_path.read_text(encoding="utf-8"))
        trace = json.loads(trace_path.read_text(encoding="utf-8"))

        for key in ("topic", "field", "consensus", "conflicts", "evidence_gaps", "candidate_questions"):
            assert key in evidence_map
        assert len(evidence_map["consensus"]) >= 3
        assert len(evidence_map["conflicts"]) >= 2
        assert len(evidence_map["evidence_gaps"]) >= 2

        assert "hypotheses" in hypotheses
        assert len(hypotheses["hypotheses"]) >= 2
        sample_h = hypotheses["hypotheses"][0]
        for key in ("hypothesis", "exposure", "outcome", "direction", "rationale"):
            assert key in sample_h

        assert "study_designs" in designs
        assert len(designs["study_designs"]) >= 1
        sample_d = designs["study_designs"][0]
        for key in (
            "design_type",
            "population",
            "sample_size_estimate",
            "exposure",
            "outcome",
            "covariates",
            "analysis_method",
        ):
            assert key in sample_d

        assert "quality_control" in trace
        assert "status" in trace
        assert trace["status"] in ("ok", "needs_review", "blocked")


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

