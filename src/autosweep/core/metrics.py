"""Multi-metric tracking and comparison."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class MetricSnapshot:
    """A snapshot of metrics at a point in time.

    Keys are metric names (e.g. "ruff_errors", "mypy_errors"),
    values are counts (lower is better).
    """

    values: dict[str, int] = field(default_factory=dict)

    def __getitem__(self, key: str) -> int:
        return self.values[key]

    def __setitem__(self, key: str, value: int) -> None:
        self.values[key] = value

    def __contains__(self, key: str) -> bool:
        return key in self.values

    def total(self) -> int:
        return sum(self.values.values())

    def is_empty(self) -> bool:
        return len(self.values) == 0


def is_improvement(baseline: MetricSnapshot, candidate: MetricSnapshot) -> bool:
    """Check if candidate is an improvement over baseline.

    Rules:
    - At least one metric must decrease (improve)
    - No metric may increase (regress)
    - Metrics only present in one snapshot are ignored
    """
    common_keys = set(baseline.values.keys()) & set(candidate.values.keys())
    if not common_keys:
        return False

    any_improved = False
    for key in common_keys:
        if candidate[key] > baseline[key]:
            return False  # regression
        if candidate[key] < baseline[key]:
            any_improved = True

    return any_improved


@dataclass
class ExperimentRecord:
    """Record of a single experiment in the autoresearch loop."""

    experiment_id: int
    description: str
    file_changed: str
    baseline: MetricSnapshot
    result: MetricSnapshot
    accepted: bool
    reason: str
    duration_s: float = 0.0
    step_timings: dict[str, float] = field(default_factory=dict)
    search_used: bool = False
    source_url: str | None = None
    error: str | None = None
    timestamp: str = ""

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        """Serialize to a JSON-compatible dict."""
        return {
            "experiment_id": self.experiment_id,
            "description": self.description,
            "file_changed": self.file_changed,
            "baseline": self.baseline.values,
            "result": self.result.values,
            "accepted": self.accepted,
            "reason": self.reason,
            "duration_s": self.duration_s,
            "step_timings": self.step_timings,
            "search_used": self.search_used,
            "source_url": self.source_url,
            "error": self.error,
            "timestamp": self.timestamp,
        }


class MetricHistory:
    """Tracks metric snapshots across experiments."""

    def __init__(self) -> None:
        self.records: list[ExperimentRecord] = []
        self._current_baseline: MetricSnapshot | None = None

    @property
    def current_baseline(self) -> MetricSnapshot | None:
        return self._current_baseline

    @current_baseline.setter
    def current_baseline(self, snapshot: MetricSnapshot) -> None:
        self._current_baseline = snapshot

    def add_record(self, record: ExperimentRecord) -> None:
        self.records.append(record)
        if record.accepted:
            self._current_baseline = record.result

    @property
    def accepted_count(self) -> int:
        return sum(1 for r in self.records if r.accepted)

    @property
    def rejected_count(self) -> int:
        return sum(1 for r in self.records if not r.accepted)

    @property
    def total_count(self) -> int:
        return len(self.records)

    @property
    def total_duration(self) -> float:
        return sum(r.duration_s for r in self.records)

    @property
    def average_duration(self) -> float:
        if not self.records:
            return 0.0
        return self.total_duration / len(self.records)
