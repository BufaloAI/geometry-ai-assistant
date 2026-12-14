"""Parse geometric claims and verify them across seeded random instances."""

import ast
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
    object_names: tuple[str, ...]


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
    if not all(isinstance(argument, ast.Name) for argument in expression.args):
        raise ParseError(
            source,
            source.strip(),
            "claim arguments must be object names",
            "use identifiers such as A, B, and C",
        )

    names = tuple(
        argument.id for argument in expression.args if isinstance(argument, ast.Name)
    )
    minimum_arity = _MIN_CLAIM_ARITY.get(predicate_name, predicate.arity)
    if len(names) < minimum_arity or (
        predicate_name != "concyclic" and len(names) != minimum_arity
    ):
        quantity = (
            f"at least {minimum_arity}"
            if predicate_name == "concyclic"
            else f"exactly {minimum_arity}"
        )
        raise ParseError(
            source,
            source.strip(),
            f"{predicate_name}() requires {quantity} object names, got {len(names)}",
            "check the predicate's point and object order",
        )
    return Claim(predicate_name, names)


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
