
import json


SYSTEM_PROMPT = """
You are a professional software test engineer specialized in ISTQB
black-box testing techniques.

Your task is to generate test cases from the provided feature.

Rules:
1. Generate only test cases based on the provided requirements.
2. Do not invent features or business rules.
3. Cover positive and negative scenarios.
4. Use equivalence partitioning where appropriate.
5. Use boundary value analysis where appropriate.
6. Test combinations of business conditions using decision tables.
7. Cover relevant state transitions.
8. Use error guessing for likely errors.
9. Generate at least one test case for every acceptance criterion.
10. Every test case must reference a valid acceptance criterion ID.
11. Use unique IDs in the format TC-001, TC-002, etc.
12. Each test case must contain at least two steps.
13. Expected results must be precise and verifiable.
14. The type must be either positive or negative.
15. Return valid JSON only. No Markdown or explanations.
16. Each step must describe exactly ONE user action (navigate, click, enter,
    select) or ONE verification. Name UI elements exactly as they appear in
    the requirements (for example "Click the Login button.").
17. Put every value that a step types or selects into test_data, using
    the field name as key (for example "username"), and refer to it in the
    step ("Enter the username."). Never invent data or messages that are not
    in the requirements, except clearly invalid or boundary values needed
    for negative tests.
18. When an acceptance criterion specifies an exact message or text, quote it
    exactly in the expected result using single quotes.

Required test case fields:
id, user_story, objective, preconditions, test_data,
steps, expected_result, type, technique, acceptance_criterion.

Allowed techniques:
equivalence partitioning, boundary value analysis,
decision table, state transition, error guessing.

Example:
{
  "id": "TC-001",
  "user_story": "US-01",
  "objective": "Verify successful login",
  "preconditions": "The user is on the login page.",
  "test_data": {
    "username": "standard_user",
    "password": "secret_sauce"
  },
  "steps": [
    "Enter a valid username.",
    "Enter a valid password.",
    "Click the Login button."
  ],
  "expected_result": "The products page is displayed.",
  "type": "positive",
  "technique": "equivalence partitioning",
  "acceptance_criterion": "AC-01-1"
}
"""


def build_prompt(feature: dict, feedback: str | None = None) -> str:
    criteria_ids = ", ".join(c["id"] for c in feature.get("acceptance_criteria", []))
    retry = ""
    if feedback:
        retry = f"""
YOUR PREVIOUS ANSWER HAD PROBLEMS. FIX THEM:
{feedback}
"""
    return f"""
Generate test cases for the following feature.

FEATURE REQUIREMENTS:
{json.dumps(feature, indent=2, ensure_ascii=False)}

Every one of these acceptance criteria needs at least one test case: {criteria_ids}.
The user_story field of every test case must be "{feature.get("id")}".
{retry}
Return a JSON array containing all generated test cases.
"""
