"""Trace one LLM-backed request with OpenTelemetry and print the span tree.

A support assistant looks up policy text, calls a model, runs the tool the model
asks for, then calls the model again. The model, the tool and the clock are fakes,
and every span gets explicit timestamps, so each run prints the same thing.

    python3 -m venv venv && venv/bin/pip install opentelemetry-sdk==1.46.2
    venv/bin/python trace_llm_request.py       (tested on Python 3.13)
"""
import json
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

# All this service knows about the GenAI conventions, pinned to v0.1.0.
SCHEMA_URL = "https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev"
NAMES = {
    "operation": "gen_ai.operation.name",
    "agent": "gen_ai.agent.name",
    "provider": "gen_ai.provider.name",
    "model_asked": "gen_ai.request.model",
    "model_answered": "gen_ai.response.model",
    "streamed": "gen_ai.request.stream",
    "prompt_name": "gen_ai.prompt.name",
    "prompt_version": "gen_ai.prompt.version",
    "first_chunk_s": "gen_ai.response.time_to_first_chunk",
    "finish_reasons": "gen_ai.response.finish_reasons",
    "input_tokens": "gen_ai.usage.input_tokens",  # includes cached tokens
    "cached_tokens": "gen_ai.usage.cache_read.input_tokens",
    "output_tokens": "gen_ai.usage.output_tokens",
    "tool": "gen_ai.tool.name",
    "tool_call_id": "gen_ai.tool.call.id",
    # The conventions have no name for these two, so they use our own prefix.
    "index_version": "acme.retrieval.index_version",
    "result_bytes": "acme.tool.result_bytes",
}


def attrs(**fields):
    """Map our field names to attribute names. A typo raises KeyError."""
    return {NAMES[field]: value for field, value in fields.items()}


class Clock:
    now = 1_798_102_800_000_000_000  # 2026-12-24 09:00 UTC in nanoseconds

    def wait(self, seconds):
        self.now += round(seconds * 1e9)


@contextmanager
def span(name, kind=trace.SpanKind.INTERNAL, **fields):
    s = tracer.start_span(name, None, kind, attrs(**fields), start_time=clock.now)
    try:
        with trace.use_span(s):  # sets status ERROR if the block raises
            yield lambda **more: s.set_attributes(attrs(**more))
    finally:
        s.end(end_time=clock.now)


def fake_model(prompt, output_tokens, finish):
    """4 bytes a token. Reads 13,000 uncached tokens a second, writes 60."""
    input_tokens, cached_tokens = len(prompt) // 4, 1_920
    first_chunk_s = 0.4 + (input_tokens - cached_tokens) / 13_000
    clock.wait(first_chunk_s + output_tokens / 60)
    return dict(model_answered="example-large-2026-11-05", finish_reasons=[finish],
                first_chunk_s=round(first_chunk_s, 2), input_tokens=input_tokens,
                cached_tokens=cached_tokens, output_tokens=output_tokens)


def call_model(prompt, output_tokens, finish):
    with span("chat example-large", trace.SpanKind.CLIENT, operation="chat",
              provider="example", model_asked="example-large", streamed=True,
              prompt_name="support", prompt_version="v14") as record:
        reply = fake_model(prompt, output_tokens, finish)
        record(**reply)
    return reply


def handle_request(orders_returned):
    with span("invoke_agent support", operation="invoke_agent", agent="support") as record:
        with span("retrieval", operation="retrieval", index_version="2026-12-01"):
            clock.wait(0.2)
        prompt = "s" * 7_680 + "p" * 800 + "Can I still return the headphones?"
        first = call_model(prompt, 38, "tool_call")
        with span("execute_tool get_orders", operation="execute_tool",
                  tool="get_orders", tool_call_id="call_1") as record_tool:
            clock.wait(0.6)
            orders = json.dumps([{"order": n, "tracking": "x" * 1_760}
                                 for n in range(orders_returned)])
            record_tool(result_bytes=len(orders))
        second = call_model(prompt + orders, 212, "stop")
        record(**{f: first[f] + second[f] for f in ("input_tokens", "output_tokens")})


def show(spans, parent=None, pad=""):
    hidden = {NAMES[f] for f in ("operation", "agent", "provider", "model_asked",
                                 "streamed", "prompt_name", "tool", "tool_call_id")}
    for s in sorted(spans, key=lambda s: s.start_time):
        if (s.parent and s.parent.span_id) == parent:
            print(f"{pad}{s.name}  {(s.end_time - s.start_time) / 1e9:.1f} s")
            for name in (n for n in s.attributes if n not in hidden):
                print(f"{pad}    {name} = {json.dumps(s.attributes[name])}")
            show(spans, s.context.span_id, pad + "  ")


clock, exporter, provider = Clock(), InMemorySpanExporter(), TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(exporter))
tracer = provider.get_tracer("support-assistant", schema_url=SCHEMA_URL)

handle_request(orders_returned=214)
show(exporter.get_finished_spans())

exporter.clear()
handle_request(orders_returned=5)
root = exporter.get_finished_spans()[-1]  # the agent span ends last
print(f"\nget_orders capped at 5 orders: {(root.end_time - root.start_time) / 1e9:.1f} s,"
      f" {root.attributes[NAMES['input_tokens']]} input tokens")
