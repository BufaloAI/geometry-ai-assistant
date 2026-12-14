from verify.steps import StepValidationResult, validate_steps


PROGRAM = (
    "A = point(0, 0)\n"
    "B = point(2, 0)\n"
    "M = midpoint(A, B)\n"
    "C = point(1, 1)"
)
VALID_STEPS = [
    {
        "id": "s1",
        "kind": "given",
        "claim": "collinear(A, M, B)",
        "why": "Given",
        "uses": [],
        "draw": [],
    },
    {
        "id": "s2",
        "kind": "derived",
        "claim": "eq_len(A, M, M, B)",
        "why": "M is the midpoint of AB",
        "uses": ["s1"],
        "draw": [{"op": "mark_equal_len", "objs": ["AM", "MB"]}],
    },
]


def test_valid_given_and_derived_steps_return_structured_feedback() -> None:
    result = validate_steps(PROGRAM, VALID_STEPS, ["collinear(A, M, B)"])
    assert isinstance(result, StepValidationResult)
    assert result.valid
    assert [step.step_id for step in result.steps] == ["s1", "s2"]
    assert all(step.passed_instances == 20 for step in result.steps)
    assert all(step.failing_instances == 0 for step in result.steps)
    assert result.steps[1].worst_deviation is not None


def test_given_claim_must_match_problem_givens() -> None:
    result = validate_steps(PROGRAM, VALID_STEPS[:1], ["eq_len(A, B, M, B)"])
    assert not result.valid
    assert not result.steps[0].valid
    assert "does not match" in " ".join(result.steps[0].errors)


def test_claim_failure_reports_failed_instances_and_deviation() -> None:
    false_step = {
        **VALID_STEPS[1],
        "claim": "perp(A, M, A, B)",
        "uses": ["s1"],
    }
    result = validate_steps(
        PROGRAM,
        [VALID_STEPS[0], false_step],
        ["collinear(A, M, B)"],
    )
    feedback = result.steps[1]
    assert not feedback.valid
    assert feedback.failing_instances == 20
    assert feedback.worst_deviation is not None
    assert feedback.worst_deviation > 1e-6


def test_step_ids_must_be_unique_and_uses_must_be_earlier() -> None:
    steps = [
        {
            **VALID_STEPS[0],
            "id": "same",
            "uses": ["s2"],
        },
        {
            **VALID_STEPS[1],
            "id": "same",
            "uses": ["same"],
        },
    ]
    result = validate_steps(PROGRAM, steps, ["collinear(A, M, B)"])
    assert not result.valid
    assert "not an earlier step" in " ".join(result.steps[0].errors)
    assert "not unique" in " ".join(result.steps[1].errors)


def test_frozen_step_schema_and_draw_operations_are_enforced() -> None:
    malformed = {
        **VALID_STEPS[1],
        "unexpected": True,
        "draw": [{"op": "delete_step", "objs": ["A"]}],
    }
    result = validate_steps(PROGRAM, [malformed], [])
    assert not result.valid
    errors = " ".join(result.steps[0].errors)
    assert "unexpected step fields" in errors
    assert "unsupported operation" in errors


def test_missing_fields_and_bad_reference_return_feedback_not_exceptions() -> None:
    result = validate_steps(
        PROGRAM,
        [{"id": "s1", "kind": "derived", "claim": "collinear(A, M, B)", "uses": ["x"]}],
        [],
    )
    assert not result.valid
    errors = " ".join(result.steps[0].errors)
    assert "missing step fields" in errors
    assert "not an earlier step" in errors
