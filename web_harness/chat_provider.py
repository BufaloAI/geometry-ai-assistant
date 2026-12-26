"""Problem-spec parsing providers for the local chat page."""

from typing import Protocol, Sequence
import json
import os

from scripts.problem_spec import ProblemSpec, ProblemSpecError
from verify.solve import OpenAICompatibleClient
from web_harness.settings import AppSettings


_MOCK_SPEC = {
    "objects": ["A", "B", "M"],
    "program": (
        "A = point(0, 0)\n"
        "B = point(2, 0)\n"
        "M = midpoint(A, B)"
    ),
    "givens": ["collinear(A, M, B)"],
    "goal": "eq_len(A, M, M, B)",
}
_MOCK_STEPS = [
    {
        "id": "s1",
        "kind": "given",
        "claim": "collinear(A, M, B)",
        "why": "M lies on segment AB.",
        "uses": [],
        "draw": [],
    },
    {
        "id": "s2",
        "kind": "derived",
        "claim": "eq_len(A, M, M, B)",
        "why": "A midpoint divides a segment into two equal halves.",
        "uses": ["s1"],
        "draw": [{"op": "mark_equal_len", "objs": ["AM", "MB"]}],
    },
]


class ChatProvider(Protocol):
    """Provider that parses student text and supplies proof completions."""

    mode: str

    def parse_problem(self, description: str) -> ProblemSpec:
        ...

    def complete(self, messages: Sequence[dict[str, str]]) -> str:
        ...


class MockChatProvider:
    """Deterministic local provider for development and tests."""

    mode = "mock"

    def parse_problem(self, description: str) -> ProblemSpec:
        if not description.strip():
            raise ValueError("describe a geometry problem before submitting")
        return ProblemSpec.from_dict(_MOCK_SPEC, source="mock provider")

    def complete(self, messages: Sequence[dict[str, str]]) -> str:
        _ = messages
        return json.dumps(_MOCK_STEPS)


class OpenAICompatibleChatProvider:
    """OpenAI-compatible problem parser and proof-completion client."""

    mode = "model"

    def __init__(self, *, base_url: str, model: str, api_key: str | None) -> None:
        self._client = OpenAICompatibleClient(
            base_url=base_url,
            model=model,
            api_key=api_key,
        )

    def parse_problem(self, description: str) -> ProblemSpec:
        content = self._client.complete(
            [
                {
                    "role": "system",
                    "content": (
                        "Convert the student's geometry problem into one JSON "
                        "object with fields objects (list of names), program "
                        "(construction DSL), givens (list of claim strings), "
                        "and goal (claim string). Return JSON only. Do not "
                        "include proof steps or HTML."
                    ),
                },
                {"role": "user", "content": description},
            ]
        )
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as error:
            raise ProblemSpecError(
                f"provider returned invalid problem-spec JSON: {error.msg}"
            ) from error
        return ProblemSpec.from_dict(parsed, source="provider response")

    def complete(self, messages: Sequence[dict[str, str]]) -> str:
        return self._client.complete(messages)


def create_chat_provider(settings: AppSettings) -> ChatProvider:
    """Create the configured provider, reading credentials only from the environment."""
    base_url = settings.provider_base_url
    if base_url.startswith("mock://"):
        return MockChatProvider()
    if not base_url.startswith(("http://", "https://")):
        raise ValueError("provider base_url must use http(s) or mock://")
    return OpenAICompatibleChatProvider(
        base_url=base_url,
        model=settings.provider_model,
        api_key=os.getenv("GEOMETRY_MODEL_API_KEY"),
    )
