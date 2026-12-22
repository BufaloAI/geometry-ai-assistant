import json
from pathlib import Path

from verify.solve import (
    OpenAICompatibleClient,
    solve_problem,
)


PROBLEM = {
    "id": "solve_test",
    "program": (
        "A = point(0, 0)\n"
        "B = point(2, 0)\n"
        "M = midpoint(A, B)\n"
    ),
    "givens": ["collinear(A, M, B)"],
    "goal": "eq_len(A, M, M, B)",
}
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


class FakeClient:
    def __init__(self, responses: list[str]) -> None:
        self.responses = iter(responses)

    def complete(self, messages: list[dict[str, str]]) -> str:
        return next(self.responses)


def test_solve_loop_stops_when_goal_and_steps_verify(tmp_path: Path) -> None:
    log_path = tmp_path / "attempts.jsonl"
    result = solve_problem(
        PROBLEM,
        FakeClient([json.dumps(TRUE_STEPS)]),
        retry_cap=4,
        n=20,
        seed=7,
        log_path=log_path,
    )
    assert result.status == "solved"
    assert len(result.attempts) == 1
    assert result.attempts[0].status == "solved"
    assert len(log_path.read_text(encoding="utf-8").splitlines()) == 1


def test_solve_loop_retries_and_adds_structured_feedback(tmp_path: Path) -> None:
    false_steps = [
        {
            **TRUE_STEPS[1],
            "claim": "perp(A, M, A, B)",
        }
    ]
    client = FakeClient(
        [json.dumps(false_steps), json.dumps(TRUE_STEPS)]
    )
    result = solve_problem(
        PROBLEM,
        client,
        retry_cap=4,
        n=20,
        seed=7,
        log_path=tmp_path / "attempts.jsonl",
    )
    assert result.status == "solved"
    assert len(result.attempts) == 2
    first = result.attempts[0]
    assert first.status == "invalid_steps"
    assert first.feedback
    assert first.feedback[0].step_id == "s2"
    assert first.feedback[0].failing_instances == 20
    assert first.feedback[0].counterexamples
    assert first.feedback[0].deviation is not None


def test_solve_loop_exhausts_retry_cap_and_reports_unsolved() -> None:
    false_steps = [
        {
            **TRUE_STEPS[1],
            "claim": "perp(A, M, A, B)",
        }
    ]
    result = solve_problem(
        PROBLEM,
        FakeClient([json.dumps(false_steps)] * 5),
        retry_cap=4,
        n=20,
        seed=7,
    )
    assert result.status == "unsolved"
    assert len(result.attempts) == 5
    assert [attempt.attempt for attempt in result.attempts] == [1, 2, 3, 4, 5]


def test_openai_client_uses_configurable_environment(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1/")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    client = OpenAICompatibleClient()
    assert client.base_url == "https://example.test/v1"
    assert client.api_key == "test-key"
    assert client.model == "test-model"
