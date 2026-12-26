"""Remove synthetic proof steps not needed to derive their goal."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from verify.steps import validate_steps


def _reachable_steps(problem: dict[str, object]) -> tuple[list[dict[str, object]], set[str]]:
    raw_steps = problem.get("steps")
    goal = problem.get("goal")
    if not isinstance(raw_steps, list) or not isinstance(goal, str):
        raise ValueError("problem must have a steps list and goal claim")

    steps: list[dict[str, object]] = []
    steps_by_id: dict[str, dict[str, object]] = {}
    goal_ids: list[str] = []
    for raw_step in raw_steps:
        if not isinstance(raw_step, dict):
            raise ValueError("proof steps must be objects")
        step_id = raw_step.get("id")
        claim = raw_step.get("claim")
        uses = raw_step.get("uses")
        if (
            not isinstance(step_id, str)
            or not step_id
            or not isinstance(claim, str)
            or not isinstance(uses, list)
            or not all(isinstance(use, str) and use for use in uses)
        ):
            raise ValueError("proof steps must have an id, claim, and uses list")
        if step_id in steps_by_id:
            raise ValueError(f"duplicate proof step ID {step_id!r}")
        steps.append(raw_step)
        steps_by_id[step_id] = raw_step
        if claim == goal:
            goal_ids.append(step_id)

    if not goal_ids:
        raise ValueError("proof does not contain a step matching its goal")
    reachable: set[str] = set()
    pending = [goal_ids[-1]]
    while pending:
        step_id = pending.pop()
        if step_id in reachable:
            continue
        step = steps_by_id.get(step_id)
        if step is None:
            raise ValueError(f"proof references unknown step ID {step_id!r}")
        reachable.add(step_id)
        pending.extend(step["uses"])
    return steps, reachable


def _pruned_problem(
    problem: dict[str, object],
) -> tuple[dict[str, object], int, int]:
    steps, reachable = _reachable_steps(problem)
    retained = [step for step in steps if step["id"] in reachable]
    id_map = {
        str(step["id"]): f"s{index + 1}"
        for index, step in enumerate(retained)
    }
    pruned_steps: list[dict[str, object]] = []
    for step in retained:
        updated = dict(step)
        updated["id"] = id_map[str(step["id"])]
        updated["uses"] = [id_map[use] for use in step["uses"]]
        pruned_steps.append(updated)

    updated_problem = dict(problem)
    updated_problem["steps"] = pruned_steps
    updated_problem["givens"] = [
        step["claim"]
        for step in pruned_steps
        if step["kind"] == "given" and step.get("source") != "construction"
    ]
    return updated_problem, len(steps) - len(pruned_steps), len(steps)


def prune_dataset(
    problems_dir: str | Path,
    *,
    n: int = 20,
    seed: int = 2026,
) -> dict[str, object]:
    """Prune each generated proof, validate it, and refresh its manifest."""
    root = Path(problems_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"problem directory does not exist: {root}")

    pending_writes: list[tuple[Path, dict[str, object], bytes]] = []
    before_lengths: Counter[str] = Counter()
    after_lengths: Counter[str] = Counter()
    family_counts: dict[str, dict[str, int]] = {}

    for path in sorted(root.rglob("*.json")):
        if path.name == "manifest.json":
            continue
        problem = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(problem, dict):
            continue
        metadata = problem.get("metadata")
        if (
            not isinstance(metadata, dict)
            or metadata.get("category") != "synthetic"
            or not isinstance(metadata.get("family"), str)
        ):
            continue

        updated, removed_count, original_count = _pruned_problem(problem)
        program = updated.get("program")
        givens = updated.get("givens")
        steps = updated.get("steps")
        if (
            not isinstance(program, str)
            or not isinstance(givens, list)
            or not all(isinstance(given, str) for given in givens)
            or not isinstance(steps, list)
        ):
            raise ValueError(f"generated problem has invalid proof fields: {path}")
        instance_seed = metadata.get("instance_seed", seed)
        if isinstance(instance_seed, bool) or not isinstance(instance_seed, int):
            instance_seed = seed
        validation = validate_steps(program, steps, givens, n=n, seed=instance_seed)
        if not validation.valid:
            errors = [
                f"{feedback.step_id}: {error}"
                for feedback in validation.steps
                for error in feedback.errors
            ]
            raise ValueError(f"pruned proof failed validation in {path}: {errors}")

        family = metadata["family"]
        counts = family_counts.setdefault(
            family,
            {"proofs": 0, "total_steps": 0, "unreachable_steps": 0},
        )
        counts["proofs"] += 1
        counts["total_steps"] += original_count
        counts["unreachable_steps"] += removed_count
        before_lengths[str(original_count)] += 1
        after_lengths[str(len(steps))] += 1
        serialized = (json.dumps(updated, indent=2, sort_keys=True) + "\n").encode()
        pending_writes.append((path, updated, serialized))

    if not pending_writes:
        raise ValueError(f"no generated problem files found in {root}")

    for path, _problem, serialized in pending_writes:
        path.write_bytes(serialized)

    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), list):
            raise ValueError(f"{manifest_path} has an invalid generated-data manifest")
        hashes_by_path = {
            path.relative_to(root).as_posix(): hashlib.sha256(serialized).hexdigest()
            for path, _problem, serialized in pending_writes
        }
        for entry in manifest["files"]:
            if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                raise ValueError(f"{manifest_path} has an invalid file entry")
            if entry["path"] in hashes_by_path:
                entry["sha256"] = hashes_by_path[entry["path"]]
        diversity = manifest.get("diversity_report")
        if not isinstance(diversity, dict):
            raise ValueError(f"{manifest_path} has no diversity report")
        diversity["proof_length_histogram"] = dict(sorted(after_lengths.items()))
        manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    families = {}
    for family, counts in sorted(family_counts.items()):
        total_steps = counts["total_steps"]
        families[family] = {
            **counts,
            "unreachable_fraction": (
                counts["unreachable_steps"] / total_steps if total_steps else 0.0
            ),
        }
    return {
        "proof_count": len(pending_writes),
        "removed_steps": sum(
            counts["unreachable_steps"] for counts in family_counts.values()
        ),
        "before_proof_length_histogram": dict(sorted(before_lengths.items())),
        "after_proof_length_histogram": dict(sorted(after_lengths.items())),
        "families": families,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problems_dir", type=Path, nargs="?", default=Path("data/synthetic"))
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=2026)
    arguments = parser.parse_args()
    report = prune_dataset(arguments.problems_dir, n=arguments.n, seed=arguments.seed)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
