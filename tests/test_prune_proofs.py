import json
from pathlib import Path

from scripts.prune_proofs import prune_dataset
from verify.steps import validate_steps


PROGRAM = (
    "A = point(0, 0)\n"
    "B = point(2, 0)\n"
    "M = midpoint(A, B)\n"
    "D = point(0, 1)\n"
)


def test_prune_dataset_keeps_goal_dependencies_and_refreshes_metadata(
    tmp_path: Path,
) -> None:
    split = tmp_path / "train"
    split.mkdir()
    problem = {
        "id": "sample",
        "program": PROGRAM,
        "givens": ["collinear(A, M, B)", "perp(A, D, A, B)"],
        "goal": "eq_len(A, M, M, B)",
        "steps": [
            {
                "id": "old-a",
                "kind": "given",
                "claim": "collinear(A, M, B)",
                "why": "Given",
                "uses": [],
                "draw": [],
            },
            {
                "id": "old-b",
                "kind": "given",
                "source": "construction",
                "claim": "perp(A, D, A, B)",
                "why": "From perpendicular construction",
                "uses": [],
                "draw": [],
            },
            {
                "id": "old-c",
                "kind": "derived",
                "claim": "perp(A, D, A, B)",
                "why": "An unrelated fact",
                "uses": ["old-b"],
                "draw": [{"op": "mark_right", "objs": ["AD", "AB"]}],
            },
            {
                "id": "old-d",
                "kind": "derived",
                "claim": "eq_len(A, M, M, B)",
                "why": "M is the midpoint",
                "uses": ["old-a"],
                "draw": [{"op": "mark_equal_len", "objs": ["AM", "MB"]}],
            },
        ],
        "metadata": {
            "category": "synthetic",
            "family": "midpoint_test_v1",
            "instance_seed": 1,
        },
    }
    problem_path = split / "sample.json"
    problem_path.write_text(json.dumps(problem), encoding="utf-8")
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {
                "files": [{"path": "train/sample.json", "sha256": "stale"}],
                "diversity_report": {"proof_length_histogram": {"4": 1}},
            }
        ),
        encoding="utf-8",
    )

    report = prune_dataset(tmp_path, n=20, seed=1)

    updated = json.loads(problem_path.read_text(encoding="utf-8"))
    assert [step["id"] for step in updated["steps"]] == ["s1", "s2"]
    assert updated["steps"][1]["uses"] == ["s1"]
    assert updated["steps"][1]["draw"] == [
        {"op": "mark_equal_len", "objs": ["AM", "MB"]}
    ]
    assert updated["givens"] == ["collinear(A, M, B)"]
    assert validate_steps(
        PROGRAM,
        updated["steps"],
        updated["givens"],
        n=20,
        seed=1,
    ).valid

    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["diversity_report"]["proof_length_histogram"] == {"2": 1}
    assert manifest["files"][0]["sha256"]
    assert report["removed_steps"] == 2
    assert report["after_proof_length_histogram"] == {"2": 1}


def test_prune_dataset_rejects_proof_without_goal_step(tmp_path: Path) -> None:
    (tmp_path / "train").mkdir()
    (tmp_path / "train" / "bad.json").write_text(
        json.dumps(
            {
                "program": PROGRAM,
                "givens": [],
                "goal": "eq_len(A, M, M, B)",
                "steps": [],
                "metadata": {"category": "synthetic", "family": "bad_v1"},
            }
        ),
        encoding="utf-8",
    )

    try:
        prune_dataset(tmp_path)
    except ValueError as error:
        assert "does not contain a step matching its goal" in str(error)
    else:
        raise AssertionError("proof without a goal step was accepted")
