
from pathlib import Path
from typing import Any, Callable

from backend.intelligence.code_document_extractor import (
    extract_code_documents,
)
from backend.intelligence.bug_localizer import BugLocalizer
from backend.intelligence.root_cause_analyzer import RootCauseAnalyzer
from backend.repair.repair_planner import RepairPlanner
from backend.repair.patch_generator import PatchGenerator
from backend.repair.patch_applier import PatchApplier
from backend.validation.patch_validator import PatchValidator


class RepairOrchestrator:
    """
    Coordinates RepoMedic's complete bug diagnosis and repair pipeline.

    Pipeline:
        1. Extract repository code documents
        2. Localize the reported bug
        3. Analyze potential root causes
        4. Generate a repair plan
        5. Generate a proposed patch
        6. Apply the patch to an isolated repository copy
        7. Validate the patched copy

    The original repository is never modified.
    """

    def __init__(
        self,
        llm_callable: Callable | Any | None = None,
        validation_timeout: int = 120,
        patch_timeout: int = 30,
        keep_workspace: bool = False,
    ):
        self.bug_localizer = BugLocalizer()
        self.root_cause_analyzer = RootCauseAnalyzer()
        self.repair_planner = RepairPlanner()

        self.patch_generator = PatchGenerator(
            llm_callable=llm_callable
        )

        self.patch_applier = PatchApplier(
            timeout=patch_timeout
        )

        self.patch_validator = PatchValidator(
            timeout=validation_timeout
        )

        self.keep_workspace = keep_workspace

    @staticmethod
    def _to_dict(result: Any) -> dict:
        """Convert supported result objects into dictionaries."""

        if isinstance(result, dict):
            return result

        if hasattr(result, "to_dict"):
            return result.to_dict()

        raise TypeError(
            f"Expected a dictionary or an object with to_dict(), "
            f"received {type(result).__name__}."
        )

    @staticmethod
    def _normalize_localization(
        localization_result: dict,
    ) -> dict:
        """
        Move call graph evidence to the fields expected by
        RootCauseAnalyzer.

        BugLocalizer stores this evidence inside graph_evidence,
        while RootCauseAnalyzer reads callers and callees directly.
        """

        candidates = localization_result.get(
            "ranked_candidates",
            [],
        )

        for candidate in candidates:
            graph_evidence = candidate.get(
                "graph_evidence",
                {},
            )

            candidate["callers"] = graph_evidence.get(
                "callers",
                [],
            )

            candidate["callees"] = graph_evidence.get(
                "callees",
                [],
            )

        return localization_result

    @staticmethod
    def _adapt_repair_plan(
        repair_plan: dict,
        best_hypothesis: dict,
    ) -> dict:
        """
        Adapt RepairPlanner's output to the input expected
        by PatchGenerator.

        Preserve the original repair plan fields.
        """

        adapted_plan = dict(repair_plan)

        adapted_plan["hypothesis"] = (
            repair_plan.get("root_cause_hypothesis")
            or best_hypothesis.get("hypothesis", "")
        )

        adapted_plan["objective"] = (
            repair_plan.get("repair_objective")
            or repair_plan.get("suggested_approach", "")
        )

        adapted_plan["missing_evidence"] = (
            best_hypothesis.get("missing_evidence", [])
        )

        adapted_plan["supporting_evidence"] = (
            repair_plan.get("supporting_evidence")
            or best_hypothesis.get("supporting_evidence", [])
        )

        adapted_plan["suggested_approach"] = (
            repair_plan.get("suggested_approach", "")
        )

        return adapted_plan

    @staticmethod
    def _stage(
        status: str,
        details: Any = None,
    ) -> dict:
        return {
            "status": status,
            "details": details,
        }

    def run(
        self,
        repo_path: str | Path,
        bug_report: str,
        top_k: int = 10,
        test_command: str | None = None,
        timeout: int | None = None,
    ) -> dict:
        """
        Execute the complete RepoMedic repair pipeline.

        Args:
            repo_path:
                Path to the original Python repository.

            bug_report:
                Description of the bug or unexpected behavior.

            top_k:
                Number of candidate functions to retrieve.

            test_command:
                Optional custom test command.

            timeout:
                Optional validation timeout override.

        Returns:
            A structured dictionary containing all pipeline
            results and the final repair status.
        """

        result = {
            "success": False,
            "status": "started",
            "repository_path": str(repo_path),
            "bug_report": bug_report,
            "stages": {},
            "report": {},
            "workspace": None,
        }

        current_stage = "repository_validation"
        workspace_path = None

        try:
            # --------------------------------------------------
            # STEP 1: VALIDATE REPOSITORY
            # --------------------------------------------------

            original_repo = self.patch_applier.validate_repository(
                repo_path
            )

            result["repository_path"] = str(original_repo)

            # --------------------------------------------------
            # STEP 2: EXTRACT CODE DOCUMENTS
            # --------------------------------------------------

            current_stage = "code_extraction"

            extraction_result = extract_code_documents(
                original_repo
            )

            code_documents = extraction_result.get(
                "documents",
                [],
            )

            result["stages"]["code_extraction"] = self._stage(
                "completed",
                {
                    "total_documents": len(code_documents),
                    "parse_failures": extraction_result.get(
                        "parse_failures",
                        [],
                    ),
                },
            )

            if not code_documents:
                result["status"] = "no_code_documents"
                result["report"]["message"] = (
                    "No Python function documents could be extracted."
                )
                return result

            # --------------------------------------------------
            # STEP 3: BUG LOCALIZATION
            # --------------------------------------------------

            current_stage = "bug_localization"

            localization_result = self.bug_localizer.localize_bug(
                bug_report=bug_report,
                code_documents=code_documents,
                repo_path=original_repo,
                top_k=top_k,
            )

            localization_result = self._normalize_localization(
                localization_result
            )

            candidates = localization_result.get(
                "ranked_candidates",
                [],
            )

            result["stages"]["bug_localization"] = self._stage(
                "completed",
                {
                    "total_candidates": len(candidates),
                    "call_graph_summary": localization_result.get(
                        "call_graph_summary",
                        {},
                    ),
                },
            )

            if not candidates:
                result["status"] = "no_candidates"
                result["report"]["message"] = (
                    "Bug localization did not identify any candidate "
                    "functions. Root cause analysis was not attempted."
                )
                return result

            # --------------------------------------------------
            # STEP 4: ROOT CAUSE ANALYSIS
            # --------------------------------------------------

            current_stage = "root_cause_analysis"

            root_cause_result = self.root_cause_analyzer.analyze(
                bug_report=bug_report,
                localization_result=localization_result,
                code_documents=code_documents,
                top_k=top_k,
            )

            best_hypothesis = root_cause_result.get(
                "best_hypothesis"
            )

            result["stages"]["root_cause_analysis"] = self._stage(
                "completed",
                {
                    "total_hypotheses": root_cause_result.get(
                        "total_hypotheses",
                        len(root_cause_result.get("hypotheses", [])),
                    ),
                    "best_hypothesis": best_hypothesis,
                },
            )

            if not best_hypothesis:
                result["status"] = "no_root_cause"
                result["report"]["message"] = (
                    "Root cause analysis did not produce a usable "
                    "hypothesis. Patch generation was skipped."
                )
                return result

            # --------------------------------------------------
            # STEP 5: REPAIR PLANNING
            # --------------------------------------------------

            current_stage = "repair_planning"

            repair_plan = self.repair_planner.generate_plan(
                repo_path=original_repo,
                root_cause_result=root_cause_result,
            )

            repair_plan = self._to_dict(repair_plan)

            adapted_plan = self._adapt_repair_plan(
                repair_plan,
                best_hypothesis,
            )

            result["stages"]["repair_planning"] = self._stage(
                "completed",
                repair_plan,
            )

            # --------------------------------------------------
            # STEP 6: PATCH GENERATION
            # --------------------------------------------------

            current_stage = "patch_generation"

            patch_generation_result = (
                self.patch_generator.generate_patch(
                    repo_path=original_repo,
                    repair_plan=adapted_plan,
                )
            )

            patch_generation_result = self._to_dict(
                patch_generation_result
            )

            result["stages"]["patch_generation"] = self._stage(
                patch_generation_result.get("status", "unknown"),
                patch_generation_result,
            )

            patch_status = patch_generation_result.get(
                "status",
                "",
            )

            if (
                patch_status != "patch_generated"
                or repair_plan.get("requires_investigation", False)
                or repair_plan.get("status") == "investigation_required"
            ):
                if (
                    repair_plan.get("requires_investigation", False)
                    or repair_plan.get("status") == "investigation_required"
                ):
                    result["status"] = "investigation_required"
                    message = (
                        "The repair plan does not have sufficient "
                        "evidence for a safe automated patch. "
                        "Patch application was skipped."
                    )
                else:
                    result["status"] = "patch_not_generated"
                    message = (
                        "Patch generation did not produce a usable patch. "
                        "Patch application was skipped."
                    )

                result["report"]["message"] = message
                return result

            # Accept the common unified-diff field names.
            unified_diff = (
                patch_generation_result.get("unified_diff")
                or patch_generation_result.get("patch")
                or patch_generation_result.get("diff")
            )

            if not isinstance(unified_diff, str) or not unified_diff.strip():
                result["status"] = "empty_patch"
                result["report"]["message"] = (
                    "Patch generation reported success, but no usable "
                    "unified diff was returned."
                )
                return result

            # --------------------------------------------------
            # STEP 7: APPLY PATCH TO ISOLATED WORKSPACE
            # --------------------------------------------------

            current_stage = "patch_application"

            application_result = self.patch_applier.apply_patch(
                repo_path=original_repo,
                unified_diff=unified_diff,
            )

            application_result = self._to_dict(
                application_result
            )

            result["stages"]["patch_application"] = self._stage(
                "completed" if application_result.get("success") else "failed",
                application_result,
            )

            if not application_result.get("success"):
                result["status"] = "patch_application_failed"
                result["report"]["message"] = (
                    application_result.get("error")
                    or "The patch could not be applied."
                )
                return result

            workspace_path = application_result.get(
                "workspace_path"
            )

            if not workspace_path:
                result["status"] = "invalid_workspace"
                result["report"]["message"] = (
                    "Patch application succeeded but did not return "
                    "a workspace path. Validation cannot proceed."
                )
                return result

            result["workspace"] = {
                "path": workspace_path,
                "applied_files": application_result.get(
                    "applied_files",
                    [],
                ),
            }

            # --------------------------------------------------
            # STEP 8: VALIDATE PATCHED REPOSITORY
            # --------------------------------------------------

            current_stage = "patch_validation"

            validation_result = self.patch_validator.validate(
                workspace_path=workspace_path,
                test_command=test_command,
                timeout=timeout,
            )

            validation_result = self._to_dict(
                validation_result
            )

            validation_status = validation_result.get(
                "status",
                "unknown",
            )

            result["stages"]["patch_validation"] = self._stage(
                validation_status,
                validation_result,
            )

            # --------------------------------------------------
            # STEP 9: FINAL STATUS AND REPORT
            # --------------------------------------------------

            if validation_status == "passed":
                result["success"] = True
                result["status"] = "validated"

                message = (
                    "The proposed patch was applied to an isolated "
                    "repository copy and all validation tests passed."
                )

            elif validation_status == "no_tests":
                result["status"] = "applied_not_validated"

                message = (
                    "The patch was applied successfully, but no tests "
                    "were discovered. The repair cannot be marked "
                    "as validated."
                )

            else:
                result["status"] = "validation_failed"

                message = (
                    "The patch was applied to the isolated workspace, "
                    "but validation did not pass."
                )

            result["report"] = {
                "message": message,
                "target_file": repair_plan.get("target_file"),
                "target_function": repair_plan.get("target_function"),
                "repair_confidence": repair_plan.get("confidence"),
                "repair_strategy": repair_plan.get("repair_strategy"),
                "applied_files": application_result.get(
                    "applied_files",
                    [],
                ),
                "validation_status": validation_status,
                "original_repository_modified": False,
            }

            return result

        except Exception as error:
            result["status"] = "error"
            result["error"] = {
                "stage": current_stage,
                "type": type(error).__name__,
                "message": str(error),
            }

            result["report"]["message"] = (
                f"RepoMedic encountered an error during "
                f"{current_stage}."
            )

            return result

        finally:
            # --------------------------------------------------
            # STEP 10: WORKSPACE CLEANUP
            # --------------------------------------------------

            if workspace_path:
                if self.keep_workspace:
                    result["workspace_cleanup"] = {
                        "status": "preserved",
                        "message": (
                            "Temporary workspace was preserved "
                            "as requested."
                        ),
                    }

                else:
                    try:
                        self.patch_applier.cleanup_workspace(
                            workspace_path
                        )

                        result["workspace_cleanup"] = {
                            "status": "cleaned",
                            "message": (
                                "Temporary workspace was removed."
                            ),
                        }

                    except Exception as cleanup_error:
                        result["workspace_cleanup"] = {
                            "status": "failed",
                            "error": str(cleanup_error),
                        }
