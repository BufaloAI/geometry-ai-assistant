import json
import math
from pathlib import Path

from dsl.evaluate import evaluate_program
from geometry.primitives import Point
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


def _shape_signature(objects: dict[str, object]) -> tuple[float, ...]:
    points = sorted(
        (
            obj
            for obj in objects.values()
            if isinstance(obj, Point) and obj.name in {"A", "B", "C", "D"}
        ),
        key=lambda point: point.name,
    )
    distances = [
        first.distance_to(second)
        for index, first in enumerate(points)
        for second in points[index + 1 :]
    ]
    scale = max(distances, default=1.0)
    if scale <= 0.0:
        return tuple(0.0 for _ in distances)
    return tuple(sorted(round(distance / scale, 8) for distance in distances))


def test_problem_shapes_vary_or_get_unique_seed_transform() -> None:
    for path in sorted(PROBLEMS_DIR.glob("*.json")):
        problem = json.loads(path.read_text(encoding="utf-8"))
        signatures = {
            _shape_signature(evaluate_program(problem["program"], seed=seed))
            for seed in range(5)
        }
        if problem.get("shape") == "unique":
            assert len(signatures) == 1, (path.name, signatures)
        else:
            assert len(signatures) >= 2, (path.name, signatures)
