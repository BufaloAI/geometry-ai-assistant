"""AST-only parser for the geometry construction language."""

import ast
import logging
import math
from dataclasses import dataclass
from typing import Callable

from errors import ParseError

logger = logging.getLogger(__name__)
ConstructionValue = str | float


@dataclass(frozen=True)
class Construction:
    """One named construction and its literal or point-name arguments."""

    name: str
    operation: str
    arguments: tuple[ConstructionValue, ...]


class ConstructionParser:
    """Parse allowed construction assignments without executing user input."""

    def __init__(self) -> None:
        self._operations: dict[
            str, Callable[[ast.Call, str, str], tuple[ConstructionValue, ...]]
        ] = {
            "point": self._parse_point,
            "midpoint": self._parse_midpoint,
            "free_point": self._parse_free_point,
            "free": self._parse_free_point,
            "foot": self._parse_foot,
            "circumcircle": self._parse_circumcircle,
            "circumcenter": self._parse_circumcenter,
            "intersection": self._parse_intersection,
            "line_intersection": self._parse_intersection,
            "reflection": self._parse_reflection,
            "reflect": self._parse_reflection,
            "angle_bisector_foot": self._parse_angle_bisector_foot,
            "circle_point": self._parse_circle_point,
            "antipode": self._parse_antipode,
        }

    def _error(
        self,
        source: str,
        construction: str,
        reason: str,
        hint: str,
    ) -> ParseError:
        return ParseError(source, construction, reason, hint)

    def _parse_point(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        if call.keywords:
            raise self._error(
                source,
                construction,
                "point() does not accept keyword arguments",
                "provide two positional coordinates, for example point(1, -2.5)",
            )
        if len(call.args) != 2:
            raise self._error(
                source,
                construction,
                f"point() takes exactly two numeric coordinates, got {len(call.args)}",
                "provide two finite numeric literals, for example point(1, -2.5)",
            )
        values: list[float] = []
        for argument in call.args:
            sign = 1.0
            literal = argument
            if isinstance(argument, ast.UnaryOp) and isinstance(
                argument.op, (ast.UAdd, ast.USub)
            ):
                literal = argument.operand
                if isinstance(argument.op, ast.USub):
                    sign = -1.0
            if not isinstance(literal, ast.Constant) or isinstance(literal.value, bool):
                raise self._error(
                    source,
                    construction,
                    "point() coordinates must be numeric literals",
                    "replace each coordinate with an integer or decimal literal",
                )
            if not isinstance(literal.value, (int, float)):
                raise self._error(
                    source,
                    construction,
                    "point() coordinates must be numeric literals",
                    "replace each coordinate with an integer or decimal literal",
                )
            coordinate = sign * float(literal.value)
            if not math.isfinite(coordinate):
                raise self._error(
                    source,
                    construction,
                    f"point() coordinate {coordinate!r} is not finite",
                    "use finite numeric coordinates",
                )
            values.append(coordinate)
        return tuple(values)

    def _point_names(
        self,
        call: ast.Call,
        source: str,
        construction: str,
        operation: str,
    ) -> tuple[str, ...]:
        if call.keywords:
            raise self._error(
                source,
                construction,
                f"{operation}() does not accept keyword arguments",
                "pass point names as positional arguments",
            )
        if not all(isinstance(argument, ast.Name) for argument in call.args):
            raise self._error(
                source,
                construction,
                f"{operation}() arguments must be point names",
                "use names such as A, B, and C as positional arguments",
            )
        return tuple(argument.id for argument in call.args if isinstance(argument, ast.Name))

    def _parse_midpoint(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        names = self._point_names(call, source, construction, "midpoint")
        if len(names) != 2:
            raise self._error(
                source,
                construction,
                f"midpoint() takes exactly two point names, got {len(names)}",
                "provide two distinct point names, for example midpoint(B, C)",
            )
        if names[0] == names[1]:
            raise self._error(
                source,
                construction,
                f"midpoint() received the same point name twice: {names[0]}",
                "provide two distinct point names",
            )
        return names

    def _parse_free_point(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        if call.args or call.keywords:
            operation = (
                call.func.id if isinstance(call.func, ast.Name) else "free_point"
            )
            raise self._error(
                source,
                construction,
                f"{operation}() takes no arguments, "
                f"got {len(call.args) + len(call.keywords)}",
                f"write {operation}() with empty parentheses",
            )
        return ()

    def _parse_named_points(
        self,
        call: ast.Call,
        source: str,
        construction: str,
        operation: str,
        count: int,
        usage: str,
    ) -> tuple[str, ...]:
        names = self._point_names(call, source, construction, operation)
        if len(names) != count:
            raise self._error(
                source,
                construction,
                f"{operation}() takes exactly {count} point names, got {len(names)}",
                usage,
            )
        return names

    def _parse_foot(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        return self._parse_named_points(
            call, source, construction, "foot", 3, "use foot(P, A, B)"
        )

    def _parse_circumcircle(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        names = self._parse_named_points(
            call,
            source,
            construction,
            "circumcircle",
            3,
            "provide three distinct non-collinear point names",
        )
        if len(set(names)) != 3:
            raise self._error(
                source,
                construction,
                f"circumcircle() received duplicate point names: {names!r}",
                "provide three distinct point names",
            )
        return names

    def _parse_circumcenter(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        names = self._parse_named_points(
            call,
            source,
            construction,
            "circumcenter",
            3,
            "provide three distinct non-collinear point names",
        )
        if len(set(names)) != 3:
            raise self._error(
                source,
                construction,
                f"circumcenter() received duplicate point names: {names!r}",
                "provide three distinct point names",
            )
        return names

    def _parse_intersection(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        return self._parse_named_points(
            call,
            source,
            construction,
            "intersection",
            4,
            "use intersection(A, B, C, D) for lines AB and CD",
        )

    def _parse_reflection(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        return self._parse_named_points(
            call,
            source,
            construction,
            "reflection",
            3,
            "use reflection(P, A, B) to reflect P across line AB",
        )

    def _parse_angle_bisector_foot(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        return self._parse_named_points(
            call,
            source,
            construction,
            "angle_bisector_foot",
            3,
            "use angle_bisector_foot(A, B, C) for the angle at B",
        )

    def _parse_circle_point(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        return self._parse_named_points(
            call,
            source,
            construction,
            "circle_point",
            1,
            "provide the name of a previously constructed circle",
        )

    def _parse_antipode(
        self, call: ast.Call, source: str, construction: str
    ) -> tuple[ConstructionValue, ...]:
        return self._parse_named_points(
            call,
            source,
            construction,
            "antipode",
            2,
            "use antipode(P, circle_name) for a point on the circle",
        )

    def _parse_assignment(
        self, statement: ast.stmt, source: str, text: str
    ) -> Construction:
        if not isinstance(statement, ast.Assign):
            raise self._error(
                source,
                text,
                "each program line must be a named assignment",
                "write one assignment such as M = midpoint(B, C)",
            )
        if len(statement.targets) != 1 or not isinstance(statement.targets[0], ast.Name):
            raise self._error(
                source,
                text,
                "construction target must be one object name",
                "assign the result to one name, such as A or gamma",
            )
        if not isinstance(statement.value, ast.Call) or not isinstance(
            statement.value.func, ast.Name
        ):
            raise self._error(
                source,
                text,
                "construction must call one supported operation",
                "use a supported point, line, circle, or angle construction",
            )
        if statement.value.keywords and statement.value.func.id != "point":
            raise self._error(
                source,
                text,
                f"{statement.value.func.id}() does not accept keyword arguments",
                "pass construction arguments positionally",
            )
        operation = statement.value.func.id
        parser = self._operations.get(operation)
        if parser is None:
            raise self._error(
                source,
                text,
                f"unsupported construction operation {operation!r}",
                "use a supported point, line, circle, or angle construction",
            )
        arguments = parser(statement.value, source, text)
        result = Construction(statement.targets[0].id, operation, arguments)
        logger.debug("parsed construction %r", result)
        return result

    def parse_program(self, source: str) -> tuple[Construction, ...]:
        """Parse a multi-line program into ordered construction records."""
        try:
            module = ast.parse(source, mode="exec")
        except SyntaxError as error:
            line = source.splitlines()[error.lineno - 1] if error.lineno else source
            raise self._error(
                source,
                line.strip(),
                f"syntax error at line {error.lineno}: {error.msg}",
                "check the assignment and parentheses on the reported line",
            ) from error
        if not module.body:
            raise self._error(
                source, "", "program contains no constructions", "add a construction assignment"
            )

        constructions: list[Construction] = []
        defined_names: set[str] = set()
        for statement in module.body:
            text = ast.get_source_segment(source, statement) or ""
            construction = self._parse_assignment(statement, source, text.strip())
            if construction.name in defined_names:
                raise self._error(
                    source,
                    text.strip(),
                    f"object name {construction.name!r} is defined more than once",
                    "assign each construction a unique object name",
                )
            defined_names.add(construction.name)
            constructions.append(construction)
        return tuple(constructions)

    def parse_construction(self, source: str) -> Construction:
        """Parse exactly one assignment, preserving the original API."""
        constructions = self.parse_program(source)
        if len(constructions) != 1:
            raise self._error(
                source,
                source.strip(),
                f"expected one construction, got {len(constructions)}",
                "use parse_program() to parse multiple construction lines",
            )
        return constructions[0]


def parse_program(source: str) -> tuple[Construction, ...]:
    """Parse a multi-line construction program safely."""
    return ConstructionParser().parse_program(source)


def parse_construction(source: str) -> Construction:
    """Parse one construction assignment safely."""
    return ConstructionParser().parse_construction(source)
