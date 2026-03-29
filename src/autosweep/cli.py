"""Autosweep CLI — entry point."""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path

import click

from autosweep.languages.detector import detect_languages
from autosweep.llm.claude_api import ClaudeAPIProvider
from autosweep.modes.quality import run_quality_sweep
from autosweep.modes.security import run_security_sweep
from autosweep.modes.v2_driven import run_v2_driven_sweep

log = logging.getLogger("autosweep")


def _setup_logging(verbose: bool, log_dir: Path | None = None) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    log.setLevel(level)
    log.addHandler(handler)

    if log_dir:
        date_str = datetime.now().strftime("%Y-%m-%d")
        file_handler = logging.FileHandler(log_dir / f"autosweep-{date_str}.log")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        log.addHandler(file_handler)


@click.group()
def main() -> None:
    """Autosweep — autonomous code quality and security improvement."""


@main.command()
@click.option("--repo", type=click.Path(exists=True, file_okay=False), default=".",
              help="Path to git repository")
@click.option("--budget", type=int, default=50, help="Maximum number of experiments")
@click.option("--lang", type=str, default="auto", help="Language (python, auto)")
@click.option("--verbose", is_flag=True, help="Verbose output")
@click.option("--model", type=click.Choice(["opus", "sonnet"]), default="sonnet",
              help="LLM model")
def quality(repo: str, budget: int, lang: str, verbose: bool, model: str) -> None:
    """Run quality sweep — fix linter issues, reduce warnings."""
    repo_path = Path(repo).resolve()
    _setup_logging(verbose, log_dir=repo_path)

    if budget <= 0:
        click.echo("Error: --budget must be > 0", err=True)
        sys.exit(2)

    # Detect language
    plugins = detect_languages(repo_path)
    if not plugins:
        click.echo(f"Error: no supported language detected in {repo_path}", err=True)
        sys.exit(2)

    click.echo(f"Detected: {', '.join(p.name for p in plugins)}")

    # Use first detected plugin (multi-plugin support in Stage 2)
    plugin = plugins[0]

    # Setup LLM
    model_id = "claude-opus-4-20250514" if model == "opus" else "claude-sonnet-4-20250514"
    try:
        llm = ClaudeAPIProvider(model=model_id)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(2)

    # Run sweep
    try:
        history, report_path = run_quality_sweep(repo_path, plugin, llm, budget, verbose)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(2)

    # Summary
    click.echo(f"\nDone! {history.accepted_count} improvements, "
               f"{history.rejected_count} rejected out of {history.total_count} experiments.")
    if report_path:
        click.echo(f"Report: {report_path}")

    sys.exit(0 if history.accepted_count > 0 else 1)


@main.command()
@click.option("--repo", type=click.Path(exists=True, file_okay=False), default=".",
              help="Path to git repository")
@click.option("--budget", type=int, default=30, help="Maximum experiments for known patterns")
@click.option("--adversarial-budget", type=int, default=5, help="Max adversarial hypotheses")
@click.option("--verbose", is_flag=True, help="Verbose output")
@click.option("--model", type=click.Choice(["opus", "sonnet"]), default="sonnet",
              help="LLM model")
@click.option("--v2-report", type=click.Path(exists=True, dir_okay=False), default=None,
              help="Path to V2 security audit report (markdown)")
@click.option("--auto-fix", is_flag=True, default=False,
              help="Enable auto-fix mode (default: test-only)")
