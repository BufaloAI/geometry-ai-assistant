"""Parse geometric claims and verify them across seeded random instances."""

import ast
from collections.abc import Mapping
from dataclasses import dataclass
import logging
import random
from typing import Literal

from dsl.evaluate import ConstructedObject, evaluate_program
from errors import DegenerateGeometryError, ParseError, PredicateArgumentError
from geometry.primitives import Circle, Line, Point
from verify.predicates import (
    DEFAULT_TOLERANCE,
    PREDICATES,
    PredicateEvaluation,
)

logger = logging.getLogger(__name__)
MIN_USABLE_INSTANCES = 15
_MIN_CLAIM_ARITY: dict[str, int] = {"concyclic": 3, "tangent": 3}


@dataclass(frozen=True)
class Claim:
    """A parsed predicate name and its referenced object identifiers."""

    predicate: str
    arguments: tuple[str | float, ...]

    @property
    def object_names(self) -> tuple[str, ...]:
        """Return point and object references in claim argument order."""
        return tuple(value for value in self.arguments if isinstance(value, str))


@dataclass(frozen=True)
class ClaimVerificationResult:
    """Counts and worst residual from a random-instance claim verification."""

    claim: str
    requested: int
    passed: int
    failed: int
    skipped_degenerate: int
    worst_deviation: float | None
    verified: bool
    minimum_usable: int

    @property
    def usable(self) -> int:
        """Return the number of instances that reached predicate evaluation."""
        return self.passed + self.failed

    @property
    def status(self) -> Literal["verified", "failed", "inconclusive"]:
        """Describe whether the requested usable-sample threshold was met."""
        if self.verified:
            return "verified"
        if self.usable < self.minimum_usable:
            return "inconclusive"
        return "failed"


def parse_claim(source: str) -> Claim:
    """Parse a safe claim expression such as ``perp(A, D, B, C)``."""
    try:
        expression = ast.parse(source, mode="eval").body
    except SyntaxError as error:
        raise ParseError(
            source,
            source.strip(),
            f"claim syntax error: {error.msg}",
            "write a predicate call such as perp(A, D, B, C)",
        ) from error

    if not isinstance(expression, ast.Call) or not isinstance(
        expression.func, ast.Name
    ):
        raise ParseError(
            source,
            source.strip(),
            "claim must be a call to a registered predicate",
            "use a predicate name followed by point names in parentheses",
        )
    if expression.keywords:
        raise ParseError(
            source,
            source.strip(),
            "claim predicates do not accept keyword arguments",
            "pass named objects positionally",
        )
    predicate_name = expression.func.id
    predicate = PREDICATES.get(predicate_name)
    if predicate is None:
        raise ParseError(
            source,
            source.strip(),
            f"unknown predicate {predicate_name!r}",
            f"use one of: {', '.join(sorted(PREDICATES))}",
        )
    arguments: list[str | float] = []
    numeric_indices = (
        {"length_is": {2}, "angle_is": {3}}.get(predicate_name, set())
    )
    for index, argument in enumerate(expression.args):
        if isinstance(argument, ast.Name) and index not in numeric_indices:
            arguments.append(argument.id)
            continue
        if (
            index in numeric_indices
            and isinstance(argument, ast.Constant)
            and not isinstance(argument.value, bool)
            and isinstance(argument.value, (int, float))
        ):
            arguments.append(float(argument.value))
            continue
        if (
            index in numeric_indices
            and isinstance(argument, ast.UnaryOp)
            and isinstance(argument.op, (ast.UAdd, ast.USub))
            and isinstance(argument.operand, ast.Constant)
            and not isinstance(argument.operand.value, bool)
            and isinstance(argument.operand.value, (int, float))
        ):
            sign = -1.0 if isinstance(argument.op, ast.USub) else 1.0
            arguments.append(sign * float(argument.operand.value))
            continue
        raise ParseError(
            source,
            source.strip(),
            "claim arguments must be object names, with numeric target values "
            "for length_is and angle_is",
            "use named points and a numeric final target where required",
        )

    argument_tuple = tuple(arguments)
    minimum_arity = _MIN_CLAIM_ARITY.get(predicate_name, predicate.arity)
    if len(argument_tuple) < minimum_arity or (
        predicate_name not in ("concyclic",) and len(argument_tuple) != minimum_arity
    ):
        quantity = (
            f"at least {minimum_arity}"
            if predicate_name == "concyclic"
            else f"exactly {minimum_arity}"
        )
        raise ParseError(
            source,
            source.strip(),
            f"{predicate_name}() requires {quantity} arguments, "
            f"got {len(argument_tuple)}",
            "check the predicate's point and object order",
        )
    if predicate_name == "length_is" and argument_tuple[2] < 0:
        raise ParseError(
            source,
            source.strip(),
            "length_is() target length must be nonnegative",
            "provide a nonnegative target length",
        )
    if predicate_name == "angle_is" and not 0 <= argument_tuple[3] <= 180:
        raise ParseError(
            source,
            source.strip(),
            "angle_is() target must be in [0, 180] degrees",
            "provide a target angle between 0 and 180 degrees",
        )
    return Claim(predicate_name, argument_tuple)


