"""Numerically certified geometry rules and forward chaining."""

from dataclasses import dataclass
from functools import lru_cache
import re
from typing import Iterable, Mapping, Sequence

from dsl.parser import Construction, parse_program
from errors import GeometryError
from verify.claims import Claim, parse_claim, verify_claim


@dataclass(frozen=True)
class RuleSample:
    """Random-instance program and claims used to certify a rule."""

    program: str
    premises: tuple[str, ...]
    conclusion: str


@dataclass(frozen=True)
class Rule:
    """Premise patterns, construction conditions, and conclusion pattern."""

    name: str
    premise_patterns: tuple[str, ...]
    conclusion_pattern: str
    justification: str
    construction_patterns: tuple[str, ...]
    sample: RuleSample


@dataclass(frozen=True)
class RuleVerification:
    """Numerical certification result for a rule."""

    rule_name: str
    accepted: bool
    failures: tuple[str, ...]


@dataclass(frozen=True)
class RuleFact:
    """A previously verified fact tied to its source proof step."""

    step_id: str
    claim: str


@dataclass(frozen=True)
class RuleApplication:
    """A rule conclusion and the prior proof steps that support it."""

    rule_name: str
    claim: str
    premise_step_ids: tuple[str, ...]
    justification: str


RULES: tuple[Rule, ...] = (
    Rule(
        name="midpoint_equal_halves",
        premise_patterns=("collinear(A, M, B)",),
        conclusion_pattern="eq_len(A, M, M, B)",
        justification="A midpoint divides its segment into equal halves.",
        construction_patterns=("M=midpoint(A,B)",),
        sample=RuleSample(
            "A = free()\nB = free()\nM = midpoint(A, B)",
            ("collinear(A, M, B)",),
            "eq_len(A, M, M, B)",
        ),
    ),
    Rule(
        name="equal_radii",
        premise_patterns=("concyclic(A, B, C, D)",),
        conclusion_pattern="eq_len(O, A, O, D)",
        justification="Radii of the same circle are equal.",
        construction_patterns=(
            "O=circumcenter(A,B,C)",
            "R=circumcircle(A,B,C)",
            "D=circle_point(R)",
        ),
        sample=RuleSample(
            "A = free()\nB = free()\nC = free()\n"
            "O = circumcenter(A, B, C)\nR = circumcircle(A, B, C)\n"
            "D = circle_point(R)",
            ("concyclic(A, B, C, D)",),
            "eq_len(O, A, O, D)",
        ),
    ),
    Rule(
        name="perpendicular_right_angle",
        premise_patterns=("perp(A, B, B, C)",),
        conclusion_pattern="angle_is(A, B, C, 90)",
        justification="Perpendicular lines form a right angle.",
        construction_patterns=(),
        sample=RuleSample(
            "A = free()\nB = free()\nC = rotate(A, B, 90)",
            ("perp(A, B, B, C)",),
            "angle_is(A, B, C, 90)",
        ),
    ),
    Rule(
        name="vertical_angles",
        premise_patterns=(
            "collinear(A, X, B)",
            "collinear(C, X, D)",
        ),
        conclusion_pattern="eq_angle(A, X, C, B, X, D)",
        justification="Vertically opposite angles are equal.",
        construction_patterns=(),
        sample=RuleSample(
            "X = free()\nA = free()\nC = free()\n"
            "B = rotate(A, X, 180)\nD = rotate(C, X, 180)",
            ("collinear(A, X, B)", "collinear(C, X, D)"),
            "eq_angle(A, X, C, B, X, D)",
        ),
    ),
    Rule(
        name="alternate_interior_angles",
        premise_patterns=(
            "parallel(B, C, D, E)",
            "collinear(A, D, B)",
            "collinear(A, E, C)",
        ),
        conclusion_pattern="eq_angle(A, D, E, A, B, C)",
        justification=(
            "A transversal across parallel lines makes alternate interior "
            "angles equal."
        ),
        construction_patterns=(
            "D=midpoint(A,B)",
            "E=midpoint(A,C)",
        ),
        sample=RuleSample(
            "A = free()\nB = free()\nC = free()\n"
            "D = midpoint(A, B)\nE = midpoint(A, C)",
            (
                "parallel(B, C, D, E)",
                "collinear(A, D, B)",
                "collinear(A, E, C)",
            ),
            "eq_angle(A, D, E, A, B, C)",
        ),
    ),
    Rule(
        name="inscribed_angles_same_chord",
        premise_patterns=("concyclic(A, B, C, D)",),
        conclusion_pattern="eq_angle(A, B, C, A, D, C)",
        justification=(
            "Inscribed angles subtending the same chord on the same arc are equal."
        ),
        construction_patterns=(
            "B=rotate(A,O,30)",
            "C=rotate(A,O,180)",
            "D=rotate(A,O,60)",
        ),
        sample=RuleSample(
            "O = free()\nA = free()\nB = rotate(A, O, 30)\n"
            "C = rotate(A, O, 180)\nD = rotate(A, O, 60)",
            ("concyclic(A, B, C, D)",),
            "eq_angle(A, B, C, A, D, C)",
        ),
    ),
    Rule(
        name="thales_diameter",
        premise_patterns=("concyclic(A, B, C, D)",),
        conclusion_pattern="angle_is(A, C, D, 90)",
        justification="An angle subtended by a diameter is a right angle.",
        construction_patterns=(
            "R=circumcircle(A,B,C)",
            "D=antipode(A,R)",
        ),
        sample=RuleSample(
            "A = free()\nB = free()\nC = free()\n"
            "R = circumcircle(A, B, C)\nD = antipode(A, R)",
            ("concyclic(A, B, C, D)",),
            "angle_is(A, C, D, 90)",
        ),
    ),
    Rule(
        name="angle_bisector_equal_angles",
        premise_patterns=("collinear(A, D, C)",),
        conclusion_pattern="eq_angle(A, B, D, C, B, D)",
        justification="An angle bisector creates two equal adjacent angles.",
        construction_patterns=("D=angle_bisector_foot(A,B,C)",),
        sample=RuleSample(
            "A = free()\nB = free()\nC = free()\n"
            "D = angle_bisector_foot(A, B, C)",
            ("collinear(A, D, C)",),
            "eq_angle(A, B, D, C, B, D)",
        ),
    ),
    Rule(
        name="reflection_equal_distances",
        premise_patterns=("collinear(B, E, C)",),
        conclusion_pattern="eq_len(B, A, B, D)",
        justification=(
            "Reflection preserves distance from points on the mirror line."
        ),
        construction_patterns=(
            "D=reflection(A,B,C)",
            "E=midpoint(B,C)",
        ),
        sample=RuleSample(
            "A = free()\nB = free()\nC = free()\n"
            "D = reflection(A, B, C)\nE = midpoint(B, C)",
            ("collinear(B, E, C)",),
            "eq_len(B, A, B, D)",
        ),
    ),
    Rule(
        name="triangle_midsegment_parallel",
        premise_patterns=(
            "collinear(A, D, B)",
            "eq_len(A, D, D, B)",
            "collinear(A, E, C)",
            "eq_len(A, E, E, C)",
        ),
        conclusion_pattern="parallel(D, E, B, C)",
        justification=(
            "The segment joining two triangle side midpoints is parallel "
            "to the third side."
        ),
        construction_patterns=(
            "D=midpoint(A,B)",
            "E=midpoint(A,C)",
        ),
        sample=RuleSample(
            "A = free()\nB = free()\nC = free()\n"
            "D = midpoint(A, B)\nE = midpoint(A, C)",
            (
                "collinear(A, D, B)",
                "eq_len(A, D, D, B)",
                "collinear(A, E, C)",
                "eq_len(A, E, E, C)",
            ),
            "parallel(D, E, B, C)",
        ),
    ),
)


