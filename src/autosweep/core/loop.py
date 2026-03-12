"""Core autoresearch loop — modify → test → measure → keep/revert."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from autosweep.core.experiment_log import ExperimentLog
from autosweep.core.git import atomic_commit
from autosweep.core.metrics import (
    ExperimentRecord,
    MetricHistory,
    MetricSnapshot,
    is_improvement,
)
from autosweep.languages.base import LanguagePlugin
from autosweep.llm.base import LLMProvider
from autosweep.search.base import SearchProvider
from autosweep.search.websearch import sanitize_query

log = logging.getLogger(__name__)


class LoopConfig:
    def __init__(
        self,
        repo: Path,
        budget: int = 50,
        verbose: bool = False,
        commit_prefix: str = "fix",
        search_provider: SearchProvider | None = None,
        max_consecutive_errors: int = 3,
    ) -> None:
        self.repo = repo
        self.budget = budget
        self.verbose = verbose
        self.commit_prefix = commit_prefix
        self.search_provider = search_provider
        self.max_consecutive_errors = max_consecutive_errors
        self.experiment_log: ExperimentLog | None = None
        self.on_experiment: Callable[..., Any] | None = None


class AutoresearchLoop:
    """The core autoresearch loop.

    1. Run scanners → baseline metrics
    2. Loop N experiments:
       a. LLM suggests issue to fix
       b. LLM generates fix (code edit)
       c. Apply fix
       d. Run tests → fail? revert
       e. Run scanners → worse? revert
       f. Better + tests pass → commit
    """

    def __init__(
        self,
        config: LoopConfig,
        plugin: LanguagePlugin,
        llm: LLMProvider,
    ) -> None:
        self.config = config
        self.plugin = plugin
        self.llm = llm
        self.history = MetricHistory()
        self._rejected_pairs: set[tuple[str, str]] = set()
        self._consecutive_errors = 0

    def run(self) -> MetricHistory:
        """Execute the autoresearch loop. Returns metric history."""
        # Baseline
        log.info("Running baseline scanners...")
        baseline = self.plugin.run_scanners(self.config.repo)
        self.history.current_baseline = baseline
        log.info("Baseline metrics: %s", baseline.values)

        if baseline.is_empty():
            log.warning("No metrics collected — are scanners installed?")
            return self.history

        # Collect source files for LLM context
        source_files = self._collect_source_files()

        for i in range(1, self.config.budget + 1):
            log.info("--- Experiment %d/%d ---", i, self.config.budget)
            self._fire_event("start", i)

            current = self.history.current_baseline
            assert current is not None

            # Stop if all metrics are zero
            if current.total() == 0:
                log.info("All metrics at zero — nothing to fix!")
                break

            try:
                self._run_experiment(i, source_files, current)
                self._consecutive_errors = 0
            except Exception as e:
                log.error("Experiment %d failed: %s", i, e)
                self._consecutive_errors += 1
                if self._consecutive_errors >= self.config.max_consecutive_errors:
                    log.error(
                        "Stopping: %d consecutive errors",
                        self._consecutive_errors,
                    )
                    break
                continue

        return self.history

    def _run_experiment(
        self,
        experiment_id: int,
        source_files: dict[str, str],
        current_baseline: MetricSnapshot,
    ) -> None:
        exp_start = time.monotonic()
        step_timings: dict[str, float] = {}
        past_descriptions = [r.description for r in self.history.records]

        # 1. LLM analyzes and suggests
        self._fire_event("step", experiment_id, step="analyze")
        t0 = time.monotonic()
        suggestion = self.llm.analyze_issues(source_files, current_baseline, past_descriptions)
        step_timings["analyze"] = time.monotonic() - t0

        if not suggestion.file or not suggestion.issue:
            log.warning("LLM returned empty suggestion, skipping")
            return

        # Degeneration guard — skip if this exact (file, issue) was already rejected
        pair = (suggestion.file, suggestion.issue)
        if pair in self._rejected_pairs:
            log.warning("Skipping repeated suggestion: %s in %s", suggestion.issue, suggestion.file)
            self._record_rejected(
                experiment_id, suggestion.file, suggestion.issue,
                current_baseline, "repeated suggestion",
            )
            return

        log.info("Suggestion: fix '%s' in %s", suggestion.issue, suggestion.file)

        file_path = self.config.repo / suggestion.file
        if not file_path.exists():
            self._record_rejected(experiment_id, suggestion.file, suggestion.issue,
                                  current_baseline, "file not found")
            return

        original_content = file_path.read_text()

        # 2. LLM generates fix
        self._fire_event("step", experiment_id, step="fix")
        t0 = time.monotonic()
        context = f"Metrics: {current_baseline.values}"
        fix = self.llm.generate_fix(
            suggestion.file, original_content, suggestion.issue, context,
        )
        source_url: str | None = None
        search_used = False

        # 2b. Web search fallback — if fix is empty and search is available
        if (not fix.original or fix.replacement is None) and self.config.search_provider:
            log.info("Empty fix — searching web for: %s", suggestion.issue)
            query = sanitize_query(f"{suggestion.issue} fix solution")
            try:
                results = self.config.search_provider.search(query)
            except Exception as e:
                log.warning("Web search failed: %s", e)
                results = []
            if results:
                source_url = results[0].url
                search_used = True
                web_context = "\n".join(
                    f"- {r.title}: {r.snippet}" for r in results[:3]
                )
                fix = self.llm.generate_fix(
                    suggestion.file, original_content, suggestion.issue,
                    f"{context}\n\nWeb research:\n{web_context}",
                )
        step_timings["fix"] = time.monotonic() - t0

        if not fix.original or fix.replacement is None:
            self._record_rejected(experiment_id, suggestion.file, suggestion.issue,
                                  current_baseline, "empty fix")
            return

        # 3. Apply fix
        if fix.original not in original_content:
            self._record_rejected(experiment_id, suggestion.file, suggestion.issue,
                                  current_baseline, "original code not found in file")
            return

        new_content = original_content.replace(fix.original, fix.replacement, 1)
        file_path.write_text(new_content)

        # 4. Run tests
        self._fire_event("step", experiment_id, step="test")
        t0 = time.monotonic()
        test_result = self.plugin.run_tests(self.config.repo)
        step_timings["test"] = time.monotonic() - t0

        if not test_result.passed:
            log.info("Tests failed — reverting")
            file_path.write_text(original_content)
            self._record_rejected(experiment_id, suggestion.file, suggestion.issue,
                                  current_baseline, "tests failed")
            return

        # 5. Run scanners
        self._fire_event("step", experiment_id, step="scan")
        t0 = time.monotonic()
        new_metrics = self.plugin.run_scanners(self.config.repo)
        step_timings["scan"] = time.monotonic() - t0

        duration_s = time.monotonic() - exp_start

        # 6. Compare
        if is_improvement(current_baseline, new_metrics):
            log.info("Improvement! Committing...")
            msg = f"{self.config.commit_prefix}: {suggestion.issue}"
            if source_url:
                msg += f"\n\nSource: {source_url}"
            atomic_commit(
                self.config.repo,
                [suggestion.file],
                msg,
            )
            self._add_record(ExperimentRecord(
                experiment_id=experiment_id,
                description=suggestion.issue,
                file_changed=suggestion.file,
                baseline=current_baseline,
                result=new_metrics,
                accepted=True,
                reason="improvement",
                duration_s=duration_s,
                step_timings=step_timings,
                search_used=search_used,
                source_url=source_url,
            ))
            # Refresh source files cache for this file
            source_files[suggestion.file] = new_content
        else:
            log.info("No improvement — reverting")
            file_path.write_text(original_content)
            self._record_rejected(experiment_id, suggestion.file, suggestion.issue,
                                  current_baseline, "no metric improvement")

    def _fire_event(
        self, event_type: str, experiment_id: int,
        step: str = "", record: ExperimentRecord | None = None,
    ) -> None:
        if self.config.on_experiment:
            from autosweep.ui.console import ExperimentEvent
            self.config.on_experiment(ExperimentEvent(
                event_type=event_type,
                experiment_id=experiment_id,
                budget=self.config.budget,
                step=step,
                record=record,
            ))

    def _add_record(self, record: ExperimentRecord) -> None:
        """Add record to history and optionally write to experiment log."""
        self.history.add_record(record)
        if self.config.experiment_log:
            self.config.experiment_log.write_record(record)
        self._fire_event("end", record.experiment_id, record=record)

    def _record_rejected(
        self,
        experiment_id: int,
        file: str,
        description: str,
        baseline: MetricSnapshot,
        reason: str,
    ) -> None:
        self._rejected_pairs.add((file, description))
        self._add_record(ExperimentRecord(
            experiment_id=experiment_id,
            description=description,
            file_changed=file,
            baseline=baseline,
            result=baseline,
            accepted=False,
            reason=reason,
        ))

    def _collect_source_files(self) -> dict[str, str]:
        """Collect source files for LLM context."""
        files: dict[str, str] = {}
        extensions = (
            "*.py", "*.js", "*.ts", "*.php",
            "*.module", "*.install", "*.theme", "*.inc", "*.yml",
        )
        for ext in extensions:
            for path in self.config.repo.rglob(ext):
                rel = path.relative_to(self.config.repo)
                # Skip hidden dirs, node_modules, venv, etc.
                parts = rel.parts
                if any(p.startswith(".") or p in ("node_modules", ".venv", "venv", "__pycache__")
                       for p in parts):
                    continue
                try:
                    files[str(rel)] = path.read_text()
                except (UnicodeDecodeError, PermissionError):
                    continue
        return files
