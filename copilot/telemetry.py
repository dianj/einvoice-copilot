"""Optional OpenTelemetry export (OTLP over gRPC), next to the SQLite spans of copilot.observability.

Off unless OTEL_EXPORTER_OTLP_ENDPOINT is set. When a run is finished it is read back from the database and sent as one
trace: a root span for the run and a child span per node, with their stored times. The trace id is the run id, so a run
seen in the app is found in the tracing backend by the same id. Names follow the GenAI semantic conventions where they
exist (gen_ai.*). Ids, times, token counts, document ids and gate decisions only: no message, answer, invoice or error
text is sent.

Sending happens on the exporter's own thread; a collector that is down costs a log line, never an answer.
"""
import logging
import threading
from datetime import datetime

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.id_generator import RandomIdGenerator
from opentelemetry.trace import Status, StatusCode

from copilot import config

log = logging.getLogger("copilot.telemetry")

EXPORT_TIMEOUT_SECONDS = 3


class _RunIds(RandomIdGenerator):
    """The next trace gets the id of the run being exported."""
    trace_id = 0

    def generate_trace_id(self) -> int:
        return self.trace_id


_ids = _RunIds()
_provider: TracerProvider | None = None
_lock = threading.Lock()


def _tracer() -> trace.Tracer:
    global _provider
    if _provider is None:
        _provider = TracerProvider(resource=Resource.create({"service.name": "einvoice-copilot"}), id_generator=_ids,
                                   shutdown_on_exit=False)
        _provider.add_span_processor(BatchSpanProcessor(
            OTLPSpanExporter(endpoint=config.OTEL_ENDPOINT, timeout=EXPORT_TIMEOUT_SECONDS)))
    return _provider.get_tracer("copilot")


def _nanoseconds(iso: str) -> int:
    return int(datetime.fromisoformat(iso).timestamp() * 1000) * 1_000_000


def _end(start: int, ms: int | None) -> int:
    """The stored times are whole milliseconds: a step that took less still ends after it starts."""
    return start + max((ms or 0) * 1_000_000, 1_000)


def _set(span, values: dict):
    span.set_attributes({k: v for k, v in values.items() if v is not None and v != []})


def _node(tracer, parent, node: dict, model: str):
    start = _nanoseconds(node["started_at"])
    span = tracer.start_span(node["node"], context=parent, start_time=start)
    _set(span, {"copilot.status": node["status"], "copilot.llm_calls": node["llm_calls"],
                "copilot.doc_ids": node["doc_ids"]})
    if node["llm_calls"]:
        _set(span, {"gen_ai.request.model": model, "gen_ai.usage.input_tokens": node["tokens_in"],
                    "gen_ai.usage.output_tokens": node["tokens_out"]})
    for gate in node["gates"]:
        span.add_event("copilot.gate", {f"copilot.gate.{k}": gate[k] for k in ("question", "answer", "p", "action")
                                        if gate.get(k) is not None}, timestamp=start)
    if node["status"] == "error":
        span.set_status(Status(StatusCode.ERROR))
    span.end(_end(start, node["ms"]))


def export(run: dict):
    """Queue one finished run (observability.get_run). Never raises."""
    try:
        with _lock:
            tracer = _tracer()
            _ids.trace_id = int(run["run_id"], 16)
            start = _nanoseconds(run["started_at"])
            root = tracer.start_span(f"invoke_workflow {run['kind']}", context=Context(), start_time=start)
            _set(root, {"gen_ai.operation.name": "invoke_workflow", "gen_ai.conversation.id": run["thread_id"],
                        "copilot.status": run["status"], "copilot.intent": run["intent"],
                        "copilot.language": run["language"], "copilot.prompt_version": run["prompt_version"]})
            parent = trace.set_span_in_context(root, Context())
            for node in run["spans"]:
                _node(tracer, parent, node, run["model"])
            if run["status"] == "failed":
                root.set_status(Status(StatusCode.ERROR))
            root.end(_end(start, run["ms"]))
    except Exception:
        log.exception("run %s could not be exported to OpenTelemetry", run.get("run_id"))


def shutdown():
    """Send what is queued and stop (at server shutdown)."""
    global _provider
    with _lock:
        provider, _provider = _provider, None
    if provider is not None:
        provider.shutdown()
