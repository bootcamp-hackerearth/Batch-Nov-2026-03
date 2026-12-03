from datetime import date
import pytest

from coding.reference.load_code_sets import Code, CodeSet, InvalidCodeDateError


@pytest.fixture
def fy2026_set() -> CodeSet:
    return CodeSet(
        code_set_id="ICD10CM-FY2026",
        system="ICD10CM",
        version="FY2026",
        effective_from=date(2025, 10, 1),
        effective_to=date(2026, 9, 30),
    )


def test_t01_code_set_by_dos(fy2026_set: CodeSet) -> None:
    code: Code = fy2026_set.add_code(
        "E11.9", "Type 2 diabetes mellitus without complications", True
    )

    assert fy2026_set.is_valid_on(date(2026, 1, 15)) is True
    assert code.is_valid_on(date(2026, 1, 15)) is True

    assert fy2026_set.is_valid_on(date(2024, 1, 15)) is False
    assert code.is_valid_on(date(2024, 1, 15)) is False
    with pytest.raises(InvalidCodeDateError):
        code.validate_on(date(2024, 1, 15))


@pytest.mark.parametrize(
    ("dos", "expected"),
    [
        (date(2025, 10, 1), True),
        (date(2026, 9, 30), True),
        (date(2026, 1, 15), True),
        (date(2025, 9, 30), False),
        (date(2026, 10, 1), False),
    ],
)
def test_f01_effective_date_boundaries(
    fy2026_set: CodeSet, dos: date, expected: bool
) -> None:
    code: Code = fy2026_set.add_code(
        "02HV33Z",
        "Insertion of Intraluminal Device into Superior Vena Cava, Percutaneous Approach",
        True,
    )
    assert code.is_valid_on(dos) is expected
    if expected:
        code.validate_on(dos)
    else:
        with pytest.raises(InvalidCodeDateError):
            code.validate_on(dos)


def test_f01_select_code_set_for_dos_and_ts01() -> None:
    sets = [
        CodeSet(
            "ICD10CM-FY2024", "ICD10CM", "FY2024", date(2023, 10, 1), date(2024, 9, 30)
        ),
        CodeSet(
            "ICD10CM-FY2025", "ICD10CM", "FY2025", date(2024, 10, 1), date(2025, 9, 30)
        ),
        CodeSet(
            "ICD10CM-FY2026", "ICD10CM", "FY2026", date(2025, 10, 1), date(2026, 9, 30)
        ),
    ]

    selected_2026 = next((s for s in sets if s.is_valid_on(date(2026, 5, 10))), None)
    assert selected_2026 is not None
    assert selected_2026.version == "FY2026"

    selected_2024 = next((s for s in sets if s.is_valid_on(date(2024, 1, 15))), None)
    assert selected_2024 is not None
    assert selected_2024.version == "FY2024"


def test_f01_batch_ten_codes_and_metadata(tmp_path) -> None:
    sample_file = tmp_path / "icd10_sample.csv"
    rows = [
        f"A{i:02d}.0,Desc {i},{'true' if i % 2 == 0 else 'false'},2025-10-01,2026-09-30"
        for i in range(10)
    ]
    sample_file.write_text(
        "code,description,billable,effective_from,effective_to\n" + "\n".join(rows),
        encoding="utf-8",
    )

    lines = sample_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) - 1 == 10

    code_set = CodeSet(
        "ICD10CM-FY2026",
        "ICD10CM",
        "FY2026",
        date(2025, 10, 1),
        date(2026, 9, 30),
    )
    codes: list[Code] = []
    for line in lines[1:]:
        c_id, desc, billable_s, start_s, end_s = line.split(",")
        code = code_set.add_code(c_id, desc, billable_s.lower() == "true")
        codes.append(code)

    assert all(c.is_valid_on(date(2026, 2, 1)) for c in codes)
    assert not any(c.is_valid_on(date(2024, 2, 1)) for c in codes)
