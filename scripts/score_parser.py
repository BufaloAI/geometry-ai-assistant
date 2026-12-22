"""Score parsed problem predictions against semantic construction verification."""

from dataclasses import dataclass
import json
import logging
from pathlib import Path

from dsl.evaluate import evaluate_program
from scripts.problem_spec import ProblemSpecError, load_problem_spec
from verify.claims import verify_claim

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProblemScore:
    """Four semantic checks for one predicted problem spec."""

    problem_id: str
    parses: bool
    builds_figure: bool
    goal_verified: bool
    givens_verified: bool
    failures: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return (
            self.parses
            and self.builds_figure
            and self.goal_verified
            and self.givens_verified
        )

    @property
    def spec_parses(self) -> bool:
        return self.parses

    @property
    def figure_builds(self) -> bool:
        return self.builds_figure

    @property
    def goal_verifies(self) -> bool:
        return self.goal_verified

    @property
    def givens_verify(self) -> bool:
        return self.givens_verified


@dataclass(frozen=True)
class ParserScoreReport:
    """Aggregate and per-problem parser scores."""

    results: tuple[ProblemScore, ...]

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def passed(self) -> int:
        return sum(result.passed for result in self.results)

    @property
    def failed(self) -> int:
        return self.total - self.passed


def score_problem(
    gold: object,
    predicted: object,
    *,
    n: int = 20,
    seed: int = 0,
) -> ProblemScore:
    """Score one gold spec against a predicted spec or spec path."""
    try:
        gold_spec = (
            load_problem_spec(gold)
            if not isinstance(gold, str)
            else load_problem_spec(gold)
        )
    except ProblemSpecError as error:
        return ProblemScore(
            "<gold>",
            False,
            False,
            False,
            False,
            (f"gold spec: {error}",),
        )

    problem_id = getattr(gold_spec, "goal", "<unknown>")
    if hasattr(gold, "get") and isinstance(gold, dict):
        problem_id = gold.get("id", problem_id)
    if hasattr(gold, "stem"):
        problem_id = gold.stem

    try:
        predicted_spec = load_problem_spec(predicted)
    except ProblemSpecError as error:
        return ProblemScore(
            str(problem_id),
            False,
            False,
            False,
            False,
            (f"predicted spec: {error}",),
        )

    failures: list[str] = []
    try:
        evaluate_program(predicted_spec.program, seed=seed)
    except Exception as error:
        failures.append(f"program build failed: {error}")
        return ProblemScore(
            str(problem_id),
            True,
            False,
            False,
            False,
            tuple(failures),
        )

    goal_result = verify_claim(
        predicted_spec.program,
        gold_spec.goal,
        n=n,
        seed=seed,
    )
    if not goal_result.verified:
        failures.append(
            f"gold goal failed: {gold_spec.goal} "
            f"(passed={goal_result.passed}, failed={goal_result.failed}, "
            f"status={goal_result.status})"
        )

    givens_failed: list[str] = []
    for given in gold_spec.givens:
        result = verify_claim(
            predicted_spec.program,
            given,
            n=n,
            seed=seed,
        )
        if not result.verified:
            givens_failed.append(
                f"{given} (passed={result.passed}, failed={result.failed}, "
                f"status={result.status})"
            )
    if givens_failed:
        failures.append("gold givens failed: " + "; ".join(givens_failed))

    return ProblemScore(
        str(problem_id),
        True,
        True,
        goal_result.verified,
        not givens_failed,
        tuple(failures),
    )


def score_specs(
    gold_specs: object,
    predicted_specs: object,
    *,
    n: int = 20,
    seed: int = 0,
) -> ParserScoreReport:
    """Score two directories or mappings of specs by problem ID/path stem."""
    gold_dir = gold_specs if isinstance(gold_specs, (str, Path)) else None
    predicted_dir = predicted_specs if isinstance(predicted_specs, (str, Path)) else None

    if gold_dir is not None:
        gold_paths = sorted(
            Path(gold_dir).glob("*.json"),
            key=lambda path: path.stem,
        )
        predicted_root = (
            Path(predicted_dir) if predicted_dir is not None else Path("")
        )
        results: list[ProblemScore] = []
        for gold_path in gold_paths:
            predicted_path = predicted_root / gold_path.name
            if predicted_path.exists():
                results.append(
                    score_problem(gold_path, predicted_path, n=n, seed=seed)
                )
            else:
                results.append(
                    ProblemScore(
                        gold_path.stem,
                        False,
                        False,
                        False,
                        False,
                        ("predicted spec missing",),
                    )
                )
        return ParserScoreReport(tuple(results))

    if isinstance(gold_specs, dict) and isinstance(predicted_specs, dict):
        results = []
        for problem_id in sorted(gold_specs):
            gold = gold_specs[problem_id]
            predicted = predicted_specs.get(problem_id)
            if predicted is None:
                results.append(
                    ProblemScore(
                        str(problem_id),
                        False,
                        False,
                        False,
                        False,
                        ("predicted spec missing",),
                    )
                )
            else:
                result = score_problem(gold, predicted, n=n, seed=seed)
                results.append(
                    ProblemScore(
                        str(problem_id),
                        result.parses,
                        result.builds_figure,
                        result.goal_verified,
                        result.givens_verified,
                        result.failures,
                    )
                )
        return ParserScoreReport(tuple(results))

    raise TypeError("gold_specs and predicted_specs must be directories or mappings")


def score_parser(
    gold_specs: object,
    predicted_specs: object,
    *,
    n: int = 20,
    seed: int = 0,
) -> ParserScoreReport:
    """Backward-readable name for the parser scoring entry point."""
    return score_specs(gold_specs, predicted_specs, n=n, seed=seed)


score_predicted_specs = score_specs


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gold_specs", type=Path)
    parser.add_argument("predicted_specs", type=Path)
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    arguments = parser.parse_args()

    report = score_specs(
        arguments.gold_specs,
        arguments.predicted_specs,
        n=arguments.n,
        seed=arguments.seed,
    )
    print(
        json.dumps(
            {
                "total": report.total,
                "passed": report.passed,
                "failed": report.failed,
                "results": [
                    {
                        "problem": result.problem_id,
                        "parses": result.parses,
                        "builds_figure": result.builds_figure,
                        "goal_verified": result.goal_verified,
                        "givens_verified": result.givens_verified,
                        "passed": result.passed,
                        "failures": list(result.failures),
                    }
                    for result in report.results
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
