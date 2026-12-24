from verify.rules import (
    RULES,
    RuleFact,
    apply_rule,
    verify_rule_library,
)


def test_all_builtin_rules_pass_random_instance_certification() -> None:
    results = verify_rule_library(n=30, seed=2026)
    assert len(results) == len(RULES)
    assert all(result.accepted for result in results), results


def test_midpoint_rule_forward_chains_from_verified_premise() -> None:
    rule = next(rule for rule in RULES if rule.name == "midpoint_equal_halves")
    program = "A = free()\nB = free()\nM = midpoint(A, B)"
    applications = apply_rule(
        rule,
        (RuleFact("s1", "collinear(A, M, B)"),),
        program,
        n=20,
        seed=7,
    )
    assert len(applications) == 1
    assert applications[0].claim == "eq_len(A, M, M, B)"
    assert applications[0].premise_step_ids == ("s1",)


def test_midpoint_rule_rejects_collinearity_without_midpoint_construction() -> None:
    rule = next(rule for rule in RULES if rule.name == "midpoint_equal_halves")
    program = (
        "A = point(0, 0)\n"
        "B = point(3, 0)\n"
        "M = divide(A, B, 1, 2)"
    )
    applications = apply_rule(
        rule,
        (RuleFact("s1", "collinear(A, M, B)"),),
        program,
        n=20,
        seed=7,
    )
    assert applications == ()
