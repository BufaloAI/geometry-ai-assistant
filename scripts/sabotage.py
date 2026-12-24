"""Measure random-verifier acceptance of deliberately perturbed true claims."""

import argparse
from dataclasses import dataclass
import json
import logging
import math
from pathlib import Path
import random

from dsl.evaluate import evaluate_program
from dsl.parser import parse_program
from errors import GeometryError
from geometry.primitives import Point
from verify.claims import Claim, parse_claim, verify_claim
from verify.predicates import DEFAULT_TOLERANCE, PREDICATES

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class CategoryStats:
    """Attempt and false-accept counts for one mutation category."""

    attempts: int
    false_accepts: int
    raw_attempts: int = 0
    raw_false_accepts: int = 0
    tautological_drops: int = 0
    truly_true_drops: int = 0
    adjudicated_drops: int = 0

    @property
    def false_accept_rate(self) -> float:
        """Return the false-accept fraction, or zero when no attempts exist."""
        return self.false_accepts / self.attempts if self.attempts else 0.0


@dataclass(frozen=True)
class SabotageReport:
    """Aggregate verifier results for generated false-claim perturbations."""

    categories: dict[str, CategoryStats]
    raw_attempts: int = 0
    raw_false_accepts: int = 0
    tautological_drops: int = 0
    truly_true_drops: int = 0
    adjudicated_drops: int = 0
    claims_audited: int = 0
    unadjudicated_accepts: tuple[str, ...] = ()

    @property
    def attempts(self) -> int:
        """Return the total number of perturbed claims tested."""
        return sum(category.attempts for category in self.categories.values())

    @property
    def false_accepts(self) -> int:
        """Return how many perturbed claims were accepted as verified."""
        return sum(category.false_accepts for category in self.categories.values())

    @property
    def false_accept_rate(self) -> float:
        """Return the overall false-accept fraction."""
        return self.false_accepts / self.attempts if self.attempts else 0.0

    @property
    def raw_false_accept_rate(self) -> float:
        """Return the raw false-accept fraction before exclusions."""
        return (
            self.raw_false_accepts / self.raw_attempts
            if self.raw_attempts
            else 0.0
        )


def _render_claim(predicate: str, arguments: tuple[str | float, ...]) -> str:
    rendered = (value if isinstance(value, str) else repr(value) for value in arguments)
    return f"{predicate}({', '.join(rendered)})"


def _canonical_claim(claim: Claim) -> tuple[object, ...]:
    arguments = claim.arguments
    if claim.predicate in {"collinear", "concyclic"}:
        return claim.predicate, tuple(sorted(arguments))
    if claim.predicate in {"parallel", "perp", "eq_len"}:
        lines = (tuple(sorted(arguments[:2])), tuple(sorted(arguments[2:])))
        return claim.predicate, tuple(sorted(lines))
    if claim.predicate == "length_is":
        return claim.predicate, tuple(sorted(arguments[:2])), arguments[2]
    if claim.predicate == "angle_is":
        return claim.predicate, arguments[1], tuple(sorted((arguments[0], arguments[2]))), arguments[3]
    if claim.predicate == "eq_angle":
        first = (arguments[1], tuple(sorted((arguments[0], arguments[2]))))
        second = (arguments[4], tuple(sorted((arguments[3], arguments[5]))))
        return claim.predicate, tuple(sorted((first, second)))
    if claim.predicate == "tangent":
        return claim.predicate, arguments[0], tuple(sorted(arguments[1:]))
    return claim.predicate, arguments


