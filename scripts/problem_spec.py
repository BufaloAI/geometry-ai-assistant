"""Load and validate geometry problem specs."""

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Mapping

from dsl.parser import parse_program
from verify.claims import parse_claim


class ProblemSpecError(ValueError):
    """Raised when a JSON problem spec is missing or has invalid fields."""


@dataclass(frozen=True)
class ProblemSpec:
    """The prediction-relevant content of a geometry problem."""

    objects: tuple[str, ...]
    program: str
    givens: tuple[str, ...]
    goal: str

    @classmethod
    def from_dict(
        cls,
        value: object,
        *,
        source: str = "<spec>",
    ) -> "ProblemSpec":
        if not isinstance(value, dict):
            raise ProblemSpecError(f"{source}: spec must be a JSON object")

        missing = [
            name
            for name in ("program", "givens", "goal")
            if name not in value
        ]
        if missing:
            raise ProblemSpecError(
                f"{source}: missing required field(s): {', '.join(missing)}"
            )

        program = value["program"]
        givens = value["givens"]
        goal = value["goal"]
        if not isinstance(program, str) or not program.strip():
            raise ProblemSpecError(f"{source}: program must be a non-empty string")
        if not isinstance(givens, list) or not all(
            isinstance(given, str) and given.strip() for given in givens
        ):
            raise ProblemSpecError(
                f"{source}: givens must be a list of non-empty claim strings"
            )
        if not isinstance(goal, str) or not goal.strip():
            raise ProblemSpecError(f"{source}: goal must be a non-empty claim string")

        raw_objects = value.get("objects")
        if raw_objects is None:
            try:
                constructions = parse_program(program)
            except Exception as error:
                raise ProblemSpecError(
                    f"{source}: cannot derive objects from program: {error}"
                ) from error
            objects = tuple(construction.name for construction in constructions)
        elif isinstance(raw_objects, list):
            if not all(
                isinstance(name, str) and name for name in raw_objects
            ):
                raise ProblemSpecError(
                    f"{source}: objects must be a list of non-empty names"
                )
            objects = tuple(raw_objects)
        elif isinstance(raw_objects, dict):
            if not all(
                isinstance(name, str) and name for name in raw_objects
            ):
                raise ProblemSpecError(
                    f"{source}: objects keys must be non-empty names"
                )
            objects = tuple(raw_objects)
        else:
            raise ProblemSpecError(
                f"{source}: objects must be a list of names or an object"
            )

        if len(objects) != len(set(objects)):
            raise ProblemSpecError(f"{source}: object names must be unique")

        for claim_source in (*givens, goal):
            try:
                parsed = parse_claim(claim_source)
            except Exception as error:
                raise ProblemSpecError(
                    f"{source}: invalid claim {claim_source!r}: {error}"
                ) from error
            unknown = [
                name for name in parsed.object_names if name not in objects
            ]
            if unknown:
                raise ProblemSpecError(
                    f"{source}: claim {claim_source!r} references unknown "
                    f"object(s): {', '.join(sorted(set(unknown)))}"
                )

        return cls(objects, program, tuple(givens), goal)

    @classmethod
    def from_path(cls, path: str | Path) -> "ProblemSpec":
        spec_path = Path(path)
        try:
            value = json.loads(spec_path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise ProblemSpecError(f"{spec_path}: file not found") from error
        except json.JSONDecodeError as error:
            raise ProblemSpecError(
                f"{spec_path}:{error.lineno}:{error.colno}: invalid JSON: "
                f"{error.msg}"
            ) from error
        except OSError as error:
            raise ProblemSpecError(f"{spec_path}: cannot read file: {error}") from error
        return cls.from_dict(value, source=str(spec_path))

    @classmethod
    def from_file(cls, path: str | Path) -> "ProblemSpec":
        """Alias for loading a spec from a JSON file."""
        return cls.from_path(path)

    def to_dict(self) -> dict[str, object]:
        """Convert the spec to its JSON-ready representation."""
        return {
            "objects": list(self.objects),
            "program": self.program,
            "givens": list(self.givens),
            "goal": self.goal,
        }


def load_problem_spec(source: str | Path | Mapping[str, object]) -> ProblemSpec:
    """Load a problem spec from a path or JSON-object mapping."""
    if isinstance(source, ProblemSpec):
        return source
    if isinstance(source, (str, Path)):
        return ProblemSpec.from_path(source)
    return ProblemSpec.from_dict(source)


load_spec = load_problem_spec
