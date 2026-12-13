
import tempfile
import unittest

from pathlib import Path

from backend.validation.patch_validator import PatchValidator


class TestPatchValidator(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

        self.workspace_root = (
            Path(self.temp_dir.name) / "repomedic_patch_test"
        )

        self.workspace_path = (
            self.workspace_root / "repository"
        )

        self.workspace_path.mkdir(parents=True)

        self.validator = PatchValidator(timeout=5)

    def tearDown(self):
        self.temp_dir.cleanup()

    # -----------------------------------------------------
    # TEST 1: Successful test execution
    # -----------------------------------------------------

    
    def test_successful_validation(self):

        test_file = self.workspace_path / "test_sample.py"

        test_file.write_text(
            "import unittest\n"
            "\n"
            "def add(a, b):\n"
            "    return a + b\n"
            "\n"
            "class TestSample(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n",
            encoding="utf-8",
        )

        result = self.validator.validate(
            self.workspace_path
        )

        self.assertEqual(
            result.status,
            "passed",
            result.stdout + result.stderr,
        )

        self.assertTrue(result.success)
        self.assertEqual(result.exit_code, 0)

        self.assertIn(
            "test_sample.py",
            result.discovered_test_files,
        )

        print("PASS: Successful test execution.")

    # -----------------------------------------------------
    # TEST 2: Failed test execution
    # -----------------------------------------------------

    def test_failed_validation(self):

        test_file = self.workspace_path / "test_failure.py"

        test_file.write_text(
            "def test_failure():\n"
            "    assert 2 + 2 == 5\n",
            encoding="utf-8",
        )

        result = self.validator.validate(
            self.workspace_path
        )

        self.assertEqual(result.status, "failed")
        self.assertFalse(result.success)
        self.assertNotEqual(result.exit_code, 0)

        print("PASS: Failed tests correctly identified.")

    # -----------------------------------------------------
    # TEST 3: No tests discovered
    # -----------------------------------------------------

    def test_no_tests_discovered(self):

        source_file = self.workspace_path / "sample.py"

        source_file.write_text(
            "def add(a, b):\n"
            "    return a + b\n",
            encoding="utf-8",
        )

        result = self.validator.validate(
            self.workspace_path
        )

        self.assertEqual(result.status, "no_tests")
        self.assertFalse(result.success)
        self.assertEqual(result.discovered_test_files, [])

        print("PASS: Missing tests correctly identified.")

    # -----------------------------------------------------
    # TEST 4: Custom test command
    # -----------------------------------------------------

    def test_custom_test_command(self):

        result = self.validator.validate(
            self.workspace_path,
            test_command=[
                "python",
                "-c",
                "print('CUSTOM VALIDATION SUCCESS')",
            ],
        )

        self.assertEqual(result.status, "passed")
        self.assertTrue(result.success)

        self.assertIn(
            "CUSTOM VALIDATION SUCCESS",
            result.stdout,
        )

        print("PASS: Custom test command executed.")

    # -----------------------------------------------------
    # TEST 5: Execution timeout
    # -----------------------------------------------------

    def test_execution_timeout(self):

        result = self.validator.validate(
            self.workspace_path,
            test_command=[
                "python",
                "-c",
                "import time; time.sleep(10)",
            ],
            timeout=1,
        )

        self.assertEqual(result.status, "timeout")
        self.assertFalse(result.success)

        self.assertIn(
            "timed out",
            result.error.lower(),
        )

        print("PASS: Execution timeout correctly enforced.")

    # -----------------------------------------------------
    # TEST 6: Invalid workspace
    # -----------------------------------------------------

    def test_invalid_workspace(self):

        invalid_workspace = (
            Path(self.temp_dir.name) / "invalid"
        )

        invalid_workspace.mkdir()

        with self.assertRaises(ValueError):
            self.validator.validate(
                invalid_workspace
            )

        print("PASS: Invalid workspace rejected.")

    # -----------------------------------------------------
    # TEST 7: Missing workspace
    # -----------------------------------------------------

    def test_missing_workspace(self):

        missing_workspace = (
            self.workspace_root / "missing" / "repository"
        )

        with self.assertRaises(FileNotFoundError):
            self.validator.validate(
                missing_workspace
            )

        print("PASS: Missing workspace rejected.")

    # -----------------------------------------------------
    # TEST 8: Invalid timeout
    # -----------------------------------------------------

    def test_invalid_timeout(self):

        with self.assertRaises(ValueError):
            PatchValidator(timeout=0)

        with self.assertRaises(ValueError):
            self.validator.validate(
                self.workspace_path,
                test_command=[
                    "python",
                    "-c",
                    "print('test')",
                ],
                timeout=0,
            )

        print("PASS: Invalid timeout rejected.")

    # -----------------------------------------------------
    # TEST 9: Invalid custom command
    # -----------------------------------------------------

    def test_invalid_custom_command(self):

        result = self.validator.validate(
            self.workspace_path,
            test_command=[],
        )

        self.assertEqual(result.status, "error")

        self.assertIn(
            "cannot be empty",
            result.error.lower(),
        )

        print("PASS: Invalid custom command rejected.")


if __name__ == "__main__":

    print("=" * 65)
    print("PATCH VALIDATOR TEST SUITE")
    print("=" * 65)

    suite = unittest.TestLoader().loadTestsFromTestCase(
        TestPatchValidator
    )

    result = unittest.TextTestRunner(
        verbosity=0
    ).run(suite)

    print("\n" + "=" * 65)
    print("PATCH VALIDATOR TEST SUMMARY")
    print("=" * 65)

    passed = (
        result.testsRun
        - len(result.failures)
        - len(result.errors)
    )

    failed = len(result.failures) + len(result.errors)

    print(f"Total tests: {result.testsRun}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if result.wasSuccessful():
        print("\nALL TESTS PASSED!")
    else:
        print("\nSOME TESTS FAILED!")

    print("=" * 65)
