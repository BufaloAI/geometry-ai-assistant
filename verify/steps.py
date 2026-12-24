"""Validate proof steps against the frozen step schema."""

from collections.abc import Sequence
from dataclasses import dataclass
import logging

from errors import GeometryError, ParseError
from verify.claims import Claim, parse_claim, verify_claim
from verify.predicates import DEFAULT_TOLERANCE

logger = logging.getLogger(__name__)
_STEP_KEYS = {"id", "kind", "claim", "why", "uses", "draw"}
_OPTIONAL_STEP_KEYS = {"source"}
_STEP_KINDS = {"given", "derived", "proposed"}
_DRAW_ARITIES: dict[str, tuple[int, int | None]] = {
    "mark_parallel": (2, 2),
    "mark_equal_len": (2, 2),
    "mark_equal_angle": (2, 2),
    "mark_right": (1, 3),
    "highlight": (1, None),
    "add_line": (2, 2),
    "add_point": (1, 1),
}


@dataclass(frozen=True)
class StepFeedback:
    """Validation outcome for one step."""

    step_id: str
    valid: bool
    failing_instances: int
    worst_deviation: float | None
    passed_instances: int
    skipped_degenerate: int
    errors: tuple[str, ...]


@dataclass(frozen=True)
class StepValidationResult:
    """Ordered per-step validation feedback."""

    steps: tuple[StepFeedback, ...]

    @property
    def valid(self) -> bool:
        """Return whether every step passed schema and claim validation."""
        return all(step.valid for step in self.steps)


def _validate_draw(draw: object) -> tuple[str, ...]:
    if not isinstance(draw, list):
        return ("draw must be a list",)
    errors: list[str] = []
    for index, item in enumerate(draw):
        if not isinstance(item, dict):
            errors.append(f"draw[{index}] must be an object")
            continue
        if set(item) != {"op", "objs"}:
            errors.append(f"draw[{index}] must contain exactly op and objs")
            continue
        operation, objects = item["op"], item["objs"]
        if not isinstance(operation, str) or operation not in _DRAW_ARITIES:
            errors.append(f"draw[{index}] has unsupported operation {operation!r}")
            continue
        if (
            not isinstance(objects, list)
            or not all(isinstance(obj, str) and obj for obj in objects)
        ):
            errors.append(f"draw[{index}].objs must be a list of non-empty object IDs")
            continue
        minimum, maximum = _DRAW_ARITIES[operation]
        if len(objects) < minimum or (
            maximum is not None and len(objects) > maximum
        ):
            expected = (
                f"at least {minimum}"
                if maximum is None
                else f"between {minimum} and {maximum}"
            )
            errors.append(
                f"draw[{index}] operation {operation!r} requires {expected} object IDs"
            )
    return tuple(errors)


def _canonical_claim(source: str) -> Claim:
    return parse_claim(source)


