import importlib.util
import os
import subprocess
import sys
import time

from dataclasses import dataclass, field 
from pathlib import Path 
from typing import Any, Sequence 

@dataclass
class ValidationResult:
    status: str
    success: bool
    workspace_path: str
    command: list[str] = field(default_factory=list)
    exit_code: int | None = None 
    stdout: str = ""
    stderr: str = ""
    duration: float = 0.0
    discovered_test_files: list[str] = field(default_factory=list)
    message: str=""
    error: str | None = None 

    def to_dict(self) -> dict[str, Any]:
        return {
            "status" : self.status,
            "success"  : self.success,
            "workspace_path" : self.workspace_path,
            "command" : self.command,
            "exit_code": self.exit_code,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "duration": self.duration,
            "discovered_test_files" : self.discovered_test_files,
            "message": self.message,
            "error": self.error 
        }

class PatchValidator:
    IGNORED_DIRECTORIES = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".idea",
        ".pytest_cache",
        "dist",
        "build",
    }

    def __init__(self, timeout: int = 120):
        if timeout <= 0:
            raise ValueError("Timeout must be greater than zero.")

        self.timeout = timeout

    def validate_workspace(
        self,
        workspace_path: str | Path,
    ) -> Path:

        workspace_path = Path(workspace_path).resolve()

        if not workspace_path.exists():
            raise FileNotFoundError(
                f"Workspace does not exist: {workspace_path}"
            )

        if not workspace_path.is_dir():
            raise NotADirectoryError(
                f"Workspace is not a directory: {workspace_path}"
            )

        if workspace_path.name != "repository":
            raise ValueError(
                "Invalid workspace. Expected a repository directory."
            )

        if not workspace_path.parent.name.startswith(
            "repomedic_patch_"
        ):
            raise ValueError(
                "Workspace is not inside a RepoMedic temporary directory."
            )

        return workspace_path

    def discover_test_files(
        self,
        workspace_path: Path,
    ) -> list[str]:

        discovered_files = []

        for root, directories, files in os.walk(
            workspace_path,
            followlinks=False,
        ):

            directories[:] = [
                directory
                for directory in directories
                if directory not in self.IGNORED_DIRECTORIES
                and not (Path(root) / directory).is_symlink()
            ]

            for filename in files:

                if not filename.endswith(".py"):
                    continue

                if (
                    filename.startswith("test_")
                    or filename.endswith("_test.py")
                ):

                    full_path = Path(root) / filename

                    relative_path = full_path.relative_to(
                        workspace_path
                    )

                    discovered_files.append(
                        relative_path.as_posix()
                    )

        return sorted(discovered_files)

    def build_test_command(
        self,
        test_command: Sequence[str] | None = None,
    ) -> list[str]:

        if test_command is not None:

            if isinstance(test_command, (str, bytes)):
                raise TypeError(
                    "Custom test command must be a sequence of "
                    "arguments, not a single string."
                )

            command = list(test_command)

            if not command:
                raise ValueError(
                    "Custom test command cannot be empty."
                )

            if not all(
                isinstance(argument, str) and argument
                for argument in command
            ):
                raise ValueError(
                    "Every test command argument must be a "
                    "non-empty string."
                )

            if any("\x00" in argument for argument in command):
                raise ValueError(
                    "Test command contains an invalid null character."
                )

            return command

        if importlib.util.find_spec("pytest") is not None:

            return [
                sys.executable,
                "-m",
                "pytest",
                "-q",
            ]

        return [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-v",
        ]

    @staticmethod
    def decode_output(output: str | bytes | None) -> str:

        if output is None:
            return ""

        if isinstance(output, bytes):
            return output.decode(
                "utf-8",
                errors="replace",
            )

        return output

    def run_tests(
        self,
        workspace_path: Path,
        command: list[str],
        timeout: int,
        discovered_files: list[str],
    ) -> ValidationResult:

        start_time = time.perf_counter()

        try:

            process = subprocess.run(
                command,
                cwd=workspace_path,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
                shell=False,
            )

            duration = time.perf_counter() - start_time

            if process.returncode == 0:

                return ValidationResult(
                    status="passed",
                    success=True,
                    workspace_path=str(workspace_path),
                    command=command,
                    exit_code=process.returncode,
                    stdout=process.stdout,
                    stderr=process.stderr,
                    duration=round(duration, 3),
                    discovered_test_files=discovered_files,
                    message="All executed tests passed.",
                )

            return ValidationResult(
                status="failed",
                success=False,
                workspace_path=str(workspace_path),
                command=command,
                exit_code=process.returncode,
                stdout=process.stdout,
                stderr=process.stderr,
                duration=round(duration, 3),
                discovered_test_files=discovered_files,
                message="One or more tests failed.",
            )

        except subprocess.TimeoutExpired as error:

            duration = time.perf_counter() - start_time

            return ValidationResult(
                status="timeout",
                success=False,
                workspace_path=str(workspace_path),
                command=command,
                stdout=self.decode_output(error.stdout),
                stderr=self.decode_output(error.stderr),
                duration=round(duration, 3),
                discovered_test_files=discovered_files,
                message="Test execution exceeded the allowed timeout.",
                error=f"Execution timed out after {timeout} seconds.",
            )

        except FileNotFoundError as error:

            duration = time.perf_counter() - start_time

            return ValidationResult(
                status="error",
                success=False,
                workspace_path=str(workspace_path),
                command=command,
                duration=round(duration, 3),
                discovered_test_files=discovered_files,
                message="Test execution command could not be found.",
                error=str(error),
            )

        except Exception as error:

            duration = time.perf_counter() - start_time

            return ValidationResult(
                status="error",
                success=False,
                workspace_path=str(workspace_path),
                command=command,
                duration=round(duration, 3),
                discovered_test_files=discovered_files,
                message="Unexpected error during test execution.",
                error=str(error),
            )

    def validate(
        self,
        workspace_path: str | Path,
        test_command: Sequence[str] | None = None,
        timeout: int | None = None,
    ) -> ValidationResult:

        workspace = self.validate_workspace(
            workspace_path
        )

        execution_timeout = (
            self.timeout if timeout is None else timeout
        )

        if execution_timeout <= 0:
            raise ValueError(
                "Timeout must be greater than zero."
            )

        discovered_files = self.discover_test_files(
            workspace
        )

        # No custom command and no discovered tests.
        if test_command is None and not discovered_files:

            return ValidationResult(
                status="no_tests",
                success=False,
                workspace_path=str(workspace),
                discovered_test_files=[],
                message=(
                    "No Python test files were discovered. "
                    "Automatic validation was not performed."
                ),
            )

        try:

            command = self.build_test_command(
                test_command
            )

        except Exception as error:

            return ValidationResult(
                status="error",
                success=False,
                workspace_path=str(workspace),
                discovered_test_files=discovered_files,
                message="Could not construct the test command.",
                error=str(error),
            )

        return self.run_tests(
            workspace_path=workspace,
            command=command,
            timeout=execution_timeout,
            discovered_files=discovered_files,
        )

