"""Evaluate geometry programs using deterministic, seeded randomness."""

from collections.abc import Mapping
import logging
import math
import random

from dsl.parser import Construction, ConstructionValue, parse_program
from errors import DegenerateGeometryError, ParseError
from geometry.primitives import Circle, Point

logger = logging.getLogger(__name__)
ConstructedObject = Point | Circle
DEFAULT_TOLERANCE = 1e-6
DEFAULT_FIGURE_SCALE = 1.0


def _construction_text(construction: Construction) -> str:
    return (
        f"{construction.name} = {construction.operation}"
        f"{construction.arguments!r}"
    )


def _resolve_object(
    name: ConstructionValue,
    objects: dict[str, ConstructedObject],
    source: str,
    construction: Construction,
) -> ConstructedObject:
    if not isinstance(name, str):
        raise ParseError(
            source,
            _construction_text(construction),
            f"expected an object name, got {name!r}",
            "reference an object created earlier in the program",
        )
    try:
        return objects[name]
    except KeyError as error:
        raise ParseError(
            source,
            _construction_text(construction),
            f"object {name!r} has not been constructed",
            "define the object before using it",
        ) from error


def _resolve_point(
    name: ConstructionValue,
    objects: dict[str, ConstructedObject],
    source: str,
    construction: Construction,
) -> Point:
    result = _resolve_object(name, objects, source, construction)
    if not isinstance(result, Point):
        raise ParseError(
            source,
            _construction_text(construction),
            f"name {name!r} refers to a circle, not a point",
            "use the name of a constructed point",
        )
    return result


def _resolve_circle(
    name: ConstructionValue,
    objects: dict[str, ConstructedObject],
    source: str,
    construction: Construction,
) -> Circle:
    result = _resolve_object(name, objects, source, construction)
    if not isinstance(result, Circle):
        raise ParseError(
            source,
            _construction_text(construction),
            f"name {name!r} refers to a point, not a circle",
            "use the name of a constructed circle",
        )
    return result


def _normalize(
    points: tuple[Point, ...],
) -> tuple[tuple[tuple[float, float], ...], float, float, float]:
    min_x = min(point.x for point in points)
    min_y = min(point.y for point in points)
    scale = max(
        max(point.x for point in points) - min_x,
        max(point.y for point in points) - min_y,
    )
    if scale <= 0.0:
        return tuple((0.0, 0.0) for _ in points), min_x, min_y, 0.0
    normalized = tuple(
        ((point.x - min_x) / scale, (point.y - min_y) / scale)
        for point in points
    )
    return normalized, min_x, min_y, scale


def _restore_point(
    name: str,
    point: tuple[float, float],
    origin_x: float,
    origin_y: float,
    scale: float,
) -> Point:
    return Point(name, origin_x + point[0] * scale, origin_y + point[1] * scale)


def _circumcenter(
    name: str,
    points: tuple[Point, Point, Point],
    tolerance: float,
) -> Point:
    normalized, origin_x, origin_y, scale = _normalize(points)
    if scale <= 0.0:
        raise DegenerateGeometryError(
            "circumcenter", points, "all three points coincide", 0.0, tolerance
        )
    for first in range(3):
        for second in range(first + 1, 3):
            distance = math.dist(normalized[first], normalized[second])
            if distance <= tolerance:
                raise DegenerateGeometryError(
                    "circumcenter",
                    points,
                    f"points {points[first].name} and {points[second].name} coincide",
                    distance,
                    tolerance,
                )

    a, b, c = normalized
    ab = (b[0] - a[0], b[1] - a[1])
    ac = (c[0] - a[0], c[1] - a[1])
    cross = ab[0] * ac[1] - ab[1] * ac[0]
    threshold = tolerance * math.hypot(*ab) * math.hypot(*ac)
    if abs(cross) <= threshold:
        raise DegenerateGeometryError(
            "circumcenter",
            points,
            "the three points are collinear or nearly collinear",
            abs(cross),
            threshold,
        )

    ab_squared = ab[0] ** 2 + ab[1] ** 2
    ac_squared = ac[0] ** 2 + ac[1] ** 2
    center_x = a[0] + (ab_squared * ac[1] - ac_squared * ab[1]) / (2 * cross)
    center_y = a[1] + (ab[0] * ac_squared - ac[0] * ab_squared) / (2 * cross)
    return _restore_point(name, (center_x, center_y), origin_x, origin_y, scale)


