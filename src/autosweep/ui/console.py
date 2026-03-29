"""Rich terminal UI for autosweep — progress + colored output."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import IO

from rich.console import Console
from rich.table import Table

from autosweep.core.metrics import ExperimentRecord, MetricHistory


@dataclass
class ExperimentEvent:
    """Event fired during the autoresearch loop."""

    event_type: str  # "start", "step", "end"
    experiment_id: int
    budget: int
    step: str = ""
    record: ExperimentRecord | None = None


class SweepConsole:
    """Rich-based console UI for autosweep."""

    def __init__(self, file: IO[str] | None = None) -> None:
        self._console = Console(file=file, force_terminal=file is None)
        self._events: list[ExperimentEvent] = []

    def on_experiment(self, event: ExperimentEvent) -> None:
        """Callback for experiment events."""
        self._events.append(event)

        if event.event_type == "start":
            self._console.print(
                f"[bold]--- Experiment {event.experiment_id}/{event.budget} ---[/bold]"
            )
        elif event.event_type == "step":
            self._console.print(f"  [dim]{event.step}...[/dim]")
        elif event.event_type == "end" and event.record:
            r = event.record
            if r.accepted:
                self._console.print(
                    f"  [green]✅ accepted[/green]: {r.description} "
                    f"[dim]({r.duration_s:.1f}s)[/dim]"
                )
            else:
                self._console.print(
                    f"  [red]❌ {r.reason}[/red]: {r.description}"
                )

    def print_summary(self, history: MetricHistory) -> None:
        """Print a summary table of the sweep results."""
        table = Table(title="Sweep Summary")
        table.add_column("#", style="dim")
        table.add_column("File")
        table.add_column("Description")
        table.add_column("Result")
        table.add_column("Duration", justify="right")

        for r in history.records:
            style = "green" if r.accepted else "red"
            status = "✅ accepted" if r.accepted else f"❌ {r.reason}"
            dur = f"{r.duration_s:.1f}s" if r.duration_s > 0 else ""
            table.add_row(
                str(r.experiment_id), r.file_changed, r.description,
                f"[{style}]{status}[/{style}]", dur,
            )

        self._console.print()
        self._console.print(table)
        self._console.print(
            f"\n[bold]Total[/bold]: {history.accepted_count} accepted, "
            f"{history.rejected_count} rejected, "
            f"{history.total_duration:.1f}s total"
        )

    def get_callback(self) -> Callable[[ExperimentEvent], None]:
        """Return the callback function for LoopConfig."""
        return self.on_experiment

    def print_v2_findings(self, findings: list) -> None:
        """Print a Rich table of V2 findings."""
        table = Table(title="V2 Audit Findings")
        table.add_column("ID", style="dim")
        table.add_column("Severity")
        table.add_column("Category")
        table.add_column("File")
        table.add_column("Title")

        severity_styles = {"CRITICAL": "bold red", "HIGH": "red", "MEDIUM": "yellow", "LOW": "dim"}
        for f in findings:
            style = severity_styles.get(f.severity, "")
            table.add_row(
                f.id, f"[{style}]{f.severity}[/{style}]" if style else f.severity,
                f.category, f.file, f.title,
            )

        self._console.print()
        self._console.print(table)

    def print_action_plan(self, plan) -> None:
        """Print the recommended action plan as a Rich table."""
        table = Table(title=f"Action Plan ({len(plan.actions)} actions)")
        table.add_column("Type", style="bold")
        table.add_column("Finding")
        table.add_column("Description")
        table.add_column("Module")

        type_styles = {
            "run_checker": "green",
            "generate_test": "cyan",
            "autoresearch_target": "yellow",
            "manual_review": "red",
        }
        for action in plan.actions:
            style = type_styles.get(action.action_type, "")
            label = action.action_type.upper().replace("_", " ")
            table.add_row(
                f"[{style}]{label}[/{style}]" if style else label,
                action.finding_id, action.description, action.module,
            )

        self._console.print()
        self._console.print(table)
        self._console.print(f"\nEstimated budget: {plan.estimated_budget} experiments")
        if plan.new_modules_needed:
            self._console.print(f"[yellow]Gaps (no checker):[/yellow] {', '.join(plan.new_modules_needed)}")

    def print_verification_status(self, statuses: list) -> None:
        """Print verification status per V2 finding."""
        table = Table(title="V2 Finding Verification")
        table.add_column("Finding")
        table.add_column("Status")
        table.add_column("Evidence")

        status_styles = {
            "FIXED": "green", "PARTIALLY_FIXED": "yellow",
            "TEST_ADDED": "cyan", "UNRESOLVED": "red",
            "NEEDS_MANUAL_REVIEW": "bold red",
        }
        for s in statuses:
            style = status_styles.get(s.status, "")
            table.add_row(
                s.finding_id,
                f"[{style}]{s.status}[/{style}]" if style else s.status,
                s.evidence[:80],
            )

        self._console.print()
        self._console.print(table)
