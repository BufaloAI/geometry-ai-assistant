"""Numerically certified geometry rules and forward chaining."""

from dataclasses import dataclass
from functools import lru_cache
import random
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
    premise_sources: tuple[str, ...]
    auxiliary_premise_indexes: tuple[int, ...] = ()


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
        premise_sources=("construction",),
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
        premise_sources=("construction",),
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
        premise_sources=("construction",),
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
        premise_sources=("construction", "construction"),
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
        premise_sources=("given", "construction", "construction"),
        auxiliary_premise_indexes=(2,),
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
        premise_sources=("construction",),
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
        premise_sources=("construction",),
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
        premise_sources=("construction",),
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
        premise_sources=("construction",),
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
        premise_sources=(
            "construction",
            "construction",
            "construction",
            "construction",
        ),
    ),
    Rule(
        name="tangent_radius_perpendicular",
        premise_patterns=("tangent(R, A, T)",),
        conclusion_pattern="perp(O, A, A, T)",
        justification="A radius to a point of tangency is perpendicular to the tangent.",
        construction_patterns=(
            "O=free()",
            "A=free()",
            "B=rotate(A,O,47)",
            "C=rotate(A,O,131)",
            "R=circumcircle(A,B,C)",
            "T=rotate(O,A,270)",
        ),
        sample=RuleSample(
            "O = free()\nA = free()\nB = rotate(A, O, 47)\n"
            "C = rotate(A, O, 131)\nR = circumcircle(A, B, C)\n"
            "T = rotate(O, A, 270)",
            ("tangent(R, A, T)",),
            "perp(O, A, A, T)",
        ),
        premise_sources=("construction",),
    ),
    Rule(
        name="tangent_chord_inscribed_angle",
        premise_patterns=("tangent(R, A, T)", "concyclic(A, B, C)"),
        conclusion_pattern="eq_angle(T, A, B, A, C, B)",
        justification=(
            "The tangent-chord angle equals the inscribed angle subtending "
            "the same chord."
        ),
        construction_patterns=(
            "O=free()",
            "A=free()",
            "B=rotate(A,O,47)",
            "C=rotate(A,O,131)",
            "R=circumcircle(A,B,C)",
            "T=rotate(O,A,270)",
        ),
        sample=RuleSample(
            "O = free()\nA = free()\nB = rotate(A, O, 47)\n"
            "C = rotate(A, O, 131)\nR = circumcircle(A, B, C)\n"
            "T = rotate(O, A, 270)",
            ("tangent(R, A, T)", "concyclic(A, B, C)"),
            "eq_angle(T, A, B, A, C, B)",
        ),
        premise_sources=("construction", "construction"),
    ),
    Rule(
        name="similar_triangles_aa",
        premise_patterns=(
            "eq_angle(A, B, C, D, E, F)",
            "eq_angle(B, C, A, E, F, D)",
        ),
        conclusion_pattern="eq_angle(C, A, B, F, D, E)",
        justification=(
            "Two pairs of equal corresponding angles imply the third "
            "pair is equal."
        ),
        construction_patterns=(
            "O=free()",
            "A=free()",
            "X=free()",
            "B=rotate(A,O,47)",
            "C=rotate(A,O,131)",
            "D=reflection(A,O,X)",
            "E=reflection(B,O,X)",
            "F=reflection(C,O,X)",
        ),
        sample=RuleSample(
            "O = free()\nA = free()\nX = free()\n"
            "B = rotate(A, O, 47)\nC = rotate(A, O, 131)\n"
            "D = reflection(A, O, X)\nE = reflection(B, O, X)\n"
            "F = reflection(C, O, X)",
            (
                "eq_angle(A, B, C, D, E, F)",
                "eq_angle(B, C, A, E, F, D)",
            ),
            "eq_angle(C, A, B, F, D, E)",
        ),
        premise_sources=("given", "given"),
    ),
    Rule(
        name="ceva_medians_concurrent",
        premise_patterns=(
            "collinear(A, D, G)",
            "collinear(B, E, G)",
        ),
        conclusion_pattern="collinear(C, F, G)",
        justification="The three medians of a triangle concur at its centroid.",
        construction_patterns=(
            "D=midpoint(B,C)",
            "E=midpoint(A,C)",
            "F=midpoint(A,B)",
            "G=centroid(A,B,C)",
        ),
        sample=RuleSample(
            "A = free()\nB = free()\nC = free()\n"
            "D = midpoint(B, C)\nE = midpoint(A, C)\n"
            "F = midpoint(A, B)\nG = centroid(A, B, C)",
            ("collinear(A, D, G)", "collinear(B, E, G)"),
            "collinear(C, F, G)",
        ),
        premise_sources=("construction", "construction"),
    ),
    Rule(
        name="ceva_altitudes_concurrent",
        premise_patterns=(
            "perp(A, H, B, C)",
            "perp(B, H, A, C)",
        ),
        conclusion_pattern="perp(C, H, A, B)",
        justification="The three altitudes of a triangle concur at its orthocenter.",
        construction_patterns=("H=orthocenter(A,B,C)",),
        sample=RuleSample(
            "A = free()\nB = free()\nC = free()\n"
            "H = orthocenter(A, B, C)",
            ("perp(A, H, B, C)", "perp(B, H, A, C)"),
            "perp(C, H, A, B)",
        ),
        premise_sources=("construction", "construction"),
    ),
    Rule(
        name="menelaus_midpoint_special_case",
        premise_patterns=(
            "collinear(A, D, B)",
            "eq_len(A, D, D, B)",
            "collinear(A, E, C)",
            "eq_len(A, E, E, C)",
        ),
        conclusion_pattern="parallel(D, E, B, C)",
        justification=(
            "The midpoint special case of Menelaus gives the triangle "
            "midsegment parallel to the third side."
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
        premise_sources=(
            "construction",
            "construction",
            "construction",
            "construction",
        ),
    ),
    Rule(
        name="cyclic_quadrilateral_closure",
        premise_patterns=(
            "concyclic(A, B, C)",
            "concyclic(A, B, D)",
        ),
        conclusion_pattern="concyclic(A, B, C, D)",
        justification=(
            "A fourth point on the circle through three vertices completes "
            "a cyclic quadrilateral."
        ),
        construction_patterns=(
            "R=circumcircle(A,B,C)",
            "D=circle_point(R)",
        ),
        sample=RuleSample(
            "A = free()\nB = free()\nC = free()\n"
            "R = circumcircle(A, B, C)\nD = circle_point(R)",
            ("concyclic(A, B, C)", "concyclic(A, B, D)"),
            "concyclic(A, B, C, D)",
        ),
        premise_sources=("construction", "construction"),
    ),
    Rule(
        name="cyclic_quadrilateral_same_chord_angles",
        premise_patterns=("concyclic(A, B, C, D)",),
        conclusion_pattern="eq_angle(A, B, C, A, D, C)",
        justification=(
            "Angles in the same segment of a circle subtend the same chord."
        ),
        construction_patterns=(
            "O=free()",
            "A=free()",
            "B=rotate(A,O,60)",
            "C=rotate(A,O,180)",
            "D=rotate(A,O,120)",
        ),
        sample=RuleSample(
            "O = free()\nA = free()\nB = rotate(A, O, 60)\n"
            "C = rotate(A, O, 180)\nD = rotate(A, O, 120)",
            ("concyclic(A, B, C, D)",),
            "eq_angle(A, B, C, A, D, C)",
        ),
        premise_sources=("construction",),
    ),
    Rule(
        name="isosceles_base_angles",
        premise_patterns=("eq_len(A, B, A, C)",),
        conclusion_pattern="eq_angle(A, B, C, A, C, B)",
        justification="Equal sides in a triangle subtend equal base angles.",
        construction_patterns=("C=reflection(B,O,A)",),
        sample=RuleSample(
            "O = free()\nA = free()\nB = free()\n"
            "C = reflection(B, O, A)",
            ("eq_len(A, B, A, C)",),
            "eq_angle(A, B, C, A, C, B)",
        ),
        premise_sources=("given",),
    ),
    Rule(
        name="angle_chase_transitivity",
        premise_patterns=(
            "eq_angle(A, B, C, D, E, F)",
            "eq_angle(D, E, F, G, H, I)",
        ),
        conclusion_pattern="eq_angle(A, B, C, G, H, I)",
        justification="Equality of angles is transitive.",
        construction_patterns=(
            "O=free()",
            "A=free()",
            "B=rotate(A,O,31)",
            "C=rotate(A,O,97)",
            "D=rotate(A,O,73)",
            "E=rotate(B,O,73)",
            "F=rotate(C,O,73)",
            "G=rotate(A,O,146)",
            "H=rotate(B,O,146)",
            "I=rotate(C,O,146)",
        ),
        sample=RuleSample(
            "O = free()\nA = free()\nB = rotate(A, O, 31)\n"
            "C = rotate(A, O, 97)\nD = rotate(A, O, 73)\n"
            "E = rotate(B, O, 73)\nF = rotate(C, O, 73)\n"
            "G = rotate(A, O, 146)\nH = rotate(B, O, 146)\n"
            "I = rotate(C, O, 146)",
            (
                "eq_angle(A, B, C, D, E, F)",
                "eq_angle(D, E, F, G, H, I)",
            ),
            "eq_angle(A, B, C, G, H, I)",
        ),
        premise_sources=("given", "given"),
    ),
)