def _circumcircle(
    name: str,
    points: tuple[Point, Point, Point],
    tolerance: float,
) -> Circle:
    center = _circumcenter(f"{name}_center", points, tolerance)
    return Circle(center, center.distance_to(points[0]))


def _validate_triangle(
    points: tuple[Point, Point, Point],
    operation: str,
    tolerance: float,
) -> tuple[tuple[tuple[float, float], ...], float, float, float]:
    normalized, origin_x, origin_y, scale = _normalize(points)
    if scale <= 0.0:
        raise DegenerateGeometryError(
            operation, points, "all three triangle points coincide", 0.0, tolerance
        )
    for first in range(3):
        for second in range(first + 1, 3):
            distance = math.dist(normalized[first], normalized[second])
            if distance <= tolerance:
                raise DegenerateGeometryError(
                    operation,
                    points,
                    f"points {points[first].name} and {points[second].name} coincide",
                    distance,
                    tolerance,
                )
    a, b, c = normalized
    ab = (b[0] - a[0], b[1] - a[1])
    ac = (c[0] - a[0], c[1] - a[1])
    cross = abs(ab[0] * ac[1] - ab[1] * ac[0])
    threshold = tolerance * math.hypot(*ab) * math.hypot(*ac)
    if cross <= threshold:
        raise DegenerateGeometryError(
            operation,
            points,
            "triangle points are collinear or nearly collinear",
            cross,
            threshold,
        )
    return normalized, origin_x, origin_y, scale


def _incenter(
    name: str,
    points: tuple[Point, Point, Point],
    tolerance: float,
) -> Point:
    normalized, origin_x, origin_y, scale = _validate_triangle(
        points, "incenter", tolerance
    )
    a, b, c = normalized
    side_a = math.dist(b, c)
    side_b = math.dist(a, c)
    side_c = math.dist(a, b)
    perimeter = side_a + side_b + side_c
    center = (
        (side_a * a[0] + side_b * b[0] + side_c * c[0]) / perimeter,
        (side_a * a[1] + side_b * b[1] + side_c * c[1]) / perimeter,
    )
    return _restore_point(name, center, origin_x, origin_y, scale)


def _orthocenter(
    name: str,
    points: tuple[Point, Point, Point],
    tolerance: float,
) -> Point:
    normalized, origin_x, origin_y, scale = _validate_triangle(
        points, "orthocenter", tolerance
    )
    a, b, c = normalized
    ab = (b[0] - a[0], b[1] - a[1])
    ac = (c[0] - a[0], c[1] - a[1])
    cross = ab[0] * ac[1] - ab[1] * ac[0]
    ab_squared = ab[0] ** 2 + ab[1] ** 2
    ac_squared = ac[0] ** 2 + ac[1] ** 2
    center_x = a[0] + (ab_squared * ac[1] - ac_squared * ab[1]) / (2 * cross)
    center_y = a[1] + (ab[0] * ac_squared - ac[0] * ab_squared) / (2 * cross)
    orthocenter = (
        a[0] + b[0] + c[0] - 2 * center_x,
        a[1] + b[1] + c[1] - 2 * center_y,
    )
    return _restore_point(name, orthocenter, origin_x, origin_y, scale)


def _centroid(
    name: str,
    points: tuple[Point, Point, Point],
    tolerance: float,
) -> Point:
    normalized, origin_x, origin_y, scale = _validate_triangle(
        points, "centroid", tolerance
    )
    center = (
        sum(point[0] for point in normalized) / 3,
        sum(point[1] for point in normalized) / 3,
    )
    return _restore_point(name, center, origin_x, origin_y, scale)


def _rotate(
    name: str, point: Point, center: Point, degrees: float, tolerance: float
) -> Point:
    normalized, origin_x, origin_y, scale = _normalize((point, center))
    radius = math.dist(normalized[0], normalized[1])
    if radius <= tolerance:
        raise DegenerateGeometryError(
            "rotate",
            (point, center, degrees),
            f"point {point.name} coincides with rotation center {center.name}",
            radius,
            tolerance,
        )
    angle = math.radians(degrees)
    dx, dy = normalized[0][0] - normalized[1][0], normalized[0][1] - normalized[1][1]
    rotated = (
        normalized[1][0] + dx * math.cos(angle) - dy * math.sin(angle),
        normalized[1][1] + dx * math.sin(angle) + dy * math.cos(angle),
    )
    return _restore_point(name, rotated, origin_x, origin_y, scale)


