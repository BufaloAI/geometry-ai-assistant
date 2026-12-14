import json
import math
from pathlib import Path

from verify.claims import parse_claim, verify_claim
from verify.parameters import solve_parameter
from verify.steps import validate_steps

PROBLEMS_DIR = Path(__file__).parents[1] / "problems"


def test_every_problem_file_fully_verifies() -> None:
    problem_files = sorted(PROBLEMS_DIR.glob("*.json"))
    assert problem_files, "problems/ must contain at least one JSON problem"

    for path in problem_files:
        problem = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(problem, dict), path.name
        assert {"program", "givens", "goal", "steps", "expected_answer"} <= set(
            problem
        ), path.name
        assert problem.get("review_status") == "needs_human_review", path.name

        validation = validate_steps(problem["program"], problem["steps"], problem["givens"])
        assert validation.valid, (path.name, validation.steps)

        goal_result = verify_claim(problem["program"], problem["goal"], n=20, seed=7)
        assert goal_result.verified, (path.name, goal_result)
        assert parse_claim(problem["steps"][-1]["claim"]) == parse_claim(problem["goal"])

        expected = problem["expected_answer"]
        goal = parse_claim(problem["goal"])
        assert isinstance(expected["value"], (int, float)), path.name
        if goal.predicate in ("length_is", "angle_is"):
            assert math.isclose(
                goal.arguments[-1],
                expected["value"],
                rel_tol=0.0,
                abs_tol=1e-12,
            ), path.name


def test_whiteboard_parameter_solver_finds_isosceles_case() -> None:
    problem = json.loads(
        (
            PROBLEMS_DIR / "whiteboard_40deg_bisector.json"
        ).read_text(encoding="utf-8")
    )
    root = solve_parameter(problem["parameter_solver"])
    assert math.isclose(root, 1.0, rel_tol=0.0, abs_tol=1e-6)


def test_right_triangle_expected_answer_is_sqrt_10() -> None:
    problem = json.loads(
        (PROBLEMS_DIR / "right_triangle_incenter.json").read_text(encoding="utf-8")
    )
    assert math.isclose(
        problem["expected_answer"]["value"],
        math.sqrt(10),
        rel_tol=0.0,
        abs_tol=1e-12,
    )
