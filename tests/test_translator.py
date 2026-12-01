import json

import pytest

from execution.actions import validate_action, validate_actions
from execution.profile import SiteProfile
from execution.translator import BLOCKED, READY, REVIEW, is_destructive, translate_test_case
from tests.conftest import make_tc

PROFILE = SiteProfile.from_dict({
    "base_url": "http://x/", "urls": {"login page": "/login"},
    "elements": {"error message": "css=[data-test=error]", "sort dropdown": "css=[data-test=sort]"},
    "pages": {"products page": [{"action": "assert_url", "value": "inventory"}, {"action": "assert_text", "value": "Products"}]},
})


def acts(result):
    return [(a["action"], a["target"], a["value"]) for a in result.actions]


def test_happy_path_is_ready_with_navigate_fill_click_assertions():
    r = translate_test_case(make_tc(), PROFILE)
    assert r.status == READY, r.notes
    assert acts(r) == [("navigate", None, ""), ("fill", "field=username", "standard_user"), ("fill", "field=password", "secret_sauce"),
                       ("click", "button=Login", None), ("assert_url", None, "inventory"), ("assert_text", None, "Products")]
    assert validate_actions(r.actions) == []


def test_empty_field_and_quoted_error_message():
    tc = make_tc(2, test_data={"username": "", "password": "x"}, steps=["Leave the username field empty.", "Enter the password.", "Click the Login button."],
                 expected_result="The error message 'Epic sadface: Username is required' is displayed.")
    r = translate_test_case(tc, PROFILE)
    assert r.status == READY
    assert ("fill", "field=username", "") in acts(r)
    assert ("assert_text", None, "Epic sadface: Username is required") in acts(r)
    assert ("assert_visible", "css=[data-test=error]", None) in acts(r)


def test_not_inside_quoted_message_is_not_treated_as_negation():
    """Regression: found by running a real test (message contained 'do not match')."""
    tc = make_tc(expected_result="The error message 'Username and password do not match any user' is displayed.")
    r = translate_test_case(tc, PROFILE)
    assert ("assert_text", None, "Username and password do not match any user") in acts(r)
    assert not any(a[0] == "assert_not_visible" for a in acts(r))


def test_real_negation_becomes_assert_not_visible():
    tc = make_tc(expected_result="The error message is not displayed.")
    r = translate_test_case(tc, PROFILE)
    assert ("assert_not_visible", "css=[data-test=error]", None) in acts(r)


def test_select_quoted_option_with_profile_element():
    tc = make_tc(steps=["Select 'Price (low to high)' from the sort dropdown."], expected_result="The text 'Sorted by: Price (low to high)' is displayed.")
    r = translate_test_case(tc, PROFILE)
    assert r.status == READY and ("select", "css=[data-test=sort]", "Price (low to high)") in acts(r)


def test_click_link_and_explicit_url_navigation():
    tc = make_tc(steps=["Navigate to https://example.org/shop.", "Click the About link."], expected_result="The page shows 'About'.")
    r = translate_test_case(tc, PROFILE)
    assert ("navigate", None, "https://example.org/shop") in acts(r) and ("click", "link=About", None) in acts(r)


def test_untranslatable_step_blocks_test():
    r = translate_test_case(make_tc(steps=["Enter the username.", "Shake the device vigorously."]), PROFILE)
    assert r.status == BLOCKED and "Shake the device" in " ".join(r.notes)


def test_unverifiable_expected_result_blocks_test():
    r = translate_test_case(make_tc(expected_result="The system behaves correctly."), PROFILE)
    assert r.status == BLOCKED and "Expected result" in " ".join(r.notes)


def test_partially_verifiable_expected_result_needs_review():
    r = translate_test_case(make_tc(expected_result="The products page is displayed. The cart icon looks nice."), PROFILE)
    assert r.status == REVIEW


def test_unusual_precondition_needs_review():
    r = translate_test_case(make_tc(preconditions="The user has 3 items in the cart."), PROFILE)
    assert r.status == REVIEW and "Precondition" in " ".join(r.notes)


def test_descriptive_test_data_needs_review():
    r = translate_test_case(make_tc(test_data={"username": "a valid username", "password": "secret"}), PROFILE)
    assert r.status == REVIEW


def test_destructive_steps_are_flagged():
    tc = make_tc(steps=["Click the Delete account button."], expected_result="The text 'Account deleted' is displayed.")
    r = translate_test_case(tc, PROFILE)
    assert any(a["destructive"] for a in r.actions if a["action"] == "click")
    assert is_destructive("Place the order") and not is_destructive("Click the Login button")


def test_llm_assist_result_is_always_review_and_validated():
    tc = make_tc(steps=["Enter the username.", "Shake the device."])
    good = lambda s, p: json.dumps({"actions": [{"action": "click", "target": "text=Shake"}]})
    r = translate_test_case(tc, PROFILE, llm_assist=good)
    assert r.status == REVIEW and "LLM" in " ".join(r.notes)
    invented = lambda s, p: json.dumps({"actions": [{"action": "fill", "target": "field=pin", "value": "9999"}]})
    assert translate_test_case(tc, PROFILE, llm_assist=invented).status == BLOCKED
    bad_target = lambda s, p: json.dumps({"actions": [{"action": "click", "target": "#raw"}]})
    assert translate_test_case(tc, PROFILE, llm_assist=bad_target).status == BLOCKED
    assert translate_test_case(tc, PROFILE, llm_assist=lambda s, p: "garbage").status == BLOCKED


def test_action_validation():
    assert validate_action({"action": "click", "target": "button=Go"}) == []
    assert validate_action({"action": "teleport"})
    assert validate_action({"action": "click"})
    assert validate_action({"action": "click", "target": "#raw"})
    assert validate_action({"action": "fill", "target": "field=a"})
    assert validate_action({"action": "fill", "target": "field=a", "value": ""}) == []
    assert validate_action({"action": "assert_url", "value": ""})
    assert validate_action({"action": "wait_for", "value": "99999"})
    assert validate_action({"action": "assert_text", "value": "(", "match": "regex"})
    assert any("no assertion" in e for e in validate_actions([{"action": "navigate", "value": ""}]))
