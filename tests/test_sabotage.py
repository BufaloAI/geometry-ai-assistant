from pathlib import Path

from scripts.sabotage import (
    _is_structural_tautology,
    _mutations,
    run_sabotage,
)
from verify.claims import parse_claim

PROBLEMS_DIR = Path(__file__).parents[1] / "problems"


def test_mutations_include_point_vertex_and_predicate_changes() -> None:
    mutations = _mutations(
        parse_claim("angle_is(A, B, C, 90)"),
        ("A", "B", "C", "D"),
    )
    assert mutations["swap_points"]
    assert "angle_is(A, D, C, 90.0)" in mutations["change_vertex"]
    assert any(
        mutation.startswith("angle_is(")
        for mutation in mutations["numeric_mutants"]
    )


def test_sabotage_reports_false_accept_rates() -> None:
    report = run_sabotage(PROBLEMS_DIR, n=20, seed=7)
    assert report.attempts > 0
    assert 0 <= report.false_accepts <= report.attempts
    assert 0.0 <= report.false_accept_rate <= 1.0
    assert set(report.categories) == {
        "swap_points",
        "change_vertex",
        "swap_predicate",
        "numeric_mutants",
    }
    assert report.raw_attempts >= report.attempts


def test_structural_tautologies_include_identical_and_reversed_angles() -> None:
    identical = parse_claim("eq_len(A, B, A, B)")
    assert _is_structural_tautology(
        identical,
        parse_claim("eq_len(A, B, A, B)"),
    )
    original = parse_claim("angle_is(A, B, C, 90)")
    assert _is_structural_tautology(
        original,
        parse_claim("angle_is(C, B, A, 90)"),
    )


def test_exact_eq_angle_tautologies_are_structural() -> None:
    for source in (
        "eq_angle(B,A,C,B,A,C)",
        "eq_angle(B,C,A,B,C,A)",
        "eq_angle(D,A,B,B,A,D)",
    ):
        claim = parse_claim(source)
        assert _is_structural_tautology(claim, claim)

    assert _is_structural_tautology(
        parse_claim("eq_angle(B,A,C,B,A,C)"),
        parse_claim("eq_angle(C,A,B,C,A,B)"),
    )
    assert _is_structural_tautology(
        parse_claim("eq_angle(D,A,B,B,A,D)"),
        parse_claim("eq_angle(B,A,D,D,A,B)"),
    )
    assert _is_structural_tautology(
        parse_claim("eq_angle(A,B,C,D,E,F)"),
        parse_claim("eq_angle(B,A,C,B,A,C)"),
    )
    assert _is_structural_tautology(
        parse_claim("eq_angle(A,B,C,D,E,F)"),
        parse_claim("eq_angle(B,C,A,B,C,A)"),
    )
    assert _is_structural_tautology(
        parse_claim("eq_angle(A,B,C,D,E,F)"),
        parse_claim("eq_angle(D,A,B,B,A,D)"),
    )


def test_exact_eq_len_tautologies_are_structural() -> None:
    assert _is_structural_tautology(
        parse_claim("eq_len(A,B,A,B)"),
        parse_claim("eq_len(B,A,B,A)"),
    )


def test_predicate_swap_is_not_a_tautology() -> None:
    assert not _is_structural_tautology(
        parse_claim("eq_len(A,B,C,D)"),
        parse_claim("parallel(A,B,C,D)"),
    )
    mutations = _mutations(
        parse_claim("eq_len(A,B,C,D)"),
        ("A", "B", "C", "D"),
    )
    assert "parallel(A, B, C, D)" in mutations["swap_predicate"]


def test_program_canonicalization_drops_structural_angle_mutants() -> None:
    midpoint_program = (
        "A = free()\nB = free()\nC = free()\nD = free()\n"
        "M = midpoint(A, B)\nN = midpoint(C, D)"
    )
    arbitrary_goal = parse_claim("eq_angle(A, M, C, B, N, D)")
    for mutant in (
        "eq_angle(A, M, B, C, N, D)",
        "eq_angle(A, B, M, C, D, N)",
    ):
        assert _is_structural_tautology(
            arbitrary_goal,
            parse_claim(mutant),
            midpoint_program,
        )
    assert "eq_angle(A, M, B, C, N, D)" not in _mutations(
        arbitrary_goal,
        ("A", "B", "C", "D", "M", "N"),
        midpoint_program,
    )["swap_points"]


def test_program_canonicalization_preserves_adjacent_angle_mutants() -> None:
    program = (
        "A = free()\nB = free()\nC = free()\nD = free()\n"
        "X = intersection(A, B, C, D)"
    )
    assert not _is_structural_tautology(
        parse_claim("eq_angle(A, X, C, B, X, D)"),
        parse_claim("eq_angle(A, X, C, A, X, D)"),
        program,
    )


def test_program_canonicalization_matches_vertical_angle_ray_reversals() -> None:
    program = (
        "A = free()\nJ = free()\nC = free()\n"
        "P = rotate(J, A, 180)\nI = rotate(C, A, 180)"
    )
    goal = parse_claim("eq_angle(J, A, C, P, A, I)")
    mutant = parse_claim("eq_angle(J, A, I, P, A, C)")
    assert _is_structural_tautology(goal, mutant, program)
    assert "eq_angle(J, A, I, P, A, C)" not in _mutations(
        goal,
        ("A", "J", "C", "P", "I"),
        program,
    )["swap_points"]


def test_program_canonicalization_drops_thales_vertex_mutants() -> None:
    program = (
        "A = free()\nB = free()\nC = free()\n"
        "O = circumcircle(A, B, C)\nD = antipode(A, O)"
    )
    assert _is_structural_tautology(
        parse_claim("angle_is(A, B, D, 90)"),
        parse_claim("angle_is(A, C, D, 90)"),
        program,
    )
    assert "angle_is(A, C, D, 90.0)" not in _mutations(
        parse_claim("angle_is(A, B, D, 90)"),
        ("A", "B", "C", "D", "O"),
        program,
    )["change_vertex"]


def test_program_canonicalization_drops_same_line_parallel_mutants() -> None:
    program = "A = free()\nB = free()\nM = midpoint(A, B)"
    assert _is_structural_tautology(
        parse_claim("eq_len(A, M, M, B)"),
        parse_claim("parallel(A, M, M, B)"),
        program,
    )
    assert "parallel(A, M, M, B)" not in _mutations(
        parse_claim("eq_len(A, M, M, B)"),
        ("A", "B", "M"),
        program,
    )["swap_predicate"]


def test_numeric_mutant_is_not_a_tautology() -> None:
    assert not _is_structural_tautology(
        parse_claim("angle_is(A,B,C,50)"),
        parse_claim("angle_is(A,B,C,51)"),
    )
    mutations = _mutations(
        parse_claim("angle_is(A,B,C,50)"),
        ("A", "B", "C"),
    )
    assert "angle_is(A, B, C, 51.0)" in mutations["numeric_mutants"]