def security(
    repo: str, budget: int, adversarial_budget: int, verbose: bool, model: str,
    v2_report: str | None, auto_fix: bool,
) -> None:
    """Run security sweep — known patterns + adversarial discovery."""
    repo_path = Path(repo).resolve()
    _setup_logging(verbose, log_dir=repo_path)

    if budget <= 0:
        click.echo("Error: --budget must be > 0", err=True)
        sys.exit(2)

    plugins = detect_languages(repo_path)
    if not plugins:
        click.echo(f"Error: no supported language detected in {repo_path}", err=True)
        sys.exit(2)

    plugin = plugins[0]
    click.echo(f"Detected: {plugin.name}")

    model_id = "claude-opus-4-20250514" if model == "opus" else "claude-sonnet-4-20250514"
    try:
        llm = ClaudeAPIProvider(model=model_id)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(2)

    if v2_report:
        # V2-driven mode
        try:
            history, report_path, sec_report, checker_findings = run_v2_driven_sweep(
                repo_path, plugin, llm, Path(v2_report), auto_fix, budget, verbose,
            )
        except Exception as e:
            click.echo(f"Error: {e}", err=True)
            sys.exit(2)

        if history:
            click.echo(f"\nV2-driven sweep done! {history.accepted_count} improvements.")
        else:
            click.echo("\nV2-driven sweep done!")
        if report_path:
            click.echo(f"  Report: {report_path}")
        sys.exit(0)
    else:
        try:
            history, report_path, sec_report = run_security_sweep(
                repo_path, plugin, llm, budget, adversarial_budget, verbose,
            )
        except Exception as e:
            click.echo(f"Error: {e}", err=True)
            sys.exit(2)

        click.echo("\nSecurity sweep done!")
        click.echo(f"  Known patterns: {history.accepted_count} fixed")
        click.echo(f"  Adversarial: {sec_report.hypotheses_tested} tested, "
                   f"{sec_report.hypotheses_confirmed} confirmed")
        if report_path:
            click.echo(f"  Report: {report_path}")

        sys.exit(0 if history.accepted_count > 0 or sec_report.hypotheses_confirmed > 0 else 1)


@main.command()
@click.option("--repo", type=click.Path(exists=True, file_okay=False), default=".",
              help="Path to git repository")
@click.option("--budget", type=int, default=50, help="Total experiment budget")
@click.option("--verbose", is_flag=True, help="Verbose output")
@click.option("--model", type=click.Choice(["opus", "sonnet"]), default="sonnet",
              help="LLM model")
def sweep(repo: str, budget: int, verbose: bool, model: str) -> None:
    """Run quality + security sweep combined."""
    repo_path = Path(repo).resolve()
    _setup_logging(verbose, log_dir=repo_path)

    if budget <= 0:
        click.echo("Error: --budget must be > 0", err=True)
        sys.exit(2)

    plugins = detect_languages(repo_path)
    if not plugins:
        click.echo(f"Error: no supported language detected in {repo_path}", err=True)
        sys.exit(2)

    plugin = plugins[0]
    click.echo(f"Detected: {plugin.name}")

    model_id = "claude-opus-4-20250514" if model == "opus" else "claude-sonnet-4-20250514"
    try:
        llm = ClaudeAPIProvider(model=model_id)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(2)

    # Split budget: 60% quality, 40% security
    quality_budget = max(1, int(budget * 0.6))
    security_budget = max(1, budget - quality_budget)

    click.echo(f"Phase 1: Quality sweep (budget: {quality_budget})...")
    try:
        q_history, _, = run_quality_sweep(repo_path, plugin, llm, quality_budget, verbose)
    except Exception as e:
        click.echo(f"Quality sweep error: {e}", err=True)
        q_history = None

    click.echo(f"\nPhase 2: Security sweep (budget: {security_budget})...")
    try:
        s_history, report_path, sec_report = run_security_sweep(
            repo_path, plugin, llm, security_budget, 5, verbose,
        )
    except Exception as e:
        click.echo(f"Security sweep error: {e}", err=True)
        sys.exit(2)

    q_accepted = q_history.accepted_count if q_history else 0
    click.echo("\nSweep done!")
    click.echo(f"  Quality: {q_accepted} improvements")
    click.echo(f"  Security: {s_history.accepted_count} fixed, "
               f"{sec_report.hypotheses_confirmed} adversarial confirmed")
    if report_path:
        click.echo(f"  Report: {report_path}")

    total = q_accepted + s_history.accepted_count + sec_report.hypotheses_confirmed
    sys.exit(0 if total > 0 else 1)
