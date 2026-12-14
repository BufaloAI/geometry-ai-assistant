import pytest

from errors import DegenerateGeometryError, PredicateArgumentError
from verify.predicates import (
    PREDICATES,
    AngleIs,
    LengthIs,
    angle_is,
    length_is,
)


def test_length_is_true_and_false() -> None:
    assert length_is((0.0, 0.0), (3.0, 4.0), 5.0)
    assert not length_is((0.0, 0.0), (3.0, 4.0), 5.01)


def test_angle_is_true_and_false() -> None:
    assert angle_is((1.0, 0.0), (0.0, 0.0), (0.0, 1.0), 90.0)
    assert not angle_is((1.0, 0.0), (0.0, 0.0), (0.0, 1.0), 89.0)


@pytest.mark.parametrize("scale", [1e-8, 1.0, 1e8])
def test_length_is_tolerance_is_scale_relative(scale: float) -> None:
    assert length_is((0.0, 0.0), (scale, 0.0), scale * (1 + 5e-7))
    assert not length_is((0.0, 0.0), (scale, 0.0), scale * (1 + 2e-6))


def test_angle_is_uses_degrees_with_radian_tolerance() -> None:
    assert angle_is((1, 0), (0, 0), (0, 1), 90.00001)
    assert not angle_is((1, 0), (0, 0), (0, 1), 90.001)


def test_goal_predicates_are_registered_and_explainable() -> None:
    assert isinstance(PREDICATES["length_is"], LengthIs)
    assert isinstance(PREDICATES["angle_is"], AngleIs)
    assert "Result: True" in PREDICATES["length_is"].describe(
        (0.0, 0.0), (3.0, 4.0), 5.0
    )
    assert "90" in PREDICATES["angle_is"].describe(
        (1.0, 0.0), (0.0, 0.0), (0.0, 1.0), 90.0
    )


@pytest.mark.parametrize(
    ("predicate", "arguments", "reason"),
    [
        (
            length_is,
            ((0.0, 0.0), (0.0, 0.0), 0.0),
            "coincide",
        ),
        (
            angle_is,
            ((0.0, 0.0), (0.0, 0.0), (1.0, 0.0), 0.0),
            "zero-length ray",
        ),
    ],
)
def test_goal_predicates_reject_degenerate_geometry(
    predicate: object, arguments: tuple[object, ...], reason: str
) -> None:
    with pytest.raises(DegenerateGeometryError) as error:
        predicate(*arguments)  # type: ignore[operator]
    assert reason in str(error.value)


@pytest.mark.parametrize(
    ("predicate", "arguments"),
    [
        (length_is, ((0.0, 0.0), (1.0, 0.0), float("inf"))),
        (length_is, ((0.0, 0.0), (1.0, 0.0), -1.0)),
        (angle_is, ((1.0, 0.0), (0.0, 0.0), (0.0, 1.0), 181.0)),
        (angle_is, ((1.0, 0.0), (0.0, 0.0), (0.0, 1.0), float("nan"))),
    ],
)
def test_goal_predicates_validate_target_arguments(
    predicate: object, arguments: tuple[object, ...]
) -> None:
    with pytest.raises(PredicateArgumentError):
        predicate(*arguments)  # type: ignore[operator]
