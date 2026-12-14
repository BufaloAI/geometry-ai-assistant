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
  construction operations, and never execute input. `free()` and the
  compatibility alias `free_point()` use a seeded standard-library random
  generator, sampling each coordinate uniformly from `[-1, 1]` by default.
  This fixed unit-square range is the reference figure scale; an explicit
  evaluator scale expands the range to `[-scale, scale]`.
- Construction evaluation supports `point`, `midpoint`, `free`, `foot`,
  `circumcenter`, `circumcircle`, line `intersection`, `reflection`,
  `angle_bisector_foot`, plus `circle_point` and `antipode` for reproducible
  random sampling and circle theorems. Constructions with undefined results
  report `DegenerateGeometryError`.
- Triangle centers and directed constructions (`rotate`, `ray_point`, and
  `divide`) use the same normalized-coordinate geometry checks. `divide(A,
  B, m, n)` is an internal division with positive parts and
  `AP:PB = m:n`; `ray_point(A, B, degrees, length)` rotates direction AB
  counterclockwise and places the result at the requested positive distance
  from A. Incenter, orthocenter, and centroid reject degenerate triangles.
- Parameter programs declare one `param t in [lo, hi]`, followed by ordinary
  construction assignments and a `given:` block with equality predicates.
  `t` is allowed only in numeric `point()` coordinates and restricted
  arithmetic (`+`, `-`, `*`, `/`). Each root-search evaluation reuses the
  supplied random seed so free points remain fixed while `t` varies. A
  256-interval scan brackets sign changes for bisection; the all-roots API
  returns every distinct root found, and the unique-root API reports none or
  multiple roots explicitly.
- Claims are parsed as allowlisted AST calls over named objects. Each random
  instance receives a distinct seed derived from the caller seed. Degenerate
  instances are skipped; a claim is verified only when it passes every usable
  instance and at least 15 instances were usable. Fewer usable samples produce
  an inconclusive result, never a verified one.
- Keep production code standard-library-only. NumPy is not needed for the
  current primitives, parser, or verifier operations; add it only if a
  measured numerical need emerges.
- Keep the proof-step schema and stable object identifiers unchanged.
- `parallel(A, B, C, D)` compares only the directions of lines AB and CD.
  Collinear distinct lines therefore count as parallel because no incidence
  or separation condition is part of the predicate.
