import pytest

from dsl.evaluate import evaluate_program
from dsl.parser import (
    Construction,
    ConstructionParser,
    parse_construction,
    parse_program,
)
from errors import DegenerateGeometryError, ParseError
from geometry.primitives import Circle, Point


def test_parse_point_construction() -> None:
    construction = parse_construction("A = point(1, -2.5)")
    assert construction.name == "A"
    assert construction.operation == "point"
    assert construction.arguments == pytest.approx((1.0, -2.5))


def test_parse_midpoint_construction() -> None:
    assert parse_construction("M = midpoint(B, C)") == Construction(
        "M", "midpoint", ("B", "C")
    )


def test_parse_multiple_lines_and_new_operations() -> None:
    constructions = parse_program(
        "A = point(0, 0)\n"
        "B = point(2, 0)\n"
        "P = free_point()\n"
        "H = foot(P, A, B)\n"
        "circle = circumcircle(A, B, P)"
    )
    assert [item.operation for item in constructions] == [
        "point",
        "point",
        "free_point",
        "foot",
        "circumcircle",
    ]


def test_evaluate_midpoint_and_foot() -> None:
    objects = evaluate_program(
        "A = point(0, 0)\n"
        "B = point(2, 0)\n"
        "P = point(1, 3)\n"
        "M = midpoint(A, B)\n"
        "H = foot(P, A, B)"
    )
    midpoint, foot = objects["M"], objects["H"]
    assert isinstance(midpoint, Point)
    assert isinstance(foot, Point)
    assert (midpoint.x, midpoint.y) == pytest.approx((1.0, 0.0))
    assert (foot.x, foot.y) == pytest.approx((1.0, 0.0))


def test_free_point_placement_is_seeded() -> None:
    source = "A = free_point()\nB = free_point()"
    first = evaluate_program(source, seed=7)
    repeated = evaluate_program(source, seed=7)
    changed = evaluate_program(source, seed=8)
    assert isinstance(first["A"], Point)
    assert isinstance(repeated["A"], Point)
    assert isinstance(changed["A"], Point)
    assert (first["A"].x, first["A"].y) == pytest.approx(
        (repeated["A"].x, repeated["A"].y)
    )
    assert (first["A"].x, first["A"].y) != pytest.approx(
        (changed["A"].x, changed["A"].y)
    )


def test_free_point_overrides_preserve_other_seeded_points() -> None:
    source = "A = free()\nB = free()\nM = midpoint(A, B)"
    original = evaluate_program(source, seed=7)
    moved = evaluate_program(
        source,
        seed=7,
        free_point_overrides={"A": (3.0, -2.0)},
    )
    assert (moved["A"].x, moved["A"].y) == pytest.approx((3.0, -2.0))
    assert (moved["B"].x, moved["B"].y) == pytest.approx(
        (original["B"].x, original["B"].y)
    )
    assert (moved["M"].x, moved["M"].y) == pytest.approx(
        ((moved["A"].x + moved["B"].x) / 2, (moved["A"].y + moved["B"].y) / 2)
    )


def test_circle_point_override_stays_on_the_named_circle() -> None:
    source = (
        "A = point(0, 0)\n"
        "B = point(2, 0)\n"
        "C = point(0, 2)\n"
        "O = circumcircle(A, B, C)\n"
        "P = circle_point(O)"
    )
    objects = evaluate_program(
        source,
        seed=7,
        circle_point_overrides={"P": (3.0, 1.0)},
    )
    circle = objects["O"]
    point = objects["P"]
    assert isinstance(circle, Circle)
    assert isinstance(point, Point)
    assert point.distance_to(circle.center) == pytest.approx(circle.radius)


def test_circle_point_overrides_reject_non_circle_points() -> None:
    with pytest.raises(ValueError, match="circle_point constructions"):
        evaluate_program(
            "A = free()",
            circle_point_overrides={"A": (1.0, 2.0)},
        )


