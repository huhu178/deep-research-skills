# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "google-genai>=1.0.0",
#     "rich>=13.0.0",
# ]
# ///
"""
Minimal contract tests for the `--output-dir` structured output in scripts/research.py.

Goal: verify that the filesystem output contract is stable (files/dirs/JSON shape),
NOT to test Gemini content quality. Uses a fake client; no real API calls are made.

Run with:  uv run tests/test_output_contract.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
import traceback

# Ensure the project root is on sys.path so `scripts.research` is importable.
PROJECT_DIR = Path(__file__).resolve().parent.parent
os.environ.setdefault("PROJECT_DIR", str(PROJECT_DIR))
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import scripts.research as research  # type: ignore[import]


# ---------------------------------------------------------------------------
# Fake client / interaction
# ---------------------------------------------------------------------------


class FakeOutput:
    def __init__(self, text: str) -> None:
        self.text = text


class FakeInteraction:
    def __init__(self) -> None:
        self.id = "fake-interaction-123"
        self.status = "completed"
        # Two outputs: one "thinking step" and one final report
        self.outputs = [
            FakeOutput("Step 1: preliminary reasoning about the question."),
            FakeOutput(
                "# Final Report\n\nThis is the final synthesized report for the fake interaction."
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


# ---------------------------------------------------------------------------
# Test harness
# ---------------------------------------------------------------------------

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
    """
    Helper: run `research.py start ...` with a fake client and return research dir.

    - Parses args via build_parser()
    - Monkeypatches research.get_client -> FakeClient
    - Runs cmd_start(args)
    - Returns the path to the single `research-<id>/` directory inside output_dir
    """
    parser = research.build_parser()
    args = parser.parse_args(args_list)

    # Force no-cache so each test run produces a fresh research-* directory.
    setattr(args, "no_cache", True)

    # Ensure we don't accidentally hit real network/API.
    orig_get_client = research.get_client
    research.get_client = lambda: FakeClient()  # type: ignore[assignment]
    try:
        research.cmd_start(args)
    finally:
        research.get_client = orig_get_client  # type: ignore[assignment]

    # Resolve the research-<id>/ directory under the provided --output-dir
    output_dir = Path(args.output_dir)
    research_dirs = [p for p in output_dir.iterdir() if p.is_dir() and p.name.startswith("research-")]
    assert (
        len(research_dirs) == 1
    ), f"Expected exactly one research-* dir under {output_dir}, found {len(research_dirs)}"
    return research_dirs[0]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@run_test
def test_output_contract_basic():
    """Basic --output-dir contract: core files and process artifacts are present."""
    with tempfile.TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        research_dir = _run_start_with_fake_client(
            [
                "start",
                "Test question for output contract",
                "--output-dir",
                str(tmpdir),
            ]
        )

        # Core input/config files
        assert (research_dir / "input_query.txt").is_file()
        assert (research_dir / "final_query.txt").is_file()
        assert (research_dir / "run_config.json").is_file()

        # Core result files
        assert (research_dir / "report.md").is_file()
        assert (research_dir / "metadata.json").is_file()
        assert (research_dir / "interaction.json").is_file()
        assert (research_dir / "interaction_final.json").is_file()
        assert (research_dir / "sources.json").is_file()
        assert (research_dir / "timeline.json").is_file()

        # Process directories
        polls_dir = research_dir / "polls"
        steps_dir = research_dir / "steps"
        assert polls_dir.is_dir()
        assert steps_dir.is_dir()
        assert any(p.is_file() for p in polls_dir.iterdir()), "Expected at least one poll_XXX.json"
        assert any(p.is_file() for p in steps_dir.iterdir()), "Expected at least one step_XXX.txt"

        # Minimal structure checks: metadata.json
        metadata = json.loads((research_dir / "metadata.json").read_text(encoding="utf-8"))
        assert "id" in metadata and "status" in metadata and "report_file" in metadata

        # Minimal structure checks: sources.json
        sources = json.loads((research_dir / "sources.json").read_text(encoding="utf-8"))
        assert "summary" in sources and "references" in sources
        assert isinstance(sources["references"], list)


@run_test
def test_output_contract_research_planning():
    """`--prompt-template research_planning` should add planning artifacts."""
    with tempfile.TemporaryDirectory() as tmpdir_str:
        tmpdir = Path(tmpdir_str)
        research_dir = _run_start_with_fake_client(
            [
                "start",
                "Test question for research planning",
                "--prompt-template",
                "research_planning",
                "--output-dir",
                str(tmpdir),
            ]
        )

        # Planning-specific artifacts
        assert (research_dir / "report.md").is_file()
        assert (research_dir / "research_plan.md").is_file()
        assert (research_dir / "research_plan_trace.json").is_file()

        # Trace JSON should be valid and contain basic keys (v2 pipeline)
        trace = json.loads((research_dir / "research_plan_trace.json").read_text(encoding="utf-8"))
        assert "source_report" in trace
        assert "note" in trace
        # New pipeline records unit_count instead of per-type counts
        assert "unit_count" in trace


if __name__ == "__main__":  # pragma: no cover - manual runner summary
    # Print summary at the end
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


