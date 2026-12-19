"""Opt-in OTLP traces and local server timings. No request bodies or headers."""

import os, time
from opentelemetry import trace
from starlette.datastructures import MutableHeaders


def instrument(app, engine):
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

        provider = TracerProvider(
            resource=Resource.create({"service.name": "karya-api"})
        )
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(provider)
        SQLAlchemyInstrumentor().instrument(engine=engine)
    app.add_middleware(timed, tracer=trace.get_tracer("karya.api"))


def timed(asgi_app, tracer):
    async def handle(scope, receive, send):
        if scope["type"] != "http":
            return await asgi_app(scope, receive, send)
        method = scope["method"]
        with tracer.start_as_current_span(method, kind=trace.SpanKind.SERVER) as span:
            start = time.perf_counter()

            async def respond(message):
                if message["type"] == "http.response.start":
                    elapsed = (time.perf_counter() - start) * 1000
                    route = getattr(scope.get("route"), "path", "static")
                    span.update_name(method + " " + route)
                    span.set_attribute("http.route", route)
                    span.set_attribute("http.response.status_code", message["status"])
                    if message["status"] >= 500:
                        span.set_status(trace.StatusCode.ERROR)
                    headers = MutableHeaders(scope=message)
                    headers["Server-Timing"] = f"app;dur={elapsed:.2f}"
                await send(message)

            await asgi_app(scope, receive, respond)

    return handle
