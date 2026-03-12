"""Tests for core/metrics.py."""

from autosweep.core.metrics import (
    ExperimentRecord,
    MetricHistory,
    MetricSnapshot,
    is_improvement,
)


class TestMetricSnapshot:
    def test_empty_snapshot(self):
        s = MetricSnapshot()
        assert s.is_empty()
        assert s.total() == 0

    def test_values(self):
        s = MetricSnapshot({"a": 5, "b": 3})
        assert s["a"] == 5
        assert s["b"] == 3
        assert s.total() == 8
        assert not s.is_empty()

    def test_setitem(self):
        s = MetricSnapshot()
        s["x"] = 10
        assert s["x"] == 10
        assert "x" in s

    def test_contains(self):
        s = MetricSnapshot({"a": 1})
        assert "a" in s
        assert "b" not in s


class TestIsImprovement:
    def test_one_metric_decreased(self):
        baseline = MetricSnapshot({"errors": 10, "warnings": 5})
        candidate = MetricSnapshot({"errors": 8, "warnings": 5})
        assert is_improvement(baseline, candidate)

    def test_one_metric_increased(self):
        baseline = MetricSnapshot({"errors": 10, "warnings": 5})
        candidate = MetricSnapshot({"errors": 8, "warnings": 6})
        assert not is_improvement(baseline, candidate)

    def test_no_change(self):
        baseline = MetricSnapshot({"errors": 10})
        candidate = MetricSnapshot({"errors": 10})
        assert not is_improvement(baseline, candidate)

    def test_all_decreased(self):
        baseline = MetricSnapshot({"errors": 10, "warnings": 5})
        candidate = MetricSnapshot({"errors": 8, "warnings": 3})
        assert is_improvement(baseline, candidate)

    def test_no_common_keys(self):
        baseline = MetricSnapshot({"a": 1})
        candidate = MetricSnapshot({"b": 0})
        assert not is_improvement(baseline, candidate)

    def test_empty_snapshots(self):
        assert not is_improvement(MetricSnapshot(), MetricSnapshot())


class TestExperimentRecordTiming:
    def test_record_has_timing_fields(self):
        r = ExperimentRecord(
            experiment_id=1, description="fix", file_changed="a.py",
            baseline=MetricSnapshot({"e": 5}), result=MetricSnapshot({"e": 3}),
            accepted=True, reason="improvement",
        )
        assert r.duration_s == 0.0
        assert r.step_timings == {}
        assert r.search_used is False
        assert r.source_url is None
        assert r.error is None
        assert r.timestamp != ""

    def test_record_to_dict(self):
        r = ExperimentRecord(
            experiment_id=1, description="fix", file_changed="a.py",
            baseline=MetricSnapshot({"e": 5}), result=MetricSnapshot({"e": 3}),
            accepted=True, reason="improvement",
            duration_s=1.5, step_timings={"analyze": 0.5, "fix": 1.0},
            search_used=True, source_url="https://example.com",
            timestamp="2026-01-01T00:00:00+00:00",
        )
        d = r.to_dict()
        assert d["experiment_id"] == 1
        assert d["baseline"] == {"e": 5}
        assert d["result"] == {"e": 3}
        assert d["duration_s"] == 1.5
        assert d["step_timings"] == {"analyze": 0.5, "fix": 1.0}
        assert d["search_used"] is True
        assert d["source_url"] == "https://example.com"
        assert d["timestamp"] == "2026-01-01T00:00:00+00:00"

    def test_history_total_duration(self):
        h = MetricHistory()
        for i, dur in enumerate([1.0, 2.0, 3.0], 1):
            h.add_record(ExperimentRecord(
                experiment_id=i, description="fix", file_changed="a.py",
                baseline=MetricSnapshot(), result=MetricSnapshot(),
                accepted=False, reason="test", duration_s=dur,
            ))
        assert h.total_duration == 6.0

    def test_history_average_duration(self):
        h = MetricHistory()
        for i, dur in enumerate([2.0, 4.0], 1):
            h.add_record(ExperimentRecord(
                experiment_id=i, description="fix", file_changed="a.py",
                baseline=MetricSnapshot(), result=MetricSnapshot(),
                accepted=False, reason="test", duration_s=dur,
            ))
        assert h.average_duration == 3.0

    def test_history_average_duration_empty(self):
        h = MetricHistory()
        assert h.average_duration == 0.0


class TestMetricHistory:
    def test_empty_history(self):
        h = MetricHistory()
        assert h.total_count == 0
        assert h.accepted_count == 0
        assert h.rejected_count == 0

    def test_add_accepted_record(self):
        h = MetricHistory()
        h.current_baseline = MetricSnapshot({"errors": 10})
        record = ExperimentRecord(
            experiment_id=1,
            description="fix error",
            file_changed="foo.py",
            baseline=MetricSnapshot({"errors": 10}),
            result=MetricSnapshot({"errors": 8}),
            accepted=True,
            reason="improvement",
        )
        h.add_record(record)
        assert h.accepted_count == 1
        assert h.rejected_count == 0
        assert h.current_baseline is not None
        assert h.current_baseline["errors"] == 8

    def test_add_rejected_record(self):
        h = MetricHistory()
        h.current_baseline = MetricSnapshot({"errors": 10})
        record = ExperimentRecord(
            experiment_id=1,
            description="bad fix",
            file_changed="foo.py",
            baseline=MetricSnapshot({"errors": 10}),
            result=MetricSnapshot({"errors": 10}),
            accepted=False,
            reason="no improvement",
        )
        h.add_record(record)
        assert h.rejected_count == 1
        assert h.current_baseline["errors"] == 10  # unchanged
