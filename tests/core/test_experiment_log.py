"""Tests for core/experiment_log.py."""

import json
from pathlib import Path

from autosweep.core.experiment_log import ExperimentLog
from autosweep.core.metrics import ExperimentRecord, MetricSnapshot


class TestExperimentLog:
    def test_creates_file(self, tmp_path: Path):
        log_path = tmp_path / "test.jsonl"
        with ExperimentLog(log_path) as log:
            log.write_record(ExperimentRecord(
                experiment_id=1, description="fix", file_changed="a.py",
                baseline=MetricSnapshot({"e": 5}), result=MetricSnapshot({"e": 3}),
                accepted=True, reason="improvement",
            ))
        assert log_path.exists()

    def test_appends_lines(self, tmp_path: Path):
        log_path = tmp_path / "test.jsonl"
        with ExperimentLog(log_path) as log:
            for i in range(3):
                log.write_record(ExperimentRecord(
                    experiment_id=i, description=f"fix {i}", file_changed="a.py",
                    baseline=MetricSnapshot(), result=MetricSnapshot(),
                    accepted=False, reason="test",
                ))

        lines = log_path.read_text().strip().splitlines()
        assert len(lines) == 3
        for line in lines:
            data = json.loads(line)
            assert data["type"] == "experiment"

    def test_flush_after_each_write(self, tmp_path: Path):
        log_path = tmp_path / "test.jsonl"
        log = ExperimentLog(log_path)
        log.write_record(ExperimentRecord(
            experiment_id=1, description="fix", file_changed="a.py",
            baseline=MetricSnapshot(), result=MetricSnapshot(),
            accepted=True, reason="ok",
        ))
        # Read immediately — should be flushed already
        content = log_path.read_text()
        assert content.strip() != ""
        data = json.loads(content.strip())
        assert data["experiment_id"] == 1
        log.close()

    def test_context_manager(self, tmp_path: Path):
        log_path = tmp_path / "test.jsonl"
        with ExperimentLog(log_path) as log:
            log.write_record(ExperimentRecord(
                experiment_id=1, description="fix", file_changed="a.py",
                baseline=MetricSnapshot(), result=MetricSnapshot(),
                accepted=True, reason="ok",
            ))
        # File should be closed after exiting context
        assert log_path.exists()
        assert log_path.read_text().strip() != ""

    def test_session_header(self, tmp_path: Path):
        log_path = tmp_path / "test.jsonl"
        with ExperimentLog(log_path) as log:
            log.write_session_header(repo="/tmp/repo", budget=50, mode="quality")
            log.write_record(ExperimentRecord(
                experiment_id=1, description="fix", file_changed="a.py",
                baseline=MetricSnapshot(), result=MetricSnapshot(),
                accepted=True, reason="ok",
            ))

        lines = log_path.read_text().strip().splitlines()
        assert len(lines) == 2
        header = json.loads(lines[0])
        assert header["type"] == "session_start"
        assert header["repo"] == "/tmp/repo"
        assert header["budget"] == 50
        assert header["mode"] == "quality"
        assert "timestamp" in header
