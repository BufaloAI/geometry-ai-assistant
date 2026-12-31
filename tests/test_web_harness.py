from collections.abc import Generator
from contextlib import contextmanager
from http.cookiejar import CookieJar
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import time
from urllib.error import HTTPError
from urllib.request import (
    HTTPCookieProcessor,
    Request,
    build_opener,
)

import pytest
import uvicorn

from web_harness.app import create_app
from web_harness.chat_provider import MockChatProvider


_DRAG_STEPS = [
    {
        "id": "s1",
        "kind": "given",
        "source": "construction",
        "claim": "collinear(A, M, B)",
        "why": "M is constructed as the midpoint.",
        "uses": [],
        "draw": [],
    },
    {
        "id": "s2",
        "kind": "derived",
        "claim": "eq_len(A, M, M, B)",
        "why": "A midpoint bisects its segment.",
        "uses": ["s1"],
        "draw": [{"op": "mark_equal_len", "objs": ["AM", "MB"]}],
    },
    {
        "id": "s3",
        "kind": "derived",
        "claim": "perp(A, M, A, B)",
        "why": "Deliberately false sample claim.",
        "uses": ["s1"],
        "draw": [],
    },
]

_GOLD_STEPS = [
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


def _write_problem(
    root: Path,
    problem_id: str,
    *,
    steps: list[dict[str, object]],
    free_points: bool,
) -> None:
    directory = root
    directory.mkdir(parents=True, exist_ok=True)
    if free_points:
        program = "A = free()\nB = free()\nM = midpoint(A, B)"
    else:
        program = (
            "A = point(0, 0)\n"
            "B = point(2, 0)\n"
            "M = midpoint(A, B)"
        )
    problem = {
        "id": problem_id,
        "name": f"Problem {problem_id}",
        "program": program,
        "givens": ["collinear(A, M, B)"],
        "goal": "eq_len(A, M, M, B)",
        "steps": steps,
    }
    (directory / f"{problem_id}.json").write_text(
        json.dumps(problem),
        encoding="utf-8",
    )


@contextmanager
def _serve(app) -> Generator[tuple[str, uvicorn.Server], None, None]:
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=0,
            log_level="critical",
            access_log=False,
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    if not server.started:
        server.should_exit = True
        thread.join(timeout=5)
        raise RuntimeError("test web server did not start")
    sockets = server.servers
    assert sockets
    port = sockets[0].sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}", server
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        assert not thread.is_alive()


@contextmanager
def _serve_model(
    proof_steps: list[dict[str, object]],
) -> Generator[tuple[str, list[dict[str, object]]], None, None]:
    requests: list[dict[str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            body = json.loads(self.rfile.read(length))
            requests.append(
                {
                    "path": self.path,
                    "authorization": self.headers.get("Authorization"),
                    "body": body,
                }
            )
            response_body = json.dumps(
                {
                    "choices": [
                        {"message": {"content": json.dumps(proof_steps)}}
                    ]
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response_body)))
            self.end_headers()
            self.wfile.write(response_body)

        def log_message(self, format: str, *args: object) -> None:
            _ = format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        yield f"http://127.0.0.1:{port}/v1", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive()


def _post_json(url: str, payload: dict[str, object], headers=None):
    request_headers = {"Content-Type": "application/json"}
    if headers:
        request_headers.update(headers)
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=request_headers,
        method="POST",
    )
    return build_opener().open(request, timeout=5)


def _post_bytes(
    url: str,
    payload: bytes,
    content_type: str,
    *,
    chunked: bool = False,
):
    headers = {"Content-Type": content_type}
    if chunked:
        headers["Transfer-Encoding"] = "chunked"
    request = Request(
        url,
        data=payload,
        headers=headers,
        method="POST",
    )
    return build_opener().open(request, timeout=5)


def test_evaluate_endpoint_reruns_claims_and_returns_svg(tmp_path: Path) -> None:
    _write_problem(
        tmp_path,
        "drag",
        steps=_DRAG_STEPS,
        free_points=True,
    )
    app = create_app(tmp_path, model_base_url="mock://gold")
    with _serve(app) as (base_url, _):
        response = _post_json(
            f"{base_url}/api/problems/drag/evaluate",
            {
                "seed": 7,
                "positions": {
                    "A": {"x": 0.0, "y": 1.0},
                    "B": {"x": 2.0, "y": 0.0},
                },
            },
        )
        result = json.loads(response.read())

    assert result["free_points"] == ["A", "B"]
    assert result["positions"]["A"] == [0.0, 1.0]
    assert result["goal_status"] == "verified"
    assert result["svg"].startswith("<svg")
    assert 'id="pt-A"' in result["svg"]
    assert {step["id"]: step["status"] for step in result["steps"]} == {
        "s1": "verified",
        "s2": "verified",
        "s3": "broken",
    }


def test_evaluate_endpoint_rejects_overrides_for_constructed_points(
    tmp_path: Path,
) -> None:
    _write_problem(
        tmp_path,
        "fixed",
        steps=_GOLD_STEPS,
        free_points=False,
    )
    app = create_app(tmp_path, model_base_url="mock://gold")
    with _serve(app) as (base_url, _):
        with pytest.raises(HTTPError) as captured:
            _post_json(
                f"{base_url}/api/problems/fixed/evaluate",
                {"positions": {"M": {"x": 10, "y": 10}}},
            )
        assert captured.value.code == 422
        detail = json.loads(captured.value.read())
    assert "Only free points may be moved" in detail["detail"]


def test_display_metadata_controls_svg_and_hides_helper_points(
    tmp_path: Path,
) -> None:
    source = Path(__file__).parents[1] / "problems" / "whiteboard_40deg_bisector.json"
    problem = json.loads(source.read_text(encoding="utf-8"))
    (tmp_path / f"{problem['id']}.json").write_text(
        json.dumps(problem),
        encoding="utf-8",
    )
    app = create_app(tmp_path)
    with _serve(app) as (base_url, _):
        response = _post_json(
            f"{base_url}/api/problems/{problem['id']}/evaluate",
            {},
        )
        result = json.loads(response.read())

    assert result["display"]["polygons"] == [["A", "B", "C"]]
    assert result["display"]["hidden_points"] == ["R"]
    assert 'id="poly-0"' in result["svg"]
    assert 'id="pt-R"' not in result["svg"]
    assert 'id="label-R"' not in result["svg"]


def test_circle_point_drag_override_is_projected_and_reverified(
    tmp_path: Path,
) -> None:
    problem = {
        "id": "circle_drag",
        "name": "Circle drag",
        "program": (
            "A = point(0, 0)\nB = point(2, 0)\nC = point(0, 2)\n"
            "O = circumcircle(A, B, C)\nP = circle_point(O)"
        ),
        "givens": [],
        "goal": "concyclic(A, B, C, P)",
        "steps": [
            {
                "id": "s1",
                "kind": "derived",
                "claim": "concyclic(A, B, C, P)",
                "why": "P lies on the constructed circle.",
                "uses": [],
                "draw": [],
            }
        ],
        "display": {
            "polygons": [["A", "B", "C"]],
            "segments": [],
            "circles": ["O"],
            "hidden_points": [],
            "label_offsets": {},
        },
    }
    (tmp_path / "circle_drag.json").write_text(json.dumps(problem), encoding="utf-8")
    app = create_app(tmp_path, model_base_url="mock://gold")
    with _serve(app) as (base_url, _):
        result = json.loads(
            _post_json(
                f"{base_url}/api/problems/circle_drag/evaluate",
                {"circle_points": {"P": {"x": 3, "y": 1}}},
            ).read()
        )

    assert result["circle_points"] == ["P"]
    assert result["steps"][0]["status"] == "verified"
    assert result["claims"][-1]["status"] == "verified"
    assert 'id="circle-O"' in result["svg"]
    assert 'id="pt-P"' in result["svg"]
    point = next(obj for obj in result["objects"] if obj["name"] == "P")
    assert point["x"] == pytest.approx(1 + 2**0.5)
    assert point["y"] == pytest.approx(1)


def test_unique_parameter_edit_re_solves_and_rechecks_claims(
    tmp_path: Path,
) -> None:
    problem = Path(__file__).parents[1] / "problems" / "right_triangle_incenter.json"
    data = json.loads(problem.read_text(encoding="utf-8"))
    (tmp_path / f"{data['id']}.json").write_text(json.dumps(data), encoding="utf-8")
    app = create_app(tmp_path)
    with _serve(app) as (base_url, _):
        changed_ab = json.loads(
            _post_json(
                f"{base_url}/api/problems/{data['id']}/evaluate",
                {"parameters": {"given-0": 5}},
            ).read()
        )
        changed_ac = json.loads(
            _post_json(
                f"{base_url}/api/problems/{data['id']}/evaluate",
                {"parameters": {"given-1": 6}},
            ).read()
        )

    assert changed_ab["unique"] is True
    assert changed_ab["parameter_value"] == pytest.approx(5, abs=1e-6)
    assert changed_ab["steps"][0]["claim"] == "length_is(A, B, 5)"
    assert changed_ab["steps"][0]["status"] == "verified"
    point_b = next(obj for obj in changed_ab["objects"] if obj["name"] == "B")
    assert point_b["x"] == pytest.approx(5, abs=1e-6)
    point_c = next(obj for obj in changed_ac["objects"] if obj["name"] == "C")
    assert point_c["y"] == pytest.approx(6, abs=1e-6)
    assert changed_ac["steps"][1]["status"] == "verified"
    assert changed_ab["goal_status"] == "broken"


def test_solve_endpoint_defaults_to_gold_proof_mock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_problem(
        tmp_path,
        "gold",
        steps=_GOLD_STEPS,
        free_points=False,
    )
    monkeypatch.delenv("GEOMETRY_MODEL_BASE_URL", raising=False)
    app = create_app(tmp_path)
    with _serve(app) as (base_url, _):
        response = _post_json(
            f"{base_url}/solve",
            {"problem_id": "gold", "retry_cap": 0, "n": 20, "seed": 7},
        )
        result = json.loads(response.read())
    assert result["mode"] == "mock"
    assert result["status"] == "solved"
    assert result["final_steps"] == _GOLD_STEPS


def test_solve_endpoint_uses_configured_openai_compatible_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_problem(
        tmp_path,
        "remote",
        steps=_GOLD_STEPS,
        free_points=False,
    )
    monkeypatch.setenv("GEOMETRY_MODEL_NAME", "test-geometry-model")
    monkeypatch.setenv("GEOMETRY_MODEL_API_KEY", "test-api-key")
    with _serve_model(_GOLD_STEPS) as (model_url, model_requests):
        app = create_app(tmp_path, model_base_url=model_url)
        with _serve(app) as (base_url, _):
            response = _post_json(
                f"{base_url}/solve",
                {"problem_id": "remote", "retry_cap": 0, "n": 20, "seed": 7},
            )
            result = json.loads(response.read())

    assert result["mode"] == "model"
    assert result["status"] == "solved"
    assert result["final_steps"] == _GOLD_STEPS
    assert len(model_requests) == 1
    assert model_requests[0]["path"] == "/v1/chat/completions"
    assert model_requests[0]["authorization"] == "Bearer test-api-key"
    request_body = model_requests[0]["body"]
    assert isinstance(request_body, dict)
    assert request_body["model"] == "test-geometry-model"
    assert isinstance(request_body["messages"], list)


def test_chat_parse_requires_confirmation_before_solving_and_does_not_store_text(
    tmp_path: Path,
) -> None:
    class TrackingMockProvider(MockChatProvider):
        def __init__(self) -> None:
            self.completion_count = 0
            self.messages = None

        def complete(self, messages) -> str:
            self.completion_count += 1
            self.messages = messages
            return super().complete(messages)

    provider = TrackingMockProvider()
    log_path = tmp_path / "chat-log.jsonl"
    app = create_app(tmp_path, log_path=log_path, chat_provider=provider)
    with _serve(app) as (base_url, _):
        parsed_response = _post_json(
            f"{base_url}/api/chat/parse",
            {"description": "Show that a midpoint divides a segment equally."},
        )
        parsed = json.loads(parsed_response.read())
        assert parsed["mode"] == "mock"
        spec = parsed["spec"]

        with pytest.raises(HTTPError) as captured:
            _post_json(
                f"{base_url}/api/chat/solve",
                {"confirmed": False, "spec": spec},
            )
        assert captured.value.code == 409
        assert "Confirm" in json.loads(captured.value.read())["detail"]
        assert provider.completion_count == 0

        solved_response = _post_json(
            f"{base_url}/api/chat/solve",
            {"confirmed": True, "language": "tr", "spec": spec},
        )
        solved = json.loads(solved_response.read())

    assert solved["status"] == "solved"
    assert solved["figure"]["goal_status"] == "verified"
    assert solved["figure"]["svg"].startswith("<svg")
    assert [step["status"] for step in solved["figure"]["steps"]] == [
        "verified",
        "verified",
    ]
    assert provider.completion_count == 1
    assert "in Turkish" in provider.messages[1]["content"]
    assert not log_path.exists()


def test_chat_parse_rejects_oversized_description(tmp_path: Path) -> None:
    app = create_app(tmp_path, chat_provider=MockChatProvider())
    with _serve(app) as (base_url, _):
        with pytest.raises(HTTPError) as captured:
            _post_json(
                f"{base_url}/api/chat/parse",
                {"description": "x" * 5001},
            )

    assert captured.value.code == 413


def test_chat_ocr_endpoint_transcribes_image_without_saving_it(
    tmp_path: Path,
) -> None:
    class RecordingOCR:
        def __init__(self) -> None:
            self.image = None
            self.media_type = None

        def transcribe(self, image: bytes, media_type: str) -> str:
            self.image = image
            self.media_type = media_type
            return "ABC üçgeninde AB = 4, AC = 3."

    provider = RecordingOCR()
    app = create_app(tmp_path, vision_ocr_provider=provider)
    image = b"\x89PNG\r\n\x1a\nimage-data"
    with _serve(app) as (base_url, _):
        result = json.loads(
            _post_bytes(
                f"{base_url}/api/chat/ocr",
                image,
                "image/png",
            ).read()
        )

    assert result == {"transcription": "ABC üçgeninde AB = 4, AC = 3."}
    assert provider.image == image
    assert provider.media_type == "image/png"
    assert list(tmp_path.iterdir()) == []


def test_chat_ocr_endpoint_rejects_oversized_or_misidentified_images(
    tmp_path: Path,
) -> None:
    class UnusedOCR:
        def transcribe(self, image: bytes, media_type: str) -> str:
            _ = image, media_type
            raise AssertionError("invalid image reached OCR")

    app = create_app(tmp_path, vision_ocr_provider=UnusedOCR())
    requests = (
        (b"not an image", "application/octet-stream", 415, False),
        (
            b"\x89PNG\r\n\x1a\n" + b"x" * (5 * 1024 * 1024),
            "image/png",
            413,
            True,
        ),
        (b"\x89PNG\r\n\x1a\n", "image/jpeg", 415, False),
    )
    with _serve(app) as (base_url, _):
        for body, media_type, expected_status, chunked in requests:
            with pytest.raises(HTTPError) as captured:
                _post_bytes(
                    f"{base_url}/api/chat/ocr",
                    body,
                    media_type,
                    chunked=chunked,
                )
            assert captured.value.code == expected_status


def test_general_math_endpoint_marks_answer_unverified_and_uses_model_prompt(
    tmp_path: Path,
) -> None:
    class RecordingClient:
        def __init__(self) -> None:
            self.messages = None

        def complete(self, messages) -> str:
            self.messages = messages
            return "First, isolate x. Therefore x = 4."

    client = RecordingClient()
    app = create_app(tmp_path, general_math_client=client)
    with _serve(app) as (base_url, _):
        response = _post_json(
            f"{base_url}/api/general-math/solve",
            {"question": "Solve 2x + 3 = 11.", "profile": "open"},
        )
        result = json.loads(response.read())

    assert result == {
        "answer": "First, isolate x. Therefore x = 4.",
        "status": "unverified",
        "profile": "open",
        "model": "Qwen3-4B-Q8_0",
    }
    assert client.messages[0]["role"] == "system"
    assert "not independently verified" in client.messages[0]["content"]
    assert client.messages[1] == {
        "role": "user",
        "content": "Solve 2x + 3 = 11.",
    }


def test_general_math_grpo_profile_uses_its_configured_endpoint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GENERAL_MATH_GRPO_API_KEY", "grpo-key")
    monkeypatch.setenv("GENERAL_MATH_GRPO_ENABLED", "true")
    with _serve_model([]) as (model_url, model_requests):
        monkeypatch.setenv("GENERAL_MATH_GRPO_BASE_URL", model_url)
        monkeypatch.setenv("GENERAL_MATH_GRPO_MODEL", "trained-grpo-model")
        app = create_app(tmp_path)
        with _serve(app) as (base_url, _):
            config = json.loads(
                build_opener().open(
                    f"{base_url}/api/config",
                    timeout=5,
                ).read()
            )
            response = _post_json(
                f"{base_url}/api/general-math/solve",
                {"question": "Solve x = 2.", "profile": "grpo"},
            )
            result = json.loads(response.read())

    assert config["default_general_math_profile"] == "open"
    profiles = {item["id"]: item for item in config["general_math_profiles"]}
    assert profiles["open"]["configured"] is True
    assert profiles["grpo"] == {
        "id": "grpo",
        "model": "trained-grpo-model",
        "configured": True,
        "enabled": True,
    }
    assert result == {
        "answer": "[]",
        "status": "unverified",
        "profile": "grpo",
        "model": "trained-grpo-model",
    }
    assert len(model_requests) == 1
    assert model_requests[0]["authorization"] == "Bearer grpo-key"
    request_body = model_requests[0]["body"]
    assert isinstance(request_body, dict)
    assert request_body["model"] == "trained-grpo-model"