def _ray_point(
    name: str,
    start: Point,
    direction_point: Point,
    degrees: float,
    length: float,
    tolerance: float,
) -> Point:
    normalized, _, _, _ = _normalize((start, direction_point))
    direction = (
        normalized[1][0] - normalized[0][0],
        normalized[1][1] - normalized[0][1],
    )
    direction_length = math.hypot(*direction)
    if direction_length <= tolerance:
        raise DegenerateGeometryError(
            "ray_point",
            (start, direction_point, degrees, length),
            f"ray direction points {start.name} and {direction_point.name} coincide",
            direction_length,
            tolerance,
        )
    if not math.isfinite(length) or length <= 0:
        raise DegenerateGeometryError(
            "ray_point",
            (start, direction_point, degrees, length),
            "ray length must be finite and positive",
            length,
            tolerance,
        )
    ux, uy = direction[0] / direction_length, direction[1] / direction_length
    angle = math.radians(degrees)
    rotated = (
        ux * math.cos(angle) - uy * math.sin(angle),
        ux * math.sin(angle) + uy * math.cos(angle),
    )
    # Work in world coordinates after normalizing the direction to avoid
    # introducing a scale-dependent change to the requested ray length.
    return Point(
        name,
        start.x + length * rotated[0],
        start.y + length * rotated[1],
    )


def _divide(
    name: str,
    first: Point,
    second: Point,
    m: float,
    n: float,
    tolerance: float,
) -> Point:
    normalized, origin_x, origin_y, scale = _normalize((first, second))
    distance = math.dist(*normalized)
    if distance <= tolerance:
        raise DegenerateGeometryError(
            "divide",
            (first, second, m, n),
            f"segment endpoints {first.name} and {second.name} coincide",
            distance,
            tolerance,
        )
    if not math.isfinite(m) or not math.isfinite(n) or m <= 0 or n <= 0:
        raise DegenerateGeometryError(
            "divide",
            (first, second, m, n),
            "both ratio parts must be finite and positive",
            min(m, n),
            tolerance,
        )
    part_scale = max(m, n)
    scaled_m, scaled_n = m / part_scale, n / part_scale
    fraction = scaled_m / (scaled_m + scaled_n)
    a, b = normalized
    point = (
        a[0] + fraction * (b[0] - a[0]),
        a[1] + fraction * (b[1] - a[1]),
    )
    return _restore_point(name, point, origin_x, origin_y, scale)


def _line_intersection(
    name: str,
    points: tuple[Point, Point, Point, Point],
    tolerance: float,
) -> Point:
    normalized, origin_x, origin_y, scale = _normalize(points)
    if scale <= 0.0:
        raise DegenerateGeometryError(
            "intersection", points, "both lines have zero length", 0.0, tolerance
        )
    a, b, c, d = normalized
    first = (b[0] - a[0], b[1] - a[1])
    second = (d[0] - c[0], d[1] - c[1])
    first_length, second_length = math.hypot(*first), math.hypot(*second)
    for length, p, q in (
        (first_length, points[0], points[1]),
        (second_length, points[2], points[3]),
    ):
        if length <= tolerance:
            raise DegenerateGeometryError(
                "intersection",
                points,
                f"line endpoints {p.name} and {q.name} coincide",
                length,
                tolerance,
            )
    denominator = first[0] * second[1] - first[1] * second[0]
    threshold = tolerance * first_length * second_length
    if abs(denominator) <= threshold:
        offset = (c[0] - a[0], c[1] - a[1])
        separation = abs(offset[0] * first[1] - offset[1] * first[0]) / first_length
        degeneracy = (
            "the lines are coincident"
            if separation <= tolerance
            else "the lines are parallel and do not have a unique intersection"
        )
        raise DegenerateGeometryError(
            "intersection", points, degeneracy, abs(denominator), threshold
        )
    offset = (c[0] - a[0], c[1] - a[1])
    parameter = (offset[0] * second[1] - offset[1] * second[0]) / denominator
    intersection = (a[0] + parameter * first[0], a[1] + parameter * first[1])
    return _restore_point(name, intersection, origin_x, origin_y, scale)


