from collections.abc import Callable

import pytest

from verify.predicates import collinear, concyclic, eq_angle, eq_len, parallel, perp, tangent

def test_collinear_true_and_false() -> None:
    assert collinear((0.0, 0.0), (1.0, 1.0), (2.0, 2.0))
    assert not collinear((0.0, 0.0), (1.0, 0.0), (0.0, 1.0))


def test_concyclic_true_and_false() -> None:
    assert concyclic((1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0))
    assert not concyclic((1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, 0.0))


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


def test_tangent_true_and_false() -> None:
    assert tangent((0.0, 0.0), 1.0, (-2.0, 1.0), (2.0, 1.0))
    assert not tangent((0.0, 0.0), 1.0, (-2.0, 0.0), (2.0, 0.0))


@pytest.mark.parametrize(
    "predicate, arguments",
    [
        (collinear, ((0.0, 0.0), (0.0, 0.0), (1.0, 1.0))),
        (collinear, ((0.0, 0.0), (1.0, 1.0), (1.0, 1.0))),
        (concyclic, ((0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (0.0, 1.0))),
        (concyclic, ((1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (1.0, 0.0))),
        (parallel, ((0.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0))),
        (perp, ((0.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0))),
        (eq_len, ((0.0, 0.0), (0.0, 0.0), (0.0, 1.0), (1.0, 1.0))),
        (
            eq_angle,
            ((0.0, 0.0), (0.0, 0.0), (1.0, 0.0), (1.0, 0.0), (0.0, 0.0), (0.0, 1.0)),
        ),
        (tangent, ((0.0, 0.0), 0.0, (-1.0, 1.0), (1.0, 1.0))),
    ],
)
def test_predicates_reject_degenerate_geometry(
    predicate: Callable[..., bool], arguments: tuple[object, ...]
) -> None:
    with pytest.raises(ValueError):
        predicate(*arguments)