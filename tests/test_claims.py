import pytest

from dsl.evaluate import evaluate_program
from errors import DegenerateGeometryError, ParseError
from geometry.primitives import Circle, Point
from verify.claims import (
    evaluate_claim_on_objects,
    parse_claim,
    verify_claim,
)


MIDPOINT_AND_PERPENDICULAR_BISECTOR = (
    "A = free()\n"
    "B = free()\n"
    "C = free()\n"
    "M = midpoint(A, B)\n"
    "O = circumcenter(A, B, C)"
)
INSCRIBED_ANGLES = (
    "A = free()\n"
    "B = free()\n"
    "C = free()\n"
    "O = circumcenter(A, B, C)\n"
    "M = midpoint(A, B)\n"
    "D = reflection(C, O, M)"
)
THALES = (
    "A = free()\n"
    "B = free()\n"
    "C = free()\n"
    "omega = circumcircle(A, B, C)\n"
    "D = antipode(A, omega)\n"
    "E = circle_point(omega)"
)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("perp(A, D, B, C)", ("perp", ("A", "D", "B", "C"))),
        (
            "eq_angle(B, A, D, D, A, C)",
            ("eq_angle", ("B", "A", "D", "D", "A", "C")),
        ),
        ("concyclic(A, B, C, D, E)", ("concyclic", ("A", "B", "C", "D", "E"))),
        ("tangent(omega, A, B)", ("tangent", ("omega", "A", "B"))),
    ],
)
def test_parse_claim(source: str, expected: tuple[str, tuple[str, ...]]) -> None:
    parsed = parse_claim(source)
    assert (parsed.predicate, parsed.object_names) == expected


@pytest.mark.parametrize(
    "source",
    [
        "perp(A, D, B)",
        "not_a_predicate(A)",
        "perp(A, 1, B, C)",
        "perp(A, B, C, D, E)",
        "perp(A, B, C, D).__class__",
        "perp(A, B, C, D, keyword=True)",
    ],
)
def test_claim_parser_rejects_malformed_or_unsafe_claims(source: str) -> None:
    with pytest.raises(ParseError):
        parse_claim(source)


def test_seeded_free_and_geometric_constructions() -> None:
    source = (
        "A = free()\n"
        "B = free_point()\n"
        "M = midpoint(A, B)\n"
        "P = free()\n"
        "H = foot(P, A, B)\n"
        "O = circumcenter(A, B, P)\n"
        "omega = circumcircle(A, B, P)\n"
        "X = intersection(A, B, P, H)\n"
        "R = reflection(P, A, B)\n"
        "T = angle_bisector_foot(A, P, B)"
    )
    constructed = evaluate_program(source, seed=3)
    assert isinstance(constructed["M"], Point)
    assert isinstance(constructed["H"], Point)
    assert isinstance(constructed["O"], Point)
    assert isinstance(constructed["omega"], Circle)
    assert isinstance(constructed["X"], Point)
    assert isinstance(constructed["R"], Point)
    assert isinstance(constructed["T"], Point)


def test_circumcenter_circle_point_and_antipode() -> None:
    source = (
        "A = point(1, 0)\n"
        "B = point(0, 1)\n"
        "C = point(-1, 0)\n"
        "O = circumcenter(A, B, C)\n"
        "omega = circumcircle(A, B, C)\n"
        "D = antipode(A, omega)\n"
        "E = circle_point(omega)"
    )
    objects = evaluate_program(source, seed=91)
    assert isinstance(objects["O"], Point)
    assert isinstance(objects["omega"], Circle)
    assert isinstance(objects["D"], Point)
    assert isinstance(objects["E"], Point)
    assert objects["O"].x == pytest.approx(objects["omega"].center.x)
    assert objects["O"].y == pytest.approx(objects["omega"].center.y)
    assert objects["D"].x == pytest.approx(-1.0)
    assert objects["D"].y == pytest.approx(0.0)
    assert objects["E"].distance_to(objects["O"]) == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("program", "claim"),
    [
        (MIDPOINT_AND_PERPENDICULAR_BISECTOR, "eq_len(O, A, O, B)"),
        (MIDPOINT_AND_PERPENDICULAR_BISECTOR, "perp(A, B, O, M)"),
        (INSCRIBED_ANGLES, "eq_angle(A, C, B, B, D, A)"),
        (THALES, "perp(A, E, D, E)"),
    ],
)
def test_known_theorems_verify_on_seeded_instances(
    program: str, claim: str
) -> None:
    result = verify_claim(program, claim, n=20, seed=2026)
    assert result.verified
    assert result.status == "verified"
    assert result.passed >= 15
    assert result.failed == 0
    assert result.worst_deviation is not None


