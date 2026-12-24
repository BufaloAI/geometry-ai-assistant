"""Reward geometry programs and proof-step rollouts."""

from dataclasses import dataclass
from typing import Sequence

from errors import GeometryError
from verify.claims import parse_claim, verify_claim
from verify.steps import validate_steps


@dataclass(frozen=True)
class RewardBreakdown:
    """Components and total for a reward calculation."""

    goal_verified: bool
    step_fraction: float
    draw_fraction: float
    unsupported_derived_fraction: float
    proof_chain_fraction: float
    trivial_proof: bool
    score: float


def _is_draw_error(error: str) -> bool:
    lowered = error.lower()
    return "draw" in lowered or "unsupported operation" in lowered


def reward_breakdown(
    program: str,
    steps: Sequence[object],
    *,
    givens: Sequence[str] = (),
    goal: str | None = None,
    n: int = 20,
    seed: int | None = 0,
) -> RewardBreakdown:
    """Score goal verification, step validity, and draw validity."""
    if isinstance(steps, (str, bytes)):
        raise ValueError("steps must be a sequence of step objects")
    if isinstance(givens, (str, bytes)) or not all(
        isinstance(given, str) for given in givens
    ):
        raise ValueError("givens must be a sequence of claim strings")

    validation = validate_steps(
        program,
        steps,
        givens,
        n=n,
        seed=seed,
    )
    feedback = validation.steps
    normalized_steps = list(steps)
    if len(normalized_steps) != len(feedback):
        raise RuntimeError("step validation returned inconsistent feedback")

    supported: list[bool] = []
    for raw_step in normalized_steps:
        if not isinstance(raw_step, dict):
            supported.append(False)
            continue
        kind = raw_step.get("kind")
        uses = raw_step.get("uses")
        supported.append(
            kind == "given"
            or (
                kind in {"derived", "proposed"}
                and isinstance(uses, list)
                and bool(uses)
            )
        )
    step_fraction = (
        sum(
            step.valid and has_support
            for step, has_support in zip(feedback, supported, strict=True)
        )
        / len(feedback)
        if feedback
        else 0.0
    )

    proof_steps = [
        step
        for step in normalized_steps
        if isinstance(step, dict) and step.get("kind") != "given"
    ]
    proof_chain_fraction = (
        sum(
            isinstance(step.get("uses"), list) and bool(step["uses"])
            for step in proof_steps
        )
        / len(proof_steps)
        if proof_steps
        else 0.0
    )

    draw_checks: list[bool] = []
    for step in feedback:
        draw_checks.append(not any(_is_draw_error(error) for error in step.errors))
    draw_fraction = (
        sum(draw_checks) / len(draw_checks)
        if draw_checks
        else 1.0
    )

    derived_claims: list[str] = []
    if isinstance(steps, Sequence):
        for raw_step in normalized_steps:
            if not isinstance(raw_step, dict):
                continue
            if raw_step.get("kind") == "derived":
                claim = raw_step.get("claim")
                if isinstance(claim, str) and claim:
                    derived_claims.append(claim)

    unsupported = 0
    for claim in derived_claims:
        try:
            result = verify_claim(program, claim, n=n, seed=seed)
        except GeometryError:
            unsupported += 1
        else:
            if not result.verified:
                unsupported += 1
    unsupported_fraction = (
        unsupported / len(derived_claims)
        if derived_claims
        else 0.0
    )

    if goal is None:
        goal = derived_claims[-1] if derived_claims else None
    goal_verified = False
    if goal:
        try:
            goal_result = verify_claim(program, goal, n=n, seed=seed)
        except GeometryError:
            goal_verified = False
        else:
            goal_verified = goal_result.verified

    trivial_proof = False
    if goal:
        try:
            goal_claim = parse_claim(goal)
        except GeometryError:
            goal_claim = None
        if len(normalized_steps) == 1 and isinstance(normalized_steps[0], dict):
            only_step = normalized_steps[0]
            claim_source = only_step.get("claim")
            try:
                only_claim = (
                    parse_claim(claim_source)
                    if isinstance(claim_source, str)
                    else None
                )
            except GeometryError:
                only_claim = None
            trivial_proof = (
                only_claim is not None
                and only_claim == goal_claim
                and only_step.get("uses") == []
            )

    score = (
        0.35 * float(goal_verified)
        + 0.30 * step_fraction
        + 0.15 * draw_fraction
        + 0.20 * proof_chain_fraction
        - 0.50 * unsupported_fraction
        - 0.50 * float(trivial_proof)
    )
    score = max(0.0, min(1.0, score))
    return RewardBreakdown(
        goal_verified=goal_verified,
        step_fraction=step_fraction,
        draw_fraction=draw_fraction,
        unsupported_derived_fraction=unsupported_fraction,
        proof_chain_fraction=proof_chain_fraction,
        trivial_proof=trivial_proof,
        score=score,
    )


def reward(
    program: str,
    steps: Sequence[object],
    *,
    givens: Sequence[str] = (),
    goal: str | None = None,
    n: int = 20,
    seed: int | None = 0,
) -> float:
    """Return a scalar rollout score in [0, 1]."""
    return reward_breakdown(
        program,
        steps,
        givens=givens,
        goal=goal,
        n=n,
        seed=seed,
    ).score
