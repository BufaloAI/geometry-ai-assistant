"""Reward geometry programs and proof-step rollouts."""

from dataclasses import dataclass
from typing import Sequence

from errors import GeometryError
from verify.claims import verify_claim
from verify.steps import validate_steps


@dataclass(frozen=True)
class RewardBreakdown:
    """Components and total for a reward calculation."""

    goal_verified: bool
    step_fraction: float
    draw_fraction: float
    unsupported_derived_fraction: float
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
    step_fraction = (
        sum(step.valid for step in feedback) / len(feedback)
        if feedback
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
        for raw_step in steps:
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

    score = (
        0.50 * float(goal_verified)
        + 0.30 * step_fraction
        + 0.20 * draw_fraction
        - 0.50 * unsupported_fraction
    )
    score = max(0.0, min(1.0, score))
    return RewardBreakdown(
        goal_verified=goal_verified,
        step_fraction=step_fraction,
        draw_fraction=draw_fraction,
        unsupported_derived_fraction=unsupported_fraction,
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
