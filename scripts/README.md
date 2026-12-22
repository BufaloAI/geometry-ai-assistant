# Script workflows

## Generation and validation

- `generate_synthetic.py` creates deterministic synthetic problems and a split
  manifest, then can run the sabotage gate.
- `sabotage.py` measures false accepts from perturbations of verified claims.
- `problem_spec.py` loads the JSON problem-spec format with clear validation
  errors.
- `score_parser.py` verifies whether predicted programs build figures and
  whether gold givens and goals hold on them.

## Training and solving

- `export_sft.py` writes JSONL records containing prompts and frozen proof steps.
- `score_rollouts.py` applies the reward to rollout JSONL.
- `solve_loop.py` calls an OpenAI-compatible chat-completions server, verifies
  model steps, retries with structured failure feedback, and logs attempts.
