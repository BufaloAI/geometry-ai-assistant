import hashlib
from pathlib import Path

from scripts.generate_synthetic import (
    FAMILIES,
    generate_synthetic_dataset,
    write_synthetic_dataset,
)
from scripts.sabotage import run_sabotage


def test_synthetic_generation_covers_every_family() -> None:
    problems, split_by_family = generate_synthetic_dataset(
        30,
        seed=2026,
        n=20,
    )
    assert len(FAMILIES) == 30
    assert len(problems) == 30
    assert set(split_by_family) == set(FAMILIES)
    for family in FAMILIES:
        family_problems = [
            problem
            for problem in problems
            if problem["metadata"]["family"] == family
        ]
        assert len(family_problems) == 1
        assert family_problems[0]["goal"]
        steps = family_problems[0]["steps"]
        assert 2 <= len(steps) <= 8
        assert any(
            step["kind"] == "derived"
            and step["why"].startswith("rule:")
            and step["uses"]
            for step in steps
        )


def test_synthetic_splits_keep_families_wholly_separate() -> None:
    _, split_by_family = generate_synthetic_dataset(
        30,
        seed=2026,
        n=20,
    )
    split_families: dict[str, set[str]] = {}
    for family, split in split_by_family.items():
        split_families.setdefault(split, set()).add(family)
    assert len(split_families) == 3
    assert sum(map(len, split_families.values())) == len(FAMILIES)
    assert sorted(map(len, split_families.values())) == [6, 6, 18]


def test_synthetic_manifest_contains_hashes(tmp_path: Path) -> None:
    manifest = write_synthetic_dataset(
        tmp_path,
        count=30,
        seed=2026,
        n=20,
    )
    assert manifest["count"] == 30
    assert manifest["family_count"] == 30
    assert len(manifest["files"]) == 30
    for entry in manifest["files"]:
        path = tmp_path / entry["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]


def test_synthetic_claim_sabotage_has_no_false_accepts(tmp_path: Path) -> None:
    write_synthetic_dataset(
        tmp_path,
        count=30,
        seed=2026,
        n=20,
    )
    report = run_sabotage(tmp_path, n=20, seed=2026, goals_only=True)
    assert report.raw_attempts > 0
    assert report.false_accepts == 0
