import hashlib
import json
from pathlib import Path

from scripts.generate_synthetic import (
    EXISTING_FAMILIES,
    FAMILIES,
    NEW_FAMILIES,
    generate_problem,
    generate_synthetic_dataset,
    write_synthetic_dataset,
)
from scripts.program_hash import canonical_program_hash
from scripts.sabotage import run_sabotage


def _reachable_step_ids(problem: dict[str, object]) -> set[str]:
    steps = problem["steps"]
    assert isinstance(steps, list)
    steps_by_id = {step["id"]: step for step in steps}
    goal_steps = [step for step in steps if step["claim"] == problem["goal"]]
    assert goal_steps
    reachable: set[str] = set()
    pending = [goal_steps[-1]["id"]]
    while pending:
        step_id = pending.pop()
        if step_id in reachable:
            continue
        reachable.add(step_id)
        pending.extend(steps_by_id[step_id]["uses"])
    return reachable


def test_v4_generation_has_diverse_train_in_family_and_held_out_examples() -> None:
    problems, family_roles = generate_synthetic_dataset(
        1,
        in_family_test_per_family=1,
        held_out_test_per_family=1,
        seed=2026,
        n=20,
    )
    assert len(EXISTING_FAMILIES) == 30
    assert len(NEW_FAMILIES) >= 30
    assert len(FAMILIES) >= 60
    assert len(problems) == 30 * 2 + len(NEW_FAMILIES)
    assert len({problem["metadata"]["rule"] for problem in problems}) >= 8
    assert family_roles == {
        **dict.fromkeys(EXISTING_FAMILIES, "train"),
        **dict.fromkeys(NEW_FAMILIES, "held_out_test"),
    }

    splits_per_family: dict[str, set[str]] = {}
    for problem in problems:
        assert _reachable_step_ids(problem) == {
            step["id"] for step in problem["steps"]
        }
        display = problem["display"]
        assert display["polygons"]
        assert "segments" in display
        assert "circles" in display
        family = problem["metadata"]["family"]
        split = problem["metadata"]["split"]
        splits_per_family.setdefault(family, set()).add(split)
        assert 2 <= len(problem["steps"]) <= 20
        assert problem["metadata"]["program_hash"] == canonical_program_hash(
            problem["program"]
        )
        assert any(
            step["kind"] == "derived"
            and step["why"].startswith("rule:")
            and step["uses"]
            for step in problem["steps"]
        )
    for family in EXISTING_FAMILIES:
        assert splits_per_family[family] == {"train", "in_family_test"}
    for family in NEW_FAMILIES:
        assert splits_per_family[family] == {"held_out_test"}


def test_checked_in_training_proofs_have_no_unreachable_steps() -> None:
    root = Path(__file__).parents[1] / "data" / "synthetic"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    train_entries = [
        entry for entry in manifest["files"] if entry["split"] == "train"
    ]
    assert len(train_entries) == manifest["counts"]["train"]
    for entry in train_entries:
        problem = json.loads((root / entry["path"]).read_text(encoding="utf-8"))
        assert _reachable_step_ids(problem) == {
            step["id"] for step in problem["steps"]
        }, entry["id"]


def test_generator_labels_construction_facts_and_auxiliary_lines() -> None:
    midpoint = generate_problem(
        "midpoint_equal_halves_v1",
        0,
        seed=2026,
        n=20,
    )
    assert any(
        step["kind"] == "given" and step.get("source") == "construction"
        for step in midpoint["steps"]
    )
    assert midpoint["givens"] == []

    alternate = generate_problem(
        "alternate_interior_angles_v1",
        0,
        seed=2026,
        n=20,
    )
    proposed = next(
        step for step in alternate["steps"] if step["kind"] == "proposed"
    )
    assert proposed["draw"][0]["op"] == "add_line"
    assert proposed["uses"]
    assert any(proposed["id"] in step["uses"] for step in alternate["steps"])
    assert alternate["givens"]

    similar = generate_problem(
        "similar_triangles_aa_v1",
        0,
        seed=2026,
        n=20,
    )
    assert any(step["kind"] == "derived" for step in similar["steps"])
    assert all(
        step["claim"] in similar["givens"]
        for step in similar["steps"]
        if step["kind"] == "given" and "source" not in step
    )


def test_point_names_and_construction_order_are_seeded_and_varied() -> None:
    first = generate_problem(
        "midpoint_equal_halves_v1",
        0,
        seed=2026,
        n=20,
    )
    second = generate_problem(
        "midpoint_equal_halves_v1",
        0,
        seed=2027,
        n=20,
    )
    assert first["objects"] != second["objects"]
    assert first["program"] != second["program"]


def test_synthetic_manifest_records_split_and_hash_for_every_example(
    tmp_path: Path,
) -> None:
    manifest = write_synthetic_dataset(
        tmp_path,
        train_per_family=1,
        in_family_test_per_family=1,
        held_out_test_per_family=1,
        seed=2026,
        n=20,
    )
    assert manifest["count"] == 30 * 2 + len(NEW_FAMILIES)
    assert manifest["family_count"] == 60
    assert manifest["training_family_count"] == 30
    assert manifest["held_out_family_count"] == 30
    assert manifest["counts"] == {
        "train": 30,
        "in_family_test": 30,
        "held_out_test": 30,
    }
    diversity = manifest["diversity_report"]
    assert diversity["distinct_programs_by_split"] == manifest["counts"]
    assert diversity["minimum_distinct_programs"] == manifest["counts"]
    assert len(diversity["distinct_programs_per_family"]) == 60
    assert sum(diversity["proof_length_histogram"].values()) == manifest["count"]
    assert sum(diversity["rule_frequency"].values()) == manifest["count"]
    hash_sets = {
        split: set(hashes)
        for split, hashes in diversity["program_hashes_by_split"].items()
    }
    assert not (hash_sets["train"] & hash_sets["in_family_test"])
    assert not (hash_sets["train"] & hash_sets["held_out_test"])
    assert not (hash_sets["in_family_test"] & hash_sets["held_out_test"])
    train_family_hashes = {
        entry["canonical_program_hash"]
        for entry in manifest["files"]
        if manifest["families"][entry["family"]] == "train"
    }
    held_out_family_hashes = {
        entry["canonical_program_hash"]
        for entry in manifest["files"]
        if manifest["families"][entry["family"]] == "held_out_test"
    }
    assert not (train_family_hashes & held_out_family_hashes)
    for entry in manifest["files"]:
        path = tmp_path / entry["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]
        assert entry["split"] in {"train", "in_family_test", "held_out_test"}
        problem = json.loads(path.read_text(encoding="utf-8"))
        assert (
            entry["canonical_program_hash"]
            == canonical_program_hash(problem["program"])
        )


def test_canonical_program_hash_ignores_names_and_whitespace() -> None:
    first = "A=free()\nB=free()\nM=midpoint(A,B)"
    renamed = "X = free()\nY = free()\nN = midpoint(X, Y)"
    assert canonical_program_hash(first) == canonical_program_hash(renamed)


def test_sabotage_supports_a_seeded_goal_claim_limit(tmp_path: Path) -> None:
    write_synthetic_dataset(
        tmp_path,
        train_per_family=1,
        in_family_test_per_family=0,
        held_out_test_per_family=0,
        seed=2026,
        n=20,
    )
    report = run_sabotage(
        tmp_path,
        n=20,
        seed=2026,
        goals_only=True,
        max_claims=10,
    )
    assert report.claims_audited == 10
    assert report.raw_attempts > 0
