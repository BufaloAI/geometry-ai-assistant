"""Deterministic SVG rendering for points, segments, circles, and proof marks."""

from collections.abc import Iterable, Mapping, Sequence
import math
from typing import Any
from xml.sax.saxutils import escape

from geometry.primitives import Angle, Circle, Line, Point, Segment


def _fmt(value: float) -> str:
    if abs(value) < 0.0000005:
        value = 0.0
    return f"{value:.6f}".rstrip("0").rstrip(".")


def _circle_from_object(obj: object) -> Circle | None:
    return obj if isinstance(obj, Circle) else None


def _line_from_object(obj: object) -> Line | None:
    return obj if isinstance(obj, Line) else None


def _segment_from_object(obj: object) -> Segment | None:
    return obj if isinstance(obj, Segment) else None


def _as_items(value: object) -> Iterable[tuple[str, object]]:
    if isinstance(value, Mapping):
        return value.items()
    if isinstance(value, Iterable) and not isinstance(value, (str, bytes)):
        result: list[tuple[str, object]] = []
        for index, obj in enumerate(value):
            name = getattr(obj, "name", None)
            if name:
                result.append((str(name), obj))
            else:
                result.append((str(index), obj))
        return result
    return ()


def _point_pair(
    reference: str,
    points: Mapping[str, Point],
    segments: Mapping[str, Segment],
) -> tuple[Point, Point] | None:
    if reference in segments:
        segment = segments[reference]
        return segment.start, segment.end
    if len(reference) == 2:
        first, second = reference[0], reference[1]
        if first in points and second in points:
            return points[first], points[second]
    if reference in points:
        return None
    return None


def _angle_points(
    reference: str,
    points: Mapping[str, Point],
    angles: Mapping[str, Angle],
) -> tuple[Point, Point, Point] | None:
    if reference in angles:
        angle = angles[reference]
        return angle.first, angle.vertex, angle.third
    if len(reference) == 3:
        first, vertex, third = reference[0], reference[1], reference[2]
        if first in points and vertex in points and third in points:
            return points[first], points[vertex], points[third]
    return None


