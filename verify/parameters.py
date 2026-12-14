"""Solve one-dimensional geometric parameter constraints by bisection."""

import ast
from dataclasses import dataclass
import logging
import math
import operator
import re
from collections.abc import Callable

from dsl.evaluate import evaluate_program
from errors import DegenerateGeometryError, ParameterSolveError, ParseError
from verify.claims import Claim, _evaluate_claim, parse_claim
from verify.predicates import DEFAULT_TOLERANCE

logger = logging.getLogger(__name__)
_PARAMETER_LINE = re.compile(
    r"^\s*param\s+([A-Za-z_]\w*)\s+in\s+\[(.*),(.*)\]\s*$"
)
_SCAN_INTERVALS = 256
_BISECTION_ITERATIONS = 80


@dataclass(frozen=True)
class ParameterProblem:
    """Construction program, bounded parameter, and equality givens."""

    program: str
    name: str
    lower: float
    upper: float
    givens: tuple[Claim, ...]


def _literal_bound(text: str, source: str) -> float:
    try:
        value = ast.literal_eval(text.strip())
    except (SyntaxError, ValueError) as error:
        raise ParseError(
            source,
            text.strip(),
            f"parameter bound {text.strip()!r} is not a numeric literal",
            "use a finite integer or decimal bound",
        ) from error
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ParseError(
            source,
            text.strip(),
            f"parameter bound {text.strip()!r} is not numeric",
            "use a finite integer or decimal bound",
        )
    result = float(value)
    if not math.isfinite(result):
        raise ParseError(
            source,
            text.strip(),
            f"parameter bound {result!r} is not finite",
            "use finite bounds",
        )
    return result


