from errors import (
    DegenerateGeometryError,
    GeometryError,
    ParseError,
    PredicateArgumentError,
)


def test_geometry_error_includes_offending_value() -> None:
    error = GeometryError("unexpected figure ABC")
    assert isinstance(error, ValueError)
    assert "ABC" in str(error)


def test_parse_error_includes_offending_construction() -> None:
    error = ParseError(
        "M = midpoint(B)",
        "M = midpoint(B)",
        "one point name supplied",
        "provide two point names",
    )
    assert isinstance(error, ValueError)
    assert "midpoint(B)" in str(error)


def test_degenerate_error_includes_measured_value_and_tolerance() -> None:
    error = DegenerateGeometryError(
        "collinear", ("A", "B", "C"), "A and B coincide", 0.0, 1e-6
    )
    assert isinstance(error, ValueError)
    assert "0" in str(error)
    assert "A and B coincide" in str(error)


def test_predicate_argument_error_includes_actual_value() -> None:
    error = PredicateArgumentError("parallel", "four points", ("A", "B"))
    assert isinstance(error, ValueError)
    assert "'A'" in str(error)
