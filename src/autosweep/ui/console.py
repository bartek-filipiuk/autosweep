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