def _unify_claim(
    pattern: Claim,
    actual: Claim,
    bindings: dict[str, str | float],
) -> dict[str, str | float] | None:
    if pattern.predicate != actual.predicate or len(pattern.arguments) != len(
        actual.arguments
    ):
        return None
    result = dict(bindings)
    for expected, value in zip(pattern.arguments, actual.arguments, strict=True):
        if isinstance(expected, str):
            previous = result.get(expected)
            if previous is not None and previous != value:
                return None
            result[expected] = value
        elif expected != value:
            return None
    return result


def _parse_construction_pattern(
    pattern: str,
) -> tuple[str, str, tuple[str | float, ...]]:
    match = re.fullmatch(r"\s*(\w+)\s*=\s*(\w+)\((.*?)\)\s*", pattern)
    if match is None:
        raise ValueError(f"invalid construction pattern {pattern!r}")
    name, operation, raw_arguments = match.groups()
    arguments: list[str | float] = []
    for item in raw_arguments.split(",") if raw_arguments.strip() else ():
        token = item.strip()
        try:
            arguments.append(float(token))
        except ValueError:
            arguments.append(token)
    return name, operation, tuple(arguments)


def _unify_construction(
    pattern: tuple[str, str, tuple[str | float, ...]],
    construction: Construction,
    bindings: dict[str, str | float],
) -> dict[str, str | float] | None:
    name_pattern, operation_pattern, argument_patterns = pattern
    if operation_pattern != construction.operation:
        return None
    if len(argument_patterns) != len(construction.arguments):
        return None
    result = _unify_value(name_pattern, construction.name, bindings)
    if result is None:
        return None
    for expected, actual in zip(
        argument_patterns, construction.arguments, strict=True
    ):
        result = _unify_value(expected, actual, result)
        if result is None:
            return None
    return result


