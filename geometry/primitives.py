"""Immutable geometric values and their basic vector operations."""

from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Point:
    """A named point in the Euclidean plane."""

    name: str
    x: float
    y: float

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("point name must not be empty")
        if not math.isfinite(self.x) or not math.isfinite(self.y):
            raise ValueError(f"point {self.name} coordinates must be finite")

    def distance_to(self, other: Point) -> float:
        """Return the Euclidean distance to another point."""
        return math.hypot(other.x - self.x, other.y - self.y)

    def vector_to(self, other: Point) -> tuple[float, float]:
        """Return the directed vector from this point to another."""
        return other.x - self.x, other.y - self.y

    def cross(self, other: Point) -> float:
        """Return the 2D cross product of this point-vector and another."""
        return self.x * other.y - self.y * other.x

    def dot(self, other: Point) -> float:
        """Return the dot product of this point-vector and another."""
        return self.x * other.x + self.y * other.y

@dataclass(frozen=True)
class Segment:
    """A finite segment between two named points."""

    start: Point
    end: Point

    @property
    def length(self) -> float:
        """Return the segment length."""
        return self.start.distance_to(self.end)


@dataclass(frozen=True)
class Line:
    """An infinite line represented by two distinct points."""

    start: Point
    end: Point

    @property
    def direction(self) -> tuple[float, float]:
        """Return the vector from the start point to the end point."""
        return self.start.vector_to(self.end)

    def distance_to(self, point: Point) -> float:
        """Return the perpendicular distance from a point to this line."""
        direction = self.direction
        offset = self.start.vector_to(point)
        length = math.hypot(*direction)
        if length <= 0.0:
            raise ValueError(f"line through {self.start.name}, {self.end.name} is undefined")
        cross = direction[0] * offset[1] - direction[1] * offset[0]
        return abs(cross) / length


@dataclass(frozen=True)
class Circle:
    """A circle defined by its center and positive radius."""

    center: Point
    radius: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.radius) or self.radius <= 0:
            raise ValueError(f"circle radius must be positive and finite, got {self.radius}")


@dataclass(frozen=True)
class Angle:
    """An angle whose vertex is the middle point."""

    first: Point
    vertex: Point
    third: Point

    def measure(self) -> float:
        """Return the smaller angle in radians, in the range [0, pi]."""
        first_ray = self.vertex.vector_to(self.first)
        third_ray = self.vertex.vector_to(self.third)
        cross = first_ray[0] * third_ray[1] - first_ray[1] * third_ray[0]
        dot = first_ray[0] * third_ray[0] + first_ray[1] * third_ray[1]
        return math.atan2(abs(cross), dot)
