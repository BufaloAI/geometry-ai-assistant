"""Generate multi-step synthetic geometry proofs with certified rules."""

import argparse
import hashlib
import json
import random
import re
import string
from functools import lru_cache
from pathlib import Path

from dsl.parser import parse_construction
from scripts.sabotage import run_sabotage
from verify.rules import (
    RULES,
    RuleFact,
    apply_rule,
    verify_rule_library,
)
from verify.steps import validate_steps


_RULE_BY_NAME = {rule.name: rule for rule in RULES}
_VARIANTS_PER_RULE = 3
FAMILIES = tuple(
    f"{rule.name}_v{variant}"
    for rule in RULES
    for variant in range(1, _VARIANTS_PER_RULE + 1)
)
EXISTING_FAMILIES = tuple(
    f"{rule.name}_v{variant}"
    for rule in RULES[:10]
    for variant in range(1, _VARIANTS_PER_RULE + 1)
)
NEW_FAMILIES = tuple(family for family in FAMILIES if family not in EXISTING_FAMILIES)


@lru_cache(maxsize=1)
def _certified_rules() -> dict[str, object]:
    verifications = verify_rule_library(n=30, seed=2026)
    failures = [
        f"{result.rule_name}: {', '.join(result.failures)}"
        for result in verifications
        if not result.accepted
    ]
    if failures:
        raise RuntimeError(
            "rule library failed random-instance certification: "
            + "; ".join(failures)
        )
    return _RULE_BY_NAME


def _family_rule(family: str):
    try:
        rule_name, variant_text = family.rsplit("_v", 1)
        variant = int(variant_text)
    except (ValueError, TypeError) as error:
        raise ValueError(f"unknown synthetic family {family!r}") from error
    if variant not in range(1, _VARIANTS_PER_RULE + 1):
        raise ValueError(f"unknown synthetic family {family!r}")
    try:
        return _RULE_BY_NAME[rule_name], variant
    except KeyError as error:
        raise ValueError(f"unknown synthetic family {family!r}") from error


def _rename_symbols(text: str, *, seed: int) -> str:
    symbols = sorted(set(re.findall(r"\b[A-Z]\b", text)))
    available = list(string.ascii_uppercase)
    random.Random(seed).shuffle(available)
    replacements = dict(zip(symbols, available, strict=False))
    return re.sub(
        r"\b[A-Z]\b",
        lambda match: replacements[match.group()],
        text,
    )


def _randomize_construction_order(program: str, *, seed: int) -> str:
    lines = program.splitlines()
    constructions = [parse_construction(line) for line in lines]
    indexes = {construction.name: index for index, construction in enumerate(constructions)}
    dependencies = {
        index: {
            indexes[argument]
            for argument in construction.arguments
            if isinstance(argument, str) and argument in indexes
        }
        for index, construction in enumerate(constructions)
    }
    remaining = set(range(len(constructions)))
    ordered: list[str] = []
    generator = random.Random(seed)
    while remaining:
        available = [
            index
            for index in remaining
            if not dependencies[index] & remaining
        ]
        if not available:
            raise ValueError("construction program contains a dependency cycle")
        generator.shuffle(available)
        selected = available[0]
        remaining.remove(selected)
        ordered.append(lines[selected])
    return "\n".join(ordered)


def _draw_for_claim(claim: str) -> list[dict[str, object]]:
    from verify.claims import parse_claim

    parsed = parse_claim(claim)
    names = list(parsed.object_names)
    if parsed.predicate == "eq_len" and len(names) >= 4:
        return [
            {
                "op": "mark_equal_len",
                "objs": [names[0] + names[1], names[2] + names[3]],
            }
        ]
    if parsed.predicate == "eq_angle" and len(names) >= 6:
        return [
            {
                "op": "mark_equal_angle",
                "objs": [
                    "".join(names[:3]),
                    "".join(names[3:6]),
                ],
            }
        ]
    if parsed.predicate in {"perp", "angle_is"} and len(names) >= 3:
        return [
            {
                "op": "mark_right",
                "objs": [names[0] + names[1], names[1] + names[2]],
            }
        ]
    if parsed.predicate == "parallel" and len(names) >= 4:
        return [
            {
                "op": "mark_parallel",
                "objs": [names[0] + names[1], names[2] + names[3]],
            }
        ]
    return [{"op": "highlight", "objs": names[:4]}]


