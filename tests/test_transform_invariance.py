import json
import math
import random
from pathlib import Path

import pytest

from dsl.evaluate import evaluate_program
from geometry.primitives import Circle, Line, Point
from verify.claims import Claim, _resolve_claim_arguments, parse_claim
from verify.predicates import PREDICATES, DEFAULT_TOLERANCE


PROBLEMS_DIR = Path(__file__).parents[1] / "problems"


def _transform_point(
    point: Point,
    *,
    scale: float,
    angle: float,
    tx: float,
    ty: float,
    reflect: bool,
) -> Point:
    x, y = point.x * scale, point.y * scale
    if reflect:
        x, y = y, x
    cosine, sine = math.cos(angle), math.sin(angle)
    return Point(point.name, cosine * x - sine * y + tx, sine * x + cosine * y + ty)


def _transform_object(
    obj: object,
    *,
    scale: float,
    angle: float,
    tx: float,
    ty: float,
    reflect: bool,
) -> object:
    if isinstance(obj, Point):
        return _transform_point(
            obj,
            scale=scale,
            angle=angle,
            tx=tx,
            ty=ty,
            reflect=reflect,
        )
    if isinstance(obj, Circle):
        center = _transform_point(
            obj.center,
            scale=scale,
            angle=angle,
            tx=tx,
            ty=ty,
            reflect=reflect,
        )
        return Circle(center, obj.radius * scale)
    if isinstance(obj, Line):
        return Line(
            _transform_point(
                obj.start,
                scale=scale,
                angle=angle,
                tx=tx,
                ty=ty,
                reflect=reflect,
            ),
            _transform_point(
                obj.end,
                scale=scale,
                angle=angle,
                tx=tx,
                ty=ty,
                reflect=reflect,
            ),
        )
    raise TypeError(f"unsupported object type for transform: {type(obj).__name__}")


def _predicate_samples() -> dict[str, tuple[object, ...]]:
    return {
        "collinear": (
            (0.0, 0.0),
            (1.0, 1.0),
            (2.0, 2.0),
        ),
        "concyclic": (
            (1.0, 0.0),
            (0.0, 1.0),
            (-1.0, 0.0),
            (0.0, -1.0),
        ),
        "parallel": (
            (0.0, 0.0),
            (1.0, 0.0),
            (0.0, 2.0),
            (1.0, 2.0),
        ),
        "perp": (
            (0.0, 0.0),
            (1.0, 0.0),
            (0.0, 0.0),
            (0.0, 1.0),
        ),
        "eq_len": (
            (0.0, 0.0),
            (1.0, 0.0),
            (0.0, 1.0),
            (0.0, 2.0),
        ),
        "eq_angle": (
            (1.0, 0.0),
            (0.0, 0.0),
            (0.0, 1.0),
            (2.0, 0.0),
            (0.0, 0.0),
            (0.0, 2.0),
        ),
        "tangent": (
            Circle(Point("O", 0.0, 0.0), 1.0),
            Line(Point("A", -2.0, 1.0), Point("B", 2.0, 1.0)),
        ),
        "length_is": (
            (0.0, 0.0),
            (3.0, 4.0),
            5.0,
        ),
        "angle_is": (
            (1.0, 0.0),
            (0.0, 0.0),
            (0.0, 1.0),
            90.0,
        ),
    }


@pytest.mark.parametrize("transform", ["translation", "rotation", "scaling", "reflection"])
def test_every_predicate_is_invariant_under_rigid_and_scale_transforms(
    transform: str,
) -> None:
    rng = random.Random(2026)
    angle = rng.uniform(-math.pi, math.pi)
    tx, ty = rng.uniform(-10.0, 10.0), rng.uniform(-10.0, 10.0)
    scale = rng.uniform(0.25, 4.0)
    reflect = transform == "reflection"

    if transform == "translation":
        angle, scale = 0.0, 1.0
    elif transform == "rotation":
        scale, tx, ty = 1.0, 0.0, 0.0
    elif transform == "scaling":
        angle, tx, ty, reflect = 0.0, 0.0, 0.0, False
    elif transform == "reflection":
        angle, scale, tx, ty = 0.0, 1.0, 0.0, 0.0

    for name, sample in _predicate_samples().items():
        transformed = tuple(
            _transform_object(
                (
                    argument
                    if not isinstance(argument, tuple)
                    else Point(f"P{index}", *argument)
                ),
                scale=scale,
                angle=angle,
                tx=tx,
                ty=ty,
                reflect=reflect,
            )
            if not isinstance(argument, (int, float))
            else argument * scale
            if transform == "scaling"
            and name in ("length_is",)
            and isinstance(argument, float)
            else argument
            for index, argument in enumerate(sample)
        )
        # Tuple coordinates represent points; convert transformed Point objects to tuples
        # for predicates that accept coordinate tuples.
        transformed_args = tuple(
            (argument.x, argument.y)
            if isinstance(argument, Point)
            else argument
            for argument in transformed
        )
        assert PREDICATES[name].check(*transformed_args, tolerance=DEFAULT_TOLERANCE), (
            name,
            transform,
        )


@pytest.mark.parametrize("transform", ["translation", "rotation", "scaling", "reflection"])
def test_every_problem_is_invariant_under_rigid_and_scale_transforms(
    transform: str,
) -> None:
    rng = random.Random(1905)
    angle = rng.uniform(-math.pi, math.pi)
    tx, ty = rng.uniform(-10.0, 10.0), rng.uniform(-10.0, 10.0)
    scale = rng.uniform(0.25, 4.0)
    reflect = transform == "reflection"

    if transform == "translation":
        angle, scale = 0.0, 1.0
    elif transform == "rotation":
        scale, tx, ty = 1.0, 0.0, 0.0
    elif transform == "scaling":
        angle, tx, ty, reflect = 0.0, 0.0, 0.0, False
    elif transform == "reflection":
        angle, scale, tx, ty = 0.0, 1.0, 0.0, 0.0

    for path in sorted(PROBLEMS_DIR.glob("*.json")):
        problem = json.loads(path.read_text(encoding="utf-8"))
        objects = evaluate_program(problem["program"], seed=7)
        transformed_objects = {
            name: _transform_object(
                obj,
                scale=scale,
                angle=angle,
                tx=tx,
                ty=ty,
                reflect=reflect,
            )
            for name, obj in objects.items()
        }

        claims = list(problem["givens"])
        claims.append(problem["goal"])
        claims.extend(step["claim"] for step in problem["steps"])
        for claim_source in claims:
            claim = parse_claim(claim_source)
            arguments = claim.arguments
            if transform == "scaling" and claim.predicate in ("length_is",):
                arguments = tuple(
                    argument * scale if isinstance(argument, float) else argument
                    for argument in arguments
                )
            scaled_claim = Claim(claim.predicate, arguments)
            resolved = _resolve_claim_arguments(
                scaled_claim,
                transformed_objects,
                claim_source,
            )
            result = PREDICATES[scaled_claim.predicate].evaluate(
                *resolved,
                tolerance=DEFAULT_TOLERANCE,
            )
            assert result.verdict, (path.name, claim_source, transform, result.explanation)
