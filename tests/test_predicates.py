import logging
from collections.abc import Callable

import pytest

from errors import DegenerateGeometryError, PredicateArgumentError
from geometry.primitives import Angle, Circle, Line, Point
from verify.predicates import (
    PREDICATES,
    Collinear,
    collinear,
    concyclic,
    eq_angle,
    eq_len,
    parallel,
    perp,
    tangent,
)


def test_collinear_true_and_false() -> None:
    assert collinear((0.0, 0.0), (1.0, 1.0), (2.0, 2.0))
    assert not collinear((0.0, 0.0), (1.0, 0.0), (0.0, 1.0))


def test_parallel_treats_collinear_lines_as_parallel_by_direction() -> None:
    assert parallel((0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0))
    assert parallel((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0))


def test_concyclic_true_and_false_with_more_than_four_points() -> None:
    assert concyclic(
        (1.0, 0.0),
        (0.0, 1.0),
        (-1.0, 0.0),
        (0.0, -1.0),
        (0.6, 0.8),
    )
    assert not concyclic(
        (1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, 0.0)
    )


def test_parallel_true_and_false() -> None:
    assert parallel((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (2.0, 1.0))
    assert not parallel((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (0.0, 2.0))


def test_perp_true_and_false() -> None:
    assert perp((0.0, 0.0), (1.0, 0.0), (0.0, 0.0), (0.0, 1.0))
    assert not perp((0.0, 0.0), (1.0, 0.0), (0.0, 0.0), (1.0, 1.0))


def test_eq_len_true_and_false() -> None:
    assert eq_len((0.0, 0.0), (3.0, 0.0), (0.0, 0.0), (0.0, 3.0))
    assert not eq_len((0.0, 0.0), (3.0, 0.0), (0.0, 0.0), (0.0, 2.0))


def test_eq_angle_true_and_false() -> None:
    assert eq_angle(
        (1.0, 0.0), (0.0, 0.0), (0.0, 1.0),
        (2.0, 0.0), (0.0, 0.0), (0.0, 2.0),
    )
    assert not eq_angle(
        (1.0, 0.0), (0.0, 0.0), (0.0, 1.0),
        (2.0, 0.0), (0.0, 0.0), (2.0, 2.0),
    )


def test_eq_angle_distinguishes_near_equal_small_angles() -> None:
    assert not eq_angle(
        (1.0, 0.0),
        (0.0, 0.0),
        (1.0, 0.001),
        (2.0, 0.0),
        (0.0, 0.0),
        (2.0, 0.002004),
    )


def test_tangent_accepts_circle_and_line_objects() -> None:
    circle = Circle(Point("O", 0.0, 0.0), 1.0)
    tangent_line = Line(Point("A", -2.0, 1.0), Point("B", 2.0, 1.0))
    secant_line = Line(Point("C", -2.0, 0.0), Point("D", 2.0, 0.0))
    assert tangent(circle, tangent_line)
    assert tangent(circle, tangent_line, 1e-6)
    assert not tangent(circle, secant_line)


def test_tangent_keeps_legacy_call_compatibility() -> None:
    assert tangent((0.0, 0.0), 1.0, (-2.0, 1.0), (2.0, 1.0))
    assert not tangent(
        (0.0, 0.0), 1.0, (-2.0, 0.0), (2.0, 0.0), 1e-6
    )


def test_concyclic_keeps_legacy_positional_tolerance() -> None:
    assert concyclic(
        (1.0, 0.0),
        (0.0, 1.0),
        (-1.0, 0.0),
        (0.0, -1.0),
        1e-6,
    )


@pytest.mark.parametrize("scale", [1e-9, 1.0, 1e9])
def test_length_comparison_is_scale_independent(scale: float) -> None:
    assert eq_len(
        (0.0, 0.0),
        (scale, 0.0),
        (0.0, 0.0),
        (0.0, scale * (1 + 5e-7)),
    )
    assert not eq_len(
        (0.0, 0.0),
        (scale, 0.0),
        (0.0, 0.0),
        (0.0, scale * (1 + 3e-6)),
    )


@pytest.mark.parametrize("scale", [1e-9, 1.0, 1e9])
def test_angular_and_incidence_predicates_are_scale_independent(
    scale: float,
) -> None:
    assert collinear(
        (0.0, 0.0), (scale, scale), (2 * scale, 2 * scale)
    )
    assert parallel(
        (0.0, 0.0),
        (scale, 0.0),
        (0.0, scale),
        (2 * scale, scale),
    )
    assert perp(
        (0.0, 0.0),
        (scale, 0.0),
        (0.0, 0.0),
        (0.0, scale),
    )
    assert concyclic(
        (scale, 0.0),
        (0.0, scale),
        (-scale, 0.0),
        (0.0, -scale),
    )
    assert eq_angle(
        (scale, 0.0),
        (0.0, 0.0),
        (0.0, scale),
        (2 * scale, 0.0),
        (0.0, 0.0),
        (0.0, 2 * scale),
    )
    circle = Circle(Point("O", 0.0, 0.0), scale)
    line = Line(Point("A", -2 * scale, scale), Point("B", 2 * scale, scale))
    assert tangent(circle, line)


def test_near_tolerance_comparison_emits_warning(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="verify.predicates"):
        assert not eq_len(
            (0.0, 0.0), (1.0, 0.0), (0.0, 0.0), (0.0, 1.000005)
        )
    assert "near tolerance" in caplog.text


def test_predicate_registry_and_explanation() -> None:
    predicate = PREDICATES["collinear"]
    assert isinstance(predicate, Collinear)
    assert predicate.describe((0.0, 0.0), (1.0, 1.0), (2.0, 2.0)).endswith(
        "Result: True."
    )


def test_primitive_vector_helpers_and_angle_vertex_order() -> None:
    origin = Point("O", 0.0, 0.0)
    east = Point("A", 3.0, 0.0)
    north = Point("B", 0.0, 4.0)
    assert origin.distance_to(east) == pytest.approx(3.0)
    assert east.cross(north) == 12.0
    assert east.dot(north) == pytest.approx(0.0)
    assert origin.vector_to(north) == pytest.approx((0.0, 4.0))
    assert Line(origin, east).distance_to(north) == pytest.approx(4.0)
    assert Angle(east, origin, north).measure() == pytest.approx(1.57079632679)


@pytest.mark.parametrize(
    ("predicate", "arguments", "message"),
    [
        (
            collinear,
            ((0.0, 0.0), (0.0, 0.0), (1.0, 1.0)),
            "points (0.0, 0.0) and (0.0, 0.0) coincide",
        ),
        (
            concyclic,
            ((0.0, 0.0), (1.0, 0.0), (2.0, 0.0)),
            "are collinear",
        ),
        (
            concyclic,
            ((1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (1.0, 0.0)),
            "points (1.0, 0.0) and (1.0, 0.0) coincide",
        ),
        (
            parallel,
            ((0.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0)),
            "define a zero-length line",
        ),
        (
            perp,
            ((0.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0)),
            "define a zero-length line",
        ),
        (
            eq_len,
            ((0.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0)),
            "define a zero-length segment",
        ),
        (
            eq_angle,
            ((0.0, 0.0), (0.0, 0.0), (1.0, 0.0), (1.0, 0.0), (0.0, 0.0), (0.0, 1.0)),
            "zero-length ray",
        ),
        (
            tangent,
            (
                Circle(Point("O", 0.0, 0.0), 1.0),
                Line(Point("A", 1.0, 1.0), Point("B", 1.0, 1.0)),
            ),
            "has zero length",
        ),
    ],
)
def test_degenerate_predicates_report_specific_reason(
    predicate: Callable[..., bool], arguments: tuple[object, ...], message: str
) -> None:
    with pytest.raises(DegenerateGeometryError) as captured:
        predicate(*arguments)
    assert message in str(captured.value)


def test_tangent_rejects_zero_radius_circle() -> None:
    circle = Circle(Point("O", 0.0, 0.0), 1e-9)
    line = Line(Point("A", -2.0, 1e-9), Point("B", 2.0, 1e-9))
    with pytest.raises(DegenerateGeometryError, match="near-zero radius"):
        tangent(circle, line)


def test_tangent_rejects_invalid_argument_types() -> None:
    with pytest.raises(PredicateArgumentError, match="Circle, Line"):
        tangent((0.0, 0.0), (1.0, 0.0))  # type: ignore[arg-type]
