"""JSONL experiment log — append-only, crash-resilient."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from autosweep.core.metrics import ExperimentRecord


class ExperimentLog:
    """Append-only JSONL log file for experiment records."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._file = open(path, "a")  # noqa: SIM115

    def write_session_header(self, repo: str, budget: int, mode: str) -> None:
        """Write session metadata as the first line."""
        self._write_line({
            "type": "session_start",
            "repo": repo,
            "budget": budget,
            "mode": mode,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    def write_record(self, record: ExperimentRecord) -> None:
        """Write a single experiment record."""
        data = record.to_dict()
        data["type"] = "experiment"
        self._write_line(data)

    def write_session_end(self, summary: dict[str, Any]) -> None:
        """Write session end summary."""
        data = {"type": "session_end", **summary,
                "timestamp": datetime.now(timezone.utc).isoformat()}
        self._write_line(data)

    def close(self) -> None:
        if not self._file.closed:
            self._file.close()

    def _write_line(self, data: dict[str, Any]) -> None:
        self._file.write(json.dumps(data) + "\n")
        self._file.flush()

    def __enter__(self) -> ExperimentLog:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
