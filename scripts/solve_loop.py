"""CLI for the OpenAI-compatible geometry solve loop."""

import argparse
import json
from pathlib import Path

from verify.solve import OpenAICompatibleClient, solve_problem


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problem", type=Path)
    parser.add_argument("--base-url")
    parser.add_argument("--api-key")
    parser.add_argument("--model")
    parser.add_argument("--retry-cap", type=int, default=4)
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--log",
        type=Path,
        default=Path("data/solve_attempts.jsonl"),
    )
    arguments = parser.parse_args()

    problem = json.loads(arguments.problem.read_text(encoding="utf-8"))
    client = OpenAICompatibleClient(
        base_url=arguments.base_url,
        api_key=arguments.api_key,
        model=arguments.model,
    )
    result = solve_problem(
        problem,
        client,
        retry_cap=arguments.retry_cap,
        n=arguments.n,
        seed=arguments.seed,
        log_path=arguments.log,
    )
    print(
        json.dumps(
            {
                "status": result.status,
                "attempt_count": len(result.attempts),
                "final_steps": list(result.final_steps),
                "attempts": [
                    {
                        "attempt": attempt.attempt,
                        "status": attempt.status,
                        "score": attempt.score,
                        "feedback": [
                            {
                                "step_id": item.step_id,
                                "deviation": item.deviation,
                                "failing_instances": item.failing_instances,
                                "counterexamples": list(item.counterexamples),
                                "errors": list(item.errors),
                            }
                            for item in attempt.feedback
                        ],
                    }
                    for attempt in result.attempts
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
