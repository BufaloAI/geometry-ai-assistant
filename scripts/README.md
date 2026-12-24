# Script workflows

## Generation and validation

- `generate_synthetic.py` creates randomized v3 families, separate in-family
  and held-out-family tests, a split manifest, and runs the 500-goal sabotage gate.
- `sabotage.py` measures false accepts from perturbations of verified claims.
- `evaluate_model.py` evaluates baseline proofs or an OpenAI-compatible model
  on both generated test splits and reports proof-quality metrics.
- `problem_spec.py` loads the JSON problem-spec format with clear validation
  errors.
- `score_parser.py` verifies whether predicted programs build figures and
  whether gold givens and goals hold on them.

## Training and solving

- `export_sft.py` writes JSONL records containing prompts and frozen proof steps.
- `score_rollouts.py` applies the reward to rollout JSONL.
- `solve_loop.py` calls an OpenAI-compatible chat-completions server, verifies
  model steps, retries with structured failure feedback, and logs attempts.
