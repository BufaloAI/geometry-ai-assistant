"""Generate multi-step synthetic geometry proofs with certified rules."""

import argparse
from collections import Counter
import hashlib
import json
import random
import re
import string
from functools import lru_cache
from pathlib import Path

from dsl.evaluate import evaluate_program
from dsl.parser import parse_construction, parse_program
from errors import DegenerateGeometryError
from scripts.program_hash import canonical_program_hash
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


def _compose_scene(
    base_program: str,
    *,
    seed: int,
) -> tuple[str, tuple[str, ...]]:
    """Append a varied construction scene and its construction-proven facts."""
    used = set(re.findall(r"\b[A-Z]\b", base_program))
    available = [name for name in string.ascii_uppercase if name not in used]
    core_names = ("X", "Y", "Z", "M", "N", "P", "F", "R", "O", "C", "D")
    if len(available) < len(core_names) + 3:
        raise ValueError("the rule sample leaves too few point names for v4")
    names = dict(
        zip(core_names, available[: len(core_names)], strict=True)
    )
    optional_names = ("Q", "I", "G", "H", "T")
    randomizer = random.Random(seed)
    optional_count = randomizer.randint(3, min(5, len(available) - len(core_names)))
    selected_optional = set(randomizer.sample(optional_names, optional_count))
    optional_slots = available[len(core_names) : len(core_names) + optional_count]
    names.update(
        zip(
            (name for name in optional_names if name in selected_optional),
            optional_slots,
            strict=True,
        )
    )
    extra_names = available[len(core_names) + optional_count :]

    x, y, z = (names[key] for key in ("X", "Y", "Z"))
    midpoint_xy, midpoint_xz, midpoint_yz = (
        names[key] for key in ("M", "N", "P")
    )
    foot, reflected, center, circle, circle_point = (
        names[key] for key in ("F", "R", "O", "C", "D")
    )
    constructions = [
        f"{x} = free()",
        f"{y} = free()",
        f"{z} = free()",
        f"{midpoint_xy} = midpoint({x}, {y})",
        f"{midpoint_xz} = midpoint({x}, {z})",
        f"{midpoint_yz} = midpoint({y}, {z})",
        f"{foot} = foot({z}, {x}, {y})",
        f"{reflected} = reflection({z}, {x}, {y})",
        f"{center} = circumcenter({x}, {y}, {z})",
        f"{circle} = circumcircle({x}, {y}, {z})",
        f"{circle_point} = circle_point({circle})",
    ]
    for optional in optional_names:
        if optional not in selected_optional:
            continue
        point_name = names[optional]
        if optional == "Q":
            constructions.append(f"{point_name} = rotate({z}, {foot}, 90)")
        elif optional == "I":
            constructions.append(
                f"{point_name} = angle_bisector_foot({x}, {y}, {z})"
            )
        elif optional == "G":
            constructions.append(
                f"{point_name} = centroid({x}, {y}, {z})"
            )
        elif optional == "H":
            constructions.append(
                f"{point_name} = orthocenter({x}, {y}, {z})"
            )
        elif optional == "T":
            constructions.append(f"{point_name} = rotate({center}, {x}, 270)")
    constructions.extend(f"{name} = free()" for name in extra_names)

    facts = [
        f"collinear({x}, {midpoint_xy}, {y})",
        f"eq_len({x}, {midpoint_xy}, {midpoint_xy}, {y})",
        f"collinear({x}, {midpoint_xz}, {z})",
        f"eq_len({x}, {midpoint_xz}, {midpoint_xz}, {z})",
        f"collinear({y}, {midpoint_yz}, {z})",
        f"eq_len({y}, {midpoint_yz}, {midpoint_yz}, {z})",
        f"collinear({x}, {foot}, {y})",
        f"perp({z}, {foot}, {x}, {y})",
        f"eq_len({y}, {z}, {y}, {reflected})",
        f"concyclic({x}, {y}, {z})",
        f"concyclic({x}, {y}, {circle_point})",
    ]
    if "Q" in selected_optional:
        facts.append(f"perp({z}, {foot}, {foot}, {names['Q']})")
    if "I" in selected_optional:
        facts.append(f"collinear({x}, {names['I']}, {z})")
    if "G" in selected_optional:
        centroid = names["G"]
        facts.extend(
            (
                f"collinear({x}, {midpoint_yz}, {centroid})",
                f"collinear({y}, {midpoint_xz}, {centroid})",
                f"collinear({z}, {midpoint_xy}, {centroid})",
            )
        )
    if "H" in selected_optional:
        orthocenter = names["H"]
        facts.extend(
            (
                f"perp({x}, {orthocenter}, {y}, {z})",
                f"perp({y}, {orthocenter}, {x}, {z})",
                f"perp({z}, {orthocenter}, {x}, {y})",
            )
        )
    if "T" in selected_optional:
        facts.append(f"tangent({circle}, {x}, {names['T']})")
    return "\n".join(constructions), tuple(facts)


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


