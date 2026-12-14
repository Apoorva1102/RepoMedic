
import tempfile
import unittest

from pathlib import Path
from unittest.mock import Mock

from backend.repair.repair_orchestrator import RepairOrchestrator


class RepairOrchestratorTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo_path = Path(self.temp_dir.name) / "repository"
        self.repo_path.mkdir()

        self.original_file = self.repo_path / "example.py"
        self.original_content = "def calculate():\n    return 10\n"
        self.original_file.write_text(
            self.original_content,
            encoding="utf-8",
        )

        self.workspace = Path(self.temp_dir.name) / "workspace"
        self.workspace.mkdir()

        self.code_documents = [
            {
                "module": "example",
                "file_path": "example.py",
                "function_name": "calculate",
                "source_code": "def calculate():\n    return 10",
            }
        ]

        self.localization_result = {
            "total_candidates": 1,
            "call_graph_summary": {},
            "ranked_candidates": [
                {
                    "function_name": "calculate",
                    "file_path": "example.py",
                    "graph_evidence": {
                        "callers": [],
                        "callees": [],
                    },
                }
            ],
        }

        self.best_hypothesis = {
            "hypothesis": "Incorrect return value",
            "suspected_function": "calculate",
            "file_path": "example.py",
            "confidence": 0.85,
            "supporting_evidence": ["Incorrect return value"],
            "missing_evidence": [],
        }

        self.root_cause_result = {
            "best_hypothesis": self.best_hypothesis,
            "hypotheses": [self.best_hypothesis],
            "total_hypotheses": 1,
        }

        self.repair_plan = {
            "target_file": "example.py",
            "target_function": "calculate",
            "confidence": 0.85,
            "requires_investigation": False,
            "status": "ready",
            "root_cause_hypothesis": "Incorrect return value",
            "repair_objective": "Correct the returned value",
            "supporting_evidence": ["Incorrect return value"],
            "suggested_approach": "Update the return statement",
            "repair_strategy": "minimal_change",
        }

        self.patch_result = {
            "status": "patch_generated",
            "unified_diff": (
                "--- a/example.py\n"
                "+++ b/example.py\n"
                "@@ -1,2 +1,2 @@\n"
                " def calculate():\n"
                "-    return 10\n"
                "+    return 20\n"
            ),
        }

        self.application_result = {
            "success": True,
            "workspace_path": str(self.workspace),
            "applied_files": ["example.py"],
            "message": "Patch applied successfully.",
            "error": None,
        }

        self.validation_result = {
            "status": "passed",
            "exit_code": 0,
            "stdout": "All tests passed.",
            "stderr": "",
            "duration": 0.5,
        }

        self.orchestrator = RepairOrchestrator(
            keep_workspace=False,
        )

        # Mock repository document extraction.
        self.extractor = Mock(
            return_value={
                "documents": self.code_documents,
                "total_documents": 1,
                "parse_failures": [],
            }
        )

        # Mock pipeline components.
        self.orchestrator.bug_localizer = Mock()
        self.orchestrator.root_cause_analyzer = Mock()
        self.orchestrator.repair_planner = Mock()
        self.orchestrator.patch_generator = Mock()
        self.orchestrator.patch_applier = Mock()
        self.orchestrator.patch_validator = Mock()

        self.orchestrator.bug_localizer.localize_bug.return_value = (
            self.localization_result
        )

        self.orchestrator.root_cause_analyzer.analyze.return_value = (
            self.root_cause_result
        )

        self.orchestrator.repair_planner.generate_plan.return_value = (
            self.repair_plan.copy()
        )

        self.orchestrator.patch_generator.generate_patch.return_value = (
            self.patch_result
        )

        self.orchestrator.patch_applier.apply_patch.return_value = (
            self.application_result
        )

        self.orchestrator.patch_validator.validate.return_value = (
            self.validation_result
        )

        # Replace the imported extraction function.
        import backend.repair.repair_orchestrator as orchestrator_module

        self.original_extractor = (
            orchestrator_module.extract_code_documents
        )

        orchestrator_module.extract_code_documents = self.extractor

    def tearDown(self):
        import backend.repair.repair_orchestrator as orchestrator_module

        orchestrator_module.extract_code_documents = (
            self.original_extractor
        )

        self.temp_dir.cleanup()

    def run_pipeline(self):
        return self.orchestrator.run(
            repo_path=self.repo_path,
            bug_report="calculate returns an incorrect value",
        )

    def test_successful_end_to_end_repair(self):
        result = self.run_pipeline()

        self.assertEqual(result["status"], "validated")
        self.assertTrue(result["success"])

        self.assertEqual(
            result["stages"]["patch_validation"]["status"],
            "passed",
        )

        self.orchestrator.patch_applier.apply_patch.assert_called_once()
        self.orchestrator.patch_validator.validate.assert_called_once()

        print("PASS: Successful end-to-end repair.")

    def test_low_confidence_repair_is_blocked(self):
        low_confidence_plan = self.repair_plan.copy()
        low_confidence_plan.update({
            "confidence": 0.33,
            "requires_investigation": True,
            "status": "investigation_required",
        })

        self.orchestrator.repair_planner.generate_plan.return_value = (
            low_confidence_plan
        )

        self.orchestrator.patch_generator.generate_patch.return_value = {
            "status": "blocked",
            "message": "Investigation required.",
        }

        result = self.run_pipeline()

        self.assertEqual(result["status"], "investigation_required")

        self.orchestrator.patch_applier.apply_patch.assert_not_called()
        self.orchestrator.patch_validator.validate.assert_not_called()

        print("PASS: Low-confidence repair blocked.")

    def test_patch_generation_failure(self):
        self.orchestrator.patch_generator.generate_patch.return_value = {
            "status": "error",
            "error": "LLM failed to generate a patch.",
        }

        result = self.run_pipeline()

        self.assertEqual(result["status"], "patch_not_generated")

        self.orchestrator.patch_applier.apply_patch.assert_not_called()
        self.orchestrator.patch_validator.validate.assert_not_called()

        print("PASS: Patch generation failure handled.")

    def test_patch_application_failure(self):
        self.orchestrator.patch_applier.apply_patch.return_value = {
            "success": False,
            "workspace_path": None,
            "applied_files": [],
            "message": "Patch application failed.",
            "error": "Git rejected the patch.",
        }

        result = self.run_pipeline()

        self.assertEqual(
            result["status"],
            "patch_application_failed",
        )

        self.orchestrator.patch_validator.validate.assert_not_called()

        print("PASS: Patch application failure handled.")

    def test_validation_failure(self):
        self.orchestrator.patch_validator.validate.return_value = {
            "status": "failed",
            "exit_code": 1,
            "stdout": "",
            "stderr": "AssertionError",
            "duration": 0.5,
        }

        result = self.run_pipeline()

        self.assertEqual(result["status"], "validation_failed")
        self.assertFalse(result["success"])

        self.assertEqual(
            result["stages"]["patch_validation"]["status"],
            "failed",
        )

        print("PASS: Failed validation handled.")

    def test_no_tests_does_not_mark_repair_validated(self):
        self.orchestrator.patch_validator.validate.return_value = {
            "status": "no_tests",
            "exit_code": None,
            "stdout": "",
            "stderr": "",
            "duration": 0,
        }

        result = self.run_pipeline()

        self.assertEqual(
            result["status"],
            "applied_not_validated",
        )

        self.assertFalse(result["success"])

        print("PASS: No tests does not count as validation.")

    def test_original_repository_remains_unchanged(self):
        result = self.run_pipeline()

        self.assertEqual(
            self.original_file.read_text(encoding="utf-8"),
            self.original_content,
        )

        self.assertFalse(
            result["report"]["original_repository_modified"]
        )

        print("PASS: Original repository remains unchanged.")

    def test_workspace_cleanup(self):
        result = self.run_pipeline()

        self.orchestrator.patch_applier.cleanup_workspace.assert_called_once_with(
            str(self.workspace)
        )

        self.assertEqual(
            result["workspace_cleanup"]["status"],
            "cleaned",
        )

        print("PASS: Temporary workspace cleanup invoked.")

    def test_workspace_preservation_option(self):
        self.orchestrator.keep_workspace = True

        result = self.run_pipeline()

        self.orchestrator.patch_applier.cleanup_workspace.assert_not_called()

        self.assertEqual(
            result["workspace_cleanup"]["status"],
            "preserved",
        )

        print("PASS: Workspace preservation option works.")

    def test_no_candidates_stops_pipeline(self):
        self.orchestrator.bug_localizer.localize_bug.return_value = {
            "total_candidates": 0,
            "call_graph_summary": {},
            "ranked_candidates": [],
        }

        result = self.run_pipeline()

        self.assertEqual(result["status"], "no_candidates")

        self.orchestrator.root_cause_analyzer.analyze.assert_not_called()
        self.orchestrator.patch_generator.generate_patch.assert_not_called()

        print("PASS: Pipeline stops when no candidates are found.")

    def test_empty_code_documents_stop_pipeline(self):
        self.extractor.return_value = {
            "documents": [],
            "total_documents": 0,
            "parse_failures": [],
        }

        result = self.run_pipeline()

        self.assertEqual(result["status"], "no_code_documents")

        self.orchestrator.bug_localizer.localize_bug.assert_not_called()

        print("PASS: Empty code extraction handled.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
