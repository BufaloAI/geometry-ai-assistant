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
