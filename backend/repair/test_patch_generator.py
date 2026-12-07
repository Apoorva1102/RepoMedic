
import tempfile

from pathlib import Path

from backend.repair.patch_generator import PatchGenerator


# TEST FIXTURE

ORIGINAL_SOURCE = '''def calculate_total(price, quantity):
    return price * quantity


def greet(name):
    return f"Hello, {name}"
'''

GENERATED_FUNCTION = '''def calculate_total(price, quantity):
    return price * quantity + 5
'''


def create_repair_plan():

    return {
        "target_file": "sample.py",
        "target_function": "calculate_total",
        "function_location": {
            "start_line": 1,
            "end_line": 2
        },
        "hypothesis": (
            "The calculation does not include the required "
            "additional processing fee."
        ),
        "supporting_evidence": [
            {
                "type": "test_failure",
                "description": (
                    "Expected 25 but received 20."
                )
            }
        ],
        "missing_evidence": [],
        "objective": (
            "Include the required processing fee."
        ),
        "suggested_approach": [
            "Update the calculation while preserving its signature."
        ],
        "constraints": [
            "Preserve the function signature.",
            "Do not modify unrelated functions."
        ],
        "confidence": 0.92,
        "requires_investigation": False,
        "status": "ready_for_patch_generation"
    }


# MOCK LLM

def mock_llm(prompt):

    if "calculate_total" not in prompt:
        raise AssertionError(
            "Target function missing from LLM prompt."
        )

    return GENERATED_FUNCTION


# TEST RUNNER

def test_successful_patch_generation():

    print("\nTEST 1: Successful patch generation")

    with tempfile.TemporaryDirectory() as temp_dir:

        repo_path = Path(temp_dir)

        source_file = repo_path / "sample.py"

        source_file.write_text(
            ORIGINAL_SOURCE,
            encoding="utf-8"
        )

        generator = PatchGenerator(
            llm_callable=mock_llm
        )

        repair_plan = create_repair_plan()

        result = generator.generate_patch(
            repo_path,
            repair_plan
        )

        assert result["status"] == "patch_generated"

        assert result["validation"]["syntax_valid"] is True

        assert result["validation"]["signature_preserved"] is True

        assert result["modified_source_syntax_valid"] is True

        assert result["applied"] is False

        assert "return price * quantity + 5" in (
            result["proposed_function"]
        )

        print("PASS: Patch generated successfully.")

        print("\nGenerated unified diff:")
        print(result["unified_diff"])


def test_original_file_unchanged():

    print("\nTEST 2: Original file remains unchanged")

    with tempfile.TemporaryDirectory() as temp_dir:

        repo_path = Path(temp_dir)

        source_file = repo_path / "sample.py"

        source_file.write_text(
            ORIGINAL_SOURCE,
            encoding="utf-8"
        )

        generator = PatchGenerator(
            llm_callable=mock_llm
        )

        generator.generate_patch(
            repo_path,
            create_repair_plan()
        )

        current_source = source_file.read_text(
            encoding="utf-8"
        )

        assert current_source == ORIGINAL_SOURCE

        print("PASS: Original repository file was not modified.")


def test_low_confidence_plan_blocked():

    print("\nTEST 3: Low-confidence repair plan blocked")

    with tempfile.TemporaryDirectory() as temp_dir:

        repo_path = Path(temp_dir)

        source_file = repo_path / "sample.py"

        source_file.write_text(
            ORIGINAL_SOURCE,
            encoding="utf-8"
        )

        generator = PatchGenerator(
            llm_callable=mock_llm
        )

        repair_plan = create_repair_plan()

        repair_plan["requires_investigation"] = True
        repair_plan["status"] = "investigation_required"

        result = generator.generate_patch(
            repo_path,
            repair_plan
        )

        assert result["status"] == "blocked"

        print("PASS: Unsafe repair plan correctly rejected.")


def test_signature_change_rejected():

    print("\nTEST 4: Function signature preservation")

    invalid_function = '''def calculate_total(price):
    return price + 5
'''

    with tempfile.TemporaryDirectory() as temp_dir:

        repo_path = Path(temp_dir)

        source_file = repo_path / "sample.py"

        source_file.write_text(
            ORIGINAL_SOURCE,
            encoding="utf-8"
        )

        generator = PatchGenerator(
            llm_callable=lambda prompt: invalid_function
        )

        try:

            generator.generate_patch(
                repo_path,
                create_repair_plan()
            )

            raise AssertionError(
                "Changed function signature was not rejected."
            )

        except ValueError as error:

            assert "signature" in str(error).lower()

        print("PASS: Function signature change rejected.")


def test_invalid_python_rejected():

    print("\nTEST 5: Invalid Python syntax")

    invalid_function = '''def calculate_total(price, quantity):
    return price *
'''

    with tempfile.TemporaryDirectory() as temp_dir:

        repo_path = Path(temp_dir)

        source_file = repo_path / "sample.py"

        source_file.write_text(
            ORIGINAL_SOURCE,
            encoding="utf-8"
        )

        generator = PatchGenerator(
            llm_callable=lambda prompt: invalid_function
        )

        try:

            generator.generate_patch(
                repo_path,
                create_repair_plan()
            )

            raise AssertionError(
                "Invalid Python code was not rejected."
            )

        except ValueError as error:

            assert "syntax" in str(error).lower()

        print("PASS: Invalid Python syntax rejected.")


def test_path_traversal_blocked():

    print("\nTEST 6: Path traversal protection")

    with tempfile.TemporaryDirectory() as temp_dir:

        generator = PatchGenerator(
            llm_callable=mock_llm
        )

        try:

            generator.read_source_file(
                temp_dir,
                "../outside.py"
            )

            raise AssertionError(
                "Path traversal was not blocked."
            )

        except ValueError as error:

            assert "outside" in str(error).lower()

        print("PASS: External file access blocked.")



def main():

    print("=" * 65)
    print("PATCH GENERATOR TEST SUITE")
    print("=" * 65)

    tests = [
        test_successful_patch_generation,
        test_original_file_unchanged,
        test_low_confidence_plan_blocked,
        test_signature_change_rejected,
        test_invalid_python_rejected,
        test_path_traversal_blocked
    ]

    passed = 0
    failed = 0

    for test in tests:

        try:

            test()
            passed += 1

        except Exception as error:

            failed += 1

            print(f"\nFAILED: {test.__name__}")
            print(f"Reason: {error}")

    print("\n" + "=" * 65)
    print("PATCH GENERATOR TEST SUMMARY")
    print("=" * 65)

    print(f"Total tests: {len(tests)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if failed == 0:
        print("\nALL TESTS PASSED!")
    else:
        print("\nSOME TESTS FAILED.")

    print("=" * 65)


if __name__ == "__main__":
    main()
