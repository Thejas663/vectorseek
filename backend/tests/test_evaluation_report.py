"""The public record and generated report must be verifiable without model assets."""

import pytest

from evaluation.check_record import check, stored
from evaluation.report import DOC, render, update


@pytest.mark.parametrize("case", ["omit", "label", "aggregate", "score"])
def test_public_evidence_tampering(case):
    data = stored()
    split = data["splits"]["cricket"]
    row = split["queries"][0]
    if case == "omit":
        split["queries"].pop()
    elif case == "label":
        row["label"][-1] -= 1
    elif case == "aggregate":
        split["metrics"]["semantic"]["hit3"] += 1
    else:
        row["results"]["hybrid"]["order"][0][1] -= 0.001
    with pytest.raises(ValueError):
        check(data)


def test_generated_report_and_stale_table(tmp_path):
    original = DOC.read_text()
    assert original == render(original)
    altered = tmp_path / "test.md"
    altered.write_text(original.replace("| Keyword |", "| Changed |", 1))
    with pytest.raises(ValueError, match="Stale tables"):
        update(altered, write=False)
    update(altered, write=True)
    assert altered.read_text() == original


def test_missing_report_marker_fails():
    with pytest.raises(ValueError, match="marker"):
        render(DOC.read_text().replace("<!-- recovery:start -->", ""))
