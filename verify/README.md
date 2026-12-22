# Verification modules

`claims.py` parses and verifies named geometry claims.
`steps.py` validates frozen proof-step schema, ordering, draw operations,
given membership, and claims across seeded random instances.
`reward.py` combines goal verification, step validity, draw validity, and
unsupported-derived-claim penalties into a scalar reward.
`solve.py` implements the retrying solve loop, replayed counterexamples,
the OpenAI-compatible HTTP client, JSONL attempt logging, and clear
`solved`/`unsolved` results.
