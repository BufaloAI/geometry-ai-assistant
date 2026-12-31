"""Local FastAPI harness for interactive geometry verification."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
from threading import Lock
from urllib.parse import urlsplit
from urllib.error import URLError
from uuid import uuid4

from fastapi import Body, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse

from dsl.evaluate import ConstructedObject, evaluate_program
from dsl.parser import parse_program
from errors import GeometryError
from geometry.primitives import Circle, Point, Segment
from render.svg import render_svg
from scripts.problem_spec import ProblemSpec, ProblemSpecError
from verify.claims import evaluate_claim_on_objects, parse_claim
from verify.parameters import (
    _substitute_parameter,
    parse_parameter_problem,
    solve_parameter,
)
from verify.solve import ModelClient, OpenAICompatibleClient, solve_problem
from web_harness.chat_provider import (
    ChatProvider,
    OpenAICompatibleVisionOCRProvider,
    VisionOCRProvider,
    create_chat_provider,
)
from web_harness.settings import load_settings


_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_INDEX_PATH = Path(__file__).with_name("index.html")
_SESSION_COOKIE = "geometry_anonymous_session"
_LOGGING_HEADER = "x-geometry-logging"
_SESSION_ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_FINITE_NUMBER = re.compile(
    r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
)


@dataclass(frozen=True)
class _GeneralMathProfile:
    base_url: str | None
    model: str | None
    api_key: str | None
    enabled: bool


class GoldProofClient:
    """Mock model client that returns the selected problem's reference proof."""

    def __init__(self, steps: list[object]) -> None:
        self._steps = steps

    def complete(self, messages: Sequence[dict[str, str]]) -> str:
        _ = messages
        return json.dumps(self._steps)


def _sniff_image_type(image: bytes | bytearray) -> str | None:
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(image) >= 12 and image.startswith(b"RIFF") and image[8:12] == b"WEBP":
        return "image/webp"
    return None


async def _read_image_upload(request: Request) -> tuple[bytes, str]:
    declared_type = (
        request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    )
    if declared_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise HTTPException(
            status_code=415,
            detail="Upload a PNG, JPEG, or WebP image.",
        )
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > _MAX_IMAGE_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail="Problem images must be at most 5 MiB.",
                )
        except ValueError as error:
            raise HTTPException(
                status_code=400,
                detail="Invalid image content length.",
            ) from error

    image = bytearray()
    async for chunk in request.stream():
        if len(image) + len(chunk) > _MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Problem images must be at most 5 MiB.",
            )
        image.extend(chunk)
    image_bytes = bytes(image)
    detected_type = _sniff_image_type(image_bytes)
    if detected_type != declared_type:
        raise HTTPException(
            status_code=415,
            detail="Image content does not match its declared PNG, JPEG, or WebP type.",
        )
    return image_bytes, declared_type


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
    display = problem.get("display")
    if display is not None and not isinstance(display, dict):
        raise HTTPException(status_code=422, detail="Problem display must be an object")
    return problem


def _evaluation_request(
    payload: Mapping[str, object],
) -> tuple[
    int,
    dict[str, tuple[float, float]],
    dict[str, tuple[float, float]],
    dict[str, float | tuple[float, float]],
]:
    unknown_fields = set(payload) - {"seed", "positions", "circle_points", "parameters"}
    if unknown_fields:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported evaluation fields: {', '.join(sorted(unknown_fields))}",
        )
    seed = payload.get("seed", 0)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise HTTPException(status_code=422, detail="seed must be an integer")
    positions = _coordinate_overrides(payload.get("positions", {}), "positions")
    circle_points = _coordinate_overrides(
        payload.get("circle_points", {}),
        "circle_points",
    )
    raw_parameters = payload.get("parameters", {})
    if not isinstance(raw_parameters, dict):
        raise HTTPException(status_code=422, detail="parameters must be an object")
    parameters: dict[str, float | tuple[float, float]] = {}
    for name, value in raw_parameters.items():
        if not isinstance(name, str) or not name:
            raise HTTPException(status_code=422, detail="parameter keys must be text")
        if isinstance(value, list) and len(value) == 2:
            if any(
                isinstance(item, bool) or not isinstance(item, (int, float))
                for item in value
            ):
                raise HTTPException(
                    status_code=422,
                    detail=f"parameter {name!r} must be numeric",
                )
            pair = (float(value[0]), float(value[1]))
            if not all(math.isfinite(item) for item in pair):
                raise HTTPException(
                    status_code=422,
                    detail=f"parameter {name!r} must be finite",
                )
            if any(item <= 0 for item in pair):
                raise HTTPException(
                    status_code=422,
                    detail=f"ratio {name!r} must be positive",
                )
            parameters[name] = pair
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise HTTPException(
                status_code=422,
                detail=f"parameter {name!r} must be numeric",
            )
        number = float(value)
        if not math.isfinite(number):
            raise HTTPException(
                status_code=422,
                detail=f"parameter {name!r} must be finite",
            )
        parameters[name] = number
    return seed, positions, circle_points, parameters