def parse_parameter_problem(source: str) -> ParameterProblem:
    """Parse ``param t in [lo, hi]`` and a following ``given:`` block."""
    parameter_name: str | None = None
    lower: float | None = None
    upper: float | None = None
    program_lines: list[str] = []
    given_lines: list[str] = []
    reading_givens = False

    for line_number, line in enumerate(source.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            if not reading_givens:
                program_lines.append(line)
            continue
        if stripped == "given:":
            if reading_givens:
                raise ParseError(
                    source,
                    stripped,
                    "program contains more than one given: block",
                    "use one given: block after the parameter and constructions",
                )
            reading_givens = True
            continue

        match = _PARAMETER_LINE.fullmatch(line)
        if match:
            if reading_givens:
                raise ParseError(
                    source,
                    stripped,
                    f"parameter declaration on line {line_number} appears after given:",
                    "declare the parameter before the given: block",
                )
            if parameter_name is not None:
                raise ParseError(
                    source,
                    stripped,
                    "program may declare only one parameter",
                    "keep exactly one param declaration",
                )
            parameter_name = match.group(1)
            lower = _literal_bound(match.group(2), source)
            upper = _literal_bound(match.group(3), source)
            if lower >= upper:
                raise ParseError(
                    source,
                    stripped,
                    f"parameter interval must be increasing, got [{lower}, {upper}]",
                    "choose finite bounds with lo < hi",
                )
            continue

        if reading_givens:
            given_lines.append(stripped)
        else:
            program_lines.append(line)

    if parameter_name is None or lower is None or upper is None:
        raise ParseError(
            source,
            source.strip(),
            "program is missing a param declaration",
            "add a line such as param t in [-2, 2]",
        )
    if not reading_givens:
        raise ParseError(
            source,
            source.strip(),
            "program is missing a given: constraint list",
            "add given: followed by one or more predicate calls",
        )
    if not given_lines:
        raise ParseError(
            source,
            "given:",
            "constraint list is empty",
            "add at least one predicate call under given:",
        )
    claims = tuple(parse_claim(line) for line in given_lines)
    return ParameterProblem(
        "\n".join(program_lines).strip(),
        parameter_name,
        lower,
        upper,
        claims,
    )


def _numeric_expression(node: ast.expr, name: str, value: float) -> float:
    if isinstance(node, ast.Constant) and not isinstance(node.value, bool):
        if isinstance(node.value, (int, float)):
            result = float(node.value)
        else:
            raise ValueError(f"unsupported constant {node.value!r}")
    elif isinstance(node, ast.Name) and node.id == name:
        result = value
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        operand = _numeric_expression(node.operand, name, value)
        result = -operand if isinstance(node.op, ast.USub) else operand
    elif isinstance(node, ast.BinOp):
        operations: dict[type[ast.operator], Callable[[float, float], float]] = {
            ast.Add: operator.add,
            ast.Sub: operator.sub,
            ast.Mult: operator.mul,
            ast.Div: operator.truediv,
        }
        operation = operations.get(type(node.op))
        if operation is None:
            raise ValueError(f"unsupported arithmetic operator {type(node.op).__name__}")
        left = _numeric_expression(node.left, name, value)
        right = _numeric_expression(node.right, name, value)
        result = operation(left, right)
    else:
        raise ValueError(f"unsupported numeric expression {ast.dump(node)}")
    if not math.isfinite(result):
        raise ValueError("numeric expression evaluated to a non-finite value")
    return result


def _substitute_parameter(program: str, name: str, value: float) -> str:
    try:
        module = ast.parse(program, mode="exec")
    except SyntaxError as error:
        raise ParseError(
            program,
            program.strip(),
            f"construction syntax error: {error.msg}",
            "check the construction assignments",
        ) from error

    for statement in module.body:
        if not isinstance(statement, ast.Assign) or not isinstance(
            statement.value, ast.Call
        ):
            continue
        call = statement.value
        if isinstance(call.func, ast.Name) and call.func.id == "point":
            try:
                call.args = [
                    ast.Constant(value=_numeric_expression(argument, name, value))
                    for argument in call.args
                ]
            except (ValueError, ZeroDivisionError, OverflowError) as error:
                raise ParseError(
                    program,
                    ast.get_source_segment(program, statement) or "",
                    f"cannot evaluate point coordinate at {name}={value:g}: {error}",
                    f"use only finite numeric arithmetic and the parameter {name}",
                ) from error

    remaining = [
        node for node in ast.walk(module) if isinstance(node, ast.Name) and node.id == name
    ]
    if remaining:
        raise ParseError(
            program,
            name,
            f"parameter {name!r} may only appear in point() coordinate expressions",
            "move the parameter into a point(x, y) coordinate",
        )
    return ast.unparse(module)


def _residual_at(
    problem: ParameterProblem,
    claim: Claim,
    parameter_value: float,
    seed: int,
    tolerance: float,
) -> float:
    concrete_program = _substitute_parameter(
        problem.program, problem.name, parameter_value
    )
    objects = evaluate_program(
        concrete_program, seed=seed, tolerance=tolerance
    )
    return _evaluate_claim(claim, objects, claim.predicate, tolerance).residual


def _bisect(
    residual: Callable[[float], float],
    left: float,
    right: float,
    left_value: float,
    tolerance: float,
) -> float:
    for _ in range(_BISECTION_ITERATIONS):
        middle = (left + right) / 2
        middle_value = residual(middle)
        if abs(middle_value) <= tolerance * 0.01:
            return middle
        if (left_value < 0) == (middle_value < 0):
            left, left_value = middle, middle_value
        else:
            right = middle
        if abs(right - left) <= tolerance * 0.01 * max(1.0, abs(middle)):
            return (left + right) / 2
    return (left + right) / 2


def _roots_for_claim(
    problem: ParameterProblem,
    claim: Claim,
    seed: int,
    tolerance: float,
    scan_intervals: int,
) -> list[float]:
    def residual(value: float) -> float:
        return _residual_at(problem, claim, value, seed, tolerance)

    sample_values = [
        problem.lower
        + (problem.upper - problem.lower) * index / scan_intervals
        for index in range(scan_intervals + 1)
    ]
    samples: list[tuple[float, float] | None] = []
    for value in sample_values:
        try:
            samples.append((value, residual(value)))
        except DegenerateGeometryError:
            samples.append(None)

    roots: list[float] = []
    for sample in samples:
        if sample is not None and abs(sample[1]) <= tolerance * 0.01:
            roots.append(sample[0])

    for first, second in zip(samples, samples[1:]):
        if first is None or second is None:
            continue
        left, left_value = first
        right, right_value = second
        if (left_value < 0) != (right_value < 0):
            try:
                roots.append(
                    _bisect(residual, left, right, left_value, tolerance)
                )
            except DegenerateGeometryError:
                continue

    roots.sort()
    unique: list[float] = []
    for root in roots:
        if not unique or abs(root - unique[-1]) > tolerance * 0.1 * max(1.0, abs(root)):
            unique.append(root)
    return unique


def find_parameter_roots(
    source: str,
    *,
    seed: int = 0,
    tolerance: float = DEFAULT_TOLERANCE,
    scan_intervals: int = _SCAN_INTERVALS,
) -> tuple[float, ...]:
    """Return all sampled/bracketed values satisfying the given constraints."""
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError(f"tolerance must be finite and positive, got {tolerance}")
    if isinstance(scan_intervals, bool) or not isinstance(scan_intervals, int) or scan_intervals < 2:
        raise ValueError(
            f"scan_intervals must be an integer of at least two, got {scan_intervals!r}"
        )
    problem = parse_parameter_problem(source)
    candidate_claim = min(
        problem.givens,
        key=lambda claim: len(
            _roots_for_claim(problem, claim, seed, tolerance, scan_intervals)
        ),
    )
    candidate_roots = _roots_for_claim(
        problem, candidate_claim, seed, tolerance, scan_intervals
    )
    roots: list[float] = []
    for candidate in candidate_roots:
        try:
            if all(
                abs(_residual_at(problem, claim, candidate, seed, tolerance))
                <= tolerance
                for claim in problem.givens
            ):
                roots.append(candidate)
        except DegenerateGeometryError:
            continue
    logger.info(
        "parameter=%s interval=[%g, %g] roots=%r",
        problem.name,
        problem.lower,
        problem.upper,
        roots,
    )
    return tuple(roots)


def solve_parameter(
    source: str,
    *,
    seed: int = 0,
    tolerance: float = DEFAULT_TOLERANCE,
    scan_intervals: int = _SCAN_INTERVALS,
) -> float:
    """Return the unique parameter root, raising for zero or multiple roots."""
    roots = find_parameter_roots(
        source,
        seed=seed,
        tolerance=tolerance,
        scan_intervals=scan_intervals,
    )
    if not roots:
        raise ParameterSolveError(
            "No parameter value in the declared interval satisfies all givens."
        )
    if len(roots) > 1:
        formatted = ", ".join(f"{root:.12g}" for root in roots)
        raise ParameterSolveError(
            f"Several parameter roots satisfy the givens: {formatted}. "
            "Narrow the interval or add constraints."
        )
    return roots[0]