def _construction_lines(program: str) -> tuple[frozenset[str], ...]:
    constructions = parse_program(program)
    lines: list[frozenset[str]] = []
    midpoints: list[tuple[str, str, str]] = []
    for construction in constructions:
        args = construction.arguments
        if construction.operation == "midpoint":
            first, second = args
            lines.append(frozenset((construction.name, first, second)))
            midpoints.append((construction.name, first, second))
        elif construction.operation in {"divide", "foot"}:
            if construction.operation == "divide":
                first, second = args[:2]
            else:
                _, first, second = args
            lines.append(frozenset((construction.name, first, second)))
        elif construction.operation == "angle_bisector_foot":
            first, _, second = args
            lines.append(frozenset((construction.name, first, second)))
        elif construction.operation in {"intersection", "line_intersection"}:
            first, second, third, fourth = args
            lines.extend(
                (
                    frozenset((first, construction.name, second)),
                    frozenset((third, construction.name, fourth)),
                )
            )
        elif (
            construction.operation == "rotate"
            and len(args) == 3
            and isinstance(args[2], (int, float))
            and float(args[2]) % 180.0 == 0.0
        ):
            point, center, _ = args
            lines.append(frozenset((point, center, construction.name)))

    for construction in constructions:
        if construction.operation != "centroid":
            continue
        first, second, third = construction.arguments
        for midpoint, endpoint_a, endpoint_b in midpoints:
            if {endpoint_a, endpoint_b} == {second, third}:
                lines.append(
                    frozenset((first, midpoint, construction.name))
                )
    return tuple(line for line in lines if all(isinstance(point, str) for point in line))


def _line_direction(
    first: str,
    second: str,
    lines: tuple[frozenset[str], ...],
) -> tuple[str, tuple[str, ...]]:
    containing = [tuple(sorted(line)) for line in lines if {first, second} <= line]
    if containing:
        return "line", min(containing)
    return "pair", tuple(sorted((first, second)))


def _parallel_direction_pairs(
    program: str,
    lines: tuple[frozenset[str], ...],
) -> tuple[
    tuple[tuple[str, tuple[str, ...]], tuple[str, tuple[str, ...]]], ...
]:
    constructions = parse_program(program)
    midpoints = [
        (construction.name, *construction.arguments)
        for construction in constructions
        if construction.operation == "midpoint"
    ]
    pairs = []
    for first_midpoint, vertex_a, endpoint_a in midpoints:
        for second_midpoint, vertex_b, endpoint_b in midpoints:
            if first_midpoint == second_midpoint or vertex_a != vertex_b:
                continue
            pairs.append(
                (
                    _line_direction(first_midpoint, second_midpoint, lines),
                    _line_direction(endpoint_a, endpoint_b, lines),
                )
            )
    return tuple(pairs)


def _ray_relations(
    program: str,
) -> tuple[
    set[tuple[str, frozenset[str]]],
    set[tuple[str, frozenset[str]]],
]:
    same_ray: set[tuple[str, frozenset[str]]] = set()
    opposite_ray: set[tuple[str, frozenset[str]]] = set()
    for construction in parse_program(program):
        if construction.operation == "midpoint":
            first, second = construction.arguments
            midpoint = construction.name
            same_ray.add((first, frozenset((midpoint, second))))
            same_ray.add((second, frozenset((midpoint, first))))
            opposite_ray.add((midpoint, frozenset((first, second))))
        elif construction.operation in {"intersection", "line_intersection"}:
            first, second, third, fourth = construction.arguments
            opposite_ray.add(
                (construction.name, frozenset((first, second)))
            )
            opposite_ray.add(
                (construction.name, frozenset((third, fourth)))
            )
        elif (
            construction.operation == "rotate"
            and len(construction.arguments) == 3
            and isinstance(construction.arguments[2], (int, float))
            and float(construction.arguments[2]) % 180.0 == 0.0
        ):
            point, center, _ = construction.arguments
            opposite_ray.add(
                (center, frozenset((point, construction.name)))
            )
    return same_ray, opposite_ray


def _direction_class(
    direction: tuple[str, tuple[str, ...]],
    parallel_pairs: tuple[
        tuple[tuple[str, tuple[str, ...]], tuple[str, tuple[str, ...]]], ...
    ],
) -> tuple[str, tuple[str, ...]]:
    neighbors: dict[
        tuple[str, tuple[str, ...]], set[tuple[str, tuple[str, ...]]]
    ] = {}
    for first, second in parallel_pairs:
        neighbors.setdefault(first, set()).add(second)
        neighbors.setdefault(second, set()).add(first)
    found = {direction}
    pending = [direction]
    while pending:
        current = pending.pop()
        for candidate in neighbors.get(current, ()):
            if candidate not in found:
                found.add(candidate)
                pending.append(candidate)
    return min(found, key=repr)


def _point_transformations(program: str) -> tuple[dict[str, str], ...]:
    transformations: dict[tuple[object, ...], dict[str, str]] = {}
    for construction in parse_program(program):
        args = construction.arguments
        if (
            construction.operation == "rotate"
            and len(args) == 3
            and isinstance(args[0], str)
            and isinstance(args[1], str)
            and isinstance(args[2], (int, float))
        ):
            key = ("rotate", args[1], float(args[2]) % 360.0)
            transformations.setdefault(key, {})[args[0]] = construction.name
        elif (
            construction.operation == "reflection"
            and len(args) == 3
            and all(isinstance(value, str) for value in args)
        ):
            key = ("reflection", args[1], args[2])
            mapping = transformations.setdefault(key, {})
            mapping[args[0]] = construction.name
            mapping[construction.name] = args[0]
    return tuple(
        mapping for mapping in transformations.values() if mapping
    )


def _rotation_orbits(program: str) -> tuple[dict[str, float], ...]:
    rotations: dict[str, dict[str, list[tuple[str, float]]]] = {}
    for construction in parse_program(program):
        args = construction.arguments
        if (
            construction.operation == "rotate"
            and len(args) == 3
            and isinstance(args[0], str)
            and isinstance(args[1], str)
            and isinstance(args[2], (int, float))
        ):
            source, center, degrees = args
            graph = rotations.setdefault(center, {})
            graph.setdefault(source, []).append((construction.name, float(degrees)))
            graph.setdefault(construction.name, []).append((source, -float(degrees)))

    orbits: list[dict[str, float]] = []
    for graph in rotations.values():
        remaining = set(graph)
        while remaining:
            root = min(remaining)
            offsets = {root: 0.0}
            pending = [root]
            consistent = True
            while pending:
                point = pending.pop()
                for neighbor, degrees in graph[point]:
                    offset = (offsets[point] + degrees) % 360.0
                    if neighbor in offsets:
                        difference = (offsets[neighbor] - offset + 180.0) % 360.0 - 180.0
                        if abs(difference) > 1e-8:
                            consistent = False
                        continue
                    offsets[neighbor] = offset
                    pending.append(neighbor)
            remaining.difference_update(offsets)
            if consistent:
                orbits.append(offsets)
    return tuple(orbits)


def _canonical_in_program(claim: Claim, program: str) -> tuple[object, ...]:
    lines = _construction_lines(program)
    parallel_pairs = _parallel_direction_pairs(program, lines)
    same_ray, opposite_ray = _ray_relations(program)
    transformations = _point_transformations(program)
    rotation_orbits = _rotation_orbits(program)
    args = claim.arguments
    claim_args = claim.arguments
    if claim.predicate == "eq_angle":
        def ray_orientation(
            vertex: str,
            endpoint: str,
        ) -> tuple[tuple[str, ...], int] | None:
            matches = sorted(
                tuple(sorted(pair))
                for origin, pair in opposite_ray
                if origin == vertex and endpoint in pair
            )
            if len(matches) != 1:
                return None
            ordered = matches[0]
            return ordered, int(endpoint != ordered[0])

        def direct_angle_key(
            first: str,
            vertex: str,
            second: str,
        ) -> tuple[object, ...]:
            if not all(isinstance(name, str) for name in (first, vertex, second)):
                return ("angle", first, vertex, second)
            for orbit in rotation_orbits:
                if all(name in orbit for name in (first, vertex, second)):
                    first_delta = math.radians(orbit[first] - orbit[vertex])
                    second_delta = math.radians(orbit[second] - orbit[vertex])
                    first_ray = (math.cos(first_delta) - 1.0, math.sin(first_delta))
                    second_ray = (math.cos(second_delta) - 1.0, math.sin(second_delta))
                    cross = (
                        first_ray[0] * second_ray[1]
                        - first_ray[1] * second_ray[0]
                    )
                    dot = (
                        first_ray[0] * second_ray[0]
                        + first_ray[1] * second_ray[1]
                    )
                    angle = math.degrees(math.atan2(abs(cross), dot))
                    return ("rotation_angle", round(angle, 10))
            ray_pair = (vertex, frozenset((first, second)))
            if ray_pair in same_ray:
                return ("zero_angle",)
            if ray_pair in opposite_ray:
                return ("straight_angle",)
            first_orientation = ray_orientation(vertex, first)
            second_orientation = ray_orientation(vertex, second)
            if first_orientation is not None and second_orientation is not None:
                oriented = tuple(
                    sorted((first_orientation, second_orientation), key=repr)
                )
                reversed_oriented = tuple(
                    sorted(
                        (
                            (first_orientation[0], 1 - first_orientation[1]),
                            (second_orientation[0], 1 - second_orientation[1]),
                        ),
                        key=repr,
                    )
                )
                return ("oriented_angle", vertex, min(oriented, reversed_oriented, key=repr))
            return ("angle", vertex, tuple(sorted((first, second))))

        def angle_key(offset: int) -> tuple[object, ...]:
            first, vertex, second = args[offset : offset + 3]
            if not all(
                isinstance(name, str) for name in (first, vertex, second)
            ):
                return direct_angle_key(first, vertex, second)
            start = (first, vertex, second)
            found = {start}
            pending = [start]
            for mapping in transformations:
                reverse = {value: key for key, value in mapping.items()}
                for transform in (mapping, reverse):
                    if all(name in transform for name in start):
                        mapped = (
                            transform[first],
                            transform[vertex],
                            transform[second],
                        )
                        if mapped not in found:
                            found.add(mapped)
                            pending.append(mapped)
            while pending:
                current = pending.pop()
                for mapping in transformations:
                    reverse = {value: key for key, value in mapping.items()}
                    for transform in (mapping, reverse):
                        if all(name in transform for name in current):
                            mapped = tuple(transform[name] for name in current)
                            if mapped not in found:
                                found.add(mapped)
                                pending.append(mapped)
            return min(
                (
                    direct_angle_key(first_point, vertex_point, second_point)
                    for first_point, vertex_point, second_point in found
                ),
                key=repr,
            )

        return claim.predicate, tuple(
            sorted((angle_key(0), angle_key(3)), key=repr)
        )
    if claim.predicate == "angle_is":
        first, vertex, second, target = args
        if isinstance(first, str) and isinstance(vertex, str) and isinstance(second, str):
            constructions = parse_program(program)
            circle_members: dict[str, set[str]] = {}
            diameters: list[tuple[str, str, str]] = []
            for construction in constructions:
                if construction.operation == "circumcircle":
                    circle_members[construction.name] = {
                        str(name) for name in construction.arguments
                    }
                elif construction.operation == "circle_point":
                    (circle_name,) = construction.arguments
                    circle_members.setdefault(str(circle_name), set()).add(
                        construction.name
                    )
                elif construction.operation == "antipode":
                    endpoint, circle_name = construction.arguments
                    endpoint_pair = (str(endpoint), construction.name)
                    circle_members.setdefault(str(circle_name), set()).update(
                        endpoint_pair
                    )
                    diameters.append(
                        (str(circle_name), endpoint_pair[0], endpoint_pair[1])
                    )
            if target == 90.0:
                for circle_name, endpoint_a, endpoint_b in diameters:
                    if (
                        {first, second} == {endpoint_a, endpoint_b}
                        and vertex in circle_members.get(circle_name, set())
                    ):
                        return (
                            "thales_right_angle",
                            circle_name,
                            tuple(sorted((endpoint_a, endpoint_b))),
                        )
        return claim.predicate, args
    if claim.predicate == "parallel":
        first, second, third, fourth = args
        if all(isinstance(name, str) for name in args):
            directions = (
                _direction_class(
                    _line_direction(first, second, lines), parallel_pairs
                ),
                _direction_class(
                    _line_direction(third, fourth, lines), parallel_pairs
                ),
            )
            return claim.predicate, tuple(sorted(directions, key=repr))
    if claim.predicate == "perp":
        canonical = _canonical_claim(claim)
        for construction in parse_program(program):
            if construction.operation != "orthocenter":
                continue
            first, second, third = construction.arguments
            if not all(
                isinstance(name, str)
                for name in (construction.name, first, second, third)
            ):
                continue
            altitude_claims = {
                _canonical_claim(
                    Claim("perp", (first, construction.name, second, third))
                ),
                _canonical_claim(
                    Claim("perp", (second, construction.name, first, third))
                ),
                _canonical_claim(
                    Claim("perp", (third, construction.name, first, second))
                ),
            }
            if canonical in altitude_claims:
                return (
                    "orthocenter_altitude",
                    construction.name,
                    tuple(sorted((first, second, third))),
                )
    if claim.predicate == "eq_len":
        radii: dict[str, dict[str, set[str]]] = {}
        for construction in parse_program(program):
            construction_args = construction.arguments
            if (
                construction.operation == "rotate"
                and len(construction_args) == 3
                and isinstance(construction_args[0], str)
                and isinstance(construction_args[1], str)
            ):
                center = construction_args[1]
                source = construction_args[0]
                image = construction.name
                neighbors = radii.setdefault(center, {})
                neighbors.setdefault(source, set()).add(image)
                neighbors.setdefault(image, set()).add(source)

        def radius_segments(
            first: str,
            second: str,
        ) -> set[tuple[str, str]]:
            keys: set[tuple[str, str]] = set()
            for center, neighbors in radii.items():
                endpoint = (
                    second
                    if first == center
                    else first
                    if second == center
                    else None
                )
                if endpoint is None:
                    continue
                component = {endpoint}
                pending = [endpoint]
                while pending:
                    current = pending.pop()
                    for neighbor in neighbors.get(current, ()):
                        if neighbor not in component:
                            component.add(neighbor)
                            pending.append(neighbor)
                if len(component) > 1:
                    keys.add((center, min(component)))
            return keys

        if all(isinstance(name, str) for name in claim_args):
            first_radii = radius_segments(claim_args[0], claim_args[1])
            second_radii = radius_segments(claim_args[2], claim_args[3])
            common_radii = first_radii & second_radii
            if common_radii:
                return claim.predicate, (
                    "rotation_radius",
                    min(common_radii),
                )
    return _canonical_claim(claim)


