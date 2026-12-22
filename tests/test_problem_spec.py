from pathlib import Path

import pytest

from scripts.problem_spec import ProblemSpecError, load_problem_spec

PROBLEMS_DIR = Path(__file__).parents[1] / "problems"


def test_loads_all_problem_files_as_specs() -> None:
    for path in sorted(PROBLEMS_DIR.glob("*.json")):
        spec = load_problem_spec(path)
        assert spec.program
        assert spec.goal
        assert spec.objects


def test_loader_reports_missing_field_clearly() -> None:
    with pytest.raises(ProblemSpecError, match="missing required field.*goal"):
        load_problem_spec(
            {
                "objects": ["A"],
                "program": "A = free()",
                "givens": [],
            }
        )


def test_loader_reports_invalid_json_clearly(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{bad json", encoding="utf-8")
    with pytest.raises(ProblemSpecError, match=r"bad\.json:1:2: invalid JSON"):
        load_problem_spec(path)
