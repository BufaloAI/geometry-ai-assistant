import hashlib
from pathlib import Path

from scripts.generate_synthetic import (
    EXISTING_FAMILIES,
    FAMILIES,
    NEW_FAMILIES,
    generate_problem,
    generate_synthetic_dataset,
    write_synthetic_dataset,
)
from scripts.sabotage import run_sabotage


def test_v3_generation_has_train_in_family_and_held_out_examples() -> None:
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
    assert family_roles == {
        **dict.fromkeys(EXISTING_FAMILIES, "train"),
        **dict.fromkeys(NEW_FAMILIES, "held_out_test"),
    }

    splits_per_family: dict[str, set[str]] = {}
    for problem in problems:
        family = problem["metadata"]["family"]
        split = problem["metadata"]["split"]
        splits_per_family.setdefault(family, set()).add(split)
        assert 2 <= len(problem["steps"]) <= 8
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


def test_generator_labels_construction_facts_and_auxiliary_lines() -> None:
    midpoint = generate_problem(
        "midpoint_equal_halves_v1",
        0,
        seed=2026,
        n=20,
    )
    construction_step = midpoint["steps"][0]
    assert construction_step["kind"] == "given"
    assert construction_step["source"] == "construction"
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
    assert all(step["kind"] == "given" for step in similar["steps"][:-1])
    assert all("source" not in step for step in similar["steps"][:-1])
    assert len(similar["givens"]) == 2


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
    for entry in manifest["files"]:
        path = tmp_path / entry["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]
        assert entry["split"] in {"train", "in_family_test", "held_out_test"}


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