def _resolve_claim_arguments(
    claim: Claim,
    objects: dict[str, ConstructedObject],
    source: str,
) -> tuple[object, ...]:
    resolved: list[ConstructedObject] = []
    for name in claim.object_names:
        try:
            resolved.append(objects[name])
        except KeyError as error:
            raise ParseError(
                source,
                source.strip(),
                f"claim references unknown object {name!r}",
                "define every referenced object in the construction program",
            ) from error

    if claim.predicate in ("length_is", "angle_is"):
        point_count = 2 if claim.predicate == "length_is" else 3
        resolved: list[object] = []
        for argument in claim.arguments:
            if isinstance(argument, float):
                resolved.append(argument)
            else:
                try:
                    value = objects[argument]
                except KeyError as error:
                    raise ParseError(
                        source,
                        source.strip(),
                        f"claim references unknown object {argument!r}",
                        "define every referenced object in the construction program",
                    ) from error
                if not isinstance(value, Point):
                    raise ParseError(
                        source,
                        source.strip(),
                        f"predicate {claim.predicate!r} expects point {argument!r}, "
                        "got a circle",
                        "reference a named point for this predicate",
                    )
                resolved.append(value)
        if len(resolved) != point_count + 1:
            raise PredicateArgumentError(
                claim.predicate,
                f"{point_count} points followed by a numeric target",
                tuple(resolved),
            )
        return tuple(resolved)

    if claim.predicate == "tangent":
        circle, start, end = resolved
        if not isinstance(circle, Circle):
            raise PredicateArgumentError(
                "tangent", "a circle name followed by two point names", tuple(resolved)
            )
        if not isinstance(start, Point) or not isinstance(end, Point):
            raise PredicateArgumentError(
                "tangent", "a circle name followed by two point names", tuple(resolved)
            )
        return circle, Line(start, end)

    for name, value in zip(claim.object_names, resolved, strict=True):
        if not isinstance(value, Point):
            raise ParseError(
                source,
                source.strip(),
                f"predicate {claim.predicate!r} expects point {name!r}, got a circle",
                "reference a named point for this predicate",
            )
    return tuple(resolved)


def _evaluate_claim(
    claim: Claim,
    objects: dict[str, ConstructedObject],
    source: str,
    tolerance: float,
) -> PredicateEvaluation:
    arguments = _resolve_claim_arguments(claim, objects, source)
    predicate = PREDICATES[claim.predicate]
    return predicate.evaluate(*arguments, tolerance=tolerance)


def evaluate_claim_on_objects(
    claim: str,
    objects: Mapping[str, ConstructedObject],
    *,
    tolerance: float = DEFAULT_TOLERANCE,
) -> PredicateEvaluation:
    """Evaluate one claim on an already constructed figure."""
    return _evaluate_claim(
        parse_claim(claim),
        dict(objects),
        claim,
        tolerance,
    )


def verify_claim(
    program: str,
    claim: str,
    n: int = 20,
    seed: int | None = 0,
    *,
    scale: float = 1.0,
    tolerance: float = DEFAULT_TOLERANCE,
    minimum_usable: int = MIN_USABLE_INSTANCES,
) -> ClaimVerificationResult:
    """Verify a claim over independently seeded construction instances.

    A claim is verified only if it passes every usable instance and at least
    ``minimum_usable`` instances are usable. Degenerate samples are counted as
    skipped, while syntax, type, and construction errors propagate.
    """
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError(f"n must be a positive integer, got {n!r}")
    if (
        isinstance(minimum_usable, bool)
        or not isinstance(minimum_usable, int)
        or minimum_usable < 1
    ):
        raise ValueError(
            f"minimum_usable must be a positive integer, got {minimum_usable!r}"
        )
    if minimum_usable > n:
        logger.info(
            "requested sample count %d is below the usable minimum %d",
            n,
            minimum_usable,
        )

    parsed_claim = parse_claim(claim)
    seed_generator = random.Random(seed)
    passed = 0
    failed = 0
    skipped_degenerate = 0
    worst_deviation: float | None = None

    for _ in range(n):
        instance_seed = seed_generator.getrandbits(64)
        try:
            objects = evaluate_program(
                program,
                seed=instance_seed,
                scale=scale,
                tolerance=tolerance,
            )
            evaluation = _evaluate_claim(
                parsed_claim, objects, claim, tolerance
            )
        except DegenerateGeometryError as error:
            skipped_degenerate += 1
            logger.debug("skipping degenerate instance: %s", error)
            continue

        if evaluation.verdict:
            passed += 1
        else:
            failed += 1
        if worst_deviation is None or evaluation.deviation > worst_deviation:
            worst_deviation = evaluation.deviation

    verified = failed == 0 and passed >= minimum_usable
    result = ClaimVerificationResult(
        claim=claim,
        requested=n,
        passed=passed,
        failed=failed,
        skipped_degenerate=skipped_degenerate,
        worst_deviation=worst_deviation,
        verified=verified,
        minimum_usable=minimum_usable,
    )
    logger.info(
        "claim=%r status=%s passed=%d failed=%d skipped_degenerate=%d",
        claim,
        result.status,
        passed,
        failed,
        skipped_degenerate,
    )
    return result
