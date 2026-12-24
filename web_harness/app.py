"""Local FastAPI harness for interactive geometry verification."""

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
from threading import Lock
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import Body, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse

from dsl.evaluate import ConstructedObject, evaluate_program
from dsl.parser import parse_program
from errors import GeometryError
from geometry.primitives import Circle, Point, Segment
from render.svg import render_svg
from verify.claims import evaluate_claim_on_objects, parse_claim
from verify.solve import ModelClient, OpenAICompatibleClient, solve_problem


_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_INDEX_PATH = Path(__file__).with_name("index.html")
_SESSION_COOKIE = "geometry_anonymous_session"
_LOGGING_HEADER = "x-geometry-logging"
_SESSION_ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")


class GoldProofClient:
    """Mock model client that returns the selected problem's reference proof."""

    def __init__(self, steps: list[object]) -> None:
        self._steps = steps

    def complete(self, messages: Sequence[dict[str, str]]) -> str:
        _ = messages
        return json.dumps(self._steps)


def _read_problem(root: Path, problem_id: str) -> dict[str, object]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", problem_id):
        raise HTTPException(status_code=404, detail="Problem not found")
    resolved_root = root.resolve()
    path = (root / f"{problem_id}.json").resolve()
    if not path.is_relative_to(resolved_root) or not path.is_file():
        raise HTTPException(status_code=404, detail="Problem not found")
    try:
        problem = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=422,
            detail=f"Problem file {path.name!r} contains invalid JSON",
        ) from error
    except OSError as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not read problem file {path.name!r}",
        ) from error
    if not isinstance(problem, dict):
        raise HTTPException(status_code=422, detail="Problem must be a JSON object")
    if not isinstance(problem.get("program"), str):
        raise HTTPException(status_code=422, detail="Problem program must be text")
    if not isinstance(problem.get("goal"), str):
        raise HTTPException(status_code=422, detail="Problem goal must be text")
    givens = problem.get("givens", [])
    if not isinstance(givens, list) or not all(
        isinstance(given, str) for given in givens
    ):
        raise HTTPException(
            status_code=422,
            detail="Problem givens must be a list of claims",
        )
    steps = problem.get("steps")
    if not isinstance(steps, list) or not all(
        isinstance(step, dict)
        and isinstance(step.get("claim"), str)
        and isinstance(step.get("kind"), str)
        for step in steps
    ):
        raise HTTPException(
            status_code=422,
            detail="Problem steps must contain a kind and a claim",
        )
    return problem


def _evaluation_request(
    payload: Mapping[str, object],
) -> tuple[int, dict[str, tuple[float, float]]]:
    unknown_fields = set(payload) - {"seed", "positions"}
    if unknown_fields:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported evaluation fields: {', '.join(sorted(unknown_fields))}",
        )
    seed = payload.get("seed", 0)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise HTTPException(status_code=422, detail="seed must be an integer")
    raw_positions = payload.get("positions", {})
    if not isinstance(raw_positions, dict):
        raise HTTPException(status_code=422, detail="positions must be an object")

    positions: dict[str, tuple[float, float]] = {}
    for name, raw_position in raw_positions.items():
        if not isinstance(name, str) or not name:
            raise HTTPException(
                status_code=422,
                detail="position keys must be non-empty point names",
            )
        if not isinstance(raw_position, dict) or set(raw_position) != {"x", "y"}:
            raise HTTPException(
                status_code=422,
                detail=f"position for {name!r} must contain x and y only",
            )
        coordinates = (raw_position["x"], raw_position["y"])
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            for value in coordinates
        ):
            raise HTTPException(
                status_code=422,
                detail=f"position for {name!r} must use numeric coordinates",
            )
        try:
            x, y = float(coordinates[0]), float(coordinates[1])
        except OverflowError as error:
            raise HTTPException(
                status_code=422,
                detail=f"position for {name!r} must be finite",
            ) from error
        if not math.isfinite(x) or not math.isfinite(y):
            raise HTTPException(
                status_code=422,
                detail=f"position for {name!r} must be finite",
            )
        positions[name] = (x, y)
    return seed, positions


