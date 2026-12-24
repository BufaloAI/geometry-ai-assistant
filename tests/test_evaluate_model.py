from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

from scripts.evaluate_model import evaluate_model
from verify.solve import OpenAICompatibleClient


_PROGRAM = "A = point(0, 0)\nB = point(2, 0)\nM = midpoint(A, B)"
_STEPS = [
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
        "why": "rule: midpoint_equal_halves — A midpoint divides its segment equally.",
        "uses": ["s1"],
        "draw": [{"op": "mark_equal_len", "objs": ["AM", "MB"]}],
    },
]


def _write_test_problem(root: Path, split: str) -> None:
    directory = root / split
    directory.mkdir(parents=True, exist_ok=True)
    problem = {
        "id": f"test_{split}",
        "program": _PROGRAM,
        "givens": ["collinear(A, M, B)"],
        "goal": "eq_len(A, M, M, B)",
        "steps": _STEPS,
        "metadata": {
            "category": "synthetic",
            "family": "midpoint_equal_halves_v1",
            "rule": "midpoint_equal_halves",
            "split": split,
        },
    }
    (directory / f"{problem['id']}.json").write_text(
        json.dumps(problem),
        encoding="utf-8",
    )


def test_oracle_evaluates_both_test_splits_with_all_metrics(
    tmp_path: Path,
) -> None:
    for split in ("in_family_test", "held_out_test"):
        _write_test_problem(tmp_path, split)

    report = evaluate_model(tmp_path, oracle=True, n=20, seed=7)
    assert report["mode"] == "oracle"
    assert set(report["splits"]) == {"in_family_test", "held_out_test"}
    for metrics in (*report["splits"].values(), report["overall"]):
        expected_count = 2 if metrics is report["overall"] else 1
        assert metrics["problems"] == expected_count
        assert metrics["goal_accuracy"] == 1.0
        assert metrics["verified_step_fraction"] == 1.0
        assert metrics["trivial_proof_rate"] == 0.0
        assert metrics["rule_name_validity"] == 1.0
        assert metrics["draw_validity"] == 1.0


def test_openai_compatible_evaluation_uses_rules_and_calls_both_splits(
    tmp_path: Path,
) -> None:
    for split in ("in_family_test", "held_out_test"):
        _write_test_problem(tmp_path, split)

    class MockHandler(BaseHTTPRequestHandler):
        prompts: list[str] = []

        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            request = json.loads(self.rfile.read(length))
            self.prompts.append(request["messages"][1]["content"])
            response = json.dumps(
                {"choices": [{"message": {"content": json.dumps(_STEPS)}}]}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, _format: str, *args: object) -> None:
            _ = (_format, args)

    server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = OpenAICompatibleClient(
            base_url=f"http://127.0.0.1:{server.server_port}/v1",
            model="geometry-test",
        )
        report = evaluate_model(
            tmp_path,
            client=client,
            n=20,
            seed=7,
            retry_cap=0,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert len(MockHandler.prompts) == 2
    assert all(
        "midpoint_equal_halves: A midpoint divides its segment into equal halves."
        in prompt
        for prompt in MockHandler.prompts
    )
    for prompt in MockHandler.prompts:
        rule_lines = [
            line for line in prompt.splitlines()
            if line.startswith("- ")
        ]
        assert 6 <= len(rule_lines) <= 8
    assert report["mode"] == "model"
    assert report["overall"]["goal_accuracy"] == 1.0
    assert report["overall"]["rule_name_validity"] == 1.0