def _coordinate_overrides(
    raw_positions: object,
    field_name: str,
) -> dict[str, tuple[float, float]]:
    if not isinstance(raw_positions, dict):
        raise HTTPException(status_code=422, detail=f"{field_name} must be an object")
    positions: dict[str, tuple[float, float]] = {}
    for name, raw_position in raw_positions.items():
        if not isinstance(name, str) or not name:
            raise HTTPException(
                status_code=422,
                detail=f"{field_name} keys must be non-empty point names",
            )
        if not isinstance(raw_position, dict) or set(raw_position) != {"x", "y"}:
            raise HTTPException(
                status_code=422,
                detail=f"{field_name} entry for {name!r} must contain x and y only",
            )
        coordinates = (raw_position["x"], raw_position["y"])
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            for value in coordinates
        ):
            raise HTTPException(
                status_code=422,
                detail=f"{field_name} entry for {name!r} must use numeric coordinates",
            )
        try:
            x, y = float(coordinates[0]), float(coordinates[1])
        except OverflowError as error:
            raise HTTPException(
                status_code=422,
                detail=f"{field_name} entry for {name!r} must be finite",
            ) from error
        if not math.isfinite(x) or not math.isfinite(y):
            raise HTTPException(
                status_code=422,
                detail=f"{field_name} entry for {name!r} must be finite",
            )
        positions[name] = (x, y)
    return positions


def _numeric_parameters(problem: Mapping[str, object]) -> list[dict[str, object]]:
    if problem.get("shape") != "unique":
        return []
    result: list[dict[str, object]] = []
    givens = problem.get("givens", [])
    if isinstance(givens, list):
        for index, source in enumerate(givens):
            if not isinstance(source, str):
                continue
            try:
                claim = parse_claim(source)
            except GeometryError:
                continue
            if claim.predicate not in {"angle_is", "length_is"}:
                continue
            value = claim.arguments[-1]
            if isinstance(value, float):
                result.append(
                    {
                        "id": f"given-{index}",
                        "kind": "angle" if claim.predicate == "angle_is" else "length",
                        "label": source,
                        "value": value,
                    }
                )

    program = problem.get("program")
    if isinstance(program, str):
        for construction in parse_program(program):
            if construction.operation != "divide" or len(construction.arguments) != 4:
                continue
            first_ratio, second_ratio = construction.arguments[2:]
            if (
                isinstance(first_ratio, (int, float))
                and not isinstance(first_ratio, bool)
                and isinstance(second_ratio, (int, float))
                and not isinstance(second_ratio, bool)
            ):
                result.append(
                    {
                        "id": f"ratio-{construction.name}",
                        "kind": "ratio",
                        "label": f"{construction.name} division ratio",
                        "value": [float(first_ratio), float(second_ratio)],
                    }
                )
    return result


def _replace_numeric_claim(source: str, value: float) -> str:
    parsed = parse_claim(source)
    if parsed.predicate not in {"angle_is", "length_is"}:
        raise ValueError(f"claim {source!r} does not have an editable numeric target")
    replacement = format(value, ".15g")
    updated, count = re.subn(
        rf",\s*{_FINITE_NUMBER.pattern}\s*\)$",
        f", {replacement})",
        source,
    )
    if count != 1:
        raise ValueError(f"could not update numeric target in {source!r}")
    return updated


def _replace_claim_line(source: str, old: str, new: str) -> str:
    return "\n".join(
        new if line.strip() == old else line
        for line in source.splitlines()
    )


