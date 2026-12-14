"""Evaluate parsed construction programs using deterministic, seeded randomness."""

import logging
import math
import random

from errors import DegenerateGeometryError, ParseError
from geometry.primitives import Circle, Point
from dsl.parser import Construction, ConstructionValue, parse_program

logger = logging.getLogger(__name__)
ConstructedObject = Point | Circle
DEFAULT_TOLERANCE = 1e-6


def _resolve_point(
    name: ConstructionValue,
    objects: dict[str, ConstructedObject],
    source: str,
    construction: Construction,
) -> Point:
    if not isinstance(name, str):
        raise ParseError(
            source,
            f"{construction.name} = {construction.operation}{construction.arguments!r}",
            f"expected a point name, got {name!r}",
            "reference a point created earlier in the program",
        )
    try:
        result = objects[name]
    except KeyError as error:
        raise ParseError(
            source,
            f"{construction.name} = {construction.operation}{construction.arguments!r}",
            f"point {name!r} has not been constructed",
            "define the point before using it",
        ) from error
    if not isinstance(result, Point):
        raise ParseError(
            source,
            f"{construction.name} = {construction.operation}{construction.arguments!r}",
            f"name {name!r} refers to a circle, not a point",
            "use the name of a constructed point",
        )
    return result


def _circumcircle(
    name: str,
    points: tuple[Point, Point, Point],
    tolerance: float,
) -> Circle:
    a = points[0]
    width = max(point.x for point in points) - min(point.x for point in points)
    height = max(point.y for point in points) - min(point.y for point in points)
    scale = max(width, height)
    if scale <= 0.0:
        raise DegenerateGeometryError(
            "circumcircle",
            points,
            "all three points coincide",
            0.0,
            tolerance,
        )
    origin_x = min(point.x for point in points)
    origin_y = min(point.y for point in points)
    normalized = tuple(
        ((point.x - origin_x) / scale, (point.y - origin_y) / scale)
        for point in points
    )
    for first in range(len(points)):
        for second in range(first + 1, len(points)):
            distance = math.hypot(
                normalized[second][0] - normalized[first][0],
                normalized[second][1] - normalized[first][1],
            )
            if distance <= tolerance:
                raise DegenerateGeometryError(
                    "circumcircle",
                    points,
                    f"points {points[first].name} and {points[second].name} coincide",
                    distance,
                    tolerance,
                )
    na, nb, nc = normalized
    ab = (nb[0] - na[0], nb[1] - na[1])
    ac = (nc[0] - na[0], nc[1] - na[1])
    cross = ab[0] * ac[1] - ab[1] * ac[0]
    threshold = tolerance * math.hypot(*ab) * math.hypot(*ac)
    if abs(cross) <= threshold:
        raise DegenerateGeometryError(
            "circumcircle",
            points,
            "the three points are collinear or nearly collinear",
            abs(cross),
            threshold,
        )
    ab_squared = ab[0] ** 2 + ab[1] ** 2
    ac_squared = ac[0] ** 2 + ac[1] ** 2
    center_x = na[0] + (ab_squared * ac[1] - ac_squared * ab[1]) / (2 * cross)
    center_y = na[1] + (ab[0] * ac_squared - ac[0] * ab_squared) / (2 * cross)
    center = Point(
        f"{name}_center",
        origin_x + center_x * scale,
        origin_y + center_y * scale,
    )
    radius = math.hypot(center.x - a.x, center.y - a.y)
    return Circle(center, radius)


def evaluate_program(
    source: str,
    *,
    seed: int | None = None,
    scale: float = 1.0,
    tolerance: float = DEFAULT_TOLERANCE,
) -> dict[str, ConstructedObject]:
    """Evaluate constructions in order; ``free_point()`` uses seeded placement."""
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError(f"random placement scale must be finite and positive, got {scale}")
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError(f"tolerance must be finite and positive, got {tolerance}")

    constructions = parse_program(source)
    generator = random.Random(seed)
    objects: dict[str, ConstructedObject] = {}
    for construction in constructions:
        arguments = construction.arguments
        if construction.operation == "point":
            x, y = arguments
            result: ConstructedObject = Point(construction.name, float(x), float(y))
        elif construction.operation == "free_point":
            result = Point(
                construction.name,
                generator.uniform(-scale, scale),
                generator.uniform(-scale, scale),
            )
        elif construction.operation == "midpoint":
            first, second = (
                _resolve_point(argument, objects, source, construction)
                for argument in arguments
            )
            result = Point(
                construction.name,
                (first.x + second.x) / 2,
                (first.y + second.y) / 2,
            )
        elif construction.operation == "foot":
            point, start, end = (
                _resolve_point(argument, objects, source, construction)
                for argument in arguments
            )
            line_length = start.distance_to(end)
            figure_points = [
                item for item in objects.values() if isinstance(item, Point)
            ] + [point, start, end]
            figure_width = max(item.x for item in figure_points) - min(
                item.x for item in figure_points
            )
            figure_height = max(item.y for item in figure_points) - min(
                item.y for item in figure_points
            )
            figure_scale = max(figure_width, figure_height)
            threshold = tolerance * figure_scale
            if line_length <= threshold:
                raise DegenerateGeometryError(
                    "foot",
                    (point, start, end),
                    f"line endpoints {start.name} and {end.name} coincide or are too close",
                    line_length,
                    threshold,
                )
            dx, dy = end.x - start.x, end.y - start.y
            parameter = ((point.x - start.x) * dx + (point.y - start.y) * dy) / (
                line_length**2
            )
            result = Point(
                construction.name,
                start.x + parameter * dx,
                start.y + parameter * dy,
            )
        elif construction.operation == "circumcircle":
            points = tuple(
                _resolve_point(argument, objects, source, construction)
                for argument in arguments
            )
            result = _circumcircle(
                construction.name,
                (points[0], points[1], points[2]),
                tolerance,
            )
        else:
            raise ParseError(
                source,
                f"{construction.name} = {construction.operation}{arguments!r}",
                f"operation {construction.operation!r} has no evaluator",
                "use an operation supported by the construction evaluator",
            )
        objects[construction.name] = result
        logger.debug("evaluated construction %r as %r", construction, result)
    return objects
