import ast
from pathlib import Path


class RepairPlanner:
    """
    Converts root-cause hypotheses into structured repair plans.

    This component does not modify source code.
    It only prepares a repair strategy for the Patch Generator.
    """

    def __init__(self):
        self.supported_strategies = {
            "nested_scope_traversal",
            "visitor_recursive_traversal",
            "mutable_default_argument",
            "generic"
        }

    # --------------------------------------------------
    # 1. SOURCE FILE UTILITIES
    # --------------------------------------------------

    @staticmethod
    def normalize_path(file_path):
        return str(file_path).replace("\\", "/")

    @staticmethod
    def read_source_file(repo_path, file_path):

        root = Path(repo_path).resolve()
        target = (root / file_path).resolve()

        # Prevent paths from escaping the repository.
        if not target.is_relative_to(root):
            raise ValueError(
                "Target file must be inside the repository."
            )

        if not target.exists():
            raise FileNotFoundError(
                f"Source file not found: {target}"
            )

        if not target.is_file():
            raise ValueError(
                f"Target path is not a file: {target}"
            )

        return target.read_text(encoding="utf-8")

    # --------------------------------------------------
    # 2. FIND SUSPECTED FUNCTION
    # --------------------------------------------------

    @staticmethod
    def find_function(source_code, function_name):

        try:
            tree = ast.parse(source_code)
        except SyntaxError as error:
            raise ValueError(
                f"Cannot parse target source file: {error}"
            )

        matches = []

        class FunctionVisitor(ast.NodeVisitor):

            def __init__(self):
                self.class_stack = []
                self.function_stack = []

            def visit_ClassDef(self, node):
                self.class_stack.append(node.name)

                for child in node.body:
                    self.visit(child)

                self.class_stack.pop()

            def visit_FunctionDef(self, node):
                self._visit_function(node)

            def visit_AsyncFunctionDef(self, node):
                self._visit_function(node)

            def _visit_function(self, node):

                qualified_parts = (
                    self.class_stack + self.function_stack + [node.name]
                )

                qualified_name = ".".join(qualified_parts)

                if (
                    node.name == function_name
                    or qualified_name == function_name
                    or function_name.endswith("." + qualified_name)
                ):
                    matches.append({
                        "name": node.name,
                        "qualified_name": qualified_name,
                        "start_line": node.lineno,
                        "end_line": node.end_lineno,
                        "source_code": "\n".join(
                            source_code.splitlines()[
                                node.lineno - 1:node.end_lineno
                            ]
                        )
                    })

                self.function_stack.append(node.name)

                for child in node.body:
                    self.visit(child)

                self.function_stack.pop()

        visitor = FunctionVisitor()
        visitor.visit(tree)

        return matches

    # --------------------------------------------------
    # 3. IDENTIFY REPAIR STRATEGY
    # --------------------------------------------------

    @staticmethod
    def identify_strategy(hypothesis):

        evidence = hypothesis.get(
            "supporting_evidence", []
        )

        evidence_types = {
            item.get("type")
            for item in evidence
        }

        if "nested_scope_traversal" in evidence_types:
            return "nested_scope_traversal"

        if "visitor_recursive_traversal" in evidence_types:
            return "visitor_recursive_traversal"

        if "mutable_default_argument" in evidence_types:
            return "mutable_default_argument"

        return "generic"

    # --------------------------------------------------
    # 4. BUILD REPAIR INSTRUCTIONS
    # --------------------------------------------------

    @staticmethod
    def build_repair_instructions(strategy):

        instructions = {
            "nested_scope_traversal": {
                "objective": (
                    "Prevent nested functions and classes from "
                    "contributing identifiers or calls to the "
                    "parent function's analysis."
                ),
                "suggested_approach": [
                    "Inspect recursive AST traversal.",
                    "Identify traversal boundaries for function scopes.",
                    "Exclude nested function and class definitions "
                    "from the current scope's collected information.",
                    "Preserve traversal of ordinary statements and expressions."
                ]
            },

            "visitor_recursive_traversal": {
                "objective": (
                    "Ensure AST visitor traversal respects nested "
                    "function scope boundaries."
                ),
                "suggested_approach": [
                    "Inspect visit_FunctionDef and visit_AsyncFunctionDef.",
                    "Determine whether generic_visit traverses nested scopes.",
                    "Implement explicit scope-aware traversal if required.",
                    "Preserve traversal of relevant child statements."
                ]
            },

            "mutable_default_argument": {
                "objective": (
                    "Prevent mutable state from being unintentionally "
                    "shared across function calls."
                ),
                "suggested_approach": [
                    "Replace mutable default arguments with None.",
                    "Initialize the mutable object inside the function.",
                    "Preserve the existing function interface where possible."
                ]
            },

            "generic": {
                "objective": (
                    "Investigate the suspected function and implement "
                    "the smallest evidence-supported correction."
                ),
                "suggested_approach": [
                    "Inspect the suspected function.",
                    "Trace relevant callers and callees.",
                    "Identify the incorrect behavior.",
                    "Propose a minimal correction."
                ]
            }
        }

        return instructions.get(
            strategy,
            instructions["generic"]
        )

    # --------------------------------------------------
    # 5. BUILD VALIDATION PLAN
    # --------------------------------------------------

    @staticmethod
    def build_validation_plan(strategy):

        common_tests = [
            "Run existing unit tests.",
            "Run relevant integration tests.",
            "Check that unrelated functionality remains unchanged."
        ]

        strategy_tests = {
            "nested_scope_traversal": [
                "Test a parent function containing a nested child function.",
                "Verify parent identifiers exclude child-only variables.",
                "Verify parent calls exclude calls made only by the child.",
                "Verify the child function's own identifiers and calls remain intact.",
                "Test multiple nesting levels."
            ],

            "visitor_recursive_traversal": [
                "Test nested synchronous functions.",
                "Test nested asynchronous functions.",
                "Verify visitor traversal respects scope boundaries.",
                "Verify ordinary statements are still traversed."
            ],

            "mutable_default_argument": [
                "Call the function repeatedly without specifying the argument.",
                "Verify mutable state is not shared unexpectedly.",
                "Test explicitly supplied mutable arguments."
            ],

            "generic": [
                "Create a reproducible failing test.",
                "Verify the original failure before applying the patch.",
                "Verify the corrected behavior after applying the patch."
            ]
        }

        return {
            "targeted_tests": strategy_tests.get(
                strategy,
                strategy_tests["generic"]
            ),
            "regression_tests": common_tests
        }

    # --------------------------------------------------
    # 6. GENERATE REPAIR PLAN
    # --------------------------------------------------

    def generate_plan(
        self,
        repo_path,
        root_cause_result
    ):

        if not isinstance(root_cause_result, dict):
            raise TypeError(
                "root_cause_result must be a dictionary."
            )

        hypothesis = root_cause_result.get(
            "best_hypothesis"
        )

        if not hypothesis:
            raise ValueError(
                "No root-cause hypothesis is available."
            )

        file_path = hypothesis.get("file_path")
        function_name = hypothesis.get("suspected_function")

        if not file_path or not function_name:
            raise ValueError(
                "Hypothesis must contain file_path and suspected_function."
            )

        file_path = self.normalize_path(file_path)

        source_code = self.read_source_file(
            repo_path,
            file_path
        )

        function_matches = self.find_function(
            source_code,
            function_name
        )

        if not function_matches:
            raise ValueError(
                f"Could not locate function '{function_name}' "
                f"in {file_path}."
            )

        # Prefer exact qualified-name match.
        matching_function = next(
            (
                item
                for item in function_matches
                if item["qualified_name"] == function_name
            ),
            function_matches[0]
        )

        strategy = self.identify_strategy(
            hypothesis
        )

        instructions = self.build_repair_instructions(
            strategy
        )

        validation_plan = self.build_validation_plan(
            strategy
        )

        confidence = float(
            hypothesis.get("confidence", 0.0)
        )

        confidence = max(
            0.0,
            min(confidence, 1.0)
        )

        # Low-confidence hypotheses require investigation first.
        requires_investigation = confidence < 0.5

        repair_plan = {
            "target_file": file_path,
            "target_function": matching_function["qualified_name"],
            "function_location": {
                "start_line": matching_function["start_line"],
                "end_line": matching_function["end_line"]
            },
            "original_function": matching_function["source_code"],
            "root_cause_hypothesis": hypothesis["hypothesis"],
            "supporting_evidence": hypothesis.get(
                "supporting_evidence", []
            ),
            "confidence": confidence,
            "repair_strategy": strategy,
            "repair_objective": instructions["objective"],
            "suggested_approach": instructions["suggested_approach"],
            "validation_plan": validation_plan,
            "constraints": [
                "Do not modify unrelated files.",
                "Preserve existing public function signatures.",
                "Avoid unnecessary refactoring.",
                "Preserve existing behavior outside the reported bug.",
                "Do not apply a patch without validation."
            ],
            "requires_investigation": requires_investigation,
            "status": (
                "investigation_required"
                if requires_investigation
                else "ready_for_patch_generation"
            )
        }

        return repair_plan
