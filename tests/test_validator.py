import json

import pytest

from generator.validator import (build_report, find_missing_coverage, parse_llm_json, validate_feature,
                                 validate_test_cases)
from tests.conftest import make_tc


def two(feature):
    return [make_tc(1, "AC-01-1"), make_tc(2, "AC-01-2", type="negative")]


def test_valid_set_passes_and_is_fully_covered(feature):
    report = build_report(json.dumps(two(feature)), feature)
    assert report.ok and len(report.test_cases) == 2
    assert report.coverage == {"AC-01-1": 1, "AC-01-2": 1}
    assert validate_test_cases(json.dumps(two(feature)), feature)[0]["id"] == "TC-001"


def test_missing_acceptance_criterion_coverage_is_detected(feature):
    raw = json.dumps([make_tc(1, "AC-01-1")])
    report = build_report(raw, feature)
    assert report.missing_criteria == ["AC-01-2"] and not report.ok
    assert find_missing_coverage(report.test_cases, feature) == ["AC-01-2"]
    with pytest.raises(ValueError, match="AC-01-2"):
        validate_test_cases(raw, feature)


def test_duplicate_ids_are_detected(feature):
    raw = json.dumps([make_tc(1, "AC-01-1"), make_tc(1, "AC-01-2")])
    report = build_report(raw, feature)
    assert report.duplicate_ids == ["TC-001"] and not report.ok
    with pytest.raises(ValueError, match="Duplicate test case ID"):
        validate_test_cases(raw, feature)


def test_invalid_references_are_detected(feature):
    raw = json.dumps([make_tc(1, "AC-99-9"), make_tc(2, "AC-01-1", user_story="US-77")])
    report = build_report(raw, feature)
    assert len(report.invalid_references) == 2
    assert report.test_cases == []
    with pytest.raises(ValueError, match="unknown acceptance criterion"):
        validate_test_cases(json.dumps([make_tc(1, "AC-99-9")]), feature)


def test_schema_violations_are_reported_per_test_case(feature):
    bad = [make_tc(1, type="neutral"), make_tc(2, steps=["only one"]), make_tc(3, id="X1"), make_tc(4, technique="guessing")]
    report = build_report(json.dumps(bad + [make_tc(5, "AC-01-1"), make_tc(6, "AC-01-2")]), feature)
    assert len(report.errors) == 4 and len(report.test_cases) == 2


def test_extra_fields_are_rejected(feature):
    tc = make_tc(1)
    tc["invented"] = "x"
    assert build_report(json.dumps([tc]), feature).errors


@pytest.mark.parametrize("wrap", [
    lambda s: s,
    lambda s: json.dumps({"test_cases": json.loads(s)}),
    lambda s: "```json\n" + s + "\n```",
    lambda s: "<think>hmm</think>" + s,
    lambda s: "Here you go: " + s + " Enjoy!",
])
def test_parse_tolerates_common_llm_wrappers(wrap, feature):
    assert len(parse_llm_json(wrap(json.dumps(two(feature))))) == 2


@pytest.mark.parametrize("raw", ["not json at all", "", "{\"a\": 1}", "42"])
def test_unparseable_responses_raise(raw, feature):
    with pytest.raises(ValueError):
        build_report(raw, feature)


def test_empty_array_raises(feature):
    with pytest.raises(ValueError, match="No test cases"):
        build_report("[]", feature)


def test_feature_validation():
    assert validate_feature({"id": "US-1", "acceptance_criteria": [{"id": "A"}]}) == []
    assert validate_feature({"id": "US-1"})
    assert validate_feature({"id": "US-1", "acceptance_criteria": [{"id": "A"}, {"id": "A"}]})
    assert validate_feature("x")


def test_warns_when_no_negative_cases(feature):
    report = build_report(json.dumps([make_tc(1, "AC-01-1"), make_tc(2, "AC-01-2")]), feature)
    assert report.warnings
