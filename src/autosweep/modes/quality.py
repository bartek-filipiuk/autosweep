"""Quality sweep mode — linter-driven fixes."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from autosweep.core.experiment_log import ExperimentLog
from autosweep.core.git import create_branch, is_git_repo
from autosweep.core.loop import AutoresearchLoop, LoopConfig
from autosweep.core.metrics import MetricHistory
from autosweep.core.reporter import generate_report, save_report
from autosweep.languages.base import LanguagePlugin
from autosweep.llm.base import LLMProvider

log = logging.getLogger(__name__)


def run_quality_sweep(
    repo: Path,
    plugin: LanguagePlugin,
    llm: LLMProvider,
    budget: int = 50,
    verbose: bool = False,
) -> tuple[MetricHistory, Path | None]:
    """Run a quality sweep on the repository.

    Returns (history, report_path).
    """
    if not is_git_repo(repo):
        raise ValueError(f"Not a git repository: {repo}")

    # Install missing tools
    log.info("Installing tools for %s...", plugin.name)
    plugin.install_tools(repo)

    # Create branch
    branch_name = create_branch(repo, "quality")

    # Get initial baseline for report
    initial_baseline = plugin.run_scanners(repo)

    # Run the loop
    date_str = datetime.now().strftime("%Y-%m-%d")
    log_path = repo / f"autosweep-log-{date_str}.jsonl"
    config = LoopConfig(repo=repo, budget=budget, verbose=verbose)
    with ExperimentLog(log_path) as exp_log:
        config.experiment_log = exp_log
        exp_log.write_session_header(str(repo), budget, "quality")
        loop = AutoresearchLoop(config, plugin, llm)
        history = loop.run()
        exp_log.write_session_end({
            "accepted": history.accepted_count,
            "rejected": history.rejected_count,
            "total": history.total_count,
        })

    # Generate report
    report = generate_report("quality", repo, initial_baseline, history, branch_name)
    report_path = save_report(report, repo)
    log.info("Report saved: %s", report_path)

    return history, report_path
