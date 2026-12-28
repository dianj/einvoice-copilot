"""Optional OpenTelemetry export: a finished run becomes one trace, received here by a real OTLP/gRPC endpoint."""
import time
from concurrent import futures

import grpc
import pytest
from opentelemetry.proto.collector.trace.v1 import trace_service_pb2, trace_service_pb2_grpc
from test_chat_api import route
from test_observability import chat, client  # noqa: F401  (client is a fixture)

from copilot import config, telemetry


class Collector(trace_service_pb2_grpc.TraceServiceServicer):
    def __init__(self):
        self.spans, self.resources = [], []

    def Export(self, request, context):  # noqa: N802  (the gRPC method's name)
        for resource in request.resource_spans:
            self.resources.append({a.key: a.value.string_value for a in resource.resource.attributes})
            self.spans += [span for scope in resource.scope_spans for span in scope.spans]
        return trace_service_pb2.ExportTraceServiceResponse()


@pytest.fixture
def collector(monkeypatch):
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=2))
    service = Collector()
    trace_service_pb2_grpc.add_TraceServiceServicer_to_server(service, server)
    port = server.add_insecure_port("127.0.0.1:0")
    server.start()
    monkeypatch.setattr(config, "OTEL_ENDPOINT", f"http://127.0.0.1:{port}")
    yield service
    telemetry.shutdown()
    server.stop(None)


def attributes(span):
    return {a.key: getattr(a.value, a.value.WhichOneof("value")) for a in span.attributes}


def test_a_run_is_exported_as_one_trace(client, fake_lm, collector):  # noqa: F811
    fake_lm.script("route", route("out_of_scope"))
    run_id = chat(client, message="Tell me a joke")[1]["run_id"]
    telemetry.shutdown()                                   # sends what is still queued
    root = next(s for s in collector.spans if not s.parent_span_id)
    nodes = [s for s in collector.spans if s.parent_span_id]
    assert {s.trace_id.hex() for s in collector.spans} == {run_id}      # found in the backend by the run id
    assert [s.name for s in nodes] == ["route", "out_of_scope"]
    assert all(s.parent_span_id == root.span_id for s in nodes)
    assert root.start_time_unix_nano <= nodes[0].start_time_unix_nano
    # A step under one millisecond is stored as 0 ms; Jaeger warns about a span that ends when it starts.
    assert all(s.end_time_unix_nano > s.start_time_unix_nano for s in collector.spans)
    top, first = attributes(root), attributes(nodes[0])
    assert top["copilot.status"] == "ok" and top["copilot.intent"] == "out_of_scope"
    assert first["gen_ai.request.model"] == config.LLM_MODEL
    assert (first["gen_ai.usage.input_tokens"], first["gen_ai.usage.output_tokens"]) == (100, 20)
    assert "gen_ai.request.model" not in attributes(nodes[1])            # no model call in this node
    assert collector.resources[0]["service.name"] == "einvoice-copilot"
    assert "joke" not in str(collector.spans)                            # no message text leaves the app


def test_a_failed_node_is_an_error_without_its_text(client, collector):  # noqa: F811
    chat(client, message="How long are invoices archived in Kestria?")   # the model is not reachable
    telemetry.shutdown()
    failed = [s for s in collector.spans if s.status.code == 2]
    assert {s.name for s in failed} >= {"route"} and all(not s.status.message for s in failed)


def test_a_dead_collector_changes_nothing_for_the_user(client, fake_lm, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config, "OTEL_ENDPOINT", "http://127.0.0.1:9")
    fake_lm.script("route", route("out_of_scope"))
    started = time.perf_counter()
    assert chat(client, message="Tell me a joke")[-1]["event"] == "final"
    telemetry.shutdown()
    assert time.perf_counter() - started < 15


def test_off_by_default(client, fake_lm):  # noqa: F811
    assert config.OTEL_ENDPOINT == ""
    fake_lm.script("route", route("out_of_scope"))
    chat(client, message="Tell me a joke")
    assert telemetry._provider is None


def test_an_export_error_is_logged_not_raised(monkeypatch, caplog):
    monkeypatch.setattr(config, "OTEL_ENDPOINT", "http://127.0.0.1:9")
    telemetry.export({"run_id": "not hex"})
    assert "could not be exported" in caplog.text
    telemetry.shutdown()
