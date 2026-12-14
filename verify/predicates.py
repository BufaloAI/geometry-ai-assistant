"""Tolerance-aware numeric implementations of the v0 geometry predicates."""

import math

Point = tuple[float, float]


def collinear(a: Point, b: Point, c: Point, tolerance: float = 1e-6) -> bool:
    """Test whether the oriented area (B-A) x (C-A) is zero."""
    ab_x, ab_y = b[0] - a[0], b[1] - a[1]
    ac_x, ac_y = c[0] - a[0], c[1] - a[1]
    bc_length = math.hypot(c[0] - b[0], c[1] - b[1])
    ab_length, ac_length = math.hypot(ab_x, ab_y), math.hypot(ac_x, ac_y)
    if min(ab_length, ac_length, bc_length) <= tolerance:
        raise ValueError("collinearity is undefined for coincident points")
    return abs(ab_x * ac_y - ab_y * ac_x) <= tolerance * ab_length * ac_length


def concyclic(
    a: Point, b: Point, c: Point, d: Point, tolerance: float = 1e-6
) -> bool:
    """Find the circle through A, B, C; test D's radial distance against it."""
    ab_x, ab_y = b[0] - a[0], b[1] - a[1]
    ac_x, ac_y = c[0] - a[0], c[1] - a[1]
    ab_length, ac_length = math.hypot(ab_x, ab_y), math.hypot(ac_x, ac_y)
    cross = ab_x * ac_y - ab_y * ac_x
    if (
        ab_length <= tolerance
        or ac_length <= tolerance
        or math.hypot(c[0] - b[0], c[1] - b[1]) <= tolerance
        or math.hypot(d[0] - a[0], d[1] - a[1]) <= tolerance
        or math.hypot(d[0] - b[0], d[1] - b[1]) <= tolerance
        or math.hypot(d[0] - c[0], d[1] - c[1]) <= tolerance
        or abs(cross) <= tolerance * ab_length * ac_length
    ):
        raise ValueError("three distinct non-collinear points are required")

    ab_squared, ac_squared = ab_x**2 + ab_y**2, ac_x**2 + ac_y**2
    center_x = a[0] + (ab_squared * ac_y - ac_squared * ab_y) / (2 * cross)
    center_y = a[1] + (ab_x * ac_squared - ac_x * ab_squared) / (2 * cross)
    radius = math.hypot(center_x - a[0], center_y - a[1])
    d_radius = math.hypot(center_x - d[0], center_y - d[1])
    return abs(radius - d_radius) <= tolerance * max(1.0, radius, d_radius)


def parallel(
    a: Point, b: Point, c: Point, d: Point, tolerance: float = 1e-6
) -> bool:
    """Test whether the normalized cross product of AB and CD is zero."""
    ab_x, ab_y = b[0] - a[0], b[1] - a[1]
    cd_x, cd_y = d[0] - c[0], d[1] - c[1]
    ab_length, cd_length = math.hypot(ab_x, ab_y), math.hypot(cd_x, cd_y)
    if ab_length <= tolerance or cd_length <= tolerance:
        raise ValueError("parallelism is undefined for a zero-length line")
    return abs(ab_x * cd_y - ab_y * cd_x) <= tolerance * ab_length * cd_length


def perp(a: Point, b: Point, c: Point, d: Point, tolerance: float = 1e-6) -> bool:
    """Test whether the normalized dot product of AB and CD is zero."""
    ab_x, ab_y = b[0] - a[0], b[1] - a[1]
    cd_x, cd_y = d[0] - c[0], d[1] - c[1]
    ab_length, cd_length = math.hypot(ab_x, ab_y), math.hypot(cd_x, cd_y)
    if ab_length <= tolerance or cd_length <= tolerance:
        raise ValueError("perpendicularity is undefined for a zero-length line")
    return abs(ab_x * cd_x + ab_y * cd_y) <= tolerance * ab_length * cd_length


def eq_len(a: Point, b: Point, c: Point, d: Point, tolerance: float = 1e-6) -> bool:
    """Compare AB and CD lengths using a scale-aware absolute difference."""
    ab_length = math.hypot(b[0] - a[0], b[1] - a[1])
    cd_length = math.hypot(d[0] - c[0], d[1] - c[1])
    if ab_length <= tolerance or cd_length <= tolerance:
        raise ValueError("equal-length comparison requires nonzero segments")
    return abs(ab_length - cd_length) <= tolerance * max(1.0, ab_length, cd_length)


def eq_angle(
    a: Point,
    b: Point,
    c: Point,
    d: Point,
    e: Point,
    f: Point,
    tolerance: float = 1e-6,
) -> bool:
    """Compare the cosines of the smaller angles ABC and DEF."""
    ba_x, ba_y = a[0] - b[0], a[1] - b[1]
    bc_x, bc_y = c[0] - b[0], c[1] - b[1]
    ed_x, ed_y = d[0] - e[0], d[1] - e[1]
    ef_x, ef_y = f[0] - e[0], f[1] - e[1]
    ba_length, bc_length = math.hypot(ba_x, ba_y), math.hypot(bc_x, bc_y)
    ed_length, ef_length = math.hypot(ed_x, ed_y), math.hypot(ef_x, ef_y)
    if min(ba_length, bc_length, ed_length, ef_length) <= tolerance:
        raise ValueError("angle comparison requires nonzero rays")
    if math.hypot(a[0] - c[0], a[1] - c[1]) <= tolerance or math.hypot(
        d[0] - f[0], d[1] - f[1]
    ) <= tolerance:
        raise ValueError("angle comparison requires distinct ray endpoints")
    first_cosine = (ba_x * bc_x + ba_y * bc_y) / (ba_length * bc_length)
    second_cosine = (ed_x * ef_x + ed_y * ef_y) / (ed_length * ef_length)
    return abs(first_cosine - second_cosine) <= tolerance


def tangent(
    center: Point,
    radius: float,
    a: Point,
    b: Point,
    tolerance: float = 1e-6,
) -> bool:
    """Test whether the center-to-line distance equals the circle radius."""
    line_x, line_y = b[0] - a[0], b[1] - a[1]
    line_length = math.hypot(line_x, line_y)
    if line_length <= tolerance or radius <= tolerance:
        raise ValueError("tangency requires a line and a positive-radius circle")
    distance = abs(line_x * (a[1] - center[1]) - line_y * (a[0] - center[0])) / line_length
    return abs(distance - radius) <= tolerance * max(1.0, distance, radius)