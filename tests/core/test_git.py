"""Tests for core/git.py."""

import subprocess
from pathlib import Path

import pytest

from autosweep.core.git import (
    GitError,
    atomic_commit,
    create_branch,
    get_changed_files,
    get_current_branch,
    has_uncommitted_changes,
    is_git_repo,
    revert_files,
)


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """Create a temporary git repository."""
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"],
        cwd=tmp_path, capture_output=True,
    )
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, capture_output=True)
    # Create initial commit
    (tmp_path / "README.md").write_text("# Test")
    subprocess.run(["git", "add", "."], cwd=tmp_path, capture_output=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=tmp_path, capture_output=True)
    return tmp_path


class TestIsGitRepo:
    def test_valid_repo(self, git_repo: Path):
        assert is_git_repo(git_repo)

    def test_not_a_repo(self, tmp_path: Path):
        assert not is_git_repo(tmp_path)


class TestGetCurrentBranch:
    def test_default_branch(self, git_repo: Path):
        branch = get_current_branch(git_repo)
        assert branch in ("main", "master")


class TestCreateBranch:
    def test_creates_branch(self, git_repo: Path):
        name = create_branch(git_repo, "quality")
        assert name.startswith("autosweep/quality-")
        assert get_current_branch(git_repo) == name


class TestAtomicCommit:
    def test_commits_file(self, git_repo: Path):
        (git_repo / "test.py").write_text("x = 1")
        commit_hash = atomic_commit(git_repo, ["test.py"], "fix: test")
        assert len(commit_hash) >= 7


class TestRevertFiles:
    def test_reverts_changes(self, git_repo: Path):
        readme = git_repo / "README.md"
        readme.write_text("changed")
        revert_files(git_repo, ["README.md"])
        assert readme.read_text() == "# Test"


class TestGetChangedFiles:
    def test_no_changes(self, git_repo: Path):
        assert get_changed_files(git_repo) == []

    def test_modified_file(self, git_repo: Path):
        (git_repo / "README.md").write_text("changed")
        assert "README.md" in get_changed_files(git_repo)


class TestAtomicCommitFailureResets:
    def test_atomic_commit_failure_resets_staging(self, git_repo: Path):
        """When commit fails, staged files should be unstaged."""
        (git_repo / "test.py").write_text("x = 1")
        # Create an empty commit message to force failure
        with pytest.raises(GitError):
            atomic_commit(git_repo, ["test.py"], "")
        # File should no longer be staged
        result = subprocess.run(
            ["git", "diff", "--cached", "--name-only"],
            cwd=git_repo, capture_output=True, text=True,
        )
        assert "test.py" not in result.stdout

    def test_atomic_commit_failure_still_raises(self, git_repo: Path):
        """After cleanup, GitError is still raised."""
        (git_repo / "test.py").write_text("x = 1")
        with pytest.raises(GitError):
            atomic_commit(git_repo, ["test.py"], "")


class TestHasUncommittedChanges:
    def test_clean_repo(self, git_repo: Path):
        assert not has_uncommitted_changes(git_repo)

    def test_dirty_repo(self, git_repo: Path):
        (git_repo / "README.md").write_text("changed")
        assert has_uncommitted_changes(git_repo)
