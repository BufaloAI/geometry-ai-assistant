from pathlib import Path

from verify.claims import ClaimVerificationResult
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


def test_program_canonicalization_maps_angles_through_shared_transforms() -> None:
    program = (
        "O = free()\nA = free()\nB = free()\nC = free()\n"
        "D = rotate(A, O, 73)\nE = rotate(B, O, 73)\n"
        "F = rotate(C, O, 73)"
    )
    assert _is_structural_tautology(
        parse_claim("eq_angle(A, B, C, D, E, F)"),
        parse_claim("eq_angle(D, E, F, A, B, C)"),
        program,
    )


def test_program_canonicalization_maps_reflected_angle_triples() -> None:
    program = (
        "O = free()\nX = free()\nA = free()\nB = free()\nC = free()\n"
        "D = reflection(A, O, X)\nE = reflection(B, O, X)\n"
        "F = reflection(C, O, X)"
    )
    assert _is_structural_tautology(
        parse_claim("eq_angle(A, B, C, D, E, F)"),
        parse_claim("eq_angle(D, E, F, A, B, C)"),
        program,
    )


def test_program_canonicalization_uses_rotation_orbit_angle_measures() -> None:
    program = (
        "O = free()\nA = free()\n"
        "B = rotate(A, O, 30)\nC = rotate(A, O, 60)\n"
        "D = rotate(A, O, 90)\nE = rotate(A, O, 120)\n"
        "F = rotate(A, O, 150)\nG = rotate(A, O, 180)\n"
        "H = rotate(A, O, 210)\nI = rotate(A, O, 240)"
    )
    assert _is_structural_tautology(
        parse_claim("eq_angle(A, B, C, D, E, F)"),
        parse_claim("eq_angle(A, B, C, G, H, I)"),
        program,
    )


def test_program_canonicalization_groups_orthocenter_altitudes() -> None:
    program = (
        "A = free()\nB = free()\nC = free()\n"
        "H = orthocenter(A, B, C)"
    )
    assert _is_structural_tautology(
        parse_claim("perp(A, H, B, C)"),
        parse_claim("perp(B, H, A, C)"),
        program,
    )


def test_program_canonicalization_groups_rotated_radii() -> None:
    program = (
        "A = free()\nB = free()\n"
        "C = rotate(B, A, 90)\nD = rotate(B, A, 180)"
    )
    assert _is_structural_tautology(
        parse_claim("eq_len(A, B, A, C)"),
        parse_claim("eq_len(A, B, A, D)"),
        program,
    )


def test_program_canonicalization_filters_constructed_equal_length_mutants() -> None:
    program = (
        "A = free()\nB = free()\n"
        "C = rotate(B, A, 90)\nD = rotate(B, A, 180)"
    )
    assert _is_structural_tautology(
        parse_claim("perp(A, B, C, D)"),
        parse_claim("eq_len(A, B, A, C)"),
        program,
    )


def test_sabotage_confirms_provisional_accepts_on_200_instances(
    tmp_path: Path, monkeypatch
) -> None:
    import json
    import scripts.sabotage as sabotage

    program = "\n".join(f"{name} = free()" for name in "ABCDEF")
    problem = {
        "program": program,
        "goal": "eq_angle(A, B, C, D, E, F)",
        "steps": [],
    }
    (tmp_path / "problem.json").write_text(json.dumps(problem))
    calls: list[tuple[str, int]] = []

    def fake_verify_claim(
        program: str,
        claim: str,
        n: int = 20,
        seed: int | None = 0,
        *,
        tolerance: float = 1e-6,
        minimum_usable: int = 15,
    ) -> ClaimVerificationResult:
        _ = (program, seed, tolerance)
        calls.append((claim, n))
        passes = n if n < 200 else 199
        return ClaimVerificationResult(
            claim=claim,
            requested=n,
            passed=passes,
            failed=n - passes,
            skipped_degenerate=0,
            worst_deviation=0.0,
            verified=n < 200,
            minimum_usable=minimum_usable,
        )

    monkeypatch.setattr(sabotage, "verify_claim", fake_verify_claim)
    report = run_sabotage(tmp_path, n=20, seed=3, goals_only=True)
    assert any(n == 200 and claim != problem["goal"] for claim, n in calls)
    assert report.unadjudicated_accepts == ()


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
