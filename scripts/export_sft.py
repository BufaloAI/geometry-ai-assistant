"""Export verified geometry problems as SFT JSONL."""

import argparse
import json
from pathlib import Path


def _prompt(problem: dict[str, object]) -> str:
    givens = problem.get("givens", [])
    return "\n".join(
        (
            "Solve this geometry problem.",
            f"Objects: {', '.join(problem.get('objects', []))}",
            f"Program:\n{problem['program']}",
            f"Givens: {', '.join(givens) if givens else '(none)'}",
            f"Goal: {problem['goal']}",
            "Return a JSON list of frozen proof steps.",
        )
    )


def _problem_files(problems_dir: Path) -> list[Path]:
    paths: list[Path] = []
    for path in sorted(problems_dir.rglob("*.json")):
        if path.name == "manifest.json":
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and "program" in value and "goal" in value:
            paths.append(path)
    return paths


def export_sft_jsonl(
    problems_dir: str | Path,
    output_path: str | Path,
) -> int:
    """Write one SFT record per JSON problem file."""
    root = Path(problems_dir)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    count = 0
    with output.open("w", encoding="utf-8") as handle:
        for path in _problem_files(root):
            problem = json.loads(path.read_text(encoding="utf-8"))
            problem_id = str(problem["id"])
            if problem_id in seen:
                continue
            seen.add(problem_id)
            steps = problem.get("steps", [])
            record = {
                "id": problem_id,
                "problem": str(problem.get("name", problem_id)),
                "prompt": _prompt(problem),
                "response": json.dumps(steps, sort_keys=True),
                "messages": [
                    {"role": "user", "content": _prompt(problem)},
                    {
                        "role": "assistant",
                        "content": json.dumps(steps, sort_keys=True),
                    },
                ],
                "program": problem["program"],
                "givens": problem.get("givens", []),
                "goal": problem["goal"],
                "steps": steps,
            }
            handle.write(json.dumps(record, sort_keys=True) + "\n")
            count += 1
    return count


export_sft = export_sft_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problems_dir", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/sft.jsonl"))
    arguments = parser.parse_args()
    count = 0
    if len(arguments.problems_dir) == 1:
        count = export_sft_jsonl(arguments.problems_dir[0], arguments.output)
    else:
        output = arguments.output
        output.parent.mkdir(parents=True, exist_ok=True)
        seen: set[str] = set()
        with output.open("w", encoding="utf-8") as handle:
            for directory in arguments.problems_dir:
                for path in _problem_files(directory):
                    problem = json.loads(path.read_text(encoding="utf-8"))
                    problem_id = str(problem["id"])
                    if problem_id in seen:
                        continue
                    seen.add(problem_id)
                    steps = problem.get("steps", [])
                    record = {
                        "id": problem_id,
                        "problem": str(problem.get("name", problem_id)),
                        "prompt": _prompt(problem),
                        "response": json.dumps(steps, sort_keys=True),
                        "messages": [
                            {"role": "user", "content": _prompt(problem)},
                            {
                                "role": "assistant",
                                "content": json.dumps(steps, sort_keys=True),
                            },
                        ],
                        "program": problem["program"],
                        "givens": problem.get("givens", []),
                        "goal": problem["goal"],
                        "steps": steps,
                    }
                    handle.write(json.dumps(record, sort_keys=True) + "\n")
                    count += 1
    print(json.dumps({"count": count, "output": str(arguments.output)}))


if __name__ == "__main__":
    main()