def _replace_divide_ratio(
    source: str,
    construction_name: str,
    ratio: tuple[float, float],
) -> str:
    first, second = (format(value, ".15g") for value in ratio)
    pattern = re.compile(
        rf"(^\s*{re.escape(construction_name)}\s*=\s*divide\([^,]+,[^,]+,)"
        r"\s*[^,]+,\s*[^)]+(\).*$)",
        re.MULTILINE,
    )
    updated, count = pattern.subn(rf"\g<1>{first}, {second}\g<2>", source)
    if count != 1:
        raise ValueError(
            f"could not update divide() ratio for {construction_name!r}"
        )
    return updated


def _replace_point_coordinate(
    source: str,
    point_name: str,
    coordinate_index: int,
    value: float,
) -> str:
    if coordinate_index not in (0, 1):
        raise ValueError("point coordinate binding must be 0 or 1")
    replacement = format(value, ".15g")
    x_pattern = re.compile(
        rf"(^\s*{re.escape(point_name)}\s*=\s*point\()\s*[^,]+"
        rf"(,\s*[^)]+\).*$)",
        re.MULTILINE,
    )
    y_pattern = re.compile(
        rf"(^\s*{re.escape(point_name)}\s*=\s*point\([^,]+,)\s*[^)]+"
        rf"(\).*$)",
        re.MULTILINE,
    )
    pattern = x_pattern if coordinate_index == 0 else y_pattern
    updated, count = pattern.subn(
        rf"\g<1>{replacement}\g<2>",
        source,
    )
    if count != 1:
        raise ValueError(f"could not bind parameter to point {point_name!r}")
    return updated


def _apply_problem_parameters(
    problem: dict[str, object],
    values: Mapping[str, float | tuple[float, float]],
) -> tuple[dict[str, object], float | None]:
    if not values:
        return problem, None
    descriptors = {
        str(item["id"]): item for item in _numeric_parameters(problem)
    }
    unknown = set(values) - descriptors.keys()
    if problem.get("shape") != "unique" or unknown:
        invalid = ", ".join(sorted(unknown)) or "parameters"
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported problem parameters: {invalid}",
        )

    updated = dict(problem)
    givens = list(problem.get("givens", []))
    steps = [dict(step) for step in problem["steps"]]
    program = str(problem["program"])
    solver_source = problem.get("parameter_solver")
    bindings = problem.get("parameter_bindings", {})
    if not isinstance(bindings, dict):
        raise HTTPException(status_code=422, detail="parameter_bindings must be an object")
    for parameter_id, value in values.items():
        descriptor = descriptors[parameter_id]
        if descriptor["kind"] in {"angle", "length"}:
            if not isinstance(value, float):
                raise HTTPException(
                    status_code=422,
                    detail=f"Parameter {parameter_id!r} must be a number",
                )
            index = int(parameter_id.removeprefix("given-"))
            old_claim = str(givens[index])
            new_claim = _replace_numeric_claim(old_claim, value)
            givens[index] = new_claim
            steps = [
                {
                    **step,
                    "claim": (
                        new_claim if step.get("claim") == old_claim else step["claim"]
                    ),
                }
                for step in steps
            ]
            if isinstance(solver_source, str):
                solver_source = _replace_claim_line(
                    solver_source,
                    old_claim,
                    new_claim,
                )
                binding = bindings.get(parameter_id)
                if binding is not None:
                    if (
                        not isinstance(binding, dict)
                        or not isinstance(binding.get("point"), str)
                        or isinstance(binding.get("coordinate"), bool)
                        or not isinstance(binding.get("coordinate"), int)
                    ):
                        raise HTTPException(
                            status_code=422,
                            detail=f"Invalid parameter binding for {parameter_id!r}",
                        )
                    solver_source = _replace_point_coordinate(
                        solver_source,
                        binding["point"],
                        binding["coordinate"],
                        value,
                    )
        else:
            if not isinstance(value, tuple):
                raise HTTPException(
                    status_code=422,
                    detail=f"Parameter {parameter_id!r} must be a ratio pair",
                )
            construction_name = parameter_id.removeprefix("ratio-")
            program = _replace_divide_ratio(program, construction_name, value)
            if isinstance(solver_source, str):
                solver_source = _replace_divide_ratio(
                    solver_source,
                    construction_name,
                    value,
                )

    updated["givens"] = givens
    updated["steps"] = steps
    updated["program"] = program
    if isinstance(solver_source, str):
        try:
            parameter = solve_parameter(solver_source)
            parameter_problem = parse_parameter_problem(solver_source)
            updated["program"] = _substitute_parameter(
                parameter_problem.program,
                parameter_problem.name,
                parameter,
            )
        except (GeometryError, ValueError) as error:
            raise HTTPException(
                status_code=422,
                detail=f"Could not solve the edited parameters: {error}",
            ) from error
        return updated, parameter
    raise HTTPException(
        status_code=422,
        detail="This unique problem has no parameter solver",
    )


