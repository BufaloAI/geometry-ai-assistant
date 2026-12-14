import pytest

from errors import ParameterSolveError, ParseError
from verify.parameters import (
    find_parameter_roots,
    parse_parameter_problem,
    solve_parameter,
)


UNIQUE_LENGTH_ROOT = (
    "param t in [-2, -0.5]\n"
    "A = point(t, 0)\n"
    "B = point(0, 0)\n"
    "given:\n"
    "length_is(A, B, 1)"
)


def test_parameter_program_and_unique_root() -> None:
    problem = parse_parameter_problem(UNIQUE_LENGTH_ROOT)
    assert problem.name == "t"
    assert (problem.lower, problem.upper) == (-2.0, -0.5)
    assert len(problem.givens) == 1
    assert solve_parameter(UNIQUE_LENGTH_ROOT) == pytest.approx(-1.0, abs=1e-6)


def test_parameter_expression_uses_restricted_arithmetic() -> None:
    source = (
        "param t in [-2, -0.5]\n"
        "A = point(2 * t + 1, 0)\n"
        "B = point(1, 0)\n"
        "given:\n"
        "length_is(A, B, 1)"
    )
    assert solve_parameter(source) == pytest.approx(-0.5, abs=1e-6)


def test_multiple_roots_are_returned_and_solver_reports_ambiguity() -> None:
    source = (
        "param t in [-2, 2]\n"
        "A = point(t, 0)\n"
        "B = point(0, 0)\n"
        "given:\n"
        "length_is(A, B, 1)"
    )
    roots = find_parameter_roots(source)
    assert roots == pytest.approx((-1.0, 1.0), abs=1e-6)
    with pytest.raises(ParameterSolveError, match="Several parameter roots"):
        solve_parameter(source)


def test_no_root_has_clear_error() -> None:
    source = (
        "param t in [2, 3]\n"
        "A = point(t, 0)\n"
        "B = point(0, 0)\n"
        "given:\n"
        "length_is(A, B, 1)"
    )
    with pytest.raises(ParameterSolveError, match="No parameter value"):
        solve_parameter(source)


def test_given_constraints_must_share_a_root() -> None:
    source = (
        "param t in [-2, 2]\n"
        "A = point(t, 0)\n"
        "B = point(0, 0)\n"
        "C = point(1, 0)\n"
        "given:\n"
        "length_is(A, B, 1)\n"
        "length_is(A, C, 1)"
    )
    with pytest.raises(ParameterSolveError, match="No parameter value"):
        solve_parameter(source)


@pytest.mark.parametrize(
    "source",
    [
        "A = point(0, 0)\ngiven:\nlength_is(A, A, 0)",
        "param t in [1, 1]\nA = point(t, 0)\ngiven:\nlength_is(A, A, 0)",
        "param t in [0, inf]\nA = point(t, 0)\ngiven:\nlength_is(A, A, 0)",
        "param t in [0, 1]\nA = point(t, 0)",
        "param t in [0, 1]\nA = point(t, 0)\ngiven:",
        "param t in [0, 1]\nA = point(t, 0)\nB = point(0, 0)\ngiven:\nlength_is(A, B, t)",
    ],
)
def test_parameter_program_rejects_malformed_declarations(source: str) -> None:
    with pytest.raises(ParseError):
        parse_parameter_problem(source)


def test_parameter_cannot_be_used_in_non_point_construction_arguments() -> None:
    source = (
        "param t in [1, 2]\n"
        "A = point(0, 0)\n"
        "B = point(1, 0)\n"
        "C = divide(A, B, t, 1)\n"
        "given:\n"
        "length_is(A, B, 1)"
    )
    with pytest.raises(ParseError, match="may only appear in point"):
        solve_parameter(source)


def test_parameter_root_can_be_found_by_signed_angle_residual() -> None:
    source = (
        "param t in [0.5, 1.5]\n"
        "A = point(t, 1)\n"
        "B = point(0, 0)\n"
        "C = point(1, 0)\n"
        "given:\n"
        "angle_is(A, B, C, 45)"
    )
    assert solve_parameter(source) == pytest.approx(1.0, abs=1e-5)
