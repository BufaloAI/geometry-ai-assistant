"""Measure random-verifier acceptance of deliberately perturbed true claims."""

import argparse
from dataclasses import dataclass
import json
import logging
from pathlib import Path

from dsl.evaluate import evaluate_program
from errors import GeometryError
from geometry.primitives import Point
from verify.claims import Claim, parse_claim, verify_claim
from verify.predicates import DEFAULT_TOLERANCE, PREDICATES

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class CategoryStats:
    """Attempt and false-accept counts for one mutation category."""

    attempts: int
    false_accepts: int

    @property
    def false_accept_rate(self) -> float:
        """Return the false-accept fraction, or zero when no attempts exist."""
        return self.false_accepts / self.attempts if self.attempts else 0.0


@dataclass(frozen=True)
class SabotageReport:
    """Aggregate verifier results for generated false-claim perturbations."""

    categories: dict[str, CategoryStats]

    @property
    def attempts(self) -> int:
        """Return the total number of perturbed claims tested."""
        return sum(category.attempts for category in self.categories.values())

    @property
    def false_accepts(self) -> int:
        """Return how many perturbed claims were accepted as verified."""
        return sum(category.false_accepts for category in self.categories.values())

    @property
    def false_accept_rate(self) -> float:
        """Return the overall false-accept fraction."""
        return self.false_accepts / self.attempts if self.attempts else 0.0


def _render_claim(predicate: str, arguments: tuple[str | float, ...]) -> str:
    rendered = (value if isinstance(value, str) else repr(value) for value in arguments)
    return f"{predicate}({', '.join(rendered)})"


def _canonical_claim(claim: Claim) -> tuple[object, ...]:
    arguments = claim.arguments
    if claim.predicate in {"collinear", "concyclic"}:
        return claim.predicate, tuple(sorted(arguments))
    if claim.predicate in {"parallel", "perp", "eq_len"}:
        lines = (tuple(sorted(arguments[:2])), tuple(sorted(arguments[2:])))
        return claim.predicate, tuple(sorted(lines))
    if claim.predicate == "length_is":
        return claim.predicate, tuple(sorted(arguments[:2])), arguments[2]
    if claim.predicate == "angle_is":
        return claim.predicate, arguments[1], tuple(sorted((arguments[0], arguments[2]))), arguments[3]
    if claim.predicate == "eq_angle":
        first = (arguments[1], tuple(sorted((arguments[0], arguments[2]))))
        second = (arguments[4], tuple(sorted((arguments[3], arguments[5]))))
        return claim.predicate, tuple(sorted((first, second)))
    if claim.predicate == "tangent":
        return claim.predicate, arguments[0], tuple(sorted(arguments[1:]))
    return claim.predicate, arguments


def _mutations(
    claim: Claim, point_names: tuple[str, ...]
) -> dict[str, set[str]]:
    mutations: dict[str, set[str]] = {
        "swap_points": set(),
        "change_vertex": set(),
        "swap_predicate": set(),
    }
    arguments = claim.arguments

    for left in range(len(arguments)):
        if not isinstance(arguments[left], str):
            continue
        for right in range(left + 1, len(arguments)):
            if not isinstance(arguments[right], str):
                continue
            if claim.predicate in {"collinear", "concyclic"}:
                continue
            swapped = list(arguments)
            swapped[left], swapped[right] = swapped[right], swapped[left]
            if _canonical_claim(claim) == _canonical_claim(
                Claim(claim.predicate, tuple(swapped))
            ):
                continue
            mutations["swap_points"].add(
                _render_claim(claim.predicate, tuple(swapped))
            )

    vertex_indices = {
        "angle_is": (1,),
        "eq_angle": (1, 4),
    }.get(claim.predicate, ())
    for index in vertex_indices:
        current_vertex = arguments[index]
        for point_name in point_names:
            if point_name == current_vertex:
                continue
            changed = list(arguments)
            changed[index] = point_name
            mutations["change_vertex"].add(
                _render_claim(claim.predicate, tuple(changed))
            )

    for name, predicate in PREDICATES.items():
        if name != claim.predicate and predicate.arity == len(arguments):
            mutations["swap_predicate"].add(_render_claim(name, arguments))

    return mutations


def run_sabotage(
    problems_dir: Path,
    *,
    n: int = 20,
    seed: int = 0,
    tolerance: float = DEFAULT_TOLERANCE,
) -> SabotageReport:
    """Test point, vertex, and predicate perturbations of verified problem claims."""
    counts = {
        name: [0, 0]
        for name in ("swap_points", "change_vertex", "swap_predicate")
    }
    problem_files = sorted(problems_dir.glob("*.json"))
    if not problem_files:
        raise ValueError(f"no JSON problems found in {problems_dir}")

    attempt_index = 0
    for path in problem_files:
        problem = json.loads(path.read_text(encoding="utf-8"))
        program = problem["program"]
        figure = evaluate_program(program, seed=seed)
        point_names = tuple(
            name for name, value in figure.items() if isinstance(value, Point)
        )
        claim_sources = {
            step["claim"] for step in problem["steps"]
        } | {problem["goal"]}
        for source in sorted(claim_sources):
            parsed = parse_claim(source)
            original = verify_claim(
                program, source, n=n, seed=seed, tolerance=tolerance
            )
            if not original.verified:
                raise ValueError(
                    f"baseline claim {source!r} in {path.name} is "
                    f"{original.status}, not verified"
                )

            for category, candidates in _mutations(parsed, point_names).items():
                for mutated in sorted(candidates):
                    counts[category][0] += 1
                    try:
                        result = verify_claim(
                            program,
                            mutated,
                            n=n,
                            seed=seed + attempt_index + 1,
                            tolerance=tolerance,
                        )
                    except GeometryError:
                        result = None
                    if result is not None and result.verified:
                        counts[category][1] += 1
                    attempt_index += 1

    report = SabotageReport(
        {
            name: CategoryStats(attempts, false_accepts)
            for name, (attempts, false_accepts) in counts.items()
        }
    )
    logger.info(
        "False-accept rate: %d/%d (%.2f%%)",
        report.false_accepts,
        report.attempts,
        report.false_accept_rate * 100,
    )
    for name, stats in report.categories.items():
        logger.info(
            "%s: %d/%d (%.2f%%)",
            name,
            stats.false_accepts,
            stats.attempts,
            stats.false_accept_rate * 100,
        )
    return report


def main() -> None:
    """Run sabotage measurements for the repository's JSON problem set."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--problems-dir",
        type=Path,
        default=Path(__file__).parents[1] / "problems",
    )
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("verify.claims").setLevel(logging.WARNING)
    logging.getLogger("verify.predicates").setLevel(logging.WARNING)
    run_sabotage(arguments.problems_dir, n=arguments.n, seed=arguments.seed)


if __name__ == "__main__":
    main()