def _is_structural_tautology(
    original: Claim,
    mutant: Claim,
    program: str | None = None,
) -> bool:
    """Detect claim-local tautologies without comparing against verifier results."""
    if original.predicate != mutant.predicate:
        if program is not None and mutant.predicate == "eq_len":
            mutant_key = _canonical_in_program(mutant, program)
            if mutant_key[1][0] == "rotation_radius":
                return True
        if program is not None and mutant.predicate == "parallel":
            first, second, third, fourth = mutant.arguments
            if all(isinstance(name, str) for name in mutant.arguments):
                lines = _construction_lines(program)
                parallel_pairs = _parallel_direction_pairs(program, lines)
                first_direction = _direction_class(
                    _line_direction(first, second, lines), parallel_pairs
                )
                second_direction = _direction_class(
                    _line_direction(third, fourth, lines), parallel_pairs
                )
                return first_direction == second_direction
        return False
    if original.predicate == "angle_is":
        if original.arguments[3] != mutant.arguments[3]:
            return False
        identical = original.arguments == mutant.arguments
        arm_reversed = (
            original.arguments[1] == mutant.arguments[1]
            and tuple(sorted((original.arguments[0], original.arguments[2])))
            == tuple(sorted((mutant.arguments[0], mutant.arguments[2])))
        )
        if identical or arm_reversed:
            return True
    if original.predicate == "eq_angle":
        def normalize_angle(arguments: tuple[str | float, ...], offset: int) -> tuple[str, tuple[str, str]]:
            vertex = arguments[offset + 1]
            arms = tuple(sorted((arguments[offset], arguments[offset + 2])))
            if not isinstance(vertex, str):
                return "", arms
            return vertex, arms

        mutant_angles = tuple(
            sorted(
                (
                    normalize_angle(mutant.arguments, 0),
                    normalize_angle(mutant.arguments, 3),
                )
            )
        )
        if mutant_angles[0] == mutant_angles[1]:
            return True
    if original.predicate == "eq_len":
        def normalize_segment(
            arguments: tuple[str | float, ...], offset: int
        ) -> tuple[str, str]:
            first, second = arguments[offset], arguments[offset + 1]
            if not isinstance(first, str) or not isinstance(second, str):
                return "", ""
            return tuple(sorted((first, second)))

        mutant_sides = tuple(
            sorted(
                (
                    normalize_segment(mutant.arguments, 0),
                    normalize_segment(mutant.arguments, 2),
                )
            )
        )
        if mutant_sides[0] == mutant_sides[1]:
            return True
    if program is not None:
        original_key = _canonical_in_program(original, program)
        mutant_key = _canonical_in_program(mutant, program)
        if original_key == mutant_key:
            return True
        if (
            mutant.predicate == "eq_angle"
            and mutant_key[1][0] == mutant_key[1][1]
        ):
            return True
        if mutant.predicate == "parallel":
            first, second, third, fourth = mutant.arguments
            if all(isinstance(name, str) for name in mutant.arguments):
                lines = _construction_lines(program)
                parallel_pairs = _parallel_direction_pairs(program, lines)
                first_direction = _direction_class(
                    _line_direction(first, second, lines), parallel_pairs
                )
                second_direction = _direction_class(
                    _line_direction(third, fourth, lines), parallel_pairs
                )
                if first_direction == second_direction:
                    return True
    return False