def render_svg(
    objects: Mapping[str, object] | Iterable[object] | None = None,
    draw_ops: Sequence[Mapping[str, Any]] | None = None,
    *,
    points: Mapping[str, Point] | Iterable[Point] | None = None,
    segments: Mapping[str, Segment] | Iterable[Segment] | None = None,
    circles: Mapping[str, Circle] | Iterable[Circle] | None = None,
    lines: Mapping[str, Line] | Iterable[Line] | None = None,
    angles: Mapping[str, Angle] | Iterable[Angle] | None = None,
    draw: Sequence[Mapping[str, Any]] | None = None,
    width: int = 800,
    height: int = 600,
) -> str:
    """Render a geometry scene as deterministic, scale-normalized SVG XML."""
    point_map: dict[str, Point] = {}
    segment_map: dict[str, Segment] = {}
    circle_map: dict[str, Circle] = {}
    line_map: dict[str, Line] = {}
    angle_map: dict[str, Angle] = {}

    if objects is not None:
        for key, obj in _as_items(objects):
            if isinstance(obj, Point):
                point_map[obj.name] = obj
            elif isinstance(obj, Segment):
                segment_map[f"{obj.start.name}{obj.end.name}"] = obj
            elif isinstance(obj, Circle):
                circle_map[f"{obj.center.name}-{_fmt(obj.radius)}"] = obj
            elif isinstance(obj, Line):
                line_map[f"{obj.start.name}{obj.end.name}"] = obj
            elif isinstance(obj, Angle):
                angle_map[f"{obj.first.name}{obj.vertex.name}{obj.third.name}"] = obj
            else:
                point_map[str(key)] = obj if isinstance(obj, Point) else point_map.get(str(key), obj)  # type: ignore[assignment]

    if points is not None:
        for key, obj in _as_items(points):
            point_map[obj.name] = obj
    if segments is not None:
        for key, obj in _as_items(segments):
            segment_map[str(key) if key else f"{obj.start.name}{obj.end.name}"] = obj
    if circles is not None:
        for key, obj in _as_items(circles):
            circle_map[str(key)] = obj
    if lines is not None:
        for key, obj in _as_items(lines):
            line_map[str(key)] = obj
    if angles is not None:
        for key, obj in _as_items(angles):
            angle_map[str(key)] = obj

    coordinates: list[tuple[float, float]] = list(
        (point.x, point.y) for point in point_map.values()
    )
    for segment in segment_map.values():
        coordinates.extend(((segment.start.x, segment.start.y), (segment.end.x, segment.end.y)))
    for line in line_map.values():
        coordinates.extend(((line.start.x, line.start.y), (line.end.x, line.end.y)))
    for angle in angle_map.values():
        coordinates.extend(
            (
                (angle.first.x, angle.first.y),
                (angle.vertex.x, angle.vertex.y),
                (angle.third.x, angle.third.y),
            )
        )
    for circle in circle_map.values():
        coordinates.extend(
            (
                (circle.center.x - circle.radius, circle.center.y - circle.radius),
                (circle.center.x + circle.radius, circle.center.y + circle.radius),
            )
        )

    if not coordinates:
        coordinates = [(0.0, 0.0), (1.0, 1.0)]
    min_x = min(x for x, _ in coordinates)
    max_x = max(x for x, _ in coordinates)
    min_y = min(y for _, y in coordinates)
    max_y = max(y for _, y in coordinates)
    span_x = max(max_x - min_x, 1e-9)
    span_y = max(max_y - min_y, 1e-9)
    span = max(span_x, span_y)
    padding = span * 0.12
    center_x = (min_x + max_x) / 2
    center_y = (min_y + max_y) / 2
    view_x = center_x - span / 2 - padding
    view_y = center_y - span / 2 - padding
    view_span = span + padding * 2

    lines_out: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="{_fmt(view_x)} {_fmt(view_y)} {_fmt(view_span)} {_fmt(view_span)}" '
            'role="img">'
        ),
        '  <g id="segments">',
    ]

    sorted_segments: list[tuple[str, Segment]] = []
    for key, segment in segment_map.items():
        sorted_segments.append((key, segment))
    for key, line in sorted(line_map.items()):
        sorted_segments.append((key, Segment(line.start, line.end)))
    for key, segment in sorted(sorted_segments, key=lambda item: item[0]):
        lines_out.append(
            f'    <line id="seg-{escape(key)}" '
            f'x1="{_fmt(segment.start.x)}" y1="{_fmt(segment.start.y)}" '
            f'x2="{_fmt(segment.end.x)}" y2="{_fmt(segment.end.y)}" '
            'stroke="black" stroke-width="0.01"/>'
        )
    lines_out.append("  </g>")

    lines_out.append('  <g id="circles">')
    for key, circle in sorted(circle_map.items()):
        lines_out.append(
            f'    <circle id="circle-{escape(key)}" '
            f'cx="{_fmt(circle.center.x)}" cy="{_fmt(circle.center.y)}" '
            f'r="{_fmt(circle.radius)}" fill="none" stroke="black" stroke-width="0.01"/>'
        )
    lines_out.append("  </g>")

    lines_out.append('  <g id="points">')
    for name, point in sorted(point_map.items()):
        lines_out.append(
            f'    <circle id="pt-{escape(name)}" '
            f'cx="{_fmt(point.x)}" cy="{_fmt(point.y)}" r="{_fmt(view_span / 120)}" '
            'fill="black"/>'
        )
        lines_out.append(
            f'    <text id="label-{escape(name)}" '
            f'x="{_fmt(point.x)}" y="{_fmt(point.y - view_span / 55)}" '
            f'font-size="{_fmt(view_span / 36)}" text-anchor="middle">'
            f"{escape(name)}</text>"
        )
    lines_out.append("  </g>")

    operation_list = draw if draw is not None else draw_ops
    if operation_list:
        lines_out.append('  <g id="draw-ops">')
        for index, operation in enumerate(operation_list):
            op = operation.get("op")
            objs = operation.get("objs", [])
            if not isinstance(op, str) or not isinstance(objs, list):
                continue

            if op in ("highlight", "add_point") and objs:
                for obj_id in objs:
                    point = point_map.get(str(obj_id))
                    if point is not None:
                        lines_out.append(
                            f'    <circle id="mark-{op}-{index}-{escape(str(obj_id))}" '
                            f'cx="{_fmt(point.x)}" cy="{_fmt(point.y)}" '
                            f'r="{_fmt(view_span / 40)}" fill="none" '
                            'stroke="red" stroke-width="0.02"/>'
                        )
                    else:
                        pair = _point_pair(str(obj_id), point_map, segment_map)
                        if pair is not None:
                            first, second = pair
                            lines_out.append(
                                f'    <line id="mark-{op}-{index}-{escape(str(obj_id))}" '
                                f'x1="{_fmt(first.x)}" y1="{_fmt(first.y)}" '
                                f'x2="{_fmt(second.x)}" y2="{_fmt(second.y)}" '
                                'stroke="red" stroke-width="0.03"/>'
                            )

            if op == "add_line" and len(objs) >= 2:
                pair = _point_pair(str(objs[0]) + str(objs[1]), point_map, segment_map)
                if pair is None:
                    first = point_map.get(str(objs[0]))
                    second = point_map.get(str(objs[1]))
                    pair = (first, second) if first is not None and second is not None else None
                if pair is not None:
                    first, second = pair
                    lines_out.append(
                        f'    <line id="mark-add_line-{index}" '
                        f'x1="{_fmt(first.x)}" y1="{_fmt(first.y)}" '
                        f'x2="{_fmt(second.x)}" y2="{_fmt(second.y)}" '
                        'stroke="blue" stroke-width="0.02"/>'
                    )

            if op == "mark_equal_len":
                for pair_index, obj_id in enumerate(objs[:2]):
                    pair = _point_pair(str(obj_id), point_map, segment_map)
                    if pair is None:
                        continue
                    first, second = pair
                    dx, dy = second.x - first.x, second.y - first.y
                    length = math.hypot(dx, dy)
                    if length == 0:
                        continue
                    middle_x = (first.x + second.x) / 2
                    middle_y = (first.y + second.y) / 2
                    nx, ny = -dy / length * view_span / 90, dx / length * view_span / 90
                    lines_out.append(
                        f'    <line id="mark-equal_len-{index}-{pair_index}" '
                        f'x1="{_fmt(middle_x - nx)}" y1="{_fmt(middle_y - ny)}" '
                        f'x2="{_fmt(middle_x + nx)}" y2="{_fmt(middle_y + ny)}" '
                        'stroke="purple" stroke-width="0.02"/>'
                    )

            if op == "mark_parallel":
                for pair_index, obj_id in enumerate(objs[:2]):
                    pair = _point_pair(str(obj_id), point_map, segment_map)
                    if pair is None:
                        continue
                    first, second = pair
                    middle_x = (first.x + second.x) / 2
                    middle_y = (first.y + second.y) / 2
                    dx, dy = second.x - first.x, second.y - first.y
                    length = math.hypot(dx, dy)
                    if length == 0:
                        continue
                    nx, ny = -dy / length * view_span / 100, dx / length * view_span / 100
                    lines_out.append(
                        f'    <path id="mark-parallel-{index}-{pair_index}" '
                        f'd="M {_fmt(middle_x-nx)} {_fmt(middle_y-ny)} '
                        f'L {_fmt(middle_x)} {_fmt(middle_y)} '
                        f'L {_fmt(middle_x+nx)} {_fmt(middle_y+ny)}" '
                        'fill="none" stroke="blue" stroke-width="0.02"/>'
                    )

            if op == "mark_equal_angle":
                for pair_index, obj_id in enumerate(objs[:2]):
                    angle_points = _angle_points(str(obj_id), point_map, angle_map)
                    if angle_points is None:
                        continue
                    first, vertex, third = angle_points
                    radius = view_span / 20
                    start = (
                        vertex.x + (first.x - vertex.x) / max(first.distance_to(vertex), 1e-9) * radius
                    , vertex.y + (first.y - vertex.y) / max(first.distance_to(vertex), 1e-9) * radius
                    )
                    end = (
                        vertex.x + (third.x - vertex.x) / max(third.distance_to(vertex), 1e-9) * radius
                    , vertex.y + (third.y - vertex.y) / max(third.distance_to(vertex), 1e-9) * radius
                    )
                    lines_out.append(
                        f'    <path id="mark-equal_angle-{index}-{pair_index}" '
                        f'd="M {_fmt(start[0])} {_fmt(start[1])} '
                        f'Q {_fmt(vertex.x)} {_fmt(vertex.y)} '
                        f'{_fmt(end[0])} {_fmt(end[1])}" '
                        'fill="none" stroke="purple" stroke-width="0.02"/>'
                    )

            if op == "mark_right" and len(objs) >= 2:
                first_pair = _point_pair(str(objs[0]), point_map, segment_map)
                second_pair = _point_pair(str(objs[1]), point_map, segment_map)
                if first_pair is not None and second_pair is not None:
                    first_start, first_end = first_pair
                    second_start, second_end = second_pair
                    common = next(
                        (
                            point
                            for point in (first_start, first_end)
                            if point in (second_start, second_end)
                        ),
                        first_start,
                    )
                    size = view_span / 30
                    lines_out.append(
                        f'    <rect id="mark-right-{index}" '
                        f'x="{_fmt(common.x)}" y="{_fmt(common.y)}" '
                        f'width="{_fmt(size)}" height="{_fmt(size)}" '
                        'fill="none" stroke="purple" stroke-width="0.02"/>'
                    )
        lines_out.append("  </g>")

    lines_out.append("</svg>")
    return "\n".join(lines_out)


render = render_svg