def relevant_rule_descriptions(
    rule_name: object = None,
    *,
    seed: int = 0,
) -> tuple[str, ...]:
    """Return a needed rule with seeded distractors, or a seeded library sample."""
    randomizer = random.Random(seed)
    target = next(
        (rule for rule in RULES if rule.name == rule_name),
        None,
    ) if isinstance(rule_name, str) else None
    if target is None:
        selected = randomizer.sample(RULES, min(6, len(RULES)))
    else:
        distractors = [rule for rule in RULES if rule is not target]
        distractor_count = randomizer.randint(
            min(5, len(distractors)),
            min(7, len(distractors)),
        )
        selected = [
            target,
            *randomizer.sample(distractors, distractor_count),
        ]
    randomizer.shuffle(selected)
    return tuple(
        f"{rule.name}: {' '.join(rule.justification.split())}"
        for rule in selected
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
    if len(rule.premise_sources) != len(rule.premise_patterns):
        failures.append("premise source count does not match premise pattern count")
    if any(source not in {"given", "construction"} for source in rule.premise_sources):
        failures.append("premise sources must be 'given' or 'construction'")
    if any(
        index < 0 or index >= len(rule.premise_patterns)
        for index in rule.auxiliary_premise_indexes
    ):
        failures.append("auxiliary premise index is out of range")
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
