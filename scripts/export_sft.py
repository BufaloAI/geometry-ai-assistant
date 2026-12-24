"""Export generated training families as deduplicated SFT JSONL."""

import argparse
import json
from pathlib import Path
from typing import Iterable

from scripts.program_hash import canonical_program_hash
from verify.rules import relevant_rule_descriptions


def _prompt(problem: dict[str, object]) -> str:
    givens = problem.get("givens", [])
    objects = problem.get("objects", [])
    if not isinstance(givens, list):
        givens = []
    if not isinstance(objects, list):
        objects = []
    metadata = problem.get("metadata")
    rule_name = metadata.get("rule") if isinstance(metadata, dict) else None
    seed = (
        metadata.get("instance_seed", 0)
        if isinstance(metadata, dict)
        else 0
    )
    if isinstance(seed, bool) or not isinstance(seed, int):
        seed = 0
    rule_descriptions = relevant_rule_descriptions(rule_name, seed=seed)
    return "\n".join(
        [
            "Solve this geometry problem.",
            f"Objects: {', '.join(str(item) for item in objects)}",
            f"Program:\n{problem['program']}",
            f"Givens: {', '.join(str(item) for item in givens) if givens else '(none)'}",
            f"Goal: {problem['goal']}",
            "Relevant certified rules (name: one-line statement):",
            *(f"- {description}" for description in rule_descriptions),
            "Return a JSON list of frozen proof steps.",
        ]
    )


def _problem_files(
    problems_dir: Path,
    *,
    splits: tuple[str, ...],
) -> list[Path]:
    if not problems_dir.exists():
        raise FileNotFoundError(f"problem directory does not exist: {problems_dir}")
    paths: list[Path] = []
    for path in sorted(problems_dir.rglob("*.json")):
        if path.name == "manifest.json":
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        metadata = value.get("metadata") if isinstance(value, dict) else None
        if (
            not isinstance(value, dict)
            or "program" not in value
            or "goal" not in value
            or not isinstance(metadata, dict)
            or metadata.get("category") != "synthetic"
            or not isinstance(metadata.get("family"), str)
        ):
            continue
        split = next(
            (
                parent.name
                for parent in path.parents
                if parent.name
                in {"train", "in_family_test", "held_out_test"}
            ),
            None,
        )
        if split in splits:
            paths.append(path)
    return paths


def _record(problem: dict[str, object]) -> dict[str, object]:
    steps = problem.get("steps", [])
    prompt = _prompt(problem)
    response = json.dumps(steps, sort_keys=True)
    return {
        "id": str(problem["id"]),
        "problem": str(problem.get("name", problem["id"])),
        "prompt": prompt,
        "response": response,
        "messages": [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": response},
        ],
        "program": problem["program"],
        "program_hash": canonical_program_hash(problem["program"]),
        "givens": problem.get("givens", []),
        "goal": problem["goal"],
        "steps": steps,
    }


def _fingerprint(record: dict[str, object]) -> str:
    return str(record["program_hash"])


def export_sft_jsonl(
    problems_dir: str | Path | Iterable[str | Path],
    output_path: str | Path,
    *,
    splits: tuple[str, ...] = ("train",),
) -> int:
    """Write only generated training records; hand-authored problems are excluded."""
    roots = (
        [Path(problems_dir)]
        if isinstance(problems_dir, (str, Path))
        else [Path(path) for path in problems_dir]
    )
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    seen_fingerprints: set[str] = set()
    seen_ids: set[str] = set()
    count = 0
    with output.open("w", encoding="utf-8") as handle:
        for root in roots:
            for path in _problem_files(root, splits=splits):
                problem = json.loads(path.read_text(encoding="utf-8"))
                record = _record(problem)
                fingerprint = _fingerprint(record)
                if (
                    fingerprint in seen_fingerprints
                    or record["id"] in seen_ids
                ):
                    continue
                seen_fingerprints.add(fingerprint)
                seen_ids.add(str(record["id"]))
                handle.write(json.dumps(record, sort_keys=True) + "\n")
                count += 1
    return count


export_sft = export_sft_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problems_dir", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/sft.jsonl"))
    parser.add_argument(
        "--split",
        choices=("train", "in_family_test", "held_out_test", "all"),
        default="train",
    )
    arguments = parser.parse_args()
    splits = (
        ("train", "in_family_test", "held_out_test")
        if arguments.split == "all"
        else (arguments.split,)
    )
    count = export_sft_jsonl(
        arguments.problems_dir,
        arguments.output,
        splits=splits,
    )
    print(json.dumps({"count": count, "split": arguments.split, "output": str(arguments.output)}))


if __name__ == "__main__":
    main()