def _display_metadata(
    program: str,
    givens: list[str],
    goal: str,
    steps: list[dict[str, object]],
) -> dict[str, object]:
    """Describe a generated triangle, circles, and named proof segments."""
    from verify.claims import parse_claim

    constructions = parse_program(program)
    point_names = [
        construction.name
        for construction in constructions
        if construction.operation
        not in {"circumcircle", "circle", "line", "segment"}
    ]
    free_names = [
        construction.name
        for construction in constructions
        if construction.operation in {"free", "free_point"}
    ]
    triangle = free_names[:3] if len(free_names) >= 3 else point_names[:3]
    circles = [
        construction.name
        for construction in constructions
        if construction.operation in {"circumcircle", "circle"}
    ]
    claim_sources = [
        *givens,
        goal,
        *[
            str(step["claim"])
            for step in steps
            if isinstance(step.get("claim"), str)
        ],
    ]
    segment_names: set[tuple[str, str]] = set()
    for source in claim_sources:
        claim = parse_claim(source)
        names = list(claim.object_names)
        if claim.predicate == "collinear":
            pairs = [(names[0], names[-1])] if len(names) >= 2 else []
        elif claim.predicate in {"parallel", "perp", "eq_len"}:
            pairs = [(names[0], names[1]), (names[2], names[3])]
        elif claim.predicate == "eq_angle":
            pairs = [
                (names[index], names[index + 1])
                for start in (0, 3)
                for index in (start, start + 1)
            ]
        elif claim.predicate in {"angle_is"}:
            pairs = [(names[0], names[1]), (names[1], names[2])]
        elif claim.predicate == "length_is":
            pairs = [(names[0], names[1])]
        else:
            pairs = []
        segment_names.update(
            tuple(sorted(pair))
            for pair in pairs
            if len(pair) == 2 and pair[0] != pair[1]
        )
    return {
        "polygons": [triangle] if len(triangle) >= 3 else [],
        "segments": [
            {"name": "".join(pair), "points": list(pair)}
            for pair in sorted(segment_names)
        ],
        "circles": circles,
        "hidden_points": [],
        "label_offsets": {},
    }


