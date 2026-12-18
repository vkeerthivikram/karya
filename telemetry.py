"""Opt-in OTLP traces and local server timings. No request bodies or headers."""

import os, time
from opentelemetry import trace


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
    tracer = trace.get_tracer("karya.api")

    @app.middleware("http")
    async def timed(request, call_next):
        with tracer.start_as_current_span(
            request.method, kind=trace.SpanKind.SERVER
        ) as span:
            start = time.perf_counter()
            response = await call_next(request)
            route = getattr(request.scope.get("route"), "path", "static")
            span.update_name(request.method + " " + route)
            span.set_attribute("http.route", route)
            span.set_attribute("http.response.status_code", response.status_code)
            if response.status_code >= 500:
                span.set_status(trace.StatusCode.ERROR)
            response.headers["Server-Timing"] = (
                f"app;dur={(time.perf_counter() - start) * 1000:.2f}"
            )
            return response
