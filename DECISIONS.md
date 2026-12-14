# Decisions

- Use `1e-6` as the default tolerance. Before each predicate comparison,
  translate the participating points to the origin and scale their bounding
  box to a unit square (the larger of width and height is one). Circle radius
  is included in that scale for tangency. Thus the tolerance describes a
  dimensionless fraction of the tested figure, not an absolute coordinate
  distance, and uniform scaling or translation does not change a verdict.
- Compare angles in radians with `atan2(abs(cross), dot)`, then compare the
  angle difference directly to the angular tolerance. Comparing cosines loses
  precision near zero and pi.
- Use immutable, named geometry values (`Point`, `Segment`, `Line`, `Circle`,
  and `Angle`) for construction outputs and object-based predicate inputs.
  Existing tuple-based predicate calls remain supported except for tangency,
  whose API now explicitly takes a `Circle` and a `Line`.
- Reject zero-length lines, segments, and rays; coincident points in a
  concyclicity test; collinear triples where a circle is required; and circles
  too small to distinguish at the selected relative tolerance. Structured
  errors preserve `ValueError` compatibility and include measured values.
- Parse multi-line programs with Python's AST, dispatch only allowlisted
  construction operations, and never execute input. `free_point()` placement
  uses a seeded standard-library random generator; the evaluator supports
  `point`, `midpoint`, `free_point`, `foot`, and `circumcircle`.
- Keep production code standard-library-only. NumPy is not needed for the
  current primitives, parser, or verifier operations; add it only if a
  measured numerical need emerges.
- Keep the proof-step schema and stable object identifiers unchanged.