def _unify_value(
    expected: str | float,
    actual: str | float,
    bindings: dict[str, str | float],
) -> dict[str, str | float] | None:
    result = dict(bindings)
    if isinstance(expected, str):
        previous = result.get(expected)
        if previous is not None and previous != actual:
            return None
        result[expected] = actual
        return result
    if expected == actual:
        return result
    return None


def _match_construction_requirements(
    program: str,
    patterns: tuple[str, ...],
    bindings: dict[str, str | float],
) -> dict[str, str | float] | None:
    if not patterns:
        return bindings
    constructions = parse_program(program)
    parsed_patterns = tuple(_parse_construction_pattern(item) for item in patterns)

    def search(
        index: int,
        current: dict[str, str | float],
        used: frozenset[int],
    ) -> dict[str, str | float] | None:
        if index == len(parsed_patterns):
            return current
        for construction_index, construction in enumerate(constructions):
            if construction_index in used:
                continue
            updated = _unify_construction(
                parsed_patterns[index],
                construction,
                current,
            )
            if updated is not None:
                matched = search(
                    index + 1,
                    updated,
                    used | {construction_index},
                )
                if matched is not None:
                    return matched
        return None

    return search(0, bindings, frozenset())


def _render_pattern(
    pattern: Claim,
    bindings: Mapping[str, str | float],
) -> str:
    values = []
    for argument in pattern.arguments:
        value = bindings[argument] if isinstance(argument, str) else argument
        values.append(value if isinstance(value, str) else repr(value))
    return f"{pattern.predicate}({', '.join(values)})"


def _rule_applications(
    rule: Rule,
    facts: Sequence[RuleFact],
) -> Iterable[tuple[dict[str, str | float], tuple[RuleFact, ...]]]:
    patterns = tuple(parse_claim(pattern) for pattern in rule.premise_patterns)
    actuals = tuple((fact, parse_claim(fact.claim)) for fact in facts)

    def search(
        pattern_index: int,
        bindings: dict[str, str | float],
        selected: tuple[RuleFact, ...],
    ) -> Iterable[tuple[dict[str, str | float], tuple[RuleFact, ...]]]:
        if pattern_index == len(patterns):
            yield bindings, selected
            return
        for fact, actual in actuals:
            if fact in selected:
                continue
            unified = _unify_claim(patterns[pattern_index], actual, bindings)
            if unified is not None:
                yield from search(
                    pattern_index + 1,
                    unified,
                    (*selected, fact),
                )

    return search(0, {}, ())


