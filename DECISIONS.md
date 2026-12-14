# Decisions

- Use `1e-6` as the default numerical tolerance, matching the project contract
  and giving a practical floor for floating-point construction noise. Angular
  and parallel tests normalize by vector lengths; length and radius comparisons
  scale the tolerance by the larger magnitude.
- Reject zero-length lines/rays, coincident inputs where a predicate is
  undefined, collinear triples for circle construction, and zero-radius circles
  for tangency. These cases do not define the intended geometric object.
- Parse only one assignment using the allowlisted `point()` and `midpoint()`
  calls. Python's AST is used only as a syntax parser; input is never executed.
- Keep the step schema unchanged and use only the Python standard library in
  production code.