
TEST_CASE_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string", "pattern": "^TC-\\d{3}$"},
        "user_story": {"type": "string"},
        "objective": {"type": "string"},
        "preconditions": {"type": "string"},
        "test_data": {"type": "object"},
        "steps": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 2
        },
        "expected_result": {"type": "string"},
        "type": {
            "type": "string",
            "enum": ["positive", "negative"]
        },
        "technique": {
            "type": "string",
            "enum": [
                "equivalence partitioning",
                "boundary value analysis",
                "decision table",
                "state transition",
                "error guessing"
            ]
        },
        "acceptance_criterion": {"type": "string"}
    },
    "required": [
        "id",
        "user_story",
        "objective",
        "preconditions",
        "test_data",
        "steps",
        "expected_result",
        "type",
        "technique",
        "acceptance_criterion"
    ],
    "additionalProperties": False
}