def verify_rule(
    rule: Rule,
    *,
    n: int = 30,
    seed: int = 0,
) -> RuleVerification:
    """Numerically test every premise and conclusion on shared random seeds."""
    failures: list[str] = []
    try:
        conclusion_pattern = parse_claim(rule.conclusion_pattern)
        premise_patterns = tuple(
            parse_claim(pattern) for pattern in rule.premise_patterns
        )
    except GeometryError as error:
        return RuleVerification(rule.name, False, (f"invalid rule pattern: {error}",))

    for sample_index, sample in enumerate((rule.sample,)):
        if len(sample.premises) != len(premise_patterns):
            failures.append("sample premise count does not match rule")
            continue
        sample_facts = tuple(
            RuleFact(f"p{index}", claim)
            for index, claim in enumerate(sample.premises)
        )
        applications = tuple(_rule_applications(rule, sample_facts))
        matching = next(
            (
                (bindings, selected)
                for bindings, selected in applications
                if len(selected) == len(sample.premises)
            ),
            None,
        )
        if matching is None:
            failures.append("sample premises do not match rule patterns")
            continue
        bindings, _ = matching
        construction_bindings = _match_construction_requirements(
            sample.program,
            rule.construction_patterns,
            bindings,
        )
        if construction_bindings is None:
            failures.append("sample does not satisfy construction requirements")
            continue
        bindings = construction_bindings
        expected = _render_pattern(conclusion_pattern, bindings)
        if parse_claim(expected) != parse_claim(sample.conclusion):
            failures.append(
                f"sample conclusion {sample.conclusion!r} does not match {expected!r}"
            )
            continue

        for claim in (*sample.premises, sample.conclusion):
            try:
                result = verify_claim(
                    sample.program,
                    claim,
                    n=n,
                    seed=seed + sample_index,
                )
            except GeometryError as error:
                failures.append(f"{claim}: {error}")
                continue
            if not result.verified:
                failures.append(
                    f"{claim}: {result.status}, passed={result.passed}, "
                    f"failed={result.failed}, skipped={result.skipped_degenerate}"
                )
    return RuleVerification(rule.name, not failures, tuple(failures))


def verify_rule_library(
    *,
    n: int = 30,
    seed: int = 0,
) -> tuple[RuleVerification, ...]:
    """Numerically certify every built-in rule on random instances."""
    return tuple(
        verify_rule(rule, n=n, seed=seed + index)
        for index, rule in enumerate(RULES)
    )


@lru_cache(maxsize=None)
def _certify_for_application(rule: Rule) -> RuleVerification:
    return verify_rule(rule, n=30, seed=2026)


def apply_rule(
    rule: Rule,
    facts: Sequence[RuleFact],
    program: str,
    *,
    n: int = 20,
    seed: int = 0,
) -> tuple[RuleApplication, ...]:
    """Forward-chain from known facts, construction conditions, and verification."""
    certification = _certify_for_application(rule)
    if not certification.accepted:
        raise ValueError(
            f"rule {rule.name!r} is not numerically certified: "
            + "; ".join(certification.failures)
        )
    applications: list[RuleApplication] = []
    conclusion_pattern = parse_claim(rule.conclusion_pattern)
    for bindings, selected in _rule_applications(rule, facts):
        construction_bindings = _match_construction_requirements(
            program,
            rule.construction_patterns,
            bindings,
        )
        if construction_bindings is None:
            continue
        bindings = construction_bindings
        conclusion = _render_pattern(conclusion_pattern, bindings)
        try:
            result = verify_claim(
                program,
                conclusion,
                n=n,
                seed=seed,
            )
        except GeometryError:
            continue
        if not result.verified:
            continue
        application = RuleApplication(
            rule_name=rule.name,
            claim=conclusion,
            premise_step_ids=tuple(fact.step_id for fact in selected),
            justification=rule.justification,
        )
        if application not in applications:
            applications.append(application)
    return tuple(applications)


_RULE_BY_NAME = {rule.name: rule for rule in RULES}


def get_rule(name: str) -> Rule:
    """Get a registered rule by its stable machine-readable name."""
    try:
        return _RULE_BY_NAME[name]
    except KeyError as error:
        raise ValueError(f"unknown rule {name!r}") from error
