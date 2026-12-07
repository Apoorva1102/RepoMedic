
import ast
import re
from pathlib import Path


class RootCauseAnalyzer:
    """
    Generates evidence-based root-cause hypotheses from bug reports,
    suspicious function rankings, and repository source code.

    This is a deterministic baseline. Confidence scores are heuristic
    support scores, not calibrated probabilities.
    """

    def __init__(self, max_hypotheses=5):
        self.max_hypotheses = max_hypotheses

    # ---------------------------------------------------------
    # 1. TEXT AND DOCUMENT UTILITIES
    # ---------------------------------------------------------

    @staticmethod
    def tokenize(text):
        """Extract normalized words from text."""

        return set(re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*", text.lower()))

    @staticmethod
    def get_document_name(document):
        return (
            document.get("qualified_name")
            or document.get("function_name")
            or "unknown_function"
        )

    @staticmethod
    def get_source_code(document):
        return document.get("source_code", "") or ""

    @staticmethod
    def get_file_path(document):
        return (
            document.get("file_path")
            or document.get("relative_path")
            or "unknown_file"
        )

    @staticmethod
    def safe_float(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    # ---------------------------------------------------------
    # 2. SOURCE CODE ANALYSIS
    # ---------------------------------------------------------

    def inspect_source_code(self, source_code, bug_report):
        """
        Look for source-level patterns that may explain the report.

        These patterns are clues, not proof of a defect.
        """

        evidence = []

        if not source_code.strip():
            return evidence

        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            return evidence

        report_terms = self.tokenize(bug_report)

        # Detect broad AST traversal in nested-function-related reports.
        nested_scope_terms = {
            "nested",
            "child",
            "children",
            "scope",
            "function",
            "functions",
            "variables",
        }

        if report_terms.intersection(nested_scope_terms):

            for node in ast.walk(tree):

                if not isinstance(node, ast.Call):
                    continue

                if (
                    isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "ast"
                    and node.func.attr == "walk"
                ):
                    evidence.append({
                        "type": "nested_scope_traversal",
                        "description": (
                            "The function uses ast.walk(), which recursively "
                            "visits descendant nodes, including nested functions "
                            "and classes. Check whether those scopes should be "
                            "excluded from the current analysis."
                        ),
                    })

                    break

        # Detect recursive AST traversal through generic visitor methods.
        for node in ast.walk(tree):

            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue

            if node.name in {
                "visit_FunctionDef",
                "visit_AsyncFunctionDef",
            }:
                has_generic_visit = any(
                    isinstance(child, ast.Call)
                    and isinstance(child.func, ast.Attribute)
                    and child.func.attr == "generic_visit"
                    for child in ast.walk(node)
                )

                if has_generic_visit:
                    evidence.append({
                        "type": "visitor_recursive_traversal",
                        "description": (
                            f"{node.name} calls generic_visit(), allowing "
                            "recursive traversal into child AST nodes. "
                            "Verify that nested scopes are handled correctly."
                        ),
                    })

        # Detect mutable default arguments.
        for node in ast.walk(tree):

            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue

            defaults = node.args.defaults + [
                default
                for default in node.args.kw_defaults
                if default is not None
            ]

            for default in defaults:

                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    evidence.append({
                        "type": "mutable_default_argument",
                        "description": (
                            f"Function {node.name} has a mutable default "
                            "argument, which may retain state between calls."
                        ),
                    })

                    break

        return evidence

    # ---------------------------------------------------------
    # 3. CANDIDATE EVIDENCE COLLECTION
    # ---------------------------------------------------------

    def collect_candidate_evidence(
        self,
        candidate,
        bug_report,
        report_analysis,
    ):
        evidence = []

        candidate_name = self.get_document_name(candidate)
        file_path = self.get_file_path(candidate)

        bug_score = self.safe_float(candidate.get("bug_score"))
        final_score = self.safe_float(candidate.get("final_score"))
        retrieval_score = self.safe_float(
            candidate.get("retrieval_score")
            or candidate.get("evidence", {}).get("retrieval")
        )

        # Retrieval evidence.
        if retrieval_score > 0:
            evidence.append({
                "type": "retrieval",
                "description": (
                    f"{candidate_name} has a retrieval similarity score "
                    f"of {retrieval_score:.4f}."
                ),
            })

        # Keyword evidence.
        matched_keywords = candidate.get("matched_keywords", [])

        if matched_keywords:
            evidence.append({
                "type": "keyword_match",
                "description": (
                    "Matched report keywords: "
                    + ", ".join(matched_keywords)
                ),
            })

        # File-path evidence.
        if candidate.get("evidence", {}).get("file_match", 0) > 0:
            evidence.append({
                "type": "file_match",
                "description": (
                    f"The candidate belongs to the file mentioned "
                    f"in the bug report: {file_path}."
                ),
            })

        # Exception evidence.
        if candidate.get("evidence", {}).get("exception_match", 0) > 0:
            evidence.append({
                "type": "exception_match",
                "description": (
                    "The candidate is associated with an exception "
                    "mentioned in the bug report."
                ),
            })

        # Call graph evidence.
        callers = candidate.get("callers", [])
        callees = candidate.get("callees", [])

        if callers:
            evidence.append({
                "type": "call_graph",
                "description": (
                    "Called by: " + ", ".join(callers[:5])
                ),
            })

        if callees:
            evidence.append({
                "type": "call_graph",
                "description": (
                    "Calls: " + ", ".join(callees[:5])
                ),
            })

        # Source-level evidence.
        source_code = self.get_source_code(candidate)

        evidence.extend(
            self.inspect_source_code(source_code, bug_report)
        )

        return {
            "function_name": candidate_name,
            "file_path": file_path,
            "bug_score": bug_score,
            "final_score": final_score,
            "evidence": evidence,
        }

    # ---------------------------------------------------------
    # 4. ADDITIONAL REPOSITORY-WIDE EVIDENCE
    # ---------------------------------------------------------

    def find_additional_evidence(
        self,
        code_documents,
        bug_report,
        existing_names,
    ):
        """
        Search all extracted functions for relevant source patterns.

        This helps find functions that semantic retrieval may have
        ranked too low.
        """

        additional_candidates = []

        for document in code_documents:

            name = self.get_document_name(document)

            if name in existing_names:
                continue

            source_code = self.get_source_code(document)

            source_evidence = self.inspect_source_code(
                source_code,
                bug_report,
            )

            if not source_evidence:
                continue

            additional_candidates.append({
                "function_name": name,
                "file_path": self.get_file_path(document),
                "bug_score": 0.0,
                "final_score": 0.0,
                "evidence": source_evidence,
            })

        return additional_candidates

    # ---------------------------------------------------------
    # 5. HYPOTHESIS GENERATION
    # ---------------------------------------------------------

    def generate_hypothesis(self, candidate, bug_report):
        evidence = candidate["evidence"]

        evidence_types = {
            item["type"] for item in evidence
        }

        hypothesis = (
            "The function may contribute to the reported behavior, "
            "but the available evidence is insufficient to identify "
            "a specific root cause."
        )

        missing_evidence = [
            "A reproducible failing test case",
            "Execution-level evidence showing the incorrect behavior",
            "Verification that the suspected function causes the failure",
        ]

        if "nested_scope_traversal" in evidence_types:

            hypothesis = (
                "The function may recursively traverse nested AST nodes "
                "without isolating child function scopes. This could cause "
                "variables or function calls from nested functions to be "
                "included in the parent function's analysis."
            )

            missing_evidence = [
                "A test containing a parent function and a nested child function",
                "Expected identifiers and function calls for each scope",
                "Confirmation that the traversal includes child-scope nodes",
            ]

        elif "visitor_recursive_traversal" in evidence_types:

            hypothesis = (
                "The AST visitor may recursively traverse child nodes. "
                "Check whether its traversal behavior crosses function "
                "boundaries when processing nested definitions."
            )

            missing_evidence = [
                "A nested-function test case",
                "The expected visitor traversal behavior",
                "Confirmation of which child nodes should be excluded",
            ]

        elif "mutable_default_argument" in evidence_types:

            hypothesis = (
                "A mutable default argument may preserve state between "
                "function calls, potentially causing unexpected behavior."
            )

            missing_evidence = [
                "Repeated calls using the default argument",
                "Evidence that the mutable object changes between calls",
            ]

        return {
            "suspected_function": candidate["function_name"],
            "file_path": candidate["file_path"],
            "hypothesis": hypothesis,
            "supporting_evidence": evidence,
            "missing_evidence": missing_evidence,
        }

    # ---------------------------------------------------------
    # 6. CONFIDENCE SCORING
    # ---------------------------------------------------------

    def calculate_confidence(self, candidate):
        """
        Calculate a heuristic support score from 0 to 1.

        This is NOT a probability that the hypothesis is correct.
        """

        score = 0.0

        score += min(candidate["final_score"], 1.0) * 0.35

        evidence_types = {
            item["type"]
            for item in candidate["evidence"]
        }

        if "keyword_match" in evidence_types:
            score += 0.15

        if "file_match" in evidence_types:
            score += 0.15

        if "exception_match" in evidence_types:
            score += 0.10

        if "call_graph" in evidence_types:
            score += 0.05

        if "nested_scope_traversal" in evidence_types:
            score += 0.20

        if "visitor_recursive_traversal" in evidence_types:
            score += 0.15

        if "mutable_default_argument" in evidence_types:
            score += 0.15

        return round(min(score, 1.0), 4)

    # ---------------------------------------------------------
    # 7. MAIN ROOT CAUSE ANALYSIS PIPELINE
    # ---------------------------------------------------------

    def analyze(
        self,
        bug_report,
        localization_result,
        code_documents,
        top_k=10,
    ):
        """
        Generate ranked root-cause hypotheses.

        Parameters
        ----------
        bug_report : str
            Original natural-language bug report.

        localization_result : dict
            Output returned by BugLocalizer.localize_bug().

        code_documents : list
            Output documents from extract_code_documents().

        top_k : int
            Number of suspicious candidates to inspect.

        Returns
        -------
        dict
            Structured root-cause analysis.
        """

        if not isinstance(bug_report, str) or not bug_report.strip():
            raise ValueError("bug_report must be a non-empty string.")

        if not isinstance(localization_result, dict):
            raise TypeError("localization_result must be a dictionary.")

        if not isinstance(code_documents, list):
            raise TypeError("code_documents must be a list.")

        ranked_candidates = localization_result.get(
            "ranked_candidates", []
        )

        report_analysis = localization_result.get(
            "bug_report_analysis", {}
        )

        inspected_candidates = []

        for candidate in ranked_candidates[:top_k]:

            candidate_data = self.collect_candidate_evidence(
                candidate,
                bug_report,
                report_analysis,
            )

            inspected_candidates.append(candidate_data)

        existing_names = {
            candidate["function_name"]
            for candidate in inspected_candidates
        }

        additional_candidates = self.find_additional_evidence(
            code_documents,
            bug_report,
            existing_names,
        )

        inspected_candidates.extend(additional_candidates)

        hypotheses = []

        for candidate in inspected_candidates:

            hypothesis = self.generate_hypothesis(
                candidate,
                bug_report,
            )

            hypothesis["confidence"] = self.calculate_confidence(
                candidate
            )

            hypotheses.append(hypothesis)

        hypotheses.sort(
            key=lambda item: item["confidence"],
            reverse=True,
        )

        hypotheses = hypotheses[:self.max_hypotheses]

        if hypotheses:
            best_hypothesis = hypotheses[0]
        else:
            best_hypothesis = None

        return {
            "original_bug_report": bug_report,
            "total_candidates_inspected": len(inspected_candidates),
            "total_hypotheses": len(hypotheses),
            "best_hypothesis": best_hypothesis,
            "hypotheses": hypotheses,
            "analysis_notes": [
                "Confidence scores represent heuristic evidence strength, not probabilities.",
                "Retrieval similarity alone does not establish a root cause.",
                "Every hypothesis requires validation against actual program behavior.",
            ],
        }
