"""Evaluate geometry proofs on in-family and held-out-family test sets."""

import argparse
import json
import random
from pathlib import Path
import re
from typing import Any

from errors import GeometryError
from verify.claims import parse_claim, verify_claim
from verify.rules import RULES
from verify.solve import ModelClient, OpenAICompatibleClient, solve_problem
from verify.steps import validate_steps

_TEST_SPLITS = ("in_family_test", "held_out_test")
_RULE_NAMES = {rule.name for rule in RULES}
_RULE_PREFIX = re.compile(r"^\s*rule:\s+([A-Za-z0-9_]+)(?:\s|$)")


def _read_split(root: Path, split: str) -> list[tuple[Path, dict[str, Any]]]:
    directory = root / split
    if not directory.is_dir():
        raise FileNotFoundError(f"test split does not exist: {directory}")
    problems: list[tuple[Path, dict[str, Any]]] = []
    for path in sorted(directory.rglob("*.json")):
        if path.name == "manifest.json":
            continue
        problem = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(problem, dict):
            raise ValueError(f"problem file must contain an object: {path}")
        if not all(
            isinstance(problem.get(key), str)
            for key in ("program", "goal")
        ):
            raise ValueError(f"problem file is missing program or goal: {path}")
        problems.append((path, problem))
    if not problems:
        raise ValueError(f"test split contains no problem files: {directory}")
    return problems


def _rule_name_is_valid(step: object) -> bool:
    if not isinstance(step, dict) or step.get("kind") != "derived":
        return False
    why = step.get("why")
    if not isinstance(why, str):
        return False
    match = _RULE_PREFIX.match(why)
    return match is not None and match.group(1) in _RULE_NAMES


def _is_trivial_proof(steps: tuple[object, ...], goal: str) -> bool:
    if len(steps) != 1 or not isinstance(steps[0], dict):
        return False
    step = steps[0]
    source = step.get("claim")
    if not isinstance(source, str) or step.get("uses") != []:
        return False
    try:
        return parse_claim(source) == parse_claim(goal)
    except GeometryError:
        return False


def _new_counts() -> dict[str, int]:
    return {
        "problems": 0,
        "verified_goals": 0,
        "verified_steps": 0,
        "steps": 0,
        "trivial_proofs": 0,
        "valid_rule_names": 0,
        "derived_steps": 0,
        "valid_draws": 0,
        "draws": 0,
    }


def _metrics(counts: dict[str, int]) -> dict[str, int | float]:
    return {
        **counts,
        "goal_accuracy": (
            counts["verified_goals"] / counts["problems"]
            if counts["problems"]
            else 0.0
        ),
        "verified_step_fraction": (
            counts["verified_steps"] / counts["steps"]
            if counts["steps"]
            else 0.0
        ),
        "trivial_proof_rate": (
            counts["trivial_proofs"] / counts["problems"]
            if counts["problems"]
            else 0.0
        ),
        "rule_name_validity": (
            counts["valid_rule_names"] / counts["derived_steps"]
            if counts["derived_steps"]
            else 0.0
        ),
        "draw_validity": (
            counts["valid_draws"] / counts["draws"]
            if counts["draws"]
            else 0.0
        ),
    }


def evaluate_model(
    problems_dir: str | Path,
    *,
    client: ModelClient | None = None,
    baseline: bool = False,
    retry_cap: int = 0,
    n: int = 20,
    seed: int = 0,
    limit_per_split: int | None = None,
) -> dict[str, object]:
    """Run baseline or endpoint evaluation over both required test splits."""
    root = Path(problems_dir)
    if limit_per_split is not None and (
        isinstance(limit_per_split, bool)
        or not isinstance(limit_per_split, int)
        or limit_per_split < 1
    ):
        raise ValueError("limit_per_split must be a positive integer")
    if not baseline and client is None:
        client = OpenAICompatibleClient()

    split_counts: dict[str, dict[str, int]] = {}
    combined = _new_counts()
    for split_index, split in enumerate(_TEST_SPLITS):
        problems = _read_split(root, split)
        if limit_per_split is not None and len(problems) > limit_per_split:
            problems = random.Random(seed + split_index).sample(
                problems,
                limit_per_split,
            )
        counts = _new_counts()
        for problem_index, (_, problem) in enumerate(problems):
            problem_seed = seed + split_index * 1_000_003 + problem_index
            if baseline:
                raw_steps = problem.get("steps")
                if not isinstance(raw_steps, list):
                    raise ValueError(
                        f"baseline problem {problem.get('id')!r} has no steps"
                    )
                steps = tuple(raw_steps)
            else:
                if client is None:
                    raise RuntimeError("model client was not initialized")
                result = solve_problem(
                    problem,
                    client,
                    retry_cap=retry_cap,
                    n=n,
                    seed=problem_seed,
                )
                steps = result.final_steps

            givens = problem.get("givens", [])
            if not isinstance(givens, list) or not all(
                isinstance(given, str) for given in givens
            ):
                raise ValueError(
                    f"problem {problem.get('id')!r} has invalid givens"
                )
            program = problem["program"]
            validation = validate_steps(
                program,
                steps,
                givens,
                n=n,
                seed=problem_seed,
            )
            try:
                goal_verified = verify_claim(
                    program,
                    problem["goal"],
                    n=n,
                    seed=problem_seed,
                ).verified
            except GeometryError:
                goal_verified = False

            if baseline and (not validation.valid or not goal_verified):
                raise ValueError(
                    f"baseline proof failed for problem {problem.get('id')!r}"
                )

            counts["problems"] += 1
            counts["verified_goals"] += int(goal_verified)
            counts["trivial_proofs"] += int(
                _is_trivial_proof(steps, problem["goal"])
            )
            counts["verified_steps"] += sum(
                int(feedback.valid) for feedback in validation.steps
            )
            counts["steps"] += len(validation.steps)
            for step in steps:
                if isinstance(step, dict) and step.get("kind") == "derived":
                    counts["derived_steps"] += 1
                    counts["valid_rule_names"] += int(
                        _rule_name_is_valid(step)
                    )
            for feedback in validation.steps:
                counts["draws"] += 1
                draw_failed = any(
                    "draw" in error.lower()
                    or "unsupported operation" in error.lower()
                    for error in feedback.errors
                )
                counts["valid_draws"] += int(not draw_failed)

        split_counts[split] = counts
        for key, value in counts.items():
            combined[key] += value

    return {
        "mode": "baseline" if baseline else "model",
        "seed": seed,
        "splits": {
            split: _metrics(counts)
            for split, counts in split_counts.items()
        },
        "overall": _metrics(combined),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problems_dir", type=Path, nargs="?", default=Path("data/synthetic"))
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--base-url")
    parser.add_argument("--api-key")
    parser.add_argument("--model")
    parser.add_argument("--retry-cap", type=int, default=0)
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--limit-per-split", type=int)
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    client = None
    if not arguments.baseline:
        client = OpenAICompatibleClient(
            base_url=arguments.base_url,
            api_key=arguments.api_key,
            model=arguments.model,
        )
    report = evaluate_model(
        arguments.problems_dir,
        client=client,
        baseline=arguments.baseline,
        retry_cap=arguments.retry_cap,
        n=arguments.n,
        seed=arguments.seed,
        limit_per_split=arguments.limit_per_split,
    )
    rendered = json.dumps(report, indent=2, sort_keys=True)
    if arguments.output is not None:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
