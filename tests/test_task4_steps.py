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


def test_construction_given_uses_source_without_being_a_problem_given() -> None:
    construction_fact = {
        **VALID_STEPS[0],
        "source": "construction",
        "why": "M is constructed as the midpoint of AB",
    }
    result = validate_steps(
        PROGRAM,
        [construction_fact, VALID_STEPS[1]],
        [],
    )
    assert result.valid


def test_proposed_step_adds_an_auxiliary_line_used_by_a_later_step() -> None:
    proposed = {
        **VALID_STEPS[0],
        "id": "s2",
        "kind": "proposed",
        "why": "Add the side line for the angle chase",
        "uses": ["s1"],
        "draw": [{"op": "add_line", "objs": ["A", "B"]}],
    }
    conclusion = {**VALID_STEPS[1], "id": "s3", "uses": ["s2"]}
    result = validate_steps(
        PROGRAM,
        [VALID_STEPS[0], proposed, conclusion],
        ["collinear(A, M, B)"],
    )
    assert result.valid


def test_proposed_step_without_an_added_line_or_later_use_is_invalid() -> None:
    proposed = {
        **VALID_STEPS[0],
        "kind": "proposed",
        "draw": [],
    }
    result = validate_steps(
        PROGRAM,
        [proposed],
        ["collinear(A, M, B)"],
    )
    assert not result.valid
    errors = " ".join(result.steps[0].errors)
    assert "must add an auxiliary" in errors
    assert "used by a later step" in errors


def test_source_field_is_reserved_for_construction_givens() -> None:
    invalid = {
        **VALID_STEPS[0],
        "source": "problem",
    }
    result = validate_steps(
        PROGRAM,
        [invalid],
        ["collinear(A, M, B)"],
    )
    assert not result.valid
    assert "source is only valid" in " ".join(result.steps[0].errors)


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