def _free_point_names(program: str) -> set[str]:
    return {
        construction.name
        for construction in parse_program(program)
        if construction.operation in ("free", "free_point")
    }


def _segments_for_claims(
    claims: list[str],
    objects: Mapping[str, ConstructedObject],
) -> dict[str, Segment]:
    segments: dict[str, Segment] = {}

    def add_segment(first_name: object, second_name: object) -> None:
        if (
            not isinstance(first_name, str)
            or not isinstance(second_name, str)
            or first_name == second_name
            or not isinstance(objects.get(first_name), Point)
            or not isinstance(objects.get(second_name), Point)
        ):
            return
        first = objects[first_name]
        second = objects[second_name]
        assert isinstance(first, Point) and isinstance(second, Point)
        key = f"{first_name}{second_name}"
        segments.setdefault(key, Segment(first, second))

    for source in claims:
        try:
            claim = parse_claim(source)
        except GeometryError:
            continue
        arguments = claim.arguments
        if claim.predicate == "collinear":
            add_segment(arguments[0], arguments[-1])
        elif claim.predicate in {"parallel", "perp", "eq_len"}:
            add_segment(arguments[0], arguments[1])
            add_segment(arguments[2], arguments[3])
        elif claim.predicate == "eq_angle":
            for index in (0, 3):
                add_segment(arguments[index], arguments[index + 1])
                add_segment(arguments[index + 1], arguments[index + 2])
        elif claim.predicate == "angle_is":
            add_segment(arguments[0], arguments[1])
            add_segment(arguments[1], arguments[2])
        elif claim.predicate == "length_is":
            add_segment(arguments[0], arguments[1])
        elif claim.predicate == "tangent":
            add_segment(arguments[1], arguments[2])
        elif claim.predicate == "concyclic":
            point_names = claim.object_names
            for index, name in enumerate(point_names):
                add_segment(name, point_names[(index + 1) % len(point_names)])
    return segments


def _evaluate_claim_record(
    record_id: str,
    role: str,
    kind: str,
    source: str,
    objects: Mapping[str, ConstructedObject],
) -> dict[str, object]:
    try:
        parsed = parse_claim(source)
        evaluation = evaluate_claim_on_objects(source, objects)
    except GeometryError as error:
        return {
            "id": record_id,
            "role": role,
            "kind": kind,
            "claim": source,
            "objects": [],
            "status": "inconclusive",
            "deviation": None,
            "threshold": None,
            "explanation": str(error),
        }
    return {
        "id": record_id,
        "role": role,
        "kind": kind,
        "claim": source,
        "objects": list(parsed.object_names),
        "status": "verified" if evaluation.verdict else "broken",
        "deviation": evaluation.deviation,
        "threshold": evaluation.threshold,
        "explanation": evaluation.explanation,
    }