def _mutations(
    claim: Claim,
    point_names: tuple[str, ...],
    program: str | None = None,
) -> dict[str, set[str]]:
    mutations: dict[str, set[str]] = {
        "swap_points": set(),
        "change_vertex": set(),
        "swap_predicate": set(),
        "numeric_mutants": set(),
    }
    arguments = claim.arguments

    def add_mutation(
        category: str,
        predicate: str,
        changed_arguments: tuple[str | float, ...],
    ) -> None:
        mutant = Claim(predicate, changed_arguments)
        if _is_structural_tautology(claim, mutant, program):
            return
        mutations[category].add(_render_claim(predicate, changed_arguments))

    for left in range(len(arguments)):
        if not isinstance(arguments[left], str):
            continue
        for right in range(left + 1, len(arguments)):
            if not isinstance(arguments[right], str):
                continue
            if claim.predicate in {"collinear", "concyclic"}:
                continue
            swapped = list(arguments)
            swapped[left], swapped[right] = swapped[right], swapped[left]
            if _canonical_claim(claim) == _canonical_claim(
                Claim(claim.predicate, tuple(swapped))
            ):
                continue
            add_mutation("swap_points", claim.predicate, tuple(swapped))

    vertex_indices = {
        "angle_is": (1,),
        "eq_angle": (1, 4),
    }.get(claim.predicate, ())
    for index in vertex_indices:
        current_vertex = arguments[index]
        for point_name in point_names:
            if point_name == current_vertex:
                continue
            changed = list(arguments)
            changed[index] = point_name
            add_mutation("change_vertex", claim.predicate, tuple(changed))

    for name, predicate in PREDICATES.items():
        if name != claim.predicate and predicate.arity == len(arguments):
            if (
                claim.predicate in {"length_is", "angle_is"}
                and name not in {"length_is", "angle_is"}
            ):
                continue
            numeric_positions = {
                "length_is": 2,
                "angle_is": 3,
            }
            numeric_position = numeric_positions.get(name)
            if numeric_position is not None:
                if (
                    numeric_position < len(arguments)
                    and isinstance(arguments[numeric_position], (int, float))
                    and not isinstance(arguments[numeric_position], bool)
                ):
                    add_mutation("swap_predicate", name, arguments)
            elif name not in numeric_positions:
                add_mutation("swap_predicate", name, arguments)

    if claim.predicate == "angle_is":
        target = arguments[3]
        if isinstance(target, float):
            for degrees in (target - 1.0, target + 1.0):
                if 0.0 <= degrees <= 180.0:
                    changed = list(arguments)
                    changed[3] = degrees
                    add_mutation(
                        "numeric_mutants",
                        claim.predicate,
                        tuple(changed),
                    )
    if claim.predicate == "length_is":
        target = arguments[2]
        if isinstance(target, (int, float)) and not isinstance(target, bool):
            for factor in (0.99, 1.01):
                changed = list(arguments)
                changed[2] = float(target) * factor
                add_mutation(
                    "numeric_mutants",
                    claim.predicate,
                    tuple(changed),
                )

    return mutations