def _problem_steps(
    rule_name: str,
    program: str,
    premise_claims: tuple[str, ...],
    construction_claims: tuple[str, ...],
    *,
    n: int,
    seed: int,
) -> tuple[list[dict[str, object]], list[str], str, str]:
    from verify.claims import parse_claim

    rule = _certified_rules()[rule_name]
    proposed_indexes = set(rule.auxiliary_premise_indexes)
    steps: list[dict[str, object]] = []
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
        steps.append(step)
        facts.append(RuleFact(step_id, claim))

    for claim in construction_claims:
        step_id = f"s{len(steps) + 1}"
        steps.append(
            {
                "id": step_id,
                "kind": "given",
                "source": "construction",
                "claim": claim,
                "why": "Verified from the construction.",
                "uses": [],
                "draw": [],
            }
        )
        facts.append(RuleFact(step_id, claim))

    known_claims = {parse_claim(fact.claim) for fact in facts}
    applications = []
    seen_conclusions = set()
    for candidate_rule in RULES:
        for application in apply_rule(
            candidate_rule,
            facts,
            program,
            n=n,
            seed=seed,
        ):
            parsed_conclusion = parse_claim(application.claim)
            if (
                parsed_conclusion not in known_claims
                and parsed_conclusion not in seen_conclusions
            ):
                applications.append(application)
                seen_conclusions.add(parsed_conclusion)
    if not applications:
        raise RuntimeError("no certified rule derived a non-given scene claim")

    randomizer = random.Random(seed)
    randomizer.shuffle(applications)
    selected_count = randomizer.randint(1, min(4, len(applications)))
    selected_applications = applications[:selected_count]

    steps_by_id = {step["id"]: step for step in steps}
    required_ids = {
        step_id
        for application in selected_applications
        for step_id in application.premise_step_ids
    }
    pending = list(required_ids)
    while pending:
        step_id = pending.pop()
        for used_id in steps_by_id[step_id]["uses"]:
            if used_id not in required_ids:
                required_ids.add(used_id)
                pending.append(used_id)

    retained_steps = [step for step in steps if step["id"] in required_ids]
    id_map = {
        step["id"]: f"s{index + 1}"
        for index, step in enumerate(retained_steps)
    }
    result_steps = []
    for step in retained_steps:
        result_step = dict(step)
        result_step["id"] = id_map[step["id"]]
        result_step["uses"] = [id_map[used_id] for used_id in step["uses"]]
        result_steps.append(result_step)
    givens = [
        step["claim"]
        for step in result_steps
        if step["kind"] == "given" and step.get("source") != "construction"
    ]

    for application in selected_applications:
        result_steps.append(
            {
                "id": f"s{len(result_steps) + 1}",
                "kind": "derived",
                "claim": application.claim,
                "why": (
                    f"rule: {application.rule_name} — "
                    f"{application.justification}"
                ),
                "uses": [id_map[step_id] for step_id in application.premise_step_ids],
                "draw": _draw_for_claim(application.claim),
            }
        )
    goal_application = randomizer.choice(selected_applications)
    return (
        result_steps,
        givens,
        goal_application.claim,
        goal_application.rule_name,
    )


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
    scene_program, raw_construction_claims = _compose_scene(
        raw_program,
        seed=instance_seed + variant * 1019,
    )
    raw_program_lines = (*raw_program.splitlines(), *scene_program.splitlines())
    joined = "\n".join(
        (*raw_program_lines, *raw_premises, *raw_construction_claims)
    )
    renamed = _rename_symbols(joined, seed=instance_seed + variant * 1009)
    renamed_parts = renamed.splitlines()
    program = _randomize_construction_order(
        "\n".join(renamed_parts[: len(raw_program_lines)]),
        seed=instance_seed + variant * 1013,
    )
    premise_start = len(raw_program_lines)
    premise_end = premise_start + len(raw_premises)
    premise_claims = tuple(renamed_parts[premise_start:premise_end])
    construction_claims = tuple(renamed_parts[premise_end:])
    evaluate_program(program, seed=instance_seed)
    steps, givens, goal, goal_rule = _problem_steps(
        rule.name,
        program,
        premise_claims,
        construction_claims,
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
        "name": f"Synthetic {goal_rule.replace('_', ' ')} {number}",
        "review_status": "needs_human_review",
        "shape": "general",
        "objects": list(objects),
        "program": program,
        "display": _display_metadata(program, givens, goal, steps),
        "givens": givens,
        "goal": goal,
        "steps": steps,
        "metadata": {
            "category": "synthetic",
            "family": family,
            "rule": goal_rule,
            "base_rule": rule.name,
            "family_variant": variant,
            "generator_seed": seed,
            "instance_seed": instance_seed,
            "program_hash": canonical_program_hash(program),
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
    program_hashes: set[str] = set()
    next_instance_seed = seed

    def generate_unique(
        family: str,
        family_number: int,
        split: str,
    ) -> dict[str, object]:
        nonlocal next_instance_seed
        for _ in range(1000):
            try:
                problem = generate_problem(
                    family,
                    family_number,
                    seed=seed,
                    n=n,
                    instance_seed=next_instance_seed,
                )
            except DegenerateGeometryError:
                next_instance_seed += 1
                continue
            next_instance_seed += 1
            problem["metadata"]["split"] = split
            program_hash = canonical_program_hash(problem["program"])
            if program_hash not in program_hashes:
                program_hashes.add(program_hash)
                problem["metadata"]["program_hash"] = program_hash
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
    """Write v4 splits, enforcing canonical program uniqueness and diversity."""
    problems, family_roles = generate_synthetic_dataset(
        train_per_family,
        in_family_test_per_family=in_family_test_per_family,
        held_out_test_per_family=held_out_test_per_family,
        seed=seed,
        n=n,
    )
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    split_names = ("train", "in_family_test", "held_out_test")
    entries: list[dict[str, object]] = []
    counts = dict.fromkeys(split_names, 0)
    hashes_by_split: dict[str, set[str]] = {
        split: set() for split in split_names
    }
    all_hashes: set[str] = set()
    family_hashes: dict[str, set[str]] = {}
    proof_lengths: Counter[str] = Counter()
    rule_frequency: Counter[str] = Counter()
    for problem in problems:
        metadata = problem["metadata"]
        family = str(metadata["family"])
        split = str(metadata["split"])
        program_hash = canonical_program_hash(problem["program"])
        if metadata.get("program_hash") != program_hash:
            raise RuntimeError(f"canonical hash mismatch for {problem['id']!r}")
        if program_hash in all_hashes:
            raise RuntimeError(
                f"duplicate canonical program hash in {split!r}: {program_hash}"
            )
        all_hashes.add(program_hash)
        hashes_by_split[split].add(program_hash)
        family_hashes.setdefault(family, set()).add(program_hash)
        counts[split] += 1
        proof_lengths[str(len(problem["steps"]))] += 1
        rule_frequency[str(metadata["rule"])] += 1
        problem_id = str(problem["id"])
        relative = Path(split) / f"{problem_id}.json"
        entries.append(
            {
                "id": problem_id,
                "family": family,
                "rule": problem["metadata"]["rule"],
                "split": split,
                "canonical_program_hash": program_hash,
                "path": relative.as_posix(),
            }
        )

    expected_counts = {
        "train": train_per_family * len(EXISTING_FAMILIES),
        "in_family_test": in_family_test_per_family * len(EXISTING_FAMILIES),
        "held_out_test": held_out_test_per_family * len(NEW_FAMILIES),
    }
    thresholds = {
        "train": min(1500, expected_counts["train"]),
        "in_family_test": min(200, expected_counts["in_family_test"]),
        "held_out_test": min(200, expected_counts["held_out_test"]),
    }
    if len(entries) != sum(expected_counts.values()):
        raise RuntimeError("generated split counts do not match requested counts")
    for split in split_names:
        if len(hashes_by_split[split]) < thresholds[split]:
            raise RuntimeError(
                f"{split} has {len(hashes_by_split[split])} distinct programs; "
                f"requires {thresholds[split]}"
            )
    if any(
        hashes_by_split[left] & hashes_by_split[right]
        for index, left in enumerate(split_names)
        for right in split_names[index + 1 :]
    ):
        raise RuntimeError("canonical program hashes overlap between splits")
    if any(
        len(family_hashes.get(family, set())) != expected
        for family, expected in {
            **dict.fromkeys(
                EXISTING_FAMILIES,
                train_per_family + in_family_test_per_family,
            ),
            **dict.fromkeys(NEW_FAMILIES, held_out_test_per_family),
        }.items()
    ):
        raise RuntimeError("a family has fewer distinct programs than requested")

    _remove_previous_manifest_files(root)
    for split in split_names:
        (root / split).mkdir(parents=True, exist_ok=True)
    for entry, problem in zip(entries, problems, strict=True):
        path = root / str(entry["path"])
        path.write_text(
            json.dumps(problem, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        entry["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()

    manifest = {
        "generator_version": 4,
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
        "diversity_report": {
            "minimum_distinct_programs": thresholds,
            "distinct_programs_by_split": {
                split: len(hashes_by_split[split]) for split in split_names
            },
            "program_hashes_by_split": {
                split: sorted(hashes_by_split[split]) for split in split_names
            },
            "distinct_programs_per_family": {
                family: len(hashes)
                for family, hashes in sorted(family_hashes.items())
            },
            "proof_length_histogram": dict(sorted(proof_lengths.items())),
            "rule_frequency": dict(sorted(rule_frequency.items())),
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
