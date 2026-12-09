import re
import shutil
import subprocess
import tempfile

from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

@dataclass
class PatchApplicationResult:
    success: bool
    workspace_path: str | None=None
    applied_files: list[str] = field(default_factory=list)
    message: str = ""
    error: str | None=None 

    def to_dict(self) -> dict[str,Any]:
        return {
            "success" : self.success,
            "workspace_path" : self.workspace_path,
            "applied_files": self.applied_files,
            "message": self.message,
            "error": self.error
        }

class PatchApplier:
    #dont modify og repository
    IGNORED_DIRECTORIES  = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".idea",
        ".pytest_cache",
    }

    def __init__(self, timeout: int=30):
        self.timeout = timeout 

    def validate_repository(self, repo_path: str | Path) -> Path:
        repo_path = Path(repo_path).resolve()

        if not repo_path.exists():
            raise FileNotFoundError(f"repository doesnt exist : {repo_path}")

        if not repo_path.is_dir():
            raise NotADirectoryError(f"repository path is not a directory: {repo_path}")

        return repo_path

    def extract_changed_files(self, unified_diff: str, repo_path: Path) -> list[str]:
        if not unified_diff or not unified_diff.strip():
            raise ValueError("unified diff is empty")
        changed_files = []

        for line in unified_diff.splitlines():
            if not line.startswith("--- "):
                continue 
            raw_path = line[4:].split("\t",1)[0].strip()

            if raw_path == "/dev/null":
                raise ValueError("file creation or deleteion patches are not supported")
            if not raw_path.startswith("a/"):
                raise ValueError(f"Unexpected original file path: {raw_path}")

            relative_path = raw_path[2:]

            if not relative_path:
                raise ValueError("empty file path in patch")

            if "\\" in relative_path:
                raise ValueError("backslashes not allowed in patch paths")

            posix_path = PurePosixPath(relative_path)
            windows_path = PureWindowsPath(relative_path)

            if (
                posix_path.is_absolute() or windows_path.is_absolute() or windows_path.drive or ".." in posix_path.parts or "." in posix_path.parts
            ):
                raise ValueError(f"unsafe file path detected: {relative_path}")

            target = (repo_path/Path(*posix_path.parts)).resolve()

            try: target.relative_to(repo_path)
            except ValueError:
                raise ValueError(f"patch attempts to access an external file: {relative_path}")
            if not target.exists():
                raise FileNotFoundError(f"target file doesnt exist: {relative_path}")
            if not target.is_file():
                raise ValueError(f"Patch target is not a regular file: {relative_path}")

            if target.is_symlink():
                raise ValueError(f"symbolic link targets are not supported: {relative_path}")

            changed_files.append(relative_path)

        if not changed_files:
            raise ValueError("no valid file changes found in unified diff")
        return list(dict.fromkeys(changed_files))

    def create_workspace(self, repo_path: Path) -> Path:
        workspace_root = Path(tempfile.mkdtemp(prefix = "repomedic_patch_"))
        workspace_repo = workspace_root / "repository"

        def ignore_directories(directory, names):
            return {name for name in names if name in self.IGNORED_DIRECTORIES}

        try: shutil.copytree(repo_path, workspace_repo, ignore=ignore_directories, symlinks=False)

        except Exception:
            shutil.rmtree(workspace_root, ignore_errors=True)
            raise 

        return workspace_repo

    def apply_unified_diff(
        self,
        workspace_path: Path,
        unified_diff: str,
    ) -> None:

        git_command = shutil.which("git")

        if git_command is None:
            raise RuntimeError(
                "Git executable was not found. "
                "Install Git and ensure it is available in PATH."
            )

        patch_file = workspace_path.parent / "generated.patch"

        try:
            patch_file.write_text(
                unified_diff,
                encoding="utf-8",
            )

            check_command = [
                git_command,
                "apply",
                "--check",
                "--whitespace=nowarn",
                "-p1",
                str(patch_file),
            ]

            check_result = subprocess.run(
                check_command,
                cwd=workspace_path,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )

            if check_result.returncode != 0:
                raise RuntimeError(
                    "Patch validation failed: "
                    + (
                        check_result.stderr.strip()
                        or check_result.stdout.strip()
                        or "Git rejected the patch."
                    )
                )

            apply_command = [
                git_command,
                "apply",
                "--whitespace=nowarn",
                "-p1",
                str(patch_file),
            ]

            apply_result = subprocess.run(
                apply_command,
                cwd=workspace_path,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )

            if apply_result.returncode != 0:
                raise RuntimeError(
                    "Patch application failed: "
                    + (
                        apply_result.stderr.strip()
                        or apply_result.stdout.strip()
                        or "Git could not apply the patch."
                    )
                )

        finally:
            patch_file.unlink(missing_ok=True)

    def apply_patch(
        self,
        repo_path: str | Path,
        unified_diff: str,
    ) -> PatchApplicationResult:

        workspace_path = None

        try:
            original_repo = self.validate_repository(repo_path)

            changed_files = self.extract_changed_files(
                unified_diff,
                original_repo,
            )

            workspace_path = self.create_workspace(
                original_repo
            )

            self.apply_unified_diff(
                workspace_path,
                unified_diff,
            )

            # Confirm that every target still exists after application.
            for relative_path in changed_files:
                patched_file = workspace_path / relative_path

                if not patched_file.is_file():
                    raise RuntimeError(
                        f"Expected patched file is missing: "
                        f"{relative_path}"
                    )

            return PatchApplicationResult(
                success=True,
                workspace_path=str(workspace_path),
                applied_files=changed_files,
                message=(
                    "Patch successfully applied to the isolated "
                    "repository copy. Original repository remains unchanged."
                ),
            )

        except Exception as error:

            if workspace_path and workspace_path.exists():
                shutil.rmtree(
                    workspace_path.parent,
                    ignore_errors=True,
                )

            return PatchApplicationResult(
                success=False,
                message="Patch application failed.",
                error=str(error),
            )


    def cleanup_workspace(
        self,
        workspace_path: str | Path,
    ) -> None:

        workspace_path = Path(workspace_path).resolve()

        if not workspace_path.exists():
            return

        if not workspace_path.name == "repository":
            raise ValueError(
                "Invalid workspace path. Expected a repository directory."
            )

        workspace_root = workspace_path.parent

        if not workspace_root.name.startswith("repomedic_patch_"):
            raise ValueError(
                "Refusing to remove a directory outside a RepoMedic workspace."
            )

        shutil.rmtree(workspace_root)
  