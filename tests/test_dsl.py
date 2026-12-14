import pytest

from dsl.parser import Construction, parse_construction


def test_parse_point_construction() -> None:
    construction = parse_construction("A = point(1, -2.5)")
    assert construction.name == "A"
    assert construction.operation == "point"
    assert construction.arguments == pytest.approx((1.0, -2.5))


def test_parse_midpoint_construction() -> None:
    assert parse_construction("M = midpoint(B, C)") == Construction(
        "M", "midpoint", ("B", "C")
    )


@pytest.mark.parametrize(
    "source",
    [
        "A = point(B, 2)",
        "A = point(float('inf'), 2)",
        "M = midpoint(B, B)",
        "A = __import__('os').system('true')",
        "A = midpoint(B)",
    ],
)
def test_reject_invalid_or_unsafe_constructions(source: str) -> None:
    with pytest.raises(ValueError):
        parse_construction(source)