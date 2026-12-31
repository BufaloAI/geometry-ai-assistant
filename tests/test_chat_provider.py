from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from base64 import b64encode
import json
import threading

from scripts.problem_spec import ProblemSpecError
from web_harness.chat_provider import (
    MockChatProvider,
    OpenAICompatibleChatProvider,
    OpenAICompatibleVisionOCRProvider,
)


def test_mock_provider_parses_spec_and_returns_a_verified_proof_shape() -> None:
    provider = MockChatProvider()
    spec = provider.parse_problem("Find equal halves in a midpoint construction.")
    steps = json.loads(provider.complete([]))

    assert spec.goal == "eq_len(A, M, M, B)"
    assert spec.givens == ("collinear(A, M, B)",)
    assert steps[-1]["claim"] == spec.goal


def test_openai_compatible_provider_validates_parsed_problem_spec() -> None:
    requests: list[dict[str, object]] = []
    output = json.dumps(
        {
            "objects": ["A", "B", "M"],
            "program": (
                "A = point(0, 0)\nB = point(2, 0)\nM = midpoint(A, B)"
            ),
            "givens": ["collinear(A, M, B)"],
            "goal": "eq_len(A, M, M, B)",
        }
    )

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            requests.append(json.loads(self.rfile.read(length)))
            body = json.dumps(
                {"choices": [{"message": {"content": output}}]}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            _ = format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        provider = OpenAICompatibleChatProvider(
            base_url=f"http://127.0.0.1:{server.server_port}/v1",
            model="test-model",
            api_key=None,
        )
        spec = provider.parse_problem("Show that a midpoint bisects a segment.")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert not thread.is_alive()
    assert spec.program.endswith("M = midpoint(A, B)")
    assert requests[0]["model"] == "test-model"
    assert "Authorization" not in requests[0]


def test_openai_compatible_provider_rejects_invalid_spec_json() -> None:
    class Client:
        def complete(self, messages) -> str:
            _ = messages
            return "not json"

    provider = object.__new__(OpenAICompatibleChatProvider)
    provider._client = Client()

    try:
        provider.parse_problem("A geometry question")
    except ProblemSpecError as error:
        assert "invalid problem-spec JSON" in str(error)
    else:
        raise AssertionError("invalid provider JSON was accepted")


def test_openai_compatible_vision_ocr_sends_image_and_returns_transcription() -> None:
    requests: list[dict[str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            requests.append(json.loads(self.rfile.read(length)))
            body = json.dumps(
                {
                    "choices": [
                        {"message": {"content": "ABC üçgeninde AB = 4, AC = 3."}}
                    ]
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            _ = format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    image = b"\x89PNG\r\n\x1a\nexample"
    try:
        provider = OpenAICompatibleVisionOCRProvider(
            base_url=f"http://127.0.0.1:{server.server_port}/v1",
            model="test-vision-model",
            api_key=None,
        )
        transcription = provider.transcribe(image, "image/png")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert not thread.is_alive()
    assert transcription == "ABC üçgeninde AB = 4, AC = 3."
    assert requests[0]["model"] == "test-vision-model"
    messages = requests[0]["messages"]
    assert isinstance(messages, list)
    user_message = messages[1]
    assert isinstance(user_message, dict)
    content = user_message["content"]
    assert isinstance(content, list)
    image_part = content[1]
    assert isinstance(image_part, dict)
    assert image_part["image_url"] == {
        "url": f"data:image/png;base64,{b64encode(image).decode('ascii')}"
    }
