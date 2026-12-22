import json
from pathlib import Path

from scripts.problem_spec import ProblemSpec
from scripts.score_parser import score_problem, score_specs

FIXTURES = Path(__file__).parent / "fixtures" / "bad_predictions.json"
PROBLEMS_DIR = Path(__file__).parents[1] / "problems"


def _gold() -> ProblemSpec:
    return ProblemSpec(
        objects=("A", "B", "C"),
        program=(
            "A = point(0, 0)\n"
            "B = point(1, 0)\n"
            "C = point(0, 1)"
        ),
        givens=("perp(A, B, A, C)",),
        goal="angle_is(A, B, C, 45)",
    )


def test_bad_prediction_fixtures_cover_five_failure_modes() -> None:
    fixtures = json.loads(FIXTURES.read_text(encoding="utf-8"))
    assert [fixture["fixture"] for fixture in fixtures] == [
        "missing_required_field",
        "invalid_predicted_claim",
        "unknown_construction",
        "unverified_gold_goal",
        "unverified_gold_given",
    ]


def test_score_problem_reports_spec_parse_failure() -> None:
    result = score_problem(
        _gold(),
        {
            "objects": ["A"],
            "givens": [],
            "goal": "angle_is(A,A,A,90)",
        },
    )
    assert not result.parses
    assert not result.passed
    assert "missing required field" in result.failures[0]


def test_score_problem_reports_figure_build_failure() -> None:
    result = score_problem(
        _gold(),
        {
            "objects": ["A"],
            "program": "A = unsupported_operation()",
            "givens": [],
            "goal": "angle_is(A,A,A,90)",
        },
    )
    assert result.parses
    assert not result.builds_figure
    assert "program build failed" in result.failures[0]


def test_score_problem_verifies_goal_without_string_matching() -> None:
    result = score_problem(
        _gold(),
        {
            "objects": ["A", "B", "C", "D"],
            "program": (
                "A = point(0, 0)\n"
                "B = point(1, 0)\n"
                "C = point(0, 1)\n"
                "D = point(2, 0)"
            ),
            "givens": [],
            "goal": "collinear(A,B,D)",
        },
        n=20,
        seed=7,
    )
    assert result.parses
    assert result.builds_figure
    assert result.goal_verified
    assert result.givens_verified
    assert result.passed


def test_score_problem_reports_unverified_goal_and_given() -> None:
    gold = ProblemSpec(
        objects=("A", "B", "C"),
        program=(
            "A = point(0, 0)\n"
            "B = point(1, 0)\n"
            "C = point(0, 1)"
        ),
        givens=("perp(A, B, B, C)",),
        goal="angle_is(A, B, C, 90)",
    )
    result = score_problem(
        gold,
        {
            "objects": ["A", "B", "C"],
            "program": (
                "A = point(0, 0)\n"
                "B = point(1, 0)\n"
                "C = point(0, 1)"
            ),
            "givens": [],
            "goal": "collinear(A,B,C)",
        },
    )
    assert result.builds_figure
    assert not result.goal_verified
    assert not result.givens_verified
    assert len(result.failures) == 2


def test_score_specs_missing_prediction_is_reported() -> None:
    report = score_specs(
        {"missing": _gold()},
        {},
    )
    assert report.total == 1
    assert report.failed == 1
    assert report.results[0].failures == ("predicted spec missing",)
