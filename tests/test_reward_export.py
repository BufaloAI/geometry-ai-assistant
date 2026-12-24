import json
from pathlib import Path

import pytest

from scripts.export_sft import export_sft_jsonl
from scripts.program_hash import canonical_program_hash
from scripts.score_rollouts import score_rollout_record, score_rollouts
from verify.reward import reward, reward_breakdown


PROGRAM = (
    "A = point(0, 0)\n"
    "B = point(2, 0)\n"
    "M = midpoint(A, B)\n"
)
GIVENS: tuple[str, ...] = ("collinear(A, M, B)",)
TRUE_STEPS = [
    {
        "id": "s1",
        "kind": "given",
        "claim": "collinear(A, M, B)",
        "why": "Given",
        "uses": [],
        "draw": [],
    },
    {
        "id": "s2",
        "kind": "derived",
        "claim": "eq_len(A, M, M, B)",
        "why": "M is the midpoint",
        "uses": ["s1"],
        "draw": [{"op": "mark_equal_len", "objs": ["AM", "MB"]}],
    },
]


def test_false_steps_score_lower_than_true_steps() -> None:
    true_score = reward(
        PROGRAM,
        TRUE_STEPS,
        givens=GIVENS,
        goal="eq_len(A, M, M, B)",
    )
    false_steps = [
        TRUE_STEPS[0],
        {
            **TRUE_STEPS[1],
            "claim": "perp(A, M, A, B)",
            "why": "Unsupported claim",
        },
    ]
    false_score = reward(
        PROGRAM,
        false_steps,
        givens=GIVENS,
        goal="eq_len(A, M, M, B)",
    )
    assert true_score > false_score


def test_centroid_direct_goal_step_is_penalized_as_trivial_proof() -> None:
    program = (
        "A = free()\n"
        "B = free()\n"
        "C = free()\n"
        "M = midpoint(B, C)\n"
        "G = centroid(A, B, C)"
    )
    goal = "collinear(A, M, G)"
    trivial_steps = [
        {
            "id": "s1",
            "kind": "derived",
            "claim": goal,
            "why": "The centroid is on the median.",
            "uses": [],
            "draw": [],
        }
    ]
    breakdown = reward_breakdown(program, trivial_steps, goal=goal, seed=7)
    assert breakdown.trivial_proof
    assert breakdown.proof_chain_fraction == 0.0
    assert breakdown.score <= 0.15


def test_derived_steps_without_support_receive_no_step_credit() -> None:
    unsupported_step = {
        **TRUE_STEPS[1],
        "uses": [],
    }
    breakdown = reward_breakdown(
        PROGRAM,
        [TRUE_STEPS[0], unsupported_step],
        givens=GIVENS,
        goal="eq_len(A, M, M, B)",
    )
    assert breakdown.step_fraction == 0.5
    assert breakdown.proof_chain_fraction == 0.0
    assert breakdown.score < reward(
        PROGRAM,
        TRUE_STEPS,
        givens=GIVENS,
        goal="eq_len(A, M, M, B)",
    )


def test_reward_breakdown_penalizes_invalid_draw_and_unsupported_claim() -> None:
    invalid_steps = [
        {
            **TRUE_STEPS[1],
            "claim": "perp(A, M, A, B)",
            "draw": [{"op": "delete_step", "objs": ["A"]}],
        }
    ]
    breakdown = reward_breakdown(
        PROGRAM,
        invalid_steps,
        givens=(),
        goal="eq_len(A, M, M, B)",
    )
    assert breakdown.draw_fraction == 0.0
    assert breakdown.unsupported_derived_fraction == 1.0
    assert breakdown.goal_verified
    assert breakdown.score == pytest.approx(0.05, abs=1e-12)
    assert 0.0 <= breakdown.score <= 1.0


def test_reward_clamps_below_zero() -> None:
    breakdown = reward_breakdown(
        PROGRAM,
        [
            {
                **TRUE_STEPS[1],
                "claim": "perp(A, M, A, B)",
                "draw": [{"op": "delete_step", "objs": ["A"]}],
            }
        ],
        goal="perp(A, M, A, B)",
    )
    assert not breakdown.goal_verified
    assert breakdown.score == 0.0


def test_export_sft_jsonl_and_score_rollout(tmp_path: Path) -> None:
    problem_dir = tmp_path / "synthetic" / "train"
    problem_dir.mkdir(parents=True)
    problem = {
        "id": "test_problem",
        "name": "Test problem",
        "objects": ["A", "B", "M"],
        "program": PROGRAM,
        "givens": list(GIVENS),
        "goal": "eq_len(A, M, M, B)",
        "steps": TRUE_STEPS,
        "metadata": {
            "category": "synthetic",
            "family": "test_family",
            "rule": "midpoint_equal_halves",
        },
    }
    (problem_dir / "test_problem.json").write_text(
        json.dumps(problem),
        encoding="utf-8",
    )
    renamed_problem = {
        **problem,
        "id": "test_problem_renamed",
        "objects": ["X", "Y", "N"],
        "program": (
            "X = point(0, 0)\n"
            "Y = point(2, 0)\n"
            "N = midpoint(X, Y)\n"
        ),
        "givens": ["collinear(X, N, Y)"],
        "goal": "eq_len(X, N, N, Y)",
        "steps": [
            {**TRUE_STEPS[0], "claim": "collinear(X, N, Y)"},
            {
                **TRUE_STEPS[1],
                "claim": "eq_len(X, N, N, Y)",
                "why": "N is the midpoint",
                "draw": [{"op": "mark_equal_len", "objs": ["XN", "NY"]}],
            },
        ],
    }
    (problem_dir / "test_problem_renamed.json").write_text(
        json.dumps(renamed_problem),
        encoding="utf-8",
    )
    output = tmp_path / "train.jsonl"
    assert export_sft_jsonl(problem_dir, output) == 1
    record = json.loads(output.read_text(encoding="utf-8").splitlines()[0])
    assert record["prompt"]
    assert "midpoint_equal_halves:" in record["prompt"]
    assert record["program_hash"] == canonical_program_hash(PROGRAM)
    assert 6 <= sum(
        line.startswith("- ") for line in record["prompt"].splitlines()
    ) <= 8
    assert record["messages"][1]["role"] == "assistant"

    scored = score_rollout_record(record)
    assert scored["goal_verified"]
    assert scored["reward"] == pytest.approx(1.0, abs=1e-12)
    assert 0.0 <= scored["reward"] <= 1.0

    rollout_output = tmp_path / "scores.jsonl"
    assert score_rollouts(output, rollout_output) == 1
    score_record = json.loads(
        rollout_output.read_text(encoding="utf-8").splitlines()[0]
    )
    assert score_record["reward"] == scored["reward"]
