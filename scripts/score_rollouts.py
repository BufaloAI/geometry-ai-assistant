"""Score rollout JSONL records with the geometry reward."""

import argparse
import json
from pathlib import Path
from verify.reward import reward_breakdown


def _parse_steps(record: dict[str, object]) -> list[object]:
    if isinstance(record.get("steps"), list):
        return record["steps"]
    response = record.get("response")
    if isinstance(response, str):
        parsed = json.loads(response)
        if isinstance(parsed, dict) and isinstance(parsed.get("steps"), list):
            return parsed["steps"]
        if isinstance(parsed, list):
            return parsed
    return []


def score_rollout_record(
    record: dict[str, object],
    *,
    n: int = 20,
    seed: int = 0,
) -> dict[str, object]:
    """Score a rollout record if it contains program and steps."""
    program = record.get("program")
    if not isinstance(program, str):
        raise ValueError("rollout record must contain a program string")
    raw_givens = record.get("givens", [])
    givens = (
        tuple(given for given in raw_givens if isinstance(given, str))
        if isinstance(raw_givens, list)
        else ()
    )
    goal = record.get("goal")
    steps = _parse_steps(record)
    breakdown = reward_breakdown(
        program,
        steps,
        givens=givens,
        goal=goal if isinstance(goal, str) else None,
        n=n,
        seed=seed,
    )
    return {
        "id": record.get("id"),
        "reward": breakdown.score,
        "goal_verified": breakdown.goal_verified,
        "step_fraction": breakdown.step_fraction,
        "draw_fraction": breakdown.draw_fraction,
        "unsupported_derived_fraction": (
            breakdown.unsupported_derived_fraction
        ),
        "proof_chain_fraction": breakdown.proof_chain_fraction,
        "trivial_proof": breakdown.trivial_proof,
    }


def score_rollouts(
    input_path: str | Path,
    output_path: str | Path,
    *,
    n: int = 20,
    seed: int = 0,
) -> int:
    """Score JSONL rollouts and write one JSON result per input line."""
    input_file = Path(input_path)
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with input_file.open("r", encoding="utf-8") as source, output_file.open(
        "w", encoding="utf-8"
    ) as destination:
        for line in source:
            if not line.strip():
                continue
            record = json.loads(line)
            if not isinstance(record, dict):
                raise ValueError("each rollout JSONL line must be a JSON object")
            result = score_rollout_record(record, n=n, seed=seed)
            destination.write(json.dumps(result, sort_keys=True) + "\n")
            count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/rollout_scores.jsonl"))
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    arguments = parser.parse_args()
    count = score_rollouts(
        arguments.input,
        arguments.output,
        n=arguments.n,
        seed=arguments.seed,
    )
    print(json.dumps({"count": count, "output": str(arguments.output)}))


if __name__ == "__main__":
    main()
