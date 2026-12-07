import ast
import difflib
import textwrap

from pathlib import Path
from typing import Any, Callable

class PatchGenerator:
    def __init__(self, llm_callable: Callable[[str],Any] | None=None):
        self.llm_callable = llm_callable

    def read_source_file(self, repo_path: str | Path, file_path: str)-> tuple[Path, str]:
        repo_root = Path(repo_path).resolve()
        target_path = (repo_root / file_path).resolve()

        if not target_path.is_relative_to(repo_root):
            raise ValueError("Target file is outside the repository")
        if not target_path.exists():
            raise FileNotFoundError(f"Target file is not found: {file_path}")
        if target_path.suffix != ".py":
            raise ValueError("Patch Generator currently supports Python files only.")

        source_code = target_path.read_text(encoding="utf-8")
        return target_path, source_code
    def extract_target_function(self, source_code: str, function_location: dict) -> tuple[str, int, int]:
        start_line = function_location.get("start_line")
        end_line = function_location.get("end_line")

        if not isinstance(start_line, int) or not isinstance(end_line, int):
            raise ValueError("Invalid function location in repair plan")

        if start_line<1 or end_line<start_line:
            raise ValueError("Invalid function line range")

        lines = source_code.splitlines(keepends=True)

        if end_line>len(lines):
            raise ValueError("Function line range exceeds source file length")

        original_function = "".join(lines[start_line - 1:end_line])
        return original_function, start_line, end_line

    def build_prompt(self, repair_plan:dict, original_function: str)-> str:
        target_function = repair_plan.get("target_function" , "unknown")
        hypothesis = repair_plan.get("hypothesis", "No hypothesis provided")
        supporting_evidence = repair_plan.get("supporting_evidence", [])
        missing_evidence = repair_plan.get("missing_evidence",[])
        objective = repair_plan.get("objective", "fix the suspected behaviour")
        suggested_approach = repair_plan.get("suggested_approach", [])
        constraints = repair_plan.get("constraints" , [])
        return f"""
        You are an expert Python software engineer.

Your task is to propose a minimal and evidence-supported
correction to a Python function.

TARGET FUNCTION:
{target_function}

REPAIR HYPOTHESIS:
{hypothesis}

SUPPORTING EVIDENCE:
{supporting_evidence}

MISSING EVIDENCE:
{missing_evidence}

REPAIR OBJECTIVE:
{objective}

SUGGESTED APPROACH:
{suggested_approach}

CONSTRAINTS:
{constraints}

ORIGINAL FUNCTION:

{original_function}

INSTRUCTIONS:

1. Preserve the original function name.
2. Preserve its function signature.
3. Make the smallest reasonable correction.
4. Do not refactor unrelated code.
5. Do not invent dependencies or undefined variables.
6. Preserve existing behavior wherever possible.
7. Do not modify unrelated functions.
8. Do not add explanations or markdown.
9. Return the COMPLETE replacement function.
10. Return valid Python code only.

If the evidence does not justify a specific correction,
return the original function unchanged.  
"""

    def generate_replacement(self, prompt: str)-> str:
        if self.llm_callable is None: 
            raise RuntimeError("No LLM provider configured" "Pass an LLM callable when initializing PatchGenerator")
        if callable(self.llm_callable):
            response = self.llm_callable(prompt)
        elif hasattr(self.llm_callable, "invoke"):
            response = self.llm_callable.invoke(prompt)
        else: 
            raise TypeError("LLM provider must be callable or expose an invoke() method")
        if hasattr(response, "content"):
            response = response.content 
        if not isinstance(response, str):
            raise TypeError("LLM response must contain python code as a string")
        return response.strip()

    def clean_generated_code(self, generated_code: str)-> str:
        generated_code = generated_code.strip()

        if generated_code.startswith("``"):
            lines = generated_code.splitlines()

            if lines[-1].strip() == "``":
                lines = lines[1:-1]

            generated_code = "\n".join(lines)
        return textwrap.dedent(generated_code).strip()

    def validate_replacement(self, original_function: str, replacement_function: str, target_function: str) -> dict:
        try:
            original_tree = ast.parse(textwrap.dedent(original_function))
            replacement_tree = ast.parse(replacement_function)
        except SyntaxError as error:
            raise ValueError(f"Generated code contains invalid Python syntax: {error}")

        function_name = target_function.split(".")[-1]
        original_nodes = [node for node in ast.walk(original_tree)
                          if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                          and node.name == function_name]

        replacement_nodes = [node for node in ast.walk(replacement_tree) 
                             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                             and node.name == function_name]

        if not original_nodes:
            raise ValueError("Could not identify the original target function")
        if len(replacement_nodes) != 1:
            raise ValueError("Generated code must contain exactly  one target function")
        original_node = original_nodes[0]
        replacement_node = replacement_nodes[0]

        if type(original_node) is not type(replacement_node):
            raise ValueError("Generated code changed the function type" "(synchronous/asynchronous).")
        original_signature = ast.dump(original_node.args, include_attributes=False)

        replacement_signature = ast.dump(replacement_node.args, include_attributes=False)

        if original_signature!= replacement_signature:
            raise ValueError("Generated code changed the function signature")

        return {
            "syntax_valid": True,
            "function_name_valid": True,
            "signature_preserved": True
        }

    def build_modified_source(self, source_code: str, replacement_function: str, start_line: int, end_line: int) -> str:
        lines = source_code.splitlines(keepends=True)
        original_lines = lines[start_line-1:end_line]
        original_indent = len(original_lines[0])-len(original_lines[0].lstrip())

        indentation = " " * original_indent
        replacement_lines = replacement_function.splitlines()

        indented_replacement = [indentation + line if line.strip() else "" for line in replacement_lines]
        replacement_text = "\n".join(indented_replacement)+"\n"

        modified_lines = (lines[:start_line-1]+[replacement_text]+lines[end_line:])

        modified_source = "".join(modified_lines)

        try: ast.parse(modified_source)
        except SyntaxError as error:
            raise ValueError(f"Complete modified file contains invalid syntax: {error}")
        return modified_source
    def generate_diff(self, original_source: str, modified_source: str, file_path: str) -> str:
        diff = difflib.unified_diff(
            original_source.splitlines(keepends=True),
            modified_source.splitlines(keepends=True),
            fromfile=f"a/{file_path}",
            tofile=f"b/{file_path}"
        )
        return "".join(diff)

    def generate_patch(self, repo_path: str | Path, repair_plan: dict) -> dict:
        if not isinstance(repair_plan, dict):
            raise TypeError("Repair plan must be a dictionary")
        if repair_plan.get("requires_investigation", False):
            return {
               "status": "blocked",
                "reason": (
                    "Repair plan requires further investigation. "
                    "Patch generation has been prevented."
                ),
                "requires_manual_review": True 
            }

        if repair_plan.get("status") == "investigation_required":
            return {
                "status": "blocked",
                "reason": (
                    "Insufficient evidence to generate a reliable patch."
                ),
                "requires_manual_review": True
            }
        target_file = repair_plan.get("target_file")
        target_function = repair_plan.get("target_function")
        function_location = repair_plan.get("function_location")

        if not target_file or not target_function:
            raise ValueError(
                "Repair plan is missing target file or function."
            )
        if not isinstance(function_location, dict):
            raise ValueError(
                "Repair plan is missing function location."
            )

        target_path, original_source = self.read_source_file(
            repo_path,
            target_file
        )

        original_function, start_line, end_line = (
            self.extract_target_function(
                original_source,function_location)
        )

        prompt = self.build_prompt(
            repair_plan,
            original_function
        )

        generated_code = self.generate_replacement(
            prompt
        )

        replacement_function = self.clean_generated_code(
            generated_code
        )

        validation = self.validate_replacement(
            original_function,
            replacement_function,
            target_function
        )

        modified_source = self.build_modified_source(
            original_source,
            replacement_function,
            start_line,
            end_line
        )

        patch = self.generate_diff(
            original_source,
            modified_source,
            target_file
        )

        if not patch:
            return {
                "status": "no_change",
                "target_file": target_file,
                "target_function": target_function,
                "reason": (
                    "The generated function is identical to the original."
                ),
                "requires_manual_review": True
            }

        return {
            "status": "patch_generated",
            "target_file": target_file,
            "target_function": target_function,
            "absolute_target_path": str(target_path),
            "original_function": original_function,
            "proposed_function": replacement_function,
            "unified_diff": patch,
            "validation": validation,
            "modified_source_syntax_valid": True,
            "confidence": repair_plan.get("confidence"),
            "requires_manual_review": True,
            "applied": False
        }