def test_general_math_rejects_unconfigured_grpo_profile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GENERAL_MATH_GRPO_BASE_URL", raising=False)
    monkeypatch.delenv("GENERAL_MATH_GRPO_MODEL", raising=False)
    monkeypatch.delenv("GENERAL_MATH_GRPO_ENABLED", raising=False)

    class UnusedClient:
        def complete(self, messages) -> str:
            _ = messages
            raise AssertionError("unconfigured GRPO profile reached a model")

    app = create_app(tmp_path, general_math_client=UnusedClient())
    with _serve(app) as (base_url, _):
        config = json.loads(
            build_opener().open(f"{base_url}/api/config", timeout=5).read()
        )
        with pytest.raises(HTTPError) as captured:
            _post_json(
                f"{base_url}/api/general-math/solve",
                {"question": "Solve x = 2.", "profile": "grpo"},
            )

    assert captured.value.code == 503
    profiles = {item["id"]: item for item in config["general_math_profiles"]}
    assert profiles["grpo"] == {
        "id": "grpo",
        "model": "",
        "configured": False,
        "enabled": False,
    }


def test_general_math_keeps_configured_grpo_disabled_until_opted_in(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GENERAL_MATH_GRPO_BASE_URL", "http://127.0.0.1:8999/v1")
    monkeypatch.setenv("GENERAL_MATH_GRPO_MODEL", "training-checkpoint")
    monkeypatch.setenv("GENERAL_MATH_GRPO_ENABLED", "false")

    class UnusedClient:
        def complete(self, messages) -> str:
            _ = messages
            raise AssertionError("disabled GRPO profile reached a model")

    app = create_app(tmp_path, general_math_client=UnusedClient())
    with _serve(app) as (base_url, _):
        config = json.loads(
            build_opener().open(f"{base_url}/api/config", timeout=5).read()
        )
        with pytest.raises(HTTPError) as captured:
            _post_json(
                f"{base_url}/api/general-math/solve",
                {"question": "Solve x = 2.", "profile": "grpo"},
            )

    assert captured.value.code == 503
    profiles = {item["id"]: item for item in config["general_math_profiles"]}
    assert profiles["grpo"] == {
        "id": "grpo",
        "model": "training-checkpoint",
        "configured": True,
        "enabled": False,
    }


def test_general_math_endpoint_rejects_blank_and_oversized_questions(
    tmp_path: Path,
) -> None:
    class UnusedClient:
        def complete(self, messages) -> str:
            _ = messages
            raise AssertionError("invalid question reached the model")

    app = create_app(tmp_path, general_math_client=UnusedClient())
    with _serve(app) as (base_url, _):
        for payload, expected_status in (
            ({"question": "  "}, 422),
            ({"question": "Solve x = 2.", "profile": "arbitrary"}, 422),
            ({"question": "x" * 5001}, 413),
        ):
            with pytest.raises(HTTPError) as captured:
                _post_json(f"{base_url}/api/general-math/solve", payload)
            assert captured.value.code == expected_status


def test_anonymous_logging_is_opt_in_and_excludes_problem_content(
    tmp_path: Path,
) -> None:
    _write_problem(
        tmp_path,
        "private",
        steps=_GOLD_STEPS,
        free_points=False,
    )
    log_path = tmp_path / "web_sessions.jsonl"
    app = create_app(
        tmp_path,
        log_path=log_path,
        model_base_url="mock://gold",
    )
    with _serve(app) as (base_url, _):
        opener = build_opener(HTTPCookieProcessor(CookieJar()))
        opener.open(
            Request(
                f"{base_url}/api/problems/private/evaluate",
                data=b'{"seed":7,"positions":{}}',
                headers={"Content-Type": "application/json"},
                method="POST",
            ),
            timeout=5,
        ).read()
        request = Request(
            f"{base_url}/api/problems/private/evaluate",
            data=b'{"seed":7,"positions":{}}',
            headers={
                "Content-Type": "application/json",
                "X-Geometry-Logging": "opt-in",
            },
            method="POST",
        )
        opener.open(request, timeout=5).read()
        opener.open(request, timeout=5).read()

    records = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
    ]
    assert len(records) == 2
    assert records[0]["session_id"] == records[1]["session_id"]
    assert re.fullmatch(r"[0-9a-f]{32}", records[0]["session_id"])
    assert all(
        set(record) == {"session_id", "timestamp", "route", "status_code"}
        and record["route"] == "/api/problems/{problem_id}/evaluate"
        and record["status_code"] == 200
        for record in records
    )
    assert "private" not in log_path.read_text(encoding="utf-8")
    assert "collinear" not in log_path.read_text(encoding="utf-8")
