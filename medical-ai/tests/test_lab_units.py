import pytest
from medstory.laboratory import laboratory


@pytest.mark.parametrize("unit",["mmol/L","mmol / L","mg/L","g/L","ng/L"])
def test_unit_is_not_low_flag(unit):
    row, = laboratory(f"Potassium 4.7 {unit} 3.5 - 5.1")
    assert row["flag"] is None and row["comparison"]=="within"
    assert not row["review_required"]


@pytest.mark.parametrize("flag",["L","Low","منخفض","↓"])
def test_explicit_low_after_unit(flag):
    row, = laboratory(f"Potassium 3.1 mmol/L 3.5 - 5.1 {flag}")
    assert row["flag"]==flag and row["comparison"]=="below"


@pytest.mark.parametrize("unit",["mL/min/1.73 m2","mL/min/1.73m²","mL / min / 1.73 m2"])
def test_egfr_denominator(unit):
    row, = laboratory(f"eGFR 43 {unit}")
    assert row["unit"]==unit and row["value"]=="43" and not row["issues"]


@pytest.mark.parametrize("line",["eGFR 43 mL/min/1.73 m2 55","Glucose 80/90 mg/dL"])
def test_extra_number_still_requires_review(line):
    row, = laboratory(line)
    assert "ambiguous_numbers" in row["issues"] and row["review_required"]