def _foot(
    name: str,
    point: Point,
    start: Point,
    end: Point,
    tolerance: float,
) -> Point:
    normalized, origin_x, origin_y, scale = _normalize((point, start, end))
    line = (normalized[2][0] - normalized[1][0], normalized[2][1] - normalized[1][1])
    length = math.hypot(*line)
    if length <= tolerance:
        raise DegenerateGeometryError(
            "foot",
            (point, start, end),
            f"line endpoints {start.name} and {end.name} coincide or are too close",
            length,
            tolerance,
        )
    offset = (normalized[0][0] - normalized[1][0], normalized[0][1] - normalized[1][1])
    parameter = (offset[0] * line[0] + offset[1] * line[1]) / (length**2)
    projection = (
        normalized[1][0] + parameter * line[0],
        normalized[1][1] + parameter * line[1],
    )
    return _restore_point(name, projection, origin_x, origin_y, scale)


def _reflect(
    name: str,
    point: Point,
    start: Point,
    end: Point,
    tolerance: float,
) -> Point:
    normalized, origin_x, origin_y, scale = _normalize((point, start, end))
    direction = (
        normalized[2][0] - normalized[1][0],
        normalized[2][1] - normalized[1][1],
    )
    length = math.hypot(*direction)
    if length <= tolerance:
        raise DegenerateGeometryError(
            "reflection",
            (point, start, end),
            f"reflection axis endpoints {start.name} and {end.name} coincide",
            length,
            tolerance,
        )
    offset = (normalized[0][0] - normalized[1][0], normalized[0][1] - normalized[1][1])
    parameter = (offset[0] * direction[0] + offset[1] * direction[1]) / (length**2)
    projection = (
        normalized[1][0] + parameter * direction[0],
        normalized[1][1] + parameter * direction[1],
    )
    reflected = (
        2 * projection[0] - normalized[0][0],
        2 * projection[1] - normalized[0][1],
    )
    return _restore_point(name, reflected, origin_x, origin_y, scale)


def _angle_bisector_foot(
    name: str,
    first: Point,
    vertex: Point,
    third: Point,
    tolerance: float,
) -> Point:
    normalized, origin_x, origin_y, scale = _normalize((first, vertex, third))
    if scale <= 0.0:
        raise DegenerateGeometryError(
            "angle_bisector_foot",
            (first, vertex, third),
            "all three angle points coincide",
            0.0,
            tolerance,
        )
    a, b, c = normalized
    first_ray = (a[0] - b[0], a[1] - b[1])
    third_ray = (c[0] - b[0], c[1] - b[1])
    first_length, third_length = math.hypot(*first_ray), math.hypot(*third_ray)
    if first_length <= tolerance:
        raise DegenerateGeometryError(
            "angle_bisector_foot",
            (first, vertex, third),
            f"points {first.name} and {vertex.name} coincide",
            first_length,
            tolerance,
        )
    if third_length <= tolerance:
        raise DegenerateGeometryError(
            "angle_bisector_foot",
            (first, vertex, third),
            f"points {third.name} and {vertex.name} coincide",
            third_length,
            tolerance,
        )
    cross = first_ray[0] * third_ray[1] - first_ray[1] * third_ray[0]
    threshold = tolerance * first_length * third_length
    if abs(cross) <= threshold:
        raise DegenerateGeometryError(
            "angle_bisector_foot",
            (first, vertex, third),
            "the three points are collinear or nearly collinear",
            abs(cross),
            threshold,
        )

    foot = (
        (third_length * a[0] + first_length * c[0]) / (first_length + third_length),
        (third_length * a[1] + first_length * c[1]) / (first_length + third_length),
    )
    return _restore_point(name, foot, origin_x, origin_y, scale)


