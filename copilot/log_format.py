"""Log lines as text (local default) or as JSON (LOG_FORMAT=json, for a log collector).

A JSON line carries the run and thread it belongs to, so one conversation's lines can be found next to its spans in
`/api/runs/{id}`.
"""
import json
import logging
from datetime import UTC, datetime

from . import observability

TEXT_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {"time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
                "level": record.levelname, "logger": record.name, "message": record.getMessage()}
        if run_id := observability.current_run.get():
            line["run_id"] = run_id
        if thread_id := observability.current_thread.get():
            line["thread_id"] = thread_id
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False)


def configure(fmt: str = "text"):
    """Replace the root handler's format; uvicorn's own access log keeps its format."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter() if fmt == "json" else logging.Formatter(TEXT_FORMAT))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
