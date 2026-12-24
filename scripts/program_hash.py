"""Canonical program identities for split leakage prevention."""

import hashlib

from dsl.parser import parse_program


def canonical_program(program: str) -> str:
    """Normalize whitespace and point names according to definition order."""
    constructions = parse_program(program)
    names = {
        construction.name: f"P{index}"
        for index, construction in enumerate(constructions)
    }
    lines: list[str] = []
    for construction in constructions:
        arguments = []
        for argument in construction.arguments:
            if isinstance(argument, str):
                try:
                    arguments.append(names[argument])
                except KeyError as error:
                    raise ValueError(
                        f"program references undefined object {argument!r}"
                    ) from error
            else:
                arguments.append(format(argument, ".15g"))
        rendered = ",".join(arguments)
        lines.append(
            f"{names[construction.name]}={construction.operation}({rendered})"
        )
    return "\n".join(lines)


def canonical_program_hash(program: str) -> str:
    """Return a SHA-256 digest of the name-independent canonical program."""
    return hashlib.sha256(canonical_program(program).encode("utf-8")).hexdigest()
