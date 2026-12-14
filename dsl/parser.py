"""Parser for the small, non-executable geometry construction language."""

import ast
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Construction:
    """One named construction and its literal or point-name arguments."""

    name: str
    operation: str
    arguments: tuple[str | float, ...]


def parse_construction(source: str) -> Construction:
    """Parse ``A = point(x, y)`` or ``M = midpoint(B, C)`` safely."""
    try:
        module = ast.parse(source, mode="exec")
    except SyntaxError as error:
        raise ValueError("invalid construction syntax") from error

    if len(module.body) != 1 or not isinstance(module.body[0], ast.Assign):
        raise ValueError("expected one named construction assignment")

    statement = module.body[0]
    if len(statement.targets) != 1 or not isinstance(statement.targets[0], ast.Name):
        raise ValueError("construction target must be one point name")
    if not isinstance(statement.value, ast.Call) or not isinstance(statement.value.func, ast.Name):
        raise ValueError("construction must call point() or midpoint()")
    if statement.value.keywords:
        raise ValueError("keyword arguments are not supported")

    name = statement.targets[0].id
    operation = statement.value.func.id
    arguments: list[str | float] = []

    if operation == "point":
        if len(statement.value.args) != 2:
            raise ValueError("point() takes two numeric coordinates")
        for argument in statement.value.args:
            sign = 1.0
            literal = argument
            if isinstance(argument, ast.UnaryOp) and isinstance(
                argument.op, (ast.UAdd, ast.USub)
            ):
                literal = argument.operand
                if isinstance(argument.op, ast.USub):
                    sign = -1.0
            if not isinstance(literal, ast.Constant) or isinstance(literal.value, bool):
                raise ValueError("point() coordinates must be numeric literals")
            if not isinstance(literal.value, (int, float)):
                raise ValueError("point() coordinates must be numeric literals")
            coordinate = sign * float(literal.value)
            if not math.isfinite(coordinate):
                raise ValueError("point() coordinates must be finite")
            arguments.append(coordinate)
    elif operation == "midpoint":
        if len(statement.value.args) != 2 or not all(
            isinstance(argument, ast.Name) for argument in statement.value.args
        ):
            raise ValueError("midpoint() takes two point names")
        first, second = (argument.id for argument in statement.value.args)
        if first == second:
            raise ValueError("midpoint() requires two distinct point names")
        arguments.extend((first, second))
    else:
        raise ValueError(f"unsupported construction: {operation}")

    return Construction(name, operation, tuple(arguments))