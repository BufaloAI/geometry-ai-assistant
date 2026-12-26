# Script workflows

## Generation and validation

- `generate_synthetic.py` creates v4 composed scenes, enforces canonical
  program-hash split separation and diversity thresholds, reports split/family
  metrics, and runs a hard-stop 500-goal sabotage gate.
- `prune_proofs.py` keeps only steps reachable from each generated goal,
  renumbers dependencies, revalidates proofs, and refreshes manifest hashes
  and proof-length statistics.
- `sabotage.py` measures false accepts from perturbations of verified claims.
- `evaluate_model.py` evaluates oracle proofs or an OpenAI-compatible model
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
