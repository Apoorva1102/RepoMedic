
import tempfile
import unittest

from pathlib import Path

from backend.repair.patch_applier import PatchApplier


class TestPatchApplier(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo_path = Path(self.temp_dir.name) / "sample_repo"
        self.repo_path.mkdir()

        self.sample_file = self.repo_path / "sample.py"

        self.original_code = (
            "def calculate_total(price, quantity):\n"
            "    return price * quantity\n"
            "\n"
            "\n"
            "def greet(name):\n"
            "    return f'Hello {name}'\n"
        )

        self.sample_file.write_text(
            self.original_code,
            encoding="utf-8",
        )

        self.patch = (
            "--- a/sample.py\n"
            "+++ b/sample.py\n"
            "@@ -1,5 +1,5 @@\n"
            " def calculate_total(price, quantity):\n"
            "-    return price * quantity\n"
            "+    return price * quantity + 5\n"
            " \n"
            " \n"
            " def greet(name):\n"
        )

        self.applier = PatchApplier()

    def tearDown(self):
        self.temp_dir.cleanup()

    # -----------------------------------------------------
    # TEST 1: Successful patch application
    # -----------------------------------------------------

    def test_successful_patch_application(self):

        result = self.applier.apply_patch(
            self.repo_path,
            self.patch,
        )

        self.assertTrue(
            result.success,
            result.error,
        )

        self.assertEqual(
            result.applied_files,
            ["sample.py"],
        )

        patched_file = (
            Path(result.workspace_path) / "sample.py"
        )

        self.assertTrue(patched_file.exists())

        patched_code = patched_file.read_text(
            encoding="utf-8"
        )

        self.assertIn(
            "return price * quantity + 5",
            patched_code,
        )

        self.assertEqual(
            result.message,
            "Patch successfully applied to the isolated "
            "repository copy. Original repository remains unchanged.",
        )

        self.applier.cleanup_workspace(
            result.workspace_path
        )

        print("PASS: Patch applied successfully.")

    # -----------------------------------------------------
    # TEST 2: Original repository remains unchanged
    # -----------------------------------------------------

    def test_original_repository_unchanged(self):

        result = self.applier.apply_patch(
            self.repo_path,
            self.patch,
        )

        self.assertTrue(
            result.success,
            result.error,
        )

        original_code_after = self.sample_file.read_text(
            encoding="utf-8"
        )

        self.assertEqual(
            original_code_after,
            self.original_code,
        )

        self.applier.cleanup_workspace(
            result.workspace_path
        )

        print("PASS: Original repository remains unchanged.")

    # -----------------------------------------------------
    # TEST 3: Invalid patch rejected
    # -----------------------------------------------------

    def test_invalid_patch_rejected(self):

        invalid_patch = (
            "--- a/sample.py\n"
            "+++ b/sample.py\n"
            "@@ -1,2 +1,2 @@\n"
            "-    return completely_wrong_code\n"
            "+    return 100\n"
        )

        result = self.applier.apply_patch(
            self.repo_path,
            invalid_patch,
        )

        self.assertFalse(result.success)

        self.assertIsNotNone(result.error)

        self.assertIsNone(result.workspace_path)

        print("PASS: Invalid patch correctly rejected.")

    # -----------------------------------------------------
    # TEST 4: Path traversal protection
    # -----------------------------------------------------

    def test_path_traversal_blocked(self):

        malicious_patch = (
            "--- a/../outside.py\n"
            "+++ b/../outside.py\n"
            "@@ -1 +1 @@\n"
            "-print('original')\n"
            "+print('modified')\n"
        )

        result = self.applier.apply_patch(
            self.repo_path,
            malicious_patch,
        )

        self.assertFalse(result.success)

        self.assertIn(
            "unsafe file path",
            result.error.lower(),
        )

        print("PASS: Path traversal attempt blocked.")

    # -----------------------------------------------------
    # TEST 5: Missing target file rejected
    # -----------------------------------------------------

    def test_missing_target_file_rejected(self):

        missing_file_patch = (
            "--- a/missing.py\n"
            "+++ b/missing.py\n"
            "@@ -1 +1 @@\n"
            "-print('old')\n"
            "+print('new')\n"
        )

        result = self.applier.apply_patch(
            self.repo_path,
            missing_file_patch,
        )

        self.assertFalse(result.success)

        self.assertIn(
            "target file",
            result.error.lower(),
        )

        self.assertIn(
            "missing.py",
            result.error.lower(),
        )

        print("PASS: Missing target file rejected.")

    # -----------------------------------------------------
    # TEST 6: Workspace cleanup
    # -----------------------------------------------------

    def test_workspace_cleanup(self):

        result = self.applier.apply_patch(
            self.repo_path,
            self.patch,
        )

        self.assertTrue(
            result.success,
            result.error,
        )

        workspace_path = Path(result.workspace_path)
        workspace_root = workspace_path.parent

        self.assertTrue(workspace_path.exists())

        self.applier.cleanup_workspace(
            workspace_path
        )

        self.assertFalse(workspace_root.exists())

        print("PASS: Temporary workspace cleaned successfully.")

    # -----------------------------------------------------
    # TEST 7: Empty patch rejected
    # -----------------------------------------------------

    def test_empty_patch_rejected(self):

        result = self.applier.apply_patch(
            self.repo_path,
            "",
        )

        self.assertFalse(result.success)

        self.assertIn(
            "empty",
            result.error.lower(),
        )

        print("PASS: Empty patch correctly rejected.")


if __name__ == "__main__":

    print("=" * 65)
    print("PATCH APPLIER TEST SUITE")
    print("=" * 65)

    suite = unittest.TestLoader().loadTestsFromTestCase(
        TestPatchApplier
    )

    result = unittest.TextTestRunner(
        verbosity=0
    ).run(suite)

    print("\n" + "=" * 65)
    print("PATCH APPLIER TEST SUMMARY")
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
