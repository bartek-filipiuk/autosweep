"""Tests for core/loop.py."""

from pathlib import Path
from unittest.mock import MagicMock

from autosweep.core.loop import AutoresearchLoop, LoopConfig
from autosweep.core.metrics import MetricSnapshot
from autosweep.languages.base import RunResult
from autosweep.llm.base import Fix, Suggestion


class TestAutoresearchLoop:
    def _make_loop(self, tmp_path: Path) -> tuple[AutoresearchLoop, MagicMock, MagicMock]:
        plugin = MagicMock()
        llm = MagicMock()
        config = LoopConfig(repo=tmp_path, budget=3)
        loop = AutoresearchLoop(config, plugin, llm)
        return loop, plugin, llm

    def test_empty_metrics_stops(self, tmp_path: Path):
        loop, plugin, llm = self._make_loop(tmp_path)
        plugin.run_scanners.return_value = MetricSnapshot()

        history = loop.run()
        assert history.total_count == 0

    def test_all_zero_stops(self, tmp_path: Path):
        loop, plugin, llm = self._make_loop(tmp_path)
        plugin.run_scanners.return_value = MetricSnapshot({"errors": 0})

        history = loop.run()
        assert history.total_count == 0

    def test_successful_experiment(self, tmp_path: Path):
        # Need a git repo for atomic_commit
        import subprocess
        subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "t@t.com"],
            cwd=tmp_path, capture_output=True,
        )
        subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, capture_output=True)
        (tmp_path / "foo.py").write_text("x = 1\nimport os\n")
        subprocess.run(["git", "add", "."], cwd=tmp_path, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, capture_output=True)

        loop, plugin, llm = self._make_loop(tmp_path)
        loop.config.budget = 1

        # Baseline has errors
        plugin.run_scanners.side_effect = [
            MetricSnapshot({"errors": 2}),  # baseline (in run)
            MetricSnapshot({"errors": 1}),  # after fix
        ]
        plugin.run_tests.return_value = RunResult(passed=True)

        llm.analyze_issues.return_value = Suggestion(
            file="foo.py", issue="unused import", reasoning="", priority=1
        )
        llm.generate_fix.return_value = Fix(
            file="foo.py",
            original="import os\n",
            replacement="",
            reasoning="remove unused import",
        )

        history = loop.run()
        assert history.accepted_count == 1

    def test_test_failure_reverts(self, tmp_path: Path):
        (tmp_path / "foo.py").write_text("x = 1\n")

        loop, plugin, llm = self._make_loop(tmp_path)
        loop.config.budget = 1

        plugin.run_scanners.return_value = MetricSnapshot({"errors": 2})
        plugin.run_tests.return_value = RunResult(passed=False)

        llm.analyze_issues.return_value = Suggestion(
            file="foo.py", issue="fix", reasoning="", priority=1
        )
        llm.generate_fix.return_value = Fix(
            file="foo.py", original="x = 1", replacement="x = 2", reasoning=""
        )

        history = loop.run()
        assert history.rejected_count == 1
        assert (tmp_path / "foo.py").read_text() == "x = 1\n"  # reverted

    def test_no_improvement_reverts(self, tmp_path: Path):
        (tmp_path / "foo.py").write_text("x = 1\n")

        loop, plugin, llm = self._make_loop(tmp_path)
        loop.config.budget = 1

        plugin.run_scanners.return_value = MetricSnapshot({"errors": 2})  # same each time
        plugin.run_tests.return_value = RunResult(passed=True)

        llm.analyze_issues.return_value = Suggestion(
            file="foo.py", issue="fix", reasoning="", priority=1
        )
        llm.generate_fix.return_value = Fix(
            file="foo.py", original="x = 1", replacement="x = 2", reasoning=""
        )

        history = loop.run()
        assert history.rejected_count == 1

    def test_web_search_fallback_on_empty_fix(self, tmp_path: Path):
        """When LLM returns empty fix and search_provider is set, retry with web context."""
        import subprocess
        subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "t@t.com"],
            cwd=tmp_path, capture_output=True,
        )
        subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, capture_output=True)
        (tmp_path / "foo.py").write_text("x = 1\nimport os\n")
        subprocess.run(["git", "add", "."], cwd=tmp_path, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, capture_output=True)

        from autosweep.search.base import SearchResult

        search = MagicMock()
        search.search.return_value = [
            SearchResult(
                title="Fix unused imports",
                url="https://example.com/fix",
                snippet="Remove unused imports with ruff",
            ),
        ]

        config = LoopConfig(repo=tmp_path, budget=1, search_provider=search)
        plugin = MagicMock()
        llm = MagicMock()
        loop = AutoresearchLoop(config, plugin, llm)

        plugin.run_scanners.side_effect = [
            MetricSnapshot({"errors": 2}),
            MetricSnapshot({"errors": 1}),
        ]
        plugin.run_tests.return_value = RunResult(passed=True)

        llm.analyze_issues.return_value = Suggestion(
            file="foo.py", issue="unused import os", reasoning="", priority=1,
        )
        # First call: empty fix. Second call (after web search): valid fix
        llm.generate_fix.side_effect = [
            Fix(file="foo.py", original="", replacement=None, reasoning=""),
            Fix(file="foo.py", original="import os\n", replacement="", reasoning="web-assisted"),
        ]

        history = loop.run()
        assert history.accepted_count == 1
        assert search.search.call_count == 1
        # generate_fix called twice: original + web-assisted retry
        assert llm.generate_fix.call_count == 2

    def test_no_web_search_when_no_provider(self, tmp_path: Path):
        """Without search_provider, empty fix is rejected immediately."""
        (tmp_path / "foo.py").write_text("x = 1\n")

        config = LoopConfig(repo=tmp_path, budget=1)
        plugin = MagicMock()
        llm = MagicMock()
        loop = AutoresearchLoop(config, plugin, llm)

        plugin.run_scanners.return_value = MetricSnapshot({"errors": 2})
        llm.analyze_issues.return_value = Suggestion(
            file="foo.py", issue="fix", reasoning="", priority=1,
        )
        llm.generate_fix.return_value = Fix(
            file="foo.py", original="", replacement=None, reasoning="",
        )

        history = loop.run()
        assert history.rejected_count == 1
        assert llm.generate_fix.call_count == 1  # no retry

    def test_api_error_continues_loop(self, tmp_path: Path):
        """When one experiment raises, the loop continues to the next."""
        (tmp_path / "foo.py").write_text("x = 1\n")

        config = LoopConfig(repo=tmp_path, budget=3)
        plugin = MagicMock()
        llm = MagicMock()
        loop = AutoresearchLoop(config, plugin, llm)

        plugin.run_scanners.return_value = MetricSnapshot({"errors": 2})

        # Experiment 1: raises; experiment 2: empty suggestion (no crash)
        call_count = 0

        def analyze_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("API exploded")
            return Suggestion(file="", issue="", reasoning="", priority=0)

        llm.analyze_issues.side_effect = analyze_side_effect

        loop.run()
        # Should have continued past the error
        assert call_count >= 2

    def test_consecutive_errors_stop_loop(self, tmp_path: Path):
        """3 consecutive errors should stop the loop."""
        (tmp_path / "foo.py").write_text("x = 1\n")

        config = LoopConfig(repo=tmp_path, budget=10, max_consecutive_errors=3)
        plugin = MagicMock()
        llm = MagicMock()
        loop = AutoresearchLoop(config, plugin, llm)

        plugin.run_scanners.return_value = MetricSnapshot({"errors": 2})
        llm.analyze_issues.side_effect = RuntimeError("always fails")

        loop.run()
        # Should stop after 3 consecutive errors, not run all 10
        assert llm.analyze_issues.call_count == 3

    def test_empty_suggestion_continues(self, tmp_path: Path):
        """Empty suggestion should not stop the loop."""
        (tmp_path / "foo.py").write_text("x = 1\n")

        config = LoopConfig(repo=tmp_path, budget=3)
        plugin = MagicMock()
        llm = MagicMock()
        loop = AutoresearchLoop(config, plugin, llm)

        plugin.run_scanners.return_value = MetricSnapshot({"errors": 2})

        # All suggestions are empty → loop runs all 3 iterations
        llm.analyze_issues.return_value = Suggestion(
            file="", issue="", reasoning="", priority=0,
        )

        loop.run()
        assert llm.analyze_issues.call_count == 3

    def test_degeneration_skips_repeated(self, tmp_path: Path):
        """Same (file, issue) pair already rejected → skip with 'repeated suggestion'."""
        (tmp_path / "foo.py").write_text("x = 1\n")

        config = LoopConfig(repo=tmp_path, budget=3)
        plugin = MagicMock()
        llm = MagicMock()
        loop = AutoresearchLoop(config, plugin, llm)

        plugin.run_scanners.return_value = MetricSnapshot({"errors": 2})
        plugin.run_tests.return_value = RunResult(passed=True)

        # Same suggestion every time
        llm.analyze_issues.return_value = Suggestion(
            file="foo.py", issue="same issue", reasoning="", priority=1,
        )
        # Fix always fails → rejected
        llm.generate_fix.return_value = Fix(
            file="foo.py", original="not found", replacement="new", reasoning="",
        )

        history = loop.run()
        # First exp: rejected "original code not found in file"
        # Second+ exp: rejected "repeated suggestion"
        repeated = [r for r in history.records if r.reason == "repeated suggestion"]
        assert len(repeated) >= 1

    def test_degeneration_allows_same_file_different_issue(self, tmp_path: Path):
        """Same file with a different issue should NOT be skipped."""
        (tmp_path / "foo.py").write_text("x = 1\n")

        config = LoopConfig(repo=tmp_path, budget=2)
        plugin = MagicMock()
        llm = MagicMock()
        loop = AutoresearchLoop(config, plugin, llm)

        plugin.run_scanners.return_value = MetricSnapshot({"errors": 2})

        call_count = 0

        def analyze_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            return Suggestion(
                file="foo.py", issue=f"issue {call_count}", reasoning="", priority=1,
            )

        llm.analyze_issues.side_effect = analyze_side_effect
        llm.generate_fix.return_value = Fix(
            file="foo.py", original="not found", replacement="new", reasoning="",
        )

        history = loop.run()
        # Both should be tried (different issues), no "repeated suggestion"
        repeated = [r for r in history.records if r.reason == "repeated suggestion"]
        assert len(repeated) == 0

    def test_max_consecutive_errors_configurable(self, tmp_path: Path):
        """max_consecutive_errors=1 should stop after first error."""
        (tmp_path / "foo.py").write_text("x = 1\n")

        config = LoopConfig(repo=tmp_path, budget=10, max_consecutive_errors=1)
        plugin = MagicMock()
        llm = MagicMock()
        loop = AutoresearchLoop(config, plugin, llm)

        plugin.run_scanners.return_value = MetricSnapshot({"errors": 2})
        llm.analyze_issues.side_effect = RuntimeError("fail")

        loop.run()
        assert llm.analyze_issues.call_count == 1

    def test_search_failure_does_not_crash_loop(self, tmp_path: Path):
        """Web search raising an exception should not crash the loop."""
        (tmp_path / "foo.py").write_text("x = 1\n")

        search = MagicMock()
        search.search.side_effect = Exception("network error")

        config = LoopConfig(repo=tmp_path, budget=1, search_provider=search)
        plugin = MagicMock()
        llm = MagicMock()
        loop = AutoresearchLoop(config, plugin, llm)

        plugin.run_scanners.return_value = MetricSnapshot({"errors": 2})
        llm.analyze_issues.return_value = Suggestion(
            file="foo.py", issue="fix", reasoning="", priority=1,
        )
        # Empty fix triggers web search fallback
        llm.generate_fix.return_value = Fix(
            file="foo.py", original="", replacement=None, reasoning="",
        )

        history = loop.run()
        # Loop should continue (record rejected, not crashed)
        assert history.rejected_count == 1
        assert search.search.call_count == 1

    def test_experiment_has_duration(self, tmp_path: Path):
        """Accepted experiment should have duration_s > 0."""
        import subprocess
        subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "t@t.com"],
            cwd=tmp_path, capture_output=True,
        )
        subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, capture_output=True)
        (tmp_path / "foo.py").write_text("x = 1\nimport os\n")
        subprocess.run(["git", "add", "."], cwd=tmp_path, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, capture_output=True)

        loop, plugin, llm = self._make_loop(tmp_path)
        loop.config.budget = 1
        plugin.run_scanners.side_effect = [
            MetricSnapshot({"errors": 2}),
            MetricSnapshot({"errors": 1}),
        ]
        plugin.run_tests.return_value = RunResult(passed=True)
        llm.analyze_issues.return_value = Suggestion(
            file="foo.py", issue="unused import", reasoning="", priority=1,
        )
        llm.generate_fix.return_value = Fix(
            file="foo.py", original="import os\n", replacement="", reasoning="",
        )

        history = loop.run()
        assert history.accepted_count == 1
        assert history.records[0].duration_s > 0

    def test_experiment_has_step_timings(self, tmp_path: Path):
        """Accepted experiment should have step_timings dict."""
        import subprocess
        subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "t@t.com"],
            cwd=tmp_path, capture_output=True,
        )
        subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, capture_output=True)
        (tmp_path / "foo.py").write_text("x = 1\nimport os\n")
        subprocess.run(["git", "add", "."], cwd=tmp_path, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, capture_output=True)

        loop, plugin, llm = self._make_loop(tmp_path)
        loop.config.budget = 1
        plugin.run_scanners.side_effect = [
            MetricSnapshot({"errors": 2}),
            MetricSnapshot({"errors": 1}),
        ]
        plugin.run_tests.return_value = RunResult(passed=True)
        llm.analyze_issues.return_value = Suggestion(
            file="foo.py", issue="unused import", reasoning="", priority=1,
        )
        llm.generate_fix.return_value = Fix(
            file="foo.py", original="import os\n", replacement="", reasoning="",
        )

        history = loop.run()
        timings = history.records[0].step_timings
        assert "analyze" in timings
        assert "fix" in timings
        assert "test" in timings
        assert "scan" in timings

    def test_collect_includes_drupal_extensions(self, tmp_path: Path):
        """Drupal file extensions (.module, .install, .theme, .inc, .yml) should be collected."""
        (tmp_path / "mymodule.module").write_text("<?php function mymodule_menu() {}")
        (tmp_path / "mymodule.install").write_text("<?php function mymodule_install() {}")
        (tmp_path / "mymodule.info.yml").write_text("name: My Module")
        (tmp_path / "mymodule.theme").write_text("<?php function mymodule_preprocess() {}")
        (tmp_path / "helper.inc").write_text("<?php function helper() {}")
        (tmp_path / "regular.py").write_text("print('hello')")

        loop, plugin, llm = self._make_loop(tmp_path)
        source_files = loop._collect_source_files()

        assert "mymodule.module" in source_files
        assert "mymodule.install" in source_files
        assert "mymodule.info.yml" in source_files
        assert "mymodule.theme" in source_files
        assert "helper.inc" in source_files
        assert "regular.py" in source_files

    def test_source_url_in_commit_message(self, tmp_path: Path):
        """When web search was used, source URL appears in commit message."""
        import subprocess
        from unittest.mock import patch

        from autosweep.search.base import SearchResult

        subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "t@t.com"],
            cwd=tmp_path, capture_output=True,
        )
        subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, capture_output=True)
        (tmp_path / "foo.py").write_text("x = 1\nimport os\n")
        subprocess.run(["git", "add", "."], cwd=tmp_path, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, capture_output=True)

        search = MagicMock()
        search.search.return_value = [
            SearchResult(title="Fix", url="https://example.com/solution", snippet="Use ruff"),
        ]

        config = LoopConfig(repo=tmp_path, budget=1, search_provider=search)
        plugin = MagicMock()
        llm = MagicMock()
        loop = AutoresearchLoop(config, plugin, llm)

        plugin.run_scanners.side_effect = [
            MetricSnapshot({"errors": 2}),
            MetricSnapshot({"errors": 1}),
        ]
        plugin.run_tests.return_value = RunResult(passed=True)
        llm.analyze_issues.return_value = Suggestion(
            file="foo.py", issue="unused import", reasoning="", priority=1,
        )
        llm.generate_fix.side_effect = [
            Fix(file="foo.py", original="", replacement=None, reasoning=""),
            Fix(file="foo.py", original="import os\n", replacement="", reasoning=""),
        ]

        with patch("autosweep.core.loop.atomic_commit") as mock_commit:
            loop.run()
            commit_msg = mock_commit.call_args[0][2]
            assert "https://example.com/solution" in commit_msg
