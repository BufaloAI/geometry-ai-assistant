import json
from pathlib import Path

from scripts.export_sft import export_sft_jsonl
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
    assert breakdown.score == 0.0


def test_export_sft_jsonl_and_score_rollout(tmp_path: Path) -> None:
    problem_dir = tmp_path / "problems"
    problem_dir.mkdir()
    problem = {
        "id": "test_problem",
        "name": "Test problem",
        "objects": ["A", "B", "M"],
        "program": PROGRAM,
        "givens": list(GIVENS),
        "goal": "eq_len(A, M, M, B)",
        "steps": TRUE_STEPS,
    }
    (problem_dir / "test_problem.json").write_text(
        json.dumps(problem),
        encoding="utf-8",
    )
    output = tmp_path / "train.jsonl"
    assert export_sft_jsonl(problem_dir, output) == 1
    record = json.loads(output.read_text(encoding="utf-8").splitlines()[0])
    assert record["prompt"]
    assert record["messages"][1]["role"] == "assistant"

    scored = score_rollout_record(record)
    assert scored["goal_verified"]
    assert scored["reward"] > 0.8

    rollout_output = tmp_path / "scores.jsonl"
    assert score_rollouts(output, rollout_output) == 1
    score_record = json.loads(
        rollout_output.read_text(encoding="utf-8").splitlines()[0]
    )
    assert score_record["reward"] == scored["reward"]