def _evaluate_problem(
    problem_id: str,
    problem: dict[str, object],
    *,
    seed: int,
    positions: dict[str, tuple[float, float]],
) -> dict[str, object]:
    program = problem["program"]
    assert isinstance(program, str)
    free_names = _free_point_names(program)
    invalid_overrides = set(positions) - free_names
    if invalid_overrides:
        names = ", ".join(sorted(invalid_overrides))
        raise HTTPException(
            status_code=422,
            detail=f"Only free points may be moved; invalid names: {names}",
        )
    try:
        objects = evaluate_program(
            program,
            seed=seed,
            free_point_overrides=positions,
        )
    except (GeometryError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    steps = problem["steps"]
    givens = problem.get("givens", [])
    goal = problem["goal"]
    assert isinstance(steps, list) and isinstance(givens, list)
    assert isinstance(goal, str)
    claim_records: list[dict[str, object]] = []
    seen_step_givens: set[str] = set()
    for index, step in enumerate(steps):
        assert isinstance(step, dict)
        step_id = step.get("id")
        if not isinstance(step_id, str) or not step_id:
            step_id = f"s{index + 1}"
        claim = step["claim"]
        kind = step["kind"]
        assert isinstance(claim, str) and isinstance(kind, str)
        display_kind = (
            "construction"
            if kind == "given" and step.get("source") == "construction"
            else kind
        )
        claim_records.append(
            _evaluate_claim_record(
                f"step:{step_id}",
                "step",
                display_kind,
                claim,
                objects,
            )
        )
        if kind == "given":
            seen_step_givens.add(claim)
    for index, given in enumerate(givens):
        assert isinstance(given, str)
        if given not in seen_step_givens:
            claim_records.append(
                _evaluate_claim_record(
                    f"given:{index + 1}",
                    "given",
                    "given",
                    given,
                    objects,
                )
            )
    goal_record = _evaluate_claim_record(
        "goal",
        "goal",
        "goal",
        goal,
        objects,
    )
    claim_records.append(goal_record)

    record_by_id = {str(record["id"]): record for record in claim_records}
    step_records = []
    for index, step in enumerate(steps):
        assert isinstance(step, dict)
        step_id = step.get("id")
        if not isinstance(step_id, str) or not step_id:
            step_id = f"s{index + 1}"
        result = record_by_id[f"step:{step_id}"]
        step_records.append(
            {
                "id": step_id,
                "kind": step.get("kind"),
                "display_kind": result["kind"],
                "claim": step["claim"],
                "why": step.get("why", ""),
                "uses": step.get("uses", []),
                "draw": step.get("draw", []),
                "objects": result["objects"],
                "status": result["status"],
                "deviation": result["deviation"],
            }
        )

    object_records: list[dict[str, object]] = []
    for name, obj in objects.items():
        if isinstance(obj, Point):
            object_records.append(
                {
                    "name": name,
                    "kind": "point",
                    "x": obj.x,
                    "y": obj.y,
                    "draggable": name in free_names,
                }
            )
        elif isinstance(obj, Circle):
            object_records.append(
                {
                    "name": name,
                    "kind": "circle",
                    "center": obj.center.name,
                    "radius": obj.radius,
                    "draggable": False,
                }
            )
    all_claims = [str(record["claim"]) for record in claim_records]
    draw_ops = [
        draw_item
        for step in steps
        if isinstance(step, dict) and isinstance(step.get("draw"), list)
        for draw_item in step["draw"]
        if isinstance(draw_item, dict)
    ]
    return {
        "id": problem_id,
        "name": str(problem.get("name", problem_id)),
        "program": program,
        "givens": givens,
        "goal": goal,
        "steps": step_records,
        "claims": claim_records,
        "goal_status": goal_record["status"],
        "goal_deviation": goal_record["deviation"],
        "objects": object_records,
        "free_points": sorted(free_names),
        "positions": positions,
        "svg": render_svg(
            objects=objects,
            segments=_segments_for_claims(all_claims, objects),
            draw_ops=draw_ops,
        ),
    }


def _client_for_problem(
    problem: dict[str, object],
    configured_base_url: str | None,
) -> tuple[ModelClient, str]:
    if configured_base_url is None or configured_base_url == "mock://gold":
        steps = problem.get("steps")
        assert isinstance(steps, list)
        return GoldProofClient(steps), "mock"
    parsed_url = urlsplit(configured_base_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise ValueError(
            "GEOMETRY_MODEL_BASE_URL must be an http(s) URL or mock://gold"
        )
    return (
        OpenAICompatibleClient(
            base_url=configured_base_url,
            api_key=os.getenv("GEOMETRY_MODEL_API_KEY"),
            model=os.getenv("GEOMETRY_MODEL_NAME", "geometry-solver"),
        ),
        "model",
    )


def create_app(
    problems_dir: str | Path | None = None,
    *,
    log_path: str | Path | None = None,
    model_base_url: str | None = None,
) -> FastAPI:
    """Create the local harness app with testable paths and model settings."""
    configured_root = (
        problems_dir
        or os.getenv("GEOMETRY_PROBLEMS_DIR")
        or _REPOSITORY_ROOT / "problems"
    )
    root = Path(configured_root)
    if not root.is_absolute():
        root = _REPOSITORY_ROOT / root
    root = root.resolve()
    configured_log = (
        Path(log_path)
        if log_path is not None
        else _REPOSITORY_ROOT / "data" / "web_sessions.jsonl"
    )
    configured_base_url = (
        model_base_url
        if model_base_url is not None
        else os.getenv("GEOMETRY_MODEL_BASE_URL")
    )
    log_lock = Lock()
    app = FastAPI(title="Geometry proof harness")

    @app.middleware("http")
    async def anonymous_usage_logging(
        request: Request,
        call_next,
    ) -> Response:
        response = await call_next(request)
        if request.headers.get(_LOGGING_HEADER) != "opt-in":
            return response
        session_id = request.cookies.get(_SESSION_COOKIE, "")
        if not _SESSION_ID_PATTERN.fullmatch(session_id):
            session_id = uuid4().hex
            response.set_cookie(
                _SESSION_COOKIE,
                session_id,
                httponly=True,
                samesite="strict",
                secure=False,
            )
        route = request.scope.get("route")
        record = {
            "session_id": session_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "route": getattr(route, "path", "unknown"),
            "status_code": response.status_code,
        }
        with log_lock:
            configured_log.parent.mkdir(parents=True, exist_ok=True)
            with configured_log.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
        return response

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        try:
            page = _INDEX_PATH.read_text(encoding="utf-8")
        except OSError as error:
            raise HTTPException(
                status_code=500,
                detail="Could not read the web harness page",
            ) from error
        return HTMLResponse(page)

    @app.get("/api/problems")
    def list_problems() -> dict[str, object]:
        if not root.is_dir():
            raise HTTPException(
                status_code=500,
                detail=f"Problem directory does not exist: {root}",
            )
        problems = []
        for path in sorted(root.glob("*.json")):
            if path.is_file():
                problem = _read_problem(root, path.stem)
                problems.append(
                    {
                        "id": path.stem,
                        "name": str(problem.get("name", path.stem)),
                    }
                )
        return {"problems": problems}

    @app.post("/api/problems/{problem_id}/evaluate")
    def evaluate_problem_endpoint(
        problem_id: str,
        payload: dict[str, object] = Body(...),
    ) -> dict[str, object]:
        problem = _read_problem(root, problem_id)
        seed, positions = _evaluation_request(payload)
        return _evaluate_problem(
            problem_id,
            problem,
            seed=seed,
            positions=positions,
        )

    @app.post("/solve")
    def solve_endpoint(payload: dict[str, object] = Body(...)) -> dict[str, object]:
        unknown_fields = set(payload) - {"problem_id", "retry_cap", "n", "seed"}
        if unknown_fields:
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported solve fields: {', '.join(sorted(unknown_fields))}",
            )
        problem_id = payload.get("problem_id")
        if not isinstance(problem_id, str):
            raise HTTPException(
                status_code=422,
                detail="problem_id must be a string",
            )
        retry_cap = payload.get("retry_cap", 0)
        sample_count = payload.get("n", 20)
        seed = payload.get("seed", 0)
        if (
            isinstance(retry_cap, bool)
            or not isinstance(retry_cap, int)
            or not 0 <= retry_cap <= 4
        ):
            raise HTTPException(
                status_code=422,
                detail="retry_cap must be an integer from 0 to 4",
            )
        if (
            isinstance(sample_count, bool)
            or not isinstance(sample_count, int)
            or not 15 <= sample_count <= 100
        ):
            raise HTTPException(
                status_code=422,
                detail="n must be an integer from 15 to 100",
            )
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise HTTPException(status_code=422, detail="seed must be an integer")
        problem = _read_problem(root, problem_id)
        try:
            client, mode = _client_for_problem(problem, configured_base_url)
        except ValueError as error:
            raise HTTPException(status_code=500, detail=str(error)) from error
        result = solve_problem(
            problem,
            client,
            retry_cap=retry_cap,
            n=sample_count,
            seed=seed,
            log_path=None,
        )
        return {
            "mode": mode,
            "status": result.status,
            "attempt_count": len(result.attempts),
            "final_steps": list(result.final_steps),
            "attempts": [
                {
                    "attempt": attempt.attempt,
                    "status": attempt.status,
                    "score": attempt.score,
                    "feedback": [
                        {
                            "step_id": feedback.step_id,
                            "errors": list(feedback.errors),
                            "failing_instances": feedback.failing_instances,
                        }
                        for feedback in attempt.feedback
                    ],
                }
                for attempt in result.attempts
            ],
        }

    return app


app = create_app()
