"""Structured, actionable errors for geometry operations."""


class GeometryError(ValueError):
    """Base class for expected geometry and construction failures."""


class ParseError(GeometryError):
    """A construction source or construction reference could not be parsed."""

    def __init__(
        self,
        source: str,
        construction: str,
        reason: str,
        hint: str,
    ) -> None:
        self.source = source
        self.construction = construction
        self.reason = reason
        self.hint = hint
        super().__init__(
            f"Cannot parse construction {construction!r} from {source!r}: "
            f"{reason}. Hint: {hint}"
        )


class DegenerateGeometryError(GeometryError):
    """A predicate or construction received geometry it cannot define."""

    def __init__(
        self,
        predicate: str,
        arguments: tuple[object, ...],
        degeneracy: str,
        measured_value: float,
        tolerance: float,
    ) -> None:
        self.predicate = predicate
        self.arguments = arguments
        self.degeneracy = degeneracy
        self.measured_value = measured_value
        self.tolerance = tolerance
        super().__init__(
            f"{predicate} is undefined: {degeneracy} "
            f"(measured {measured_value:.6g}, tolerance {tolerance:.6g}; "
            f"arguments={arguments!r})"
        )


class PredicateArgumentError(GeometryError):
    """A predicate received arguments of the wrong count or type."""

    def __init__(
        self,
        predicate: str,
        expected: str,
        actual: tuple[object, ...],
    ) -> None:
        self.predicate = predicate
        self.expected = expected
        self.actual = actual
        super().__init__(
            f"{predicate} expects {expected}; received "
            f"{len(actual)} argument(s): {actual!r}"
        )


class ParameterSolveError(GeometryError):
    """A parameter constraint system could not produce exactly one solution."""