@pytest.mark.parametrize(
    ("source", "overrides", "error"),
    [
        ("A = point(0, 0)", {"A": (1.0, 2.0)}, "only allowed for free points"),
        ("A = free()", {"B": (1.0, 2.0)}, "only allowed for free points"),
        ("A = free()", {"A": (float("inf"), 0.0)}, "finite coordinates"),
        ("A = free()", {"A": (10**10000, 0)}, "finite coordinates"),
        ("A = free()", {"A": (True, 0.0)}, "finite coordinates"),
    ],
)
def test_free_point_overrides_reject_invalid_targets_and_coordinates(
    source: str,
    overrides: dict[str, tuple[float, float]],
    error: str,
) -> None:
    with pytest.raises(ValueError, match=error):
        evaluate_program(source, free_point_overrides=overrides)


def test_free_construction_uses_fixed_default_figure_range() -> None:
    objects = evaluate_program(
        "A = free()\nB = free()", seed=13
    )
    for point in objects.values():
        assert isinstance(point, Point)
        assert -1.0 <= point.x <= 1.0
        assert -1.0 <= point.y <= 1.0


def test_evaluate_circumcircle() -> None:
    result = evaluate_program(
        "A = point(1, 0)\n"
        "B = point(0, 1)\n"
        "C = point(-1, 0)\n"
        "circle = circumcircle(A, B, C)"
    )["circle"]
    assert isinstance(result, Circle)
    assert result.center.x == pytest.approx(0.0)
    assert result.center.y == pytest.approx(0.0)
    assert result.radius == pytest.approx(1.0)


@pytest.mark.parametrize(
    "source",
    [
        "A = point(B, 2)",
        "A = point(float('inf'), 2)",
        "M = midpoint(B, B)",
        "A = __import__('os').system('true')",
        "A = midpoint(B)",
        "A = free_point(1)",
        "A = foot(P, AB)",
        "A = circumcircle(B, B, C)",
        "A = point(1, 2)\nA = point(3, 4)",
    ],
)
def test_reject_invalid_or_unsafe_constructions(source: str) -> None:
    with pytest.raises(ParseError):
        parse_program(source)


def test_parse_error_carries_source_construction_reason_and_hint() -> None:
    source = "M = midpoint(B)"
    with pytest.raises(ParseError) as captured:
        parse_construction(source)
    error = captured.value
    assert error.source == source
    assert error.construction == source
    assert "got 1" in str(error)
    assert "two distinct point names" in error.hint


def test_parse_construction_rejects_program_with_multiple_lines() -> None:
    source = "A = point(0, 0)\nB = point(1, 0)"
    with pytest.raises(ParseError, match="got 2"):
        parse_construction(source)


def test_evaluator_reports_unknown_point_with_original_cause() -> None:
    with pytest.raises(ParseError, match="not been constructed") as captured:
        evaluate_program("M = midpoint(A, B)")
    assert isinstance(captured.value.__cause__, KeyError)


def test_evaluator_rejects_collinear_circumcircle_points() -> None:
    source = "A = point(0, 0)\nB = point(1, 1)\nC = point(2, 2)\nc = circumcircle(A, B, C)"
    with pytest.raises(DegenerateGeometryError, match="collinear"):
        evaluate_program(source)


def test_evaluator_rejects_coincident_circumcircle_points() -> None:
    source = (
        "A = point(0, 0)\n"
        "B = point(1, 0)\n"
        "C = point(1, 0)\n"
        "c = circumcircle(A, B, C)"
    )
    with pytest.raises(DegenerateGeometryError, match="B and C coincide"):
        evaluate_program(source)


def test_evaluator_rejects_zero_length_foot_line() -> None:
    source = (
        "A = point(0, 0)\n"
        "B = point(0, 0)\n"
        "P = point(1, 1)\n"
        "H = foot(P, A, B)"
    )
    with pytest.raises(DegenerateGeometryError, match="A and B coincide"):
        evaluate_program(source)


def test_parser_class_method_matches_wrapper() -> None:
    parser = ConstructionParser()
    assert parser.parse_construction("A = point(1, 2)") == parse_construction(
        "A = point(1, 2)"
    )