def validate_steps(
    program: str,
    steps: Sequence[object],
    givens: Sequence[str],
    *,
    n: int = 20,
    seed: int | None = 0,
    tolerance: float = DEFAULT_TOLERANCE,
) -> StepValidationResult:
    """Validate schema, ordering, given membership, and random-instance claims."""
    if isinstance(steps, (str, bytes)):
        raise ValueError("steps must be a sequence of step objects, not text")
    if isinstance(givens, (str, bytes)) or not all(
        isinstance(given, str) for given in givens
    ):
        raise ValueError("givens must be a sequence of claim strings")

    parsed_givens: set[Claim] = set()
    given_parse_errors: list[str] = []
    for given in givens:
        try:
            parsed_givens.add(_canonical_claim(given))
        except ParseError as error:
            given_parse_errors.append(f"invalid problem given {given!r}: {error}")

    seen_ids: set[str] = set()
    feedback: list[StepFeedback] = []
    for index, raw_step in enumerate(steps):
        step_id = f"<step-{index + 1}>"
        errors: list[str] = []
        if not isinstance(raw_step, dict):
            feedback.append(
                StepFeedback(
                    step_id,
                    False,
                    1,
                    None,
                    0,
                    0,
                    ("step must be an object",),
                )
            )
            continue

        raw_id = raw_step.get("id")
        if isinstance(raw_id, str) and raw_id:
            step_id = raw_id
        else:
            errors.append("id must be a non-empty string")
        missing = _STEP_KEYS - set(raw_step)
        extra = set(raw_step) - _STEP_KEYS - _OPTIONAL_STEP_KEYS
        if missing:
            errors.append(f"missing step fields: {', '.join(sorted(missing))}")
        if extra:
            errors.append(f"unexpected step fields: {', '.join(sorted(extra))}")
        if isinstance(raw_id, str) and raw_id:
            if raw_id in seen_ids:
                errors.append(f"step id {raw_id!r} is not unique")
            seen_ids.add(raw_id)

        kind = raw_step.get("kind")
        if not isinstance(kind, str) or kind not in _STEP_KINDS:
            errors.append(f"kind must be one of {', '.join(sorted(_STEP_KINDS))}")
        claim_source = raw_step.get("claim")
        if not isinstance(claim_source, str) or not claim_source:
            errors.append("claim must be a non-empty string")
        why = raw_step.get("why")
        if not isinstance(why, str):
            errors.append("why must be a string")
        uses = raw_step.get("uses")
        if not isinstance(uses, list) or not all(
            isinstance(use, str) and use for use in uses
        ):
            errors.append("uses must be a list of non-empty step IDs")
        else:
            for use in uses:
                if use not in seen_ids or use == step_id:
                    errors.append(
                        f"uses references {use!r}, which is not an earlier step"
                    )

        source = raw_step.get("source")
        if "source" in raw_step and (
            kind != "given" or source != "construction"
        ):
            errors.append(
                "source is only valid as 'construction' on a given step"
            )
        proposed_objects: set[str] = set()
        if kind == "proposed":
            draw = raw_step.get("draw")
            if isinstance(draw, list):
                for item in draw:
                    if (
                        isinstance(item, dict)
                        and item.get("op") in {"add_point", "add_line"}
                        and isinstance(item.get("objs"), list)
                    ):
                        proposed_objects.update(
                            obj
                            for obj in item["objs"]
                            if isinstance(obj, str)
                        )
            if not proposed_objects:
                errors.append(
                    "proposed steps must add an auxiliary point or line"
                )
            later_uses_step = False
            if isinstance(raw_id, str):
                for later in steps[index + 1 :]:
                    if not isinstance(later, dict):
                        continue
                    later_uses = later.get("uses")
                    if isinstance(later_uses, list) and raw_id in later_uses:
                        later_uses_step = True
                        break
            if not uses or not later_uses_step:
                errors.append(
                    "proposed steps must be supported and used by a later step"
                )

        errors.extend(_validate_draw(raw_step.get("draw")))
        parsed_claim: Claim | None = None
        if isinstance(claim_source, str) and claim_source:
            try:
                parsed_claim = _canonical_claim(claim_source)
            except ParseError as error:
                errors.append(str(error))

        if kind == "proposed" and parsed_claim is not None:
            if not proposed_objects <= set(parsed_claim.object_names):
                errors.append(
                    "proposed claim must refer to its added auxiliary objects"
                )
            later_uses_objects = False
            if isinstance(raw_id, str) and proposed_objects:
                for later in steps[index + 1 :]:
                    if not isinstance(later, dict):
                        continue
                    later_uses = later.get("uses")
                    later_claim = later.get("claim")
                    if (
                        not isinstance(later_uses, list)
                        or raw_id not in later_uses
                        or not isinstance(later_claim, str)
                    ):
                        continue
                    try:
                        later_parsed = _canonical_claim(later_claim)
                    except ParseError:
                        continue
                    if proposed_objects <= set(later_parsed.object_names):
                        later_uses_objects = True
                        break
            if not later_uses_objects:
                errors.append(
                    "a later step must use the proposed auxiliary objects"
                )

        if (
            kind == "given"
            and source != "construction"
            and parsed_claim is not None
        ):
            if parsed_claim not in parsed_givens:
                errors.append("given step claim does not match any problem given")
            errors.extend(given_parse_errors)

        failing_instances = 0
        passed_instances = 0
        skipped_degenerate = 0
        worst_deviation: float | None = None
        if parsed_claim is not None:
            try:
                result = verify_claim(
                    program,
                    claim_source,
                    n=n,
                    seed=None if seed is None else seed + index,
                    tolerance=tolerance,
                )
            except GeometryError as error:
                errors.append(f"claim could not be evaluated: {error}")
            else:
                failing_instances = result.failed
                passed_instances = result.passed
                skipped_degenerate = result.skipped_degenerate
                worst_deviation = result.worst_deviation
                if result.failed:
                    errors.append(
                        f"claim failed on {result.failed} of {result.requested} instances"
                    )
                elif not result.verified:
                    errors.append(
                        f"claim is inconclusive: only {result.usable} usable "
                        f"instances (requires {result.minimum_usable})"
                    )

        feedback.append(
            StepFeedback(
                step_id,
                not errors,
                failing_instances,
                worst_deviation,
                passed_instances,
                skipped_degenerate,
                tuple(errors),
            )
        )
    result = StepValidationResult(tuple(feedback))
    logger.info("step validation valid=%s steps=%d", result.valid, len(result.steps))
    return result
