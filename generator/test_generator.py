
import json
from generator.generator import generate_test_cases

with open("requirements/requirements.json", "r", encoding="utf-8") as file:
    requirements = json.load(file)

feature = requirements[0]

print("Generating test cases...")

try:
    test_cases = generate_test_cases(feature)

    print(f"\nSuccessfully generated {len(test_cases)} test cases.")

    for test_case in test_cases:
        print(test_case["id"], "-", test_case["objective"])

except Exception as e:
    print("Generation failed:", e)
