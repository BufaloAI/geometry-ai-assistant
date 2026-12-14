import pytest

from dsl.evaluate import evaluate_program
from dsl.parser import parse_program
from errors import DegenerateGeometryError, ParseError
from geometry.primitives import Point


def test_rotate_and_ray_point() -> None:
    objects = evaluate_program(
        "O = point(0, 0)\n"
        "A = point(2, 0)\n"
        "R = rotate(A, O, 90)\n"
        "B = point(1, 0)\n"
        "Q = ray_point(O, B, 90, 2)"
    )
    rotated, ray = objects["R"], objects["Q"]
    assert isinstance(rotated, Point)
    assert isinstance(ray, Point)
    assert (rotated.x, rotated.y) == pytest.approx((0, 2))
    assert (ray.x, ray.y) == pytest.approx((0, 2))


def test_divide_internal_ratio_ap_to_pb() -> None:
    objects = evaluate_program(
        "A = point(0, 0)\n"
        "B = point(4, 0)\n"
        "P = divide(A, B, 1, 2)"
    )
    point = objects["P"]
    assert isinstance(point, Point)
    assert (point.x, point.y) == pytest.approx((4 / 3, 0))


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        ("incenter", (1, 1)),
        ("orthocenter", (0, 0)),
        ("centroid", (4 / 3, 1)),
    ],
)
def test_triangle_centers(operation: str, expected: tuple[float, float]) -> None:
    objects = evaluate_program(
        "A = point(0, 0)\n"
        "B = point(4, 0)\n"
        "C = point(0, 3)\n"
        f"X = {operation}(A, B, C)"
    )
    center = objects["X"]
    assert isinstance(center, Point)
    assert (center.x, center.y) == pytest.approx(expected)


@pytest.mark.parametrize(
    "program",
    [
        "A = point(0, 0)\nB = point(0, 0)\nR = rotate(A, B, 30)",
        "A = point(0, 0)\nB = point(0, 0)\nR = ray_point(A, B, 30, 2)",
        "A = point(0, 0)\nB = point(0, 0)\nP = divide(A, B, 1, 2)",
        "A = point(0, 0)\nB = point(1, 1)\nC = point(2, 2)\nI = incenter(A, B, C)",
        "A = point(0, 0)\nB = point(1, 1)\nC = point(2, 2)\nH = orthocenter(A, B, C)",
        "A = point(0, 0)\nB = point(1, 1)\nC = point(2, 2)\nG = centroid(A, B, C)",
    ],
)
def test_new_constructions_reject_degenerate_input(program: str) -> None:
    with pytest.raises(DegenerateGeometryError):
        evaluate_program(program)


@pytest.mark.parametrize(
    "program",
    [
        "A = point(0, 0)\nB = point(1, 0)\nP = divide(A, B, 0, 1)",
        "A = point(0, 0)\nB = point(1, 0)\nP = divide(A, B, 1, -1)",
        "A = point(0, 0)\nB = point(1, 0)\nP = ray_point(A, B, 0, 0)",
    ],
)
def test_new_construction_literals_must_be_valid(program: str) -> None:
    with pytest.raises(ParseError):
        parse_program(program)
