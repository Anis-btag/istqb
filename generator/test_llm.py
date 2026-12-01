
import json

from llm_client import ask_llm
from prompts import SYSTEM_PROMPT

prompt = """
Generate one simple test case for a login page.

Return a JSON array with one test case.
Use these values:
- id: TC-001
- user_story: US-01
- acceptance_criterion: AC-01-1
- type: positive
- technique: equivalence partitioning
"""

print("Testing Qwen connection...")

try:
    response = ask_llm(SYSTEM_PROMPT, prompt)

    print("\nRaw response:")
    print(response)

    data = json.loads(response)

    print("\nJSON parsing successful!")
    print("Number of test cases:", len(data))

except Exception as e:
    print("\nTest failed:")
    print(e)