def _display_spec(
    problem: Mapping[str, object],
    objects: Mapping[str, ConstructedObject],
    claims: list[str],
) -> dict[str, object]:
    source_display = problem.get("display")
    display = source_display if isinstance(source_display, dict) else {}
    allowed_fields = {
        "polygons",
        "segments",
        "circles",
        "hidden_points",
        "label_offsets",
    }
    unknown = set(display) - allowed_fields
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported display fields: {', '.join(sorted(unknown))}",
        )

    polygons = display.get("polygons", [])
    if not isinstance(polygons, list) or not all(
        isinstance(polygon, list)
        and len(polygon) >= 3
        and all(isinstance(name, str) for name in polygon)
        for polygon in polygons
    ):
        raise HTTPException(
            status_code=422,
            detail="display.polygons must be lists of at least three point names",
        )
    raw_segments = display.get("segments", [])
    if not isinstance(raw_segments, list):
        raise HTTPException(status_code=422, detail="display.segments must be a list")
    named_segments: list[dict[str, object]] = []
    for segment in raw_segments:
        if (
            not isinstance(segment, dict)
            or not isinstance(segment.get("name"), str)
            or not isinstance(segment.get("points"), list)
            or len(segment["points"]) != 2
            or not all(isinstance(name, str) for name in segment["points"])
        ):
            raise HTTPException(
                status_code=422,
                detail="display.segments require a name and two point names",
            )
        first_name, second_name = segment["points"]
        if (
            not isinstance(objects.get(first_name), Point)
            or not isinstance(objects.get(second_name), Point)
            or first_name == second_name
        ):
            raise HTTPException(
                status_code=422,
                detail=f"display segment {segment['name']!r} references invalid points",
            )
        named_segments.append(
            {"name": segment["name"], "points": [first_name, second_name]}
        )

    circles = display.get("circles")
    if circles is None:
        circles = [
            name for name, obj in objects.items() if isinstance(obj, Circle)
        ]
    if not isinstance(circles, list) or not all(
        isinstance(name, str) and isinstance(objects.get(name), Circle)
        for name in circles
    ):
        raise HTTPException(
            status_code=422,
            detail="display.circles must name constructed circles",
        )

    hidden_points = display.get("hidden_points", [])
    if not isinstance(hidden_points, list) or not all(
        isinstance(name, str) and isinstance(objects.get(name), Point)
        for name in hidden_points
    ):
        raise HTTPException(
            status_code=422,
            detail="display.hidden_points must name constructed points",
        )
    label_offsets = display.get("label_offsets", {})
    if not isinstance(label_offsets, dict):
        raise HTTPException(
            status_code=422,
            detail="display.label_offsets must be an object",
        )
    normalized_offsets: dict[str, list[float]] = {}
    for name, offset in label_offsets.items():
        if (
            not isinstance(name, str)
            or not isinstance(objects.get(name), Point)
            or not isinstance(offset, list)
            or len(offset) != 2
            or any(
                isinstance(value, bool) or not isinstance(value, (int, float))
                for value in offset
            )
        ):
            raise HTTPException(
                status_code=422,
                detail=f"display label offset for {name!r} must be a numeric pair",
            )
        pair = [float(offset[0]), float(offset[1])]
        if not all(math.isfinite(value) for value in pair):
            raise HTTPException(
                status_code=422,
                detail=f"display label offset for {name!r} must be finite",
            )
        normalized_offsets[name] = pair

    segment_records: dict[str, Segment] = _segments_for_claims(claims, objects)
    for segment in named_segments:
        names = segment["points"]
        assert isinstance(names, list)
        first, second = objects[names[0]], objects[names[1]]
        assert isinstance(first, Point) and isinstance(second, Point)
        segment_records[str(segment["name"])] = Segment(first, second)
    normalized_segments = [
        {
            "name": name,
            "points": [segment.start.name, segment.end.name],
        }
        for name, segment in sorted(segment_records.items())
    ]

    normalized_polygons: list[list[str]] = []
    for polygon in polygons:
        if any(not isinstance(objects.get(name), Point) for name in polygon):
            raise HTTPException(
                status_code=422,
                detail=f"display polygon {polygon!r} references a non-point",
            )
        normalized_polygons.append(polygon)
    return {
        "polygons": normalized_polygons,
        "segments": normalized_segments,
        "circles": circles,
        "hidden_points": hidden_points,
        "label_offsets": normalized_offsets,
        "_segment_objects": segment_records,
    }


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
    circle_points: dict[str, tuple[float, float]],
    parameters: Mapping[str, float | tuple[float, float]],
) -> dict[str, object]:
    parameter_value: float | None = None
    if parameters:
        problem, parameter_value = _apply_problem_parameters(problem, parameters)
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
    circle_point_names = {
        construction.name
        for construction in parse_program(program)
        if construction.operation == "circle_point"
    }
    invalid_circle_points = set(circle_points) - circle_point_names
    if invalid_circle_points:
        names = ", ".join(sorted(invalid_circle_points))
        raise HTTPException(
            status_code=422,
            detail=f"Only circle_point constructions may be moved: {names}",
        )
    try:
        objects = evaluate_program(
            program,
            seed=seed,
            free_point_overrides=positions,
            circle_point_overrides=circle_points,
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

    all_claims = [str(record["claim"]) for record in claim_records]
    display = _display_spec(problem, objects, all_claims)
    hidden_names = set(display["hidden_points"])
    object_records: list[dict[str, object]] = []
    for name, obj in objects.items():
        if isinstance(obj, Point):
            if name in hidden_names:
                continue
            object_records.append(
                {
                    "name": name,
                    "kind": "point",
                    "x": obj.x,
                    "y": obj.y,
                    "draggable": name in free_names or name in circle_point_names,
                    "drag_handle": (
                        "circle-point"
                        if name in circle_point_names
                        else "free-point"
                        if name in free_names
                        else None
                    ),
                }
            )
        elif isinstance(obj, Circle):
            object_records.append(
                {
                    "name": name,
                    "kind": "circle",
                    "center": obj.center.name,
                    "radius": obj.radius,
                    "draggable": obj.center.name in free_names,
                    "drag_handle": "center" if obj.center.name in free_names else None,
                }
            )
    draw_ops = [
        draw_item
        for step in steps
        if isinstance(step, dict) and isinstance(step.get("draw"), list)
        for draw_item in step["draw"]
        if isinstance(draw_item, dict)
    ]
    angle_marks: set[str] = set()
    for source in all_claims:
        try:
            parsed = parse_claim(source)
        except GeometryError:
            continue
        if parsed.predicate == "angle_is":
            point_names = parsed.object_names
            if len(point_names) == 3:
                marker = "".join(point_names)
                if marker not in angle_marks:
                    angle_marks.add(marker)
                    draw_ops.append({"op": "mark_angle", "objs": [marker]})

    public_display = {
        key: value
        for key, value in display.items()
        if not key.startswith("_")
    }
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
        "free_points": sorted(free_names - hidden_names),
        "circle_points": sorted(circle_point_names - hidden_names),
        "positions": positions,
        "circle_point_positions": circle_points,
        "unique": problem.get("shape") == "unique",
        "numeric_parameters": _numeric_parameters(problem),
        "parameter_value": parameter_value,
        "display": public_display,
        "svg": render_svg(
            objects=objects,
            segments=display["_segment_objects"],
            draw_ops=draw_ops,
            polygons=display["polygons"],
            circle_names=display["circles"],
            hidden_points=display["hidden_points"],
            label_offsets={
                name: (offset[0], offset[1])
                for name, offset in display["label_offsets"].items()
            },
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
    chat_provider: ChatProvider | None = None,
    general_math_client: ModelClient | None = None,
    vision_ocr_provider: VisionOCRProvider | None = None,
) -> FastAPI:
    """Create the local harness app with testable paths and model settings."""
    settings = load_settings()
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
    configured_chat_provider = chat_provider or create_chat_provider(settings)
    configured_vision_ocr_provider = (
        vision_ocr_provider
        if vision_ocr_provider is not None
        else OpenAICompatibleVisionOCRProvider(
            base_url=settings.geometry_ocr_base_url,
            model=settings.geometry_ocr_model,
            api_key=os.getenv("GEOMETRY_OCR_API_KEY"),
        )
    )
    general_math_profiles = {
        "open": _GeneralMathProfile(
            base_url=settings.general_math_base_url,
            model=settings.general_math_model,
            api_key=os.getenv(
                "GENERAL_MATH_API_KEY",
                os.getenv("OPENAI_API_KEY"),
            ),
            enabled=True,
        ),
        "grpo": _GeneralMathProfile(
            base_url=settings.general_math_grpo_base_url,
            model=settings.general_math_grpo_model,
            api_key=os.getenv(
                "GENERAL_MATH_GRPO_API_KEY",
                os.getenv("OPENAI_API_KEY"),
            ),
            enabled=settings.general_math_grpo_enabled,
        ),
    }
    configured_general_math_clients: dict[str, ModelClient] = {}
    for profile_id, profile in general_math_profiles.items():
        if (
            not profile.enabled
            or profile.base_url is None
            or profile.model is None
        ):
            continue
        configured_general_math_clients[profile_id] = (
            general_math_client
            if general_math_client is not None
            else OpenAICompatibleClient(
                base_url=profile.base_url,
                api_key=profile.api_key,
                model=profile.model,
            )
        )
    log_lock = Lock()
    app = FastAPI(title=settings.product_name)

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

    @app.get("/api/config")
    def get_app_config() -> dict[str, object]:
        return {
            "product_name": settings.product_name,
            "default_general_math_profile": "open",
            "general_math_profiles": [
                {
                    "id": profile_id,
                    "model": profile.model or "",
                    "configured": profile.base_url is not None
                    and profile.model is not None,
                    "enabled": profile_id in configured_general_math_clients,
                }
                for profile_id, profile in general_math_profiles.items()
            ],
        }

    @app.post("/api/chat/ocr")
    async def transcribe_chat_image(request: Request) -> dict[str, str]:
        image, media_type = await _read_image_upload(request)
        try:
            transcription = configured_vision_ocr_provider.transcribe(
                image,
                media_type,
            )
        except (URLError, TimeoutError, ValueError) as error:
            raise HTTPException(
                status_code=502,
                detail=f"Problem image OCR failed: {error}",
            ) from error
        if not transcription.strip():
            raise HTTPException(
                status_code=502,
                detail="Problem image OCR returned an empty transcription.",
            )
        return {"transcription": transcription}

    @app.post("/api/general-math/solve")
    def solve_general_math(
        payload: dict[str, object] = Body(...),
    ) -> dict[str, str]:
        unknown_fields = set(payload) - {"question", "profile"}
        if unknown_fields:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Unsupported general-math fields: "
                    + ", ".join(sorted(unknown_fields))
                ),
            )
        question = payload.get("question")
        if not isinstance(question, str) or not question.strip():
            raise HTTPException(
                status_code=422,
                detail="Enter a general math question before submitting.",
            )
        if len(question) > 5000:
            raise HTTPException(
                status_code=413,
                detail="General math questions must be at most 5000 characters.",
            )
        profile_id = payload.get("profile", "open")
        if not isinstance(profile_id, str) or profile_id not in general_math_profiles:
            raise HTTPException(
                status_code=422,
                detail="Choose a supported general-math model profile.",
            )
        profile = general_math_profiles[profile_id]
        client = configured_general_math_clients.get(profile_id)
        if client is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "The GRPO profile is disabled or not configured. After "
                    "training, set GENERAL_MATH_GRPO_BASE_URL and "
                    "GENERAL_MATH_GRPO_MODEL for its server, then explicitly "
                    "set GENERAL_MATH_GRPO_ENABLED=true."
                ),
            )
        try:
            answer = client.complete(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a helpful general mathematics tutor. "
                            "Solve the student's question step by step and "
                            "reply in the language they used. State any "
                            "assumptions. Your answer is not independently "
                            "verified; do not claim that it has been verified."
                        ),
                    },
                    {"role": "user", "content": question.strip()},
                ]
            )
        except (URLError, TimeoutError, ValueError) as error:
            raise HTTPException(
                status_code=502,
                detail=f"General math model request failed: {error}",
            ) from error
        if not answer.strip():
            raise HTTPException(
                status_code=502,
                detail="General math model returned an empty answer.",
            )
        return {
            "answer": answer,
            "status": "unverified",
            "profile": profile_id,
            "model": profile.model or "",
        }

    @app.post("/api/chat/parse")
    def parse_chat_problem(payload: dict[str, object] = Body(...)) -> dict[str, object]:
        unknown_fields = set(payload) - {"description"}
        if unknown_fields:
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported chat fields: {', '.join(sorted(unknown_fields))}",
            )
        description = payload.get("description")
        if not isinstance(description, str) or not description.strip():
            raise HTTPException(
                status_code=422,
                detail="Describe a geometry problem before submitting.",
            )
        if len(description) > 5000:
            raise HTTPException(
                status_code=413,
                detail="Problem descriptions must be at most 5000 characters.",
            )
        try:
            spec = configured_chat_provider.parse_problem(description)
        except ProblemSpecError as error:
            raise HTTPException(
                status_code=422,
                detail=f"Could not parse the problem; edit the description and try again: {error}",
            ) from error
        except (URLError, TimeoutError, ValueError) as error:
            raise HTTPException(
                status_code=502,
                detail=f"Problem parser failed: {error}",
            ) from error
        return {
            "mode": configured_chat_provider.mode,
            "spec": spec.to_dict(),
        }

    @app.post("/api/chat/solve")
    def solve_chat_problem(payload: dict[str, object] = Body(...)) -> dict[str, object]:
        unknown_fields = set(payload) - {"confirmed", "spec", "language"}
        if unknown_fields:
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported chat fields: {', '.join(sorted(unknown_fields))}",
            )
        if payload.get("confirmed") is not True:
            raise HTTPException(
                status_code=409,
                detail="Confirm the edited problem spec before solving.",
            )
        language = payload.get("language", "en")
        if not isinstance(language, str) or language not in {"en", "tr"}:
            raise HTTPException(
                status_code=422,
                detail="Language must be 'en' or 'tr'.",
            )
        try:
            spec = ProblemSpec.from_dict(payload.get("spec"), source="edited spec")
        except ProblemSpecError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        try:
            objects = evaluate_program(spec.program, seed=0)
        except (GeometryError, ValueError) as error:
            raise HTTPException(status_code=422, detail=f"Invalid construction: {error}") from error
        if set(spec.objects) != set(objects):
            raise HTTPException(
                status_code=422,
                detail="The objects list must match the construction program.",
            )
        referenced_names = {
            name
            for claim in (*spec.givens, spec.goal)
            for name in parse_claim(claim).object_names
        }
        unknown_names = referenced_names - set(objects)
        if unknown_names:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Claims reference objects not built by the construction: "
                    + ", ".join(sorted(unknown_names))
                ),
            )
        problem: dict[str, object] = {
            "id": "chat",
            "name": "Student geometry problem",
            "metadata": {"response_language": language},
            **spec.to_dict(),
            "steps": [],
        }
        result = solve_problem(
            problem,
            configured_chat_provider,
            retry_cap=1,
            n=20,
            seed=0,
            log_path=None,
        )
        renderable_steps = [
            step
            for step in result.final_steps
            if isinstance(step, dict)
            and isinstance(step.get("claim"), str)
            and isinstance(step.get("kind"), str)
        ]
        rendered_problem = {**problem, "steps": renderable_steps}
        malformed_step_count = len(result.final_steps) - len(renderable_steps)
        figure_result = _evaluate_problem(
            "chat",
            rendered_problem,
            seed=0,
            positions={},
            circle_points={},
            parameters={},
        )
        return {
            "mode": configured_chat_provider.mode,
            "status": result.status,
            "attempt_count": len(result.attempts),
            "final_steps": list(result.final_steps),
            "malformed_step_count": malformed_step_count,
            "attempts": [
                {
                    "attempt": attempt.attempt,
                    "status": attempt.status,
                    "score": attempt.score,
                    "feedback": [
                        {
                            "step_id": feedback.step_id,
                            "errors": list(feedback.errors),
                        }
                        for feedback in attempt.feedback
                    ],
                }
                for attempt in result.attempts
            ],
            "figure": figure_result,
        }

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
        seed, positions, circle_points, parameters = _evaluation_request(payload)
        return _evaluate_problem(
            problem_id,
            problem,
            seed=seed,
            positions=positions,
            circle_points=circle_points,
            parameters=parameters,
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
