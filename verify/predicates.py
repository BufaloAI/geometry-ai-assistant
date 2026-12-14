"""Scale-normalized geometry predicates with structured diagnostics."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import logging
import math
from typing import TypeAlias

from errors import DegenerateGeometryError, PredicateArgumentError
from geometry.primitives import Angle, Circle, Line, Point

logger = logging.getLogger(__name__)
PointLike: TypeAlias = Point | tuple[float, float]
DEFAULT_TOLERANCE = 1e-6


@dataclass(frozen=True)
class PredicateEvaluation:
    """Computed predicate verdict and its normalized residual."""

    verdict: bool
    explanation: str
    deviation: float
    threshold: float
    residual: float = 0.0


def _coordinates(point: object, predicate: str, arguments: tuple[object, ...]) -> tuple[float, float]:
    if isinstance(point, Point):
        x, y = point.x, point.y
    elif (
        isinstance(point, tuple)
        and len(point) == 2
        and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in point)
    ):
        x, y = float(point[0]), float(point[1])
    else:
        raise PredicateArgumentError(predicate, "points or (x, y) coordinate tuples", arguments)
    if not math.isfinite(x) or not math.isfinite(y):
        raise PredicateArgumentError(predicate, "finite point coordinates", arguments)
    return float(x), float(y)


def _label(point: object) -> str:
    if isinstance(point, Point):
        return point.name
    return repr(point)


def _normalize(
    points: tuple[object, ...], extra_scale: float = 0.0, predicate: str = "geometry"
) -> tuple[tuple[tuple[float, float], ...], float]:
    coordinates = tuple(_coordinates(point, predicate, points) for point in points)
    min_x = min(point[0] for point in coordinates)
    max_x = max(point[0] for point in coordinates)
    min_y = min(point[1] for point in coordinates)
    max_y = max(point[1] for point in coordinates)
    scale = max(max_x - min_x, max_y - min_y, extra_scale)
    if scale <= 0.0:
        return tuple((0.0, 0.0) for _ in coordinates), 0.0
    return (
        tuple(((x - min_x) / scale, (y - min_y) / scale) for x, y in coordinates),
        scale,
    )


def _distance(first: tuple[float, float], second: tuple[float, float]) -> float:
    return math.hypot(second[0] - first[0], second[1] - first[1])


def _cross(
    first: tuple[float, float], second: tuple[float, float]
) -> float:
    return first[0] * second[1] - first[1] * second[0]


def _dot(first: tuple[float, float], second: tuple[float, float]) -> float:
    return first[0] * second[0] + first[1] * second[1]


def _raise_degenerate(
    predicate: str,
    arguments: tuple[object, ...],
    reason: str,
    measured: float,
    tolerance: float,
) -> None:
    raise DegenerateGeometryError(predicate, arguments, reason, measured, tolerance)


class Predicate(ABC):
    """Abstract implementation shared by all named geometry predicates."""

    name: str
    arity: int

    @abstractmethod
    def _evaluate(
        self, args: tuple[object, ...], tolerance: float
    ) -> PredicateEvaluation:
        """Compute a predicate result and its human-readable explanation."""

    def _check_arguments(
        self, args: tuple[object, ...], tolerance: float
    ) -> None:
        if not math.isfinite(tolerance) or tolerance <= 0:
            raise PredicateArgumentError(
                self.name, "a finite positive tolerance", (tolerance,)
            )
        if len(args) != self.arity:
            expected = (
                "at least three points"
                if self.name == "concyclic"
                else f"exactly {self.arity} arguments"
            )
            raise PredicateArgumentError(self.name, expected, args)

    def _run(
        self, args: tuple[object, ...], tolerance: float, verbose: bool
    ) -> PredicateEvaluation:
        self._check_arguments(args, tolerance)
        logger.debug("%s inputs=%r tolerance=%g", self.name, args, tolerance)
        result = self._evaluate(args, tolerance)
        logger.debug(
            "%s measured=%g threshold=%g verdict=%s",
            self.name,
            result.deviation,
            result.threshold,
            result.verdict,
        )
        if (
            result.threshold > 0
            and result.threshold / 10
            <= result.deviation
            <= result.threshold * 10
        ):
            logger.warning(
                "%s result is near tolerance: measured=%g threshold=%g",
                self.name,
                result.deviation,
                result.threshold,
            )
        logger.info("%s verdict=%s", self.name, result.verdict)
        if verbose:
            logger.debug("%s", result.explanation)
        return result

    def check(
        self,
        *args: object,
        tolerance: float = DEFAULT_TOLERANCE,
        verbose: bool = False,
    ) -> bool:
        """Return whether the given geometry satisfies this predicate."""
        return self.evaluate(*args, tolerance=tolerance, verbose=verbose).verdict

    def evaluate(
        self,
        *args: object,
        tolerance: float = DEFAULT_TOLERANCE,
        verbose: bool = False,
    ) -> PredicateEvaluation:
        """Return the verdict together with its normalized deviation."""
        return self._run(tuple(args), tolerance, verbose)

    def describe(
        self, *args: object, tolerance: float = DEFAULT_TOLERANCE
    ) -> str:
        """Return a short account of the computation and its outcome."""
        result = self._run(tuple(args), tolerance, False)
        return f"{self.name}: {result.explanation} Result: {result.verdict}."


class Collinear(Predicate):
    name = "collinear"
    arity = 3

    def _evaluate(
        self, args: tuple[object, ...], tolerance: float
    ) -> PredicateEvaluation:
        points, _ = _normalize(args, predicate=self.name)
        a, b, c = points
        pairs = ((0, 1, a, b), (0, 2, a, c), (1, 2, b, c))
        for first, second, p, q in pairs:
            distance = _distance(p, q)
            if distance <= tolerance:
                _raise_degenerate(
                    self.name,
                    args,
                    f"points {_label(args[first])} and {_label(args[second])} coincide",
                    distance,
                    tolerance,
                )
        ab = (b[0] - a[0], b[1] - a[1])
        ac = (c[0] - a[0], c[1] - a[1])
        measured = abs(_cross(ab, ac))
        threshold = tolerance * math.hypot(*ab) * math.hypot(*ac)
        return PredicateEvaluation(
            measured <= threshold,
            f"normalized cross product magnitude {measured:.6g} "
            f"{'is within' if measured <= threshold else 'exceeds'} "
            f"tolerance {threshold:.6g}.",
            measured,
            threshold,
            _cross(ab, ac) / (math.hypot(*ab) * math.hypot(*ac)),
        )


class Concyclic(Predicate):
    name = "concyclic"
    arity = 3

    def _check_arguments(self, args: tuple[object, ...], tolerance: float) -> None:
        if not math.isfinite(tolerance) or tolerance <= 0:
            raise PredicateArgumentError(
                self.name, "a finite positive tolerance", (tolerance,)
            )
        if len(args) < self.arity:
            raise PredicateArgumentError(self.name, "at least three points", args)

    def _evaluate(
        self, args: tuple[object, ...], tolerance: float
    ) -> PredicateEvaluation:
        points, _ = _normalize(args, predicate=self.name)
        for first in range(len(args)):
            for second in range(first + 1, len(args)):
                distance = _distance(points[first], points[second])
                if distance <= tolerance:
                    _raise_degenerate(
                        self.name,
                        args,
                        f"points {_label(args[first])} and {_label(args[second])} coincide",
                        distance,
                        tolerance,
                    )

        a, b, c = points[:3]
        ab = (b[0] - a[0], b[1] - a[1])
        ac = (c[0] - a[0], c[1] - a[1])
        cross = _cross(ab, ac)
        threshold = tolerance * math.hypot(*ab) * math.hypot(*ac)
        if abs(cross) <= threshold:
            _raise_degenerate(
                self.name,
                args,
                f"points {_label(args[0])}, {_label(args[1])}, and "
                f"{_label(args[2])} are collinear",
                abs(cross),
                threshold,
            )

        ab_squared, ac_squared = _dot(ab, ab), _dot(ac, ac)
        center = (
            a[0] + (ab_squared * ac[1] - ac_squared * ab[1]) / (2 * cross),
            a[1] + (ab[0] * ac_squared - ac[0] * ab_squared) / (2 * cross),
        )
        radius = _distance(center, a)
        deviations = tuple(abs(_distance(center, point) - radius) for point in points[3:])
        measured = max(deviations, default=0.0)
        verdict = measured <= tolerance
        signed_deviations = tuple(
            _distance(center, point) - radius for point in points[3:]
        )
        residual = (
            max(signed_deviations, key=abs) if signed_deviations else 0.0
        )
        return PredicateEvaluation(
            verdict,
            f"maximum normalized radial difference {measured:.6g} "
            f"{'is within' if verdict else 'exceeds'} tolerance {tolerance:.6g}.",
            measured,
            tolerance,
            residual,
        )


class Parallel(Predicate):
    name = "parallel"
    arity = 4

    def _evaluate(
        self, args: tuple[object, ...], tolerance: float
    ) -> PredicateEvaluation:
        points, _ = _normalize(args, predicate=self.name)
        a, b, c, d = points
        ab = (b[0] - a[0], b[1] - a[1])
        cd = (d[0] - c[0], d[1] - c[1])
        ab_length, cd_length = math.hypot(*ab), math.hypot(*cd)
        for length, first, second in (
            (ab_length, 0, 1),
            (cd_length, 2, 3),
        ):
            if length <= tolerance:
                _raise_degenerate(
                    self.name,
                    args,
                    f"points {_label(args[first])} and {_label(args[second])} "
                    "define a zero-length line",
                    length,
                    tolerance,
                )
        measured = abs(_cross(ab, cd))
        threshold = tolerance * ab_length * cd_length
        verdict = measured <= threshold
        return PredicateEvaluation(
            verdict,
            f"normalized cross product magnitude {measured:.6g} "
            f"{'is within' if verdict else 'exceeds'} tolerance {threshold:.6g}.",
            measured,
            threshold,
            _cross(ab, cd) / (ab_length * cd_length),
        )


class Perpendicular(Predicate):
    name = "perp"
    arity = 4

    def _evaluate(
        self, args: tuple[object, ...], tolerance: float
    ) -> PredicateEvaluation:
        points, _ = _normalize(args, predicate=self.name)
        a, b, c, d = points
        ab = (b[0] - a[0], b[1] - a[1])
        cd = (d[0] - c[0], d[1] - c[1])
        ab_length, cd_length = math.hypot(*ab), math.hypot(*cd)
        for length, first, second in (
            (ab_length, 0, 1),
            (cd_length, 2, 3),
        ):
            if length <= tolerance:
                _raise_degenerate(
                    self.name,
                    args,
                    f"points {_label(args[first])} and {_label(args[second])} "
                    "define a zero-length line",
                    length,
                    tolerance,
                )
        measured = abs(_dot(ab, cd))
        threshold = tolerance * ab_length * cd_length
        verdict = measured <= threshold
        return PredicateEvaluation(
            verdict,
            f"normalized dot product magnitude {measured:.6g} "
            f"{'is within' if verdict else 'exceeds'} tolerance {threshold:.6g}.",
            measured,
            threshold,
            _dot(ab, cd) / (ab_length * cd_length),
        )


class EqualLength(Predicate):
    name = "eq_len"
    arity = 4

    def _evaluate(
        self, args: tuple[object, ...], tolerance: float
    ) -> PredicateEvaluation:
        points, _ = _normalize(args, predicate=self.name)
        a, b, c, d = points
        lengths = (_distance(a, b), _distance(c, d))
        for length, first, second in (
            (lengths[0], 0, 1),
            (lengths[1], 2, 3),
        ):
            if length <= tolerance:
                _raise_degenerate(
                    self.name,
                    args,
                    f"points {_label(args[first])} and {_label(args[second])} "
                    "define a zero-length segment",
                    length,
                    tolerance,
                )
        measured = abs(lengths[0] - lengths[1])
        verdict = measured <= tolerance
        return PredicateEvaluation(
            verdict,
            f"normalized length difference {measured:.6g} "
            f"{'is within' if verdict else 'exceeds'} tolerance {tolerance:.6g}.",
            measured,
            tolerance,
            lengths[0] - lengths[1],
        )


class EqualAngle(Predicate):
    name = "eq_angle"
    arity = 6

    def _evaluate(
        self, args: tuple[object, ...], tolerance: float
    ) -> PredicateEvaluation:
        points, _ = _normalize(args, predicate=self.name)
        first_angle = Angle(
            Point("A", *points[0]), Point("B", *points[1]), Point("C", *points[2])
        ).measure()
        second_angle = Angle(
            Point("D", *points[3]), Point("E", *points[4]), Point("F", *points[5])
        ).measure()
        for index_pair in ((0, 1), (2, 1), (3, 4), (5, 4)):
            distance = _distance(points[index_pair[0]], points[index_pair[1]])
            if distance <= tolerance:
                _raise_degenerate(
                    self.name,
                    args,
                    f"points {_label(args[index_pair[0]])} and "
                    f"{_label(args[index_pair[1]])} define a zero-length ray",
                    distance,
                    tolerance,
                )
        for first, third in ((0, 2), (3, 5)):
            distance = _distance(points[first], points[third])
            if distance <= tolerance:
                _raise_degenerate(
                    self.name,
                    args,
                    f"ray endpoints {_label(args[first])} and {_label(args[third])} coincide",
                    distance,
                    tolerance,
                )
        measured = abs(first_angle - second_angle)
        verdict = measured <= tolerance
        return PredicateEvaluation(
            verdict,
            f"angles differ by {measured:.6g} radians "
            f"{'within' if verdict else 'outside'} tolerance {tolerance:.6g}.",
            measured,
            tolerance,
            first_angle - second_angle,
        )


class LengthIs(Predicate):
    name = "length_is"
    arity = 3

    def _evaluate(
        self, args: tuple[object, ...], tolerance: float
    ) -> PredicateEvaluation:
        normalized, scale = _normalize(args[:2], predicate=self.name)
        a, b = normalized
        length = _distance(a, b)
        if scale <= 0.0 or length <= tolerance:
            _raise_degenerate(
                self.name,
                args,
                f"points {_label(args[0])} and {_label(args[1])} coincide",
                length,
                tolerance,
            )
        target = args[2]
        if (
            not isinstance(target, (int, float))
            or isinstance(target, bool)
            or not math.isfinite(target)
            or target < 0
        ):
            raise PredicateArgumentError(
                self.name, "two points and a finite nonnegative target length", args
            )
        normalized_target = float(target) / scale
        measured = abs(length - normalized_target)
        verdict = measured <= tolerance
        return PredicateEvaluation(
            verdict,
            f"normalized length {length:.6g} differs from target "
            f"{normalized_target:.6g} by {measured:.6g} "
            f"{'within' if verdict else 'outside'} tolerance {tolerance:.6g}.",
            measured,
            tolerance,
            length - normalized_target,
        )


class AngleIs(Predicate):
    name = "angle_is"
    arity = 4

    def _check_arguments(
        self, args: tuple[object, ...], tolerance: float
    ) -> None:
        if not math.isfinite(tolerance) or tolerance <= 0:
            raise PredicateArgumentError(
                self.name, "a finite positive tolerance", (tolerance,)
            )
        if len(args) != self.arity:
            raise PredicateArgumentError(
                self.name,
                "three points and one angle in degrees",
                args,
            )
        degrees = args[3]
        if (
            not isinstance(degrees, (int, float))
            or isinstance(degrees, bool)
            or not math.isfinite(degrees)
            or not 0 <= degrees <= 180
        ):
            raise PredicateArgumentError(
                self.name,
                "three points and an angle in [0, 180] degrees",
                args,
            )

    def _evaluate(
        self, args: tuple[object, ...], tolerance: float
    ) -> PredicateEvaluation:
        points, _ = _normalize(args[:3], predicate=self.name)
        first, vertex, third = (
            Point("A", *points[0]),
            Point("B", *points[1]),
            Point("C", *points[2]),
        )
        first_ray = (first.x - vertex.x, first.y - vertex.y)
        third_ray = (third.x - vertex.x, third.y - vertex.y)
        first_length, third_length = math.hypot(*first_ray), math.hypot(*third_ray)
        for length, index in ((first_length, 0), (third_length, 2)):
            if length <= tolerance:
                _raise_degenerate(
                    self.name,
                    args,
                    f"points {_label(args[index])} and {_label(args[1])} "
                    "define a zero-length ray",
                    length,
                    tolerance,
                )
        cross = first_ray[0] * third_ray[1] - first_ray[1] * third_ray[0]
        dot = first_ray[0] * third_ray[0] + first_ray[1] * third_ray[1]
        angle = math.atan2(abs(cross), dot)
        target = math.radians(float(args[3]))
        measured = abs(angle - target)
        verdict = measured <= tolerance
        return PredicateEvaluation(
            verdict,
            f"angle {math.degrees(angle):.8g} degrees differs from target "
            f"{float(args[3]):.8g} degrees by {measured:.6g} radians "
            f"{'within' if verdict else 'outside'} tolerance {tolerance:.6g}.",
            measured,
            tolerance,
            angle - target,
        )


class Tangent(Predicate):
    name = "tangent"
    arity = 2

    def _evaluate(
        self, args: tuple[object, ...], tolerance: float
    ) -> PredicateEvaluation:
        circle, line = args
        if not isinstance(circle, Circle) or not isinstance(line, Line):
            raise PredicateArgumentError(
                self.name, "(Circle, Line)", args
            )
        points, scale = _normalize(
            (circle.center, line.start, line.end),
            extra_scale=circle.radius,
            predicate=self.name,
        )
        center, start, end = points
        line_vector = (end[0] - start[0], end[1] - start[1])
        line_length = math.hypot(*line_vector)
        radius = circle.radius / scale if scale else 0.0
        if line_length <= tolerance:
            _raise_degenerate(
                self.name,
                args,
                f"line through {line.start.name} and {line.end.name} has zero length",
                line_length,
                tolerance,
            )
        if radius <= tolerance:
            _raise_degenerate(
                self.name,
                args,
                f"circle centered at {circle.center.name} has near-zero radius",
                radius,
                tolerance,
            )
        offset = (start[0] - center[0], start[1] - center[1])
        distance = abs(_cross(line_vector, offset)) / line_length
        measured = abs(distance - radius)
        verdict = measured <= tolerance
        return PredicateEvaluation(
            verdict,
            f"normalized center-to-line distance {distance:.6g} differs from "
            f"radius {radius:.6g} by {measured:.6g} "
            f"{'within' if verdict else 'outside'} tolerance {tolerance:.6g}.",
            measured,
            tolerance,
            distance - radius,
        )


PREDICATES: dict[str, Predicate] = {
    predicate.name: predicate
    for predicate in (
        Collinear(),
        Concyclic(),
        Parallel(),
        Perpendicular(),
        EqualLength(),
        EqualAngle(),
        LengthIs(),
        AngleIs(),
        Tangent(),
    )
}


def collinear(
    a: PointLike, b: PointLike, c: PointLike, tolerance: float = DEFAULT_TOLERANCE,
    *, verbose: bool = False,
) -> bool:
    """Compatibility wrapper for :class:`Collinear`."""
    return PREDICATES["collinear"].check(a, b, c, tolerance=tolerance, verbose=verbose)


def concyclic(
    *points: PointLike | float,
    tolerance: float = DEFAULT_TOLERANCE,
    verbose: bool = False,
) -> bool:
    """Return whether three or more points lie on one circle."""
    if len(points) == 5 and isinstance(points[-1], (int, float)):
        if tolerance != DEFAULT_TOLERANCE:
            raise PredicateArgumentError(
                "concyclic", "one tolerance value", (points[-1], tolerance)
            )
        tolerance = float(points[-1])
        points = points[:-1]
    return PREDICATES["concyclic"].check(
        *points, tolerance=tolerance, verbose=verbose
    )


def parallel(
    a: PointLike, b: PointLike, c: PointLike, d: PointLike,
    tolerance: float = DEFAULT_TOLERANCE, *, verbose: bool = False,
) -> bool:
    """Compatibility wrapper for :class:`Parallel`."""
    return PREDICATES["parallel"].check(a, b, c, d, tolerance=tolerance, verbose=verbose)


def perp(
    a: PointLike, b: PointLike, c: PointLike, d: PointLike,
    tolerance: float = DEFAULT_TOLERANCE, *, verbose: bool = False,
) -> bool:
    """Compatibility wrapper for :class:`Perpendicular`."""
    return PREDICATES["perp"].check(a, b, c, d, tolerance=tolerance, verbose=verbose)


def eq_len(
    a: PointLike, b: PointLike, c: PointLike, d: PointLike,
    tolerance: float = DEFAULT_TOLERANCE, *, verbose: bool = False,
) -> bool:
    """Compatibility wrapper for :class:`EqualLength`."""
    return PREDICATES["eq_len"].check(a, b, c, d, tolerance=tolerance, verbose=verbose)


def eq_angle(
    a: PointLike, b: PointLike, c: PointLike, d: PointLike, e: PointLike,
    f: PointLike, tolerance: float = DEFAULT_TOLERANCE, *, verbose: bool = False,
) -> bool:
    """Compare the smaller angles ABC and DEF in radians."""
    return PREDICATES["eq_angle"].check(
        a, b, c, d, e, f, tolerance=tolerance, verbose=verbose
    )


def length_is(
    a: PointLike,
    b: PointLike,
    value: float,
    tolerance: float = DEFAULT_TOLERANCE,
    *,
    verbose: bool = False,
) -> bool:
    """Test whether segment AB has the requested scale-relative length."""
    return PREDICATES["length_is"].check(
        a, b, value, tolerance=tolerance, verbose=verbose
    )


def angle_is(
    a: PointLike,
    b: PointLike,
    c: PointLike,
    degrees: float,
    tolerance: float = DEFAULT_TOLERANCE,
    *,
    verbose: bool = False,
) -> bool:
    """Test whether angle ABC equals the requested value in degrees."""
    return PREDICATES["angle_is"].check(
        a, b, c, degrees, tolerance=tolerance, verbose=verbose
    )


def tangent(
    circle: Circle | PointLike,
    line: Line | float,
    *legacy_args: PointLike | float,
    tolerance: float = DEFAULT_TOLERANCE,
    verbose: bool = False,
) -> bool:
    """Test tangency using ``(Circle, Line)`` or the legacy four-value form."""
    if isinstance(circle, Circle) and isinstance(line, Line):
        if len(legacy_args) == 1 and isinstance(legacy_args[0], (int, float)):
            if tolerance != DEFAULT_TOLERANCE:
                raise PredicateArgumentError(
                    "tangent", "one tolerance value", (legacy_args[0], tolerance)
                )
            tolerance = float(legacy_args[0])
        elif legacy_args:
            raise PredicateArgumentError(
                "tangent", "(Circle, Line) without extra arguments", legacy_args
            )
        circle_object, line_object = circle, line
    else:
        supplied = (line, *legacy_args)
        if len(supplied) == 4 and isinstance(supplied[-1], (int, float)):
            if tolerance != DEFAULT_TOLERANCE:
                raise PredicateArgumentError(
                    "tangent", "one tolerance value", (supplied[-1], tolerance)
                )
            tolerance = float(supplied[-1])
            supplied = supplied[:-1]
        if (
            not isinstance(line, (int, float))
            or len(supplied) != 3
            or not isinstance(circle, (Point, tuple))
        ):
            raise PredicateArgumentError(
                "tangent",
                "(Circle, Line) or (center, radius, line-start, line-end)",
                (circle, line, *legacy_args),
            )
        center_x, center_y = _coordinates(circle, "tangent", (circle, *supplied))
        radius = float(line)
        if not math.isfinite(radius) or radius <= 0:
            _raise_degenerate(
                "tangent",
                (circle, *supplied),
                "circle radius must be positive",
                radius,
                tolerance,
            )
        start_x, start_y = _coordinates(supplied[1], "tangent", supplied)
        end_x, end_y = _coordinates(supplied[2], "tangent", supplied)
        center_name = circle.name if isinstance(circle, Point) else "O"
        start_name = supplied[1].name if isinstance(supplied[1], Point) else "A"
        end_name = supplied[2].name if isinstance(supplied[2], Point) else "B"
        circle_object = Circle(Point(center_name, center_x, center_y), radius)
        line_object = Line(
            Point(start_name, start_x, start_y),
            Point(end_name, end_x, end_y),
        )
    return PREDICATES["tangent"].check(
        circle_object, line_object, tolerance=tolerance, verbose=verbose
    )
