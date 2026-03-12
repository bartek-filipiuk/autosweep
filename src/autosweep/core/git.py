"""Git operations for autosweep — branch, commit, revert."""

from __future__ import annotations

import contextlib
import logging
import subprocess
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

PROTECTED_BRANCHES = {"main", "master"}


class GitError(Exception):
    pass


def _run_git(args: list[str], cwd: Path) -> str:
    """Run a git command, return stdout. Raises GitError on failure."""
    cmd = ["git", *args]
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired as e:
        raise GitError(f"Git command timed out: {cmd}") from e

    if result.returncode != 0:
        raise GitError(f"Git command failed: {cmd}\n{result.stderr.strip()}")

    return result.stdout.strip()


def is_git_repo(path: Path) -> bool:
    """Check if path is inside a git repository."""
    try:
        _run_git(["rev-parse", "--git-dir"], cwd=path)
        return True
    except GitError:
        return False


def get_current_branch(repo: Path) -> str:
    return _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=repo)


def create_branch(repo: Path, mode: str) -> str:
    """Create and checkout a new autosweep branch. Returns branch name."""
    current = get_current_branch(repo)
    if current in PROTECTED_BRANCHES:
        date_str = datetime.now().strftime("%Y-%m-%d")
        branch_name = f"autosweep/{mode}-{date_str}"
    else:
        branch_name = f"autosweep/{mode}-{datetime.now().strftime('%Y-%m-%d')}"

    try:
        _run_git(["checkout", "-b", branch_name], cwd=repo)
    except GitError:
        # Branch may already exist, try switching to it
        _run_git(["checkout", branch_name], cwd=repo)

    log.info("Created branch: %s", branch_name)
    return branch_name


def atomic_commit(repo: Path, files: list[str], message: str) -> str:
    """Stage specific files and commit. Returns commit hash.

    If commit fails, staged files are reset (best-effort) before re-raising.
    """
    for f in files:
        _run_git(["add", f], cwd=repo)
    try:
        _run_git(["commit", "-m", message], cwd=repo)
    except GitError:
        # Best-effort: unstage files so repo isn't left dirty
        with contextlib.suppress(GitError):
            _run_git(["reset", "HEAD", *files], cwd=repo)
        raise
    commit_hash = _run_git(["rev-parse", "--short", "HEAD"], cwd=repo)
    log.info("Committed %s: %s", commit_hash, message)
    return commit_hash


def revert_files(repo: Path, files: list[str]) -> None:
    """Revert specific files to their last committed state."""
    for f in files:
        _run_git(["checkout", "HEAD", "--", f], cwd=repo)
    log.info("Reverted %d file(s)", len(files))


def get_changed_files(repo: Path) -> list[str]:
    """Get list of modified (unstaged) files."""
    output = _run_git(["diff", "--name-only"], cwd=repo)
    if not output:
        return []
    return output.splitlines()


def has_uncommitted_changes(repo: Path) -> bool:
    """Check if there are uncommitted changes."""
    output = _run_git(["status", "--porcelain"], cwd=repo)
    return bool(output)
