"""Tests for core/reporter.py."""

from pathlib import Path

from autosweep.core.metrics import ExperimentRecord, MetricHistory, MetricSnapshot
from autosweep.core.reporter import generate_report, save_report


class TestGenerateReport:
    def test_basic_report(self):
        initial = MetricSnapshot({"errors": 10, "warnings": 5})
        history = MetricHistory()
        history.current_baseline = MetricSnapshot({"errors": 6, "warnings": 3})
        history.add_record(ExperimentRecord(
            experiment_id=1,
            description="fix imports",
            file_changed="foo.py",
            baseline=initial,
            result=MetricSnapshot({"errors": 6, "warnings": 3}),
            accepted=True,
            reason="improvement",
        ))

        report = generate_report(
            "quality", Path("/tmp/repo"), initial, history,
            "autosweep/quality-2026-01-01",
        )
        assert "quality" in report
        assert "errors" in report
        assert "fix imports" in report
        assert "1 accepted" in report

    def test_empty_history(self):
        initial = MetricSnapshot({"errors": 0})
        history = MetricHistory()
        history.current_baseline = initial

        report = generate_report("quality", Path("/tmp/repo"), initial, history, "branch")
        assert "0 total" in report


class TestReportTiming:
    def test_report_includes_timing_section(self):
        initial = MetricSnapshot({"errors": 10})
        history = MetricHistory()
        history.current_baseline = MetricSnapshot({"errors": 8})
        history.add_record(ExperimentRecord(
            experiment_id=1, description="fix", file_changed="a.py",
            baseline=initial, result=MetricSnapshot({"errors": 8}),
            accepted=True, reason="improvement",
            duration_s=5.2,
            step_timings={"analyze": 1.0, "fix": 2.0, "test": 1.5, "scan": 0.7},
        ))
        report = generate_report("quality", Path("/tmp"), initial, history, "branch")
        assert "## Timing" in report

    def test_report_timing_per_experiment(self):
        initial = MetricSnapshot({"errors": 10})
        history = MetricHistory()
        history.current_baseline = MetricSnapshot({"errors": 8})
        history.add_record(ExperimentRecord(
            experiment_id=1, description="fix", file_changed="a.py",
            baseline=initial, result=MetricSnapshot({"errors": 8}),
            accepted=True, reason="improvement",
            duration_s=5.2,
            step_timings={"analyze": 1.0, "fix": 2.0, "test": 1.5, "scan": 0.7},
        ))
        report = generate_report("quality", Path("/tmp"), initial, history, "branch")
        assert "Duration" in report
        assert "Analyze" in report
        assert "5.2s" in report

    def test_report_search_indicator(self):
        initial = MetricSnapshot({"errors": 10})
        history = MetricHistory()
        history.current_baseline = MetricSnapshot({"errors": 8})
        history.add_record(ExperimentRecord(
            experiment_id=1, description="fix", file_changed="a.py",
            baseline=initial, result=MetricSnapshot({"errors": 8}),
            accepted=True, reason="improvement",
            duration_s=3.0, step_timings={}, search_used=True,
        ))
        report = generate_report("quality", Path("/tmp"), initial, history, "branch")
        assert "🔍" in report

    def test_report_backward_compatible(self):
        """Records without timing should not crash report generation."""
        initial = MetricSnapshot({"errors": 10})
        history = MetricHistory()
        history.current_baseline = MetricSnapshot({"errors": 8})
        history.add_record(ExperimentRecord(
            experiment_id=1, description="fix", file_changed="a.py",
            baseline=initial, result=MetricSnapshot({"errors": 8}),
            accepted=True, reason="improvement",
        ))
        report = generate_report("quality", Path("/tmp"), initial, history, "branch")
        assert "## Timing" not in report
        assert "quality" in report


class TestLogFileCreated:
    def test_log_file_created(self, tmp_path: Path):
        from autosweep.cli import _setup_logging
        _setup_logging(verbose=True, log_dir=tmp_path)
        import logging
        log = logging.getLogger("autosweep")
        log.info("test message")
        log_files = list(tmp_path.glob("autosweep-*.log"))
        assert len(log_files) >= 1
        assert "test message" in log_files[0].read_text()
        # Cleanup handlers to avoid side effects
        for h in log.handlers[:]:
            if isinstance(h, logging.FileHandler):
                log.removeHandler(h)
                h.close()


class TestSaveReport:
    def test_saves_file(self, tmp_path: Path):
        path = save_report("# Test Report", tmp_path)
        assert path.exists()
        assert path.read_text() == "# Test Report"
        assert "autosweep-report" in path.name