def test_false_near_miss_claim_fails() -> None:
    program = (
        "A = point(0, 0)\n"
        "B = point(2, 0)\n"
        "C = point(1, 1.00001)"
    )
    result = verify_claim(program, "perp(A, C, B, C)", n=20, seed=11)
    assert not result.verified
    assert result.status == "failed"
    assert result.failed == 20
    assert result.worst_deviation is not None
    assert 1e-6 < result.worst_deviation < 1e-4


def test_evaluate_claim_on_objects_uses_the_supplied_figure() -> None:
    program = "A = point(0, 0)\nB = point(1, 1)\nC = point(2, 2)"
    objects = evaluate_program(program)
    verified = evaluate_claim_on_objects("collinear(A, B, C)", objects)
    broken = evaluate_claim_on_objects(
        "eq_len(A, B, B, C)",
        {
            **objects,
            "C": evaluate_program("C = point(3, 3)")["C"],
        },
    )
    assert verified.verdict
    assert not broken.verdict


def test_seeded_verification_is_reproducible() -> None:
    first = verify_claim(INSCRIBED_ANGLES, "eq_angle(A, C, B, B, D, A)", seed=77)
    second = verify_claim(INSCRIBED_ANGLES, "eq_angle(A, C, B, B, D, A)", seed=77)
    assert first == second


def test_insufficient_usable_samples_are_inconclusive() -> None:
    result = verify_claim(
        MIDPOINT_AND_PERPENDICULAR_BISECTOR,
        "eq_len(O, A, O, B)",
        n=14,
        seed=2026,
    )
    assert not result.verified
    assert result.status == "inconclusive"
    assert result.usable == 14


def test_all_degenerate_samples_are_skipped_not_verified() -> None:
    program = (
        "A = point(0, 0)\n"
        "B = point(1, 1)\n"
        "C = point(2, 2)\n"
        "O = circumcenter(A, B, C)"
    )
    result = verify_claim(program, "collinear(A, B, C)", n=20, seed=2)
    assert not result.verified
    assert result.status == "inconclusive"
    assert result.skipped_degenerate == 20
    assert result.passed == result.failed == 0
    assert result.worst_deviation is None


@pytest.mark.parametrize(
    "program",
    [
        "A = point(0, 0)\nB = point(1, 1)\nC = point(2, 2)\nO = circumcenter(A, B, C)",
        "A = point(0, 0)\nB = point(1, 1)\nC = point(2, 2)\nc = circumcircle(A, B, C)",
        "A = point(0, 0)\nB = point(1, 0)\nC = point(0, 1)\nD = point(1, 1)\nX = intersection(A, B, C, D)",
        "A = point(0, 0)\nB = point(1, 0)\nP = point(0, 1)\nR = reflection(P, A, A)",
        "A = point(0, 0)\nB = point(1, 0)\nC = point(2, 0)\nD = angle_bisector_foot(A, B, C)",
        "A = point(0, 0)\nB = point(2, 0)\nC = point(1, 1)\nomega = circumcircle(A, B, C)\nD = point(0, 2)\nE = antipode(D, omega)",
    ],
)
def test_new_constructions_reject_degenerate_inputs(program: str) -> None:
    with pytest.raises(DegenerateGeometryError):
        evaluate_program(program)


def test_line_intersection_computes_crossing_lines() -> None:
    objects = evaluate_program(
        "A = point(0, 0)\n"
        "B = point(2, 2)\n"
        "C = point(0, 2)\n"
        "D = point(2, 0)\n"
        "X = intersection(A, B, C, D)"
    )
    intersection = objects["X"]
    assert isinstance(intersection, Point)
    assert (intersection.x, intersection.y) == pytest.approx((1, 1))


def test_reflection_and_angle_bisector_constructions() -> None:
    objects = evaluate_program(
        "A = point(0, 0)\n"
        "B = point(2, 0)\n"
        "P = point(1, 3)\n"
        "R = reflection(P, A, B)\n"
        "C = point(1, 2)\n"
        "D = angle_bisector_foot(A, C, B)"
    )
    reflected, foot = objects["R"], objects["D"]
    assert isinstance(reflected, Point)
    assert isinstance(foot, Point)
    assert (reflected.x, reflected.y) == pytest.approx((1, -3))
    assert (foot.x, foot.y) == pytest.approx((1, 0))


def test_tangent_claim_resolves_circle_and_named_line_points() -> None:
    program = (
        "A = point(-2, 1)\n"
        "B = point(2, 1)\n"
        "C = point(1, 0)\n"
        "D = point(0, 1)\n"
        "E = point(-1, 0)\n"
        "omega = circumcircle(C, D, E)"
    )
    result = verify_claim(program, "tangent(omega, A, B)")
    assert result.verified