def evaluate_program(
    source: str,
    *,
    seed: int | None = None,
    scale: float = DEFAULT_FIGURE_SCALE,
    tolerance: float = DEFAULT_TOLERANCE,
    free_point_overrides: Mapping[str, tuple[float, float]] | None = None,
    circle_point_overrides: Mapping[str, tuple[float, float]] | None = None,
) -> dict[str, ConstructedObject]:
    """Evaluate constructions with seeded free points and optional overrides."""
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError(f"random placement scale must be finite and positive, got {scale}")
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError(f"tolerance must be finite and positive, got {tolerance}")

    constructions = parse_program(source)
    free_point_names = {
        construction.name
        for construction in constructions
        if construction.operation in ("free", "free_point")
    }
    circle_point_names = {
        construction.name
        for construction in constructions
        if construction.operation == "circle_point"
    }
    if free_point_overrides is None:
        normalized_overrides: dict[str, tuple[float, float]] = {}
    else:
        if not isinstance(free_point_overrides, Mapping):
            raise ValueError("free_point_overrides must be a mapping")
        unknown_names = set(free_point_overrides) - free_point_names
        if unknown_names:
            names = ", ".join(sorted(repr(name) for name in unknown_names))
            raise ValueError(
                f"overrides are only allowed for free points; invalid names: {names}"
            )
        normalized_overrides = {}
        for name, coordinates in free_point_overrides.items():
            if (
                not isinstance(coordinates, (tuple, list))
                or len(coordinates) != 2
                or any(
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    for value in coordinates
                )
            ):
                raise ValueError(
                    f"override for {name!r} must contain two finite coordinates"
                )
            try:
                x, y = float(coordinates[0]), float(coordinates[1])
            except OverflowError as error:
                raise ValueError(
                    f"override for {name!r} must contain two finite coordinates"
                ) from error
            if not math.isfinite(x) or not math.isfinite(y):
                raise ValueError(
                    f"override for {name!r} must contain two finite coordinates"
                )
            normalized_overrides[name] = (x, y)

    if circle_point_overrides is None:
        normalized_circle_point_overrides: dict[str, tuple[float, float]] = {}
    else:
        if not isinstance(circle_point_overrides, Mapping):
            raise ValueError("circle_point_overrides must be a mapping")
        unknown_names = set(circle_point_overrides) - circle_point_names
        if unknown_names:
            names = ", ".join(sorted(repr(name) for name in unknown_names))
            raise ValueError(
                "circle point overrides are only allowed for circle_point "
                f"constructions; invalid names: {names}"
            )
        normalized_circle_point_overrides = {}
        for name, coordinates in circle_point_overrides.items():
            if (
                not isinstance(coordinates, (tuple, list))
                or len(coordinates) != 2
                or any(
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    for value in coordinates
                )
            ):
                raise ValueError(
                    f"circle point override for {name!r} must contain "
                    "two finite coordinates"
                )
            try:
                x, y = float(coordinates[0]), float(coordinates[1])
            except OverflowError as error:
                raise ValueError(
                    f"circle point override for {name!r} must contain "
                    "two finite coordinates"
                ) from error
            if not math.isfinite(x) or not math.isfinite(y):
                raise ValueError(
                    f"circle point override for {name!r} must contain "
                    "two finite coordinates"
                )
            normalized_circle_point_overrides[name] = (x, y)

    generator = random.Random(seed)
    objects: dict[str, ConstructedObject] = {}
    for construction in constructions:
        arguments = construction.arguments
        operation = construction.operation
        if operation == "point":
            x, y = arguments
            result: ConstructedObject = Point(construction.name, float(x), float(y))
        elif operation in ("free", "free_point"):
            random_x = generator.uniform(-scale, scale)
            random_y = generator.uniform(-scale, scale)
            x, y = normalized_overrides.get(
                construction.name,
                (random_x, random_y),
            )
            result = Point(
                construction.name,
                x,
                y,
            )
        elif operation == "midpoint":
            first, second = (
                _resolve_point(argument, objects, source, construction)
                for argument in arguments
            )
            result = Point(
                construction.name,
                (first.x + second.x) / 2,
                (first.y + second.y) / 2,
            )
        elif operation in ("rotate", "ray_point"):
            first = _resolve_point(arguments[0], objects, source, construction)
            second = _resolve_point(arguments[1], objects, source, construction)
            degrees = float(arguments[2])
            if operation == "rotate":
                result = _rotate(
                    construction.name, first, second, degrees, tolerance
                )
            else:
                result = _ray_point(
                    construction.name,
                    first,
                    second,
                    degrees,
                    float(arguments[3]),
                    tolerance,
                )
        elif operation == "divide":
            first = _resolve_point(arguments[0], objects, source, construction)
            second = _resolve_point(arguments[1], objects, source, construction)
            result = _divide(
                construction.name,
                first,
                second,
                float(arguments[2]),
                float(arguments[3]),
                tolerance,
            )
        elif operation == "foot":
            point, start, end = (
                _resolve_point(argument, objects, source, construction)
                for argument in arguments
            )
            result = _foot(construction.name, point, start, end, tolerance)
        elif operation in ("circumcenter", "circumcircle"):
            points = tuple(
                _resolve_point(argument, objects, source, construction)
                for argument in arguments
            )
            triangle = (points[0], points[1], points[2])
            if operation == "circumcenter":
                result = _circumcenter(construction.name, triangle, tolerance)
            else:
                result = _circumcircle(construction.name, triangle, tolerance)
        elif operation in ("incenter", "orthocenter", "centroid"):
            points = tuple(
                _resolve_point(argument, objects, source, construction)
                for argument in arguments
            )
            triangle = (points[0], points[1], points[2])
            if operation == "incenter":
                result = _incenter(construction.name, triangle, tolerance)
            elif operation == "orthocenter":
                result = _orthocenter(construction.name, triangle, tolerance)
            else:
                result = _centroid(construction.name, triangle, tolerance)
        elif operation in ("intersection", "line_intersection"):
            points = tuple(
                _resolve_point(argument, objects, source, construction)
                for argument in arguments
            )
            result = _line_intersection(
                construction.name,
                (points[0], points[1], points[2], points[3]),
                tolerance,
            )
        elif operation in ("reflection", "reflect"):
            point, start, end = (
                _resolve_point(argument, objects, source, construction)
                for argument in arguments
            )
            result = _reflect(construction.name, point, start, end, tolerance)
        elif operation == "angle_bisector_foot":
            first, vertex, third = (
                _resolve_point(argument, objects, source, construction)
                for argument in arguments
            )
            result = _angle_bisector_foot(
                construction.name, first, vertex, third, tolerance
            )
        elif operation == "circle_point":
            circle = _resolve_circle(arguments[0], objects, source, construction)
            angle = generator.uniform(0.0, math.tau)
            if construction.name in normalized_circle_point_overrides:
                x, y = normalized_circle_point_overrides[construction.name]
                direction_x, direction_y = x - circle.center.x, y - circle.center.y
                distance = math.hypot(direction_x, direction_y)
                if distance > 0:
                    x = circle.center.x + circle.radius * direction_x / distance
                    y = circle.center.y + circle.radius * direction_y / distance
                else:
                    x = circle.center.x + circle.radius * math.cos(angle)
                    y = circle.center.y + circle.radius * math.sin(angle)
            else:
                x = circle.center.x + circle.radius * math.cos(angle)
                y = circle.center.y + circle.radius * math.sin(angle)
            result = Point(construction.name, x, y)
        elif operation == "antipode":
            point = _resolve_point(arguments[0], objects, source, construction)
            circle = _resolve_circle(arguments[1], objects, source, construction)
            scale_for_check = max(
                circle.radius,
                abs(point.x - circle.center.x),
                abs(point.y - circle.center.y),
            )
            normalized_radius = circle.radius / scale_for_check
            normalized_distance = point.distance_to(circle.center) / scale_for_check
            deviation = abs(normalized_distance - normalized_radius)
            if deviation > tolerance:
                raise DegenerateGeometryError(
                    "antipode",
                    (point, circle),
                    f"point {point.name} does not lie on the circle",
                    deviation,
                    tolerance,
                )
            result = Point(
                construction.name,
                2 * circle.center.x - point.x,
                2 * circle.center.y - point.y,
            )
        else:
            raise ParseError(
                source,
                _construction_text(construction),
                f"operation {operation!r} has no evaluator",
                "use an operation supported by the construction evaluator",
            )
        objects[construction.name] = result
        logger.debug("evaluated construction %r as %r", construction, result)
    return objects