def _proposed_draw(claim: str) -> list[dict[str, object]]:
    from verify.claims import parse_claim

    parsed = parse_claim(claim)
    names = parsed.object_names
    if parsed.predicate == "collinear" and len(names) >= 3:
        return [{"op": "add_line", "objs": [names[0], names[-1]]}]
    if len(names) >= 2:
        return [{"op": "add_line", "objs": [names[0], names[-1]]}]
    point_name = names[len(names) // 2] if names else "X"
    return [{"op": "add_point", "objs": [point_name]}]


def _problem_steps(
    rule_name: str,
    program: str,
    premise_claims: tuple[str, ...],
    *,
    n: int,
    seed: int,
) -> tuple[list[dict[str, object]], list[str], str]:
    rule = _certified_rules()[rule_name]
    proposed_indexes = set(rule.auxiliary_premise_indexes)
    steps: list[dict[str, object]] = []
    givens: list[str] = []
    facts: list[RuleFact] = []

    for premise_index, claim in enumerate(premise_claims):
        step_id = f"s{premise_index + 1}"
        if premise_index in proposed_indexes:
            prior_ids = [fact.step_id for fact in facts]
            if not prior_ids:
                raise RuntimeError("an auxiliary construction needs an earlier fact")
            step = {
                "id": step_id,
                "kind": "proposed",
                "claim": claim,
                "why": f"Proposed auxiliary construction for {rule_name}.",
                "uses": prior_ids,
                "draw": _proposed_draw(claim),
            }
        elif rule.premise_sources[premise_index] == "construction":
            step = {
                "id": step_id,
                "kind": "given",
                "source": "construction",
                "claim": claim,
                "why": "Verified from the construction.",
                "uses": [],
                "draw": [],
            }
        else:
            step = {
                "id": step_id,
                "kind": "given",
                "claim": claim,
                "why": "Given in the problem statement.",
                "uses": [],
                "draw": [],
            }
            givens.append(claim)
        steps.append(step)
        facts.append(RuleFact(step_id, claim))

    applications = apply_rule(
        rule,
        facts,
        program,
        n=n,
        seed=seed,
    )
    if not applications:
        raise RuntimeError(
            f"verified rule {rule_name!r} did not apply to its generated facts"
        )
    application = applications[0]
    conclusion = {
        "id": f"s{len(steps) + 1}",
        "kind": "derived",
        "claim": application.claim,
        "why": f"rule: {application.rule_name} — {application.justification}",
        "uses": list(application.premise_step_ids),
        "draw": _draw_for_claim(application.claim),
    }
    steps.append(conclusion)
    return steps, givens, application.claim


def generate_problem(
    family: str,
    number: int,
    *,
    seed: int,
    n: int = 20,
    instance_seed: int | None = None,
) -> dict[str, object]:
    """Generate one multi-step proof in a certified theorem family."""
    rule, variant = _family_rule(family)
    _certified_rules()
    instance_seed = seed + number if instance_seed is None else instance_seed
    raw_program = rule.sample.program
    raw_premises = rule.sample.premises
    joined = "\n".join((raw_program, *raw_premises))
    renamed = _rename_symbols(joined, seed=instance_seed + variant * 1009)
    renamed_parts = renamed.splitlines()
    program = _randomize_construction_order(
        "\n".join(renamed_parts[: len(raw_program.splitlines())]),
        seed=instance_seed + variant * 1013,
    )
    premise_claims = tuple(
        renamed_parts[len(raw_program.splitlines()) :]
    )
    steps, givens, goal = _problem_steps(
        rule.name,
        program,
        premise_claims,
        n=n,
        seed=instance_seed,
    )

    validation = validate_steps(
        program,
        steps,
        givens,
        n=n,
        seed=instance_seed,
    )
    if not validation.valid:
        errors = [
            f"{feedback.step_id}: {error}"
            for feedback in validation.steps
            for error in feedback.errors
        ]
        raise RuntimeError(
            f"generated problem {family}_{number:04d} failed validation: {errors}"
        )

    objects = tuple(
        line.split("=", 1)[0].strip()
        for line in program.splitlines()
        if "=" in line
    )
    return {
        "id": f"{family}_{number:04d}",
        "name": f"Synthetic {rule.name.replace('_', ' ')} {number}",
        "review_status": "needs_human_review",
        "shape": "general",
        "objects": list(objects),
        "program": program,
        "givens": givens,
        "goal": goal,
        "steps": steps,
        "metadata": {
            "category": "synthetic",
            "family": family,
            "rule": rule.name,
            "family_variant": variant,
            "generator_seed": seed,
            "instance_seed": instance_seed,
        },
        "expected_answer": {
            "expression": goal,
            "value": 1,
            "unit": "relation",
        },
    }


def generate_synthetic_dataset(
    train_per_family: int = 100,
    *,
    in_family_test_per_family: int = 10,
    held_out_test_per_family: int = 10,
    seed: int = 0,
    n: int = 20,
) -> tuple[list[dict[str, object]], dict[str, str]]:
    """Generate train, in-family test, and held-out-family test examples."""
    for name, count in (
        ("train_per_family", train_per_family),
        ("in_family_test_per_family", in_family_test_per_family),
        ("held_out_test_per_family", held_out_test_per_family),
    ):
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    if train_per_family == 0:
        raise ValueError("train_per_family must be greater than zero")

    family_roles = {
        **dict.fromkeys(EXISTING_FAMILIES, "train"),
        **dict.fromkeys(NEW_FAMILIES, "held_out_test"),
    }
    problems: list[dict[str, object]] = []
    fingerprints: set[bytes] = set()
    next_instance_seed = seed

    def generate_unique(
        family: str,
        family_number: int,
        split: str,
    ) -> dict[str, object]:
        nonlocal next_instance_seed
        for _ in range(1000):
            problem = generate_problem(
                family,
                family_number,
                seed=seed,
                n=n,
                instance_seed=next_instance_seed,
            )
            next_instance_seed += 1
            problem["metadata"]["split"] = split
            fingerprint = _canonical_problem_bytes(problem)
            if fingerprint not in fingerprints:
                fingerprints.add(fingerprint)
                return problem
        raise RuntimeError(
            f"could not generate a unique example for {family!r}"
        )

    for family in EXISTING_FAMILIES:
        family_instances = (
            ("train", train_per_family),
            ("in_family_test", in_family_test_per_family),
        )
        family_number = 0
        for split, amount in family_instances:
            for _ in range(amount):
                problems.append(generate_unique(family, family_number, split))
                family_number += 1
    for family in NEW_FAMILIES:
        for family_number in range(held_out_test_per_family):
            problems.append(
                generate_unique(family, family_number, "held_out_test")
            )
    return problems, family_roles


def _canonical_problem_bytes(problem: dict[str, object]) -> bytes:
    normalized = {
        key: value
        for key, value in problem.items()
        if key not in {"id", "name"}
    }
    metadata = normalized.get("metadata")
    if isinstance(metadata, dict):
        normalized["metadata"] = {
            key: value
            for key, value in metadata.items()
            if key not in {"generator_seed", "instance_seed"}
        }
    return json.dumps(
        normalized,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _remove_previous_manifest_files(root: Path) -> None:
    manifest_path = root / "manifest.json"
    if not manifest_path.exists():
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), list):
        raise ValueError(f"{manifest_path} has an invalid generated-data manifest")
    resolved_root = root.resolve()
    for entry in manifest["files"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            continue
        path = (root / entry["path"]).resolve()
        try:
            path.relative_to(resolved_root)
        except ValueError as error:
            raise ValueError(
                f"manifest path escapes the dataset directory: {entry['path']!r}"
            ) from error
        if not path.is_file():
            continue
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if (
            isinstance(existing, dict)
            and existing.get("id") == entry.get("id")
            and isinstance(existing.get("metadata"), dict)
            and existing["metadata"].get("category") == "synthetic"
        ):
            path.unlink()


def write_synthetic_dataset(
    output_dir: str | Path,
    *,
    train_per_family: int = 100,
    in_family_test_per_family: int = 10,
    held_out_test_per_family: int = 10,
    seed: int = 0,
    n: int = 20,
) -> dict[str, object]:
    """Write deduplicated v3 splits and a per-file hash manifest."""
    problems, family_roles = generate_synthetic_dataset(
        train_per_family,
        in_family_test_per_family=in_family_test_per_family,
        held_out_test_per_family=held_out_test_per_family,
        seed=seed,
        n=n,
    )
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    _remove_previous_manifest_files(root)
    split_names = ("train", "in_family_test", "held_out_test")
    for split in split_names:
        (root / split).mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, object]] = []
    counts = dict.fromkeys(split_names, 0)
    fingerprints: set[bytes] = set()
    for problem in problems:
        fingerprint = _canonical_problem_bytes(problem)
        if fingerprint in fingerprints:
            continue
        fingerprints.add(fingerprint)
        metadata = problem["metadata"]
        family = str(metadata["family"])
        split = str(metadata["split"])
        counts[split] += 1
        problem_id = str(problem["id"])
        relative = Path(split) / f"{problem_id}.json"
        path = root / relative
        path.write_text(
            json.dumps(problem, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        entries.append(
            {
                "id": problem_id,
                "family": family,
                "rule": problem["metadata"]["rule"],
                "split": split,
                "path": relative.as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )

    if len(entries) != len(problems):
        raise RuntimeError(
            f"deduplication left {len(entries)} of {len(problems)} requested problems"
        )

    manifest = {
        "seed": seed,
        "count": len(entries),
        "counts": counts,
        "family_count": len(family_roles),
        "training_family_count": len(EXISTING_FAMILIES),
        "held_out_family_count": len(NEW_FAMILIES),
        "families": family_roles,
        "instances_per_family": {
            "train": train_per_family,
            "in_family_test": in_family_test_per_family,
            "held_out_test": held_out_test_per_family,
        },
        "files": entries,
    }
    (root / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--train-per-family", type=int, default=100)
    parser.add_argument("--in-family-test-per-family", type=int, default=10)
    parser.add_argument("--held-out-test-per-family", type=int, default=10)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--sabotage-n", type=int, default=20)
    parser.add_argument("--sabotage-claims", type=int, default=500)
    arguments = parser.parse_args()

    manifest = write_synthetic_dataset(
        arguments.output_dir,
        train_per_family=arguments.train_per_family,
        in_family_test_per_family=arguments.in_family_test_per_family,
        held_out_test_per_family=arguments.held_out_test_per_family,
        seed=arguments.seed,
        n=arguments.n,
    )
    report = run_sabotage(
        arguments.output_dir,
        n=arguments.sabotage_n,
        seed=arguments.seed,
        goals_only=True,
        max_claims=arguments.sabotage_claims,
    )
    if report.claims_audited != arguments.sabotage_claims:
        raise SystemExit(
            "STOP: sabotage audit could not sample the requested number "
            f"of claims ({report.claims_audited}/{arguments.sabotage_claims})"
        )
    print(
        json.dumps(
            {
                "count": manifest["count"],
                "family_count": manifest["family_count"],
                "counts": manifest["counts"],
                "claims_audited": report.claims_audited,
                "raw_attempts": report.raw_attempts,
                "raw_false_accepts": report.raw_false_accepts,
                "adjusted_attempts": report.attempts,
                "adjusted_false_accepts": report.false_accepts,
                "unadjudicated_accepts": list(report.unadjudicated_accepts),
            },
            indent=2,
        )
    )
    if report.unadjudicated_accepts:
        raise SystemExit("STOP: unadjudicated accepted synthetic mutants")


if __name__ == "__main__":
    main()
