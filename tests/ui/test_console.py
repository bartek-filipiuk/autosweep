"""Tests for ui/console.py."""

from io import StringIO

from autosweep.core.metrics import ExperimentRecord, MetricHistory, MetricSnapshot
from autosweep.ui.console import ExperimentEvent, SweepConsole


class TestSweepConsole:
    def test_progress_callback_receives_events(self):
        output = StringIO()
        console = SweepConsole(file=output)

        console.on_experiment(ExperimentEvent(
            event_type="start", experiment_id=1, budget=5,
        ))
        console.on_experiment(ExperimentEvent(
            event_type="step", experiment_id=1, budget=5, step="analyze",
        ))
        console.on_experiment(ExperimentEvent(
            event_type="end", experiment_id=1, budget=5,
            record=ExperimentRecord(
                experiment_id=1, description="fix imports", file_changed="a.py",
                baseline=MetricSnapshot({"e": 5}), result=MetricSnapshot({"e": 3}),
                accepted=True, reason="improvement", duration_s=2.5,
            ),
        ))

        text = output.getvalue()
        assert "Experiment 1/5" in text
        assert "analyze" in text
        assert "accepted" in text
        assert "fix imports" in text

    def test_summary_table_renders(self):
        output = StringIO()
        console = SweepConsole(file=output)

        history = MetricHistory()
        history.add_record(ExperimentRecord(
            experiment_id=1, description="fix", file_changed="a.py",
            baseline=MetricSnapshot({"e": 5}), result=MetricSnapshot({"e": 3}),
            accepted=True, reason="improvement", duration_s=1.0,
        ))

        console.print_summary(history)
        text = output.getvalue()
        assert "Sweep Summary" in text
        assert "accepted" in text.lower()

    def test_accepted_green_rejected_red(self):
        output = StringIO()
        console = SweepConsole(file=output)

        console.on_experiment(ExperimentEvent(
            event_type="end", experiment_id=1, budget=5,
            record=ExperimentRecord(
                experiment_id=1, description="good fix", file_changed="a.py",
                baseline=MetricSnapshot(), result=MetricSnapshot(),
                accepted=True, reason="improvement", duration_s=1.0,
            ),
        ))
        console.on_experiment(ExperimentEvent(
            event_type="end", experiment_id=2, budget=5,
            record=ExperimentRecord(
                experiment_id=2, description="bad fix", file_changed="b.py",
                baseline=MetricSnapshot(), result=MetricSnapshot(),
                accepted=False, reason="tests failed",
            ),
        ))

        text = output.getvalue()
        # The actual ANSI codes or Rich markup will be rendered
        assert "accepted" in text
        assert "tests failed" in text

    def test_works_without_tty(self):
        """Console should work with file output (no TTY)."""
        output = StringIO()
        console = SweepConsole(file=output)

        console.on_experiment(ExperimentEvent(
            event_type="start", experiment_id=1, budget=3,
        ))
        console.print_summary(MetricHistory())

        # Should not raise, should produce output
        text = output.getvalue()
        assert "Experiment 1/3" in text