def run_sabotage(
    problems_dir: Path,
    *,
    n: int = 20,
    seed: int = 0,
    tolerance: float = DEFAULT_TOLERANCE,
    goals_only: bool = False,
    max_claims: int | None = None,
) -> SabotageReport:
    """Test point, vertex, and predicate perturbations of verified problem claims."""
    if max_claims is not None:
        if isinstance(max_claims, bool) or not isinstance(max_claims, int) or max_claims < 1:
            raise ValueError("max_claims must be a positive integer")
        if not goals_only:
            raise ValueError("max_claims requires goals_only=True")
    category_names = (
        "swap_points",
        "change_vertex",
        "swap_predicate",
        "numeric_mutants",
    )
    counts = {name: [0, 0, 0, 0, 0, 0] for name in category_names}
    problem_files: list[Path] = []
    for path in sorted(problems_dir.rglob("*.json")):
        if "manifest" in path.name:
            continue
        try:
            candidate = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict) and candidate.get("program"):
            problem_files.append(path)
    if not problem_files:
        raise ValueError(f"no JSON problems found in {problems_dir}")
    if max_claims is not None and len(problem_files) > max_claims:
        problem_files = random.Random(seed).sample(problem_files, max_claims)
    adjudication_path = problems_dir.parent / "sabotage_adjudication.json"
    adjudicated_mutants: set[tuple[str | None, str]] = set()
    if adjudication_path.exists():
        adjudication = json.loads(adjudication_path.read_text(encoding="utf-8"))
        entries = adjudication.get("adjudicated", adjudication)
        if not isinstance(entries, list):
            raise ValueError("sabotage_adjudication.json must contain a JSON list")
        adjudicated_mutants = {
            (
                entry["problem"] if isinstance(entry.get("problem"), str) else None,
                entry["mutant"],
            )
            for entry in entries
            if isinstance(entry, dict) and isinstance(entry.get("mutant"), str)
        }
    unadjudicated_accepts: list[str] = []
    claims_audited = 0

    attempt_index = 0
    for path in problem_files:
        problem = json.loads(path.read_text(encoding="utf-8"))
        program = problem["program"]
        figure = evaluate_program(program, seed=seed)
        point_names = tuple(
            name for name, value in figure.items() if isinstance(value, Point)
        )
        claim_sources = (
            {problem["goal"]}
            if goals_only
            else {step["claim"] for step in problem["steps"]}
            | {problem["goal"]}
        )
        claims_audited += len(claim_sources)
        for source in sorted(claim_sources):
            parsed = parse_claim(source)
            original = verify_claim(
                program, source, n=n, seed=seed, tolerance=tolerance
            )
            if not original.verified:
                raise ValueError(
                    f"baseline claim {source!r} in {path.name} is "
                    f"{original.status}, not verified"
                )

            for category, candidates in _mutations(
                parsed,
                point_names,
                program,
            ).items():
                for mutated in sorted(candidates):
                    counts[category][2] += 1
                    mutated_claim = parse_claim(mutated)
                    tautology = _is_structural_tautology(
                        parsed,
                        mutated_claim,
                        program,
                    )
                    try:
                        raw_result = verify_claim(
                            program,
                            mutated,
                            n=n,
                            seed=seed + attempt_index + 1,
                            tolerance=tolerance,
                        )
                    except GeometryError:
                        raw_result = None
                    if raw_result is not None and raw_result.verified:
                        counts[category][5] += 1

                    if tautology:
                        counts[category][3] += 1
                        continue

                    if raw_result is not None and raw_result.verified and n < 200:
                        try:
                            raw_result = verify_claim(
                                program,
                                mutated,
                                n=200,
                                seed=seed + attempt_index + 1,
                                tolerance=tolerance,
                            )
                        except GeometryError:
                            raw_result = None

                    adjudicated = (path.stem, mutated) in adjudicated_mutants
                    wildcard_adjudicated = (None, mutated) in adjudicated_mutants
                    if adjudicated or wildcard_adjudicated:
                        counts[category][4] += 1
                        continue

                    counts[category][0] += 1
                    if raw_result is not None and raw_result.verified:
                        counts[category][1] += 1
                        unadjudicated_accepts.append(f"{category}: {mutated}")
                    attempt_index += 1

    raw_attempts = sum(values[2] for values in counts.values())
    raw_false_accepts = sum(values[5] for values in counts.values())
    report = SabotageReport(
        {
            name: CategoryStats(
                attempts,
                false_accepts,
                raw_attempts=raw_attempts_for_category,
                raw_false_accepts=raw_false_accepts_for_category,
                tautological_drops=tautological_drops,
                truly_true_drops=0,
                adjudicated_drops=adjudicated_drops,
            )
            for name, (
                attempts,
                false_accepts,
                raw_attempts_for_category,
                tautological_drops,
                adjudicated_drops,
                raw_false_accepts_for_category,
            ) in counts.items()
        },
        raw_attempts=raw_attempts,
        raw_false_accepts=raw_false_accepts,
        tautological_drops=sum(values[3] for values in counts.values()),
        truly_true_drops=0,
        adjudicated_drops=sum(values[4] for values in counts.values()),
        claims_audited=claims_audited,
        unadjudicated_accepts=tuple(sorted(set(unadjudicated_accepts))),
    )
    logger.info(
        "Raw false-accept rate: %d/%d (%.2f%%)",
        report.raw_false_accepts,
        report.raw_attempts,
        report.raw_false_accept_rate * 100,
    )
    logger.info("Claims audited: %d", report.claims_audited)
    logger.info(
        "Adjusted false-accept rate: %d/%d (%.2f%%)",
        report.false_accepts,
        report.attempts,
        report.false_accept_rate * 100,
    )
    for name, stats in report.categories.items():
        logger.info(
            "%s: raw %d/%d (%.2f%%), adjusted %d/%d (%.2f%%), tautologies %d, adjudicated %d",
            name,
            stats.raw_false_accepts,
            stats.raw_attempts,
            (
                stats.raw_false_accepts / stats.raw_attempts * 100
                if stats.raw_attempts
                else 0.0
            ),
            stats.false_accepts,
            stats.attempts,
            stats.false_accept_rate * 100,
            stats.tautological_drops,
            stats.adjudicated_drops,
        )
    for mutant in report.unadjudicated_accepts:
        logger.warning("Unadjudicated accept: %s", mutant)
    return report


def main() -> None:
    """Run sabotage measurements for the repository's JSON problem set."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--problems-dir",
        type=Path,
        default=Path(__file__).parents[1] / "problems",
    )
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--max-claims", type=int)
    parser.add_argument(
        "--goals-only",
        action="store_true",
        help="audit only each problem's goal claim",
    )
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("verify.claims").setLevel(logging.WARNING)
    logging.getLogger("verify.predicates").setLevel(logging.WARNING)
    run_sabotage(
        arguments.problems_dir,
        n=arguments.n,
        seed=arguments.seed,
        goals_only=arguments.goals_only,
        max_claims=arguments.max_claims,
    )


if __name__ == "__main__":
    main()
