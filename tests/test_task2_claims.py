import pytest

from errors import ParseError
from verify.claims import parse_claim, verify_claim


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("length_is(A, B, 5)", ("length_is", ("A", "B", 5.0))),
        ("angle_is(A, B, C, 90)", ("angle_is", ("A", "B", "C", 90.0))),
        ("angle_is(A, B, C, 0.5)", ("angle_is", ("A", "B", "C", 0.5))),
    ],
)
def test_goal_claims_accept_literal_targets(
    source: str, expected: tuple[str, tuple[object, ...]]
) -> None:
    parsed = parse_claim(source)
    assert (parsed.predicate, parsed.arguments) == expected


@pytest.mark.parametrize(
    "source",
    [
        "length_is(A, B, -1)",
        "angle_is(A, B, C, 181)",
        "angle_is(A, B, C, float('nan'))",
        "length_is(A, B, C)",
    ],
)
def test_goal_claims_reject_invalid_targets(source: str) -> None:
    with pytest.raises(ParseError):
        parse_claim(source)


def test_length_goal_claim_verifies() -> None:
    result = verify_claim(
        "A = point(0, 0)\nB = point(3, 4)",
        "length_is(A, B, 5)",
    )
    assert result.verified
    assert result.passed == 20
    assert result.worst_deviation == pytest.approx(0.0)


def test_angle_goal_claim_verifies() -> None:
    result = verify_claim(
        "A = point(1, 0)\nB = point(0, 0)\nC = point(0, 1)",
        "angle_is(A, B, C, 90)",
    )
    assert result.verified
    assert result.passed == 20


def test_near_miss_angle_goal_fails_all_instances() -> None:
    result = verify_claim(
        "A = point(1, 0)\nB = point(0, 0)\nC = point(0, 1)",
        "angle_is(A, B, C, 90.001)",
    )
    assert not result.verified
    assert result.failed == 20
