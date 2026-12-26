"""Rastros e logs. Só saem daqui atributos da lista permitida, nunca texto do diário."""

import json
import os
import traceback
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from pathlib import Path

from opentelemetry import logs, trace
from opentelemetry.context import attach, detach
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.logs import SeverityNumber
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

type Attribute = int | float | str | bool

ALLOWED_ATTRIBUTES = frozenset(
    {
        "attempts",
        "cached_tokens",
        "chunk_count",
        "cost_usd",
        "duration_ms",
        "entry_id",
        "error_type",
        "input_tokens",
        "location",
        "model",
        "operation",
        "outcome",
        "output_tokens",
        "result_count",
        "threshold",
    }
)

# Nos testes, um atributo fora da lista é um erro; em produção, ele é descartado.
strict = False

_tracer = trace.get_tracer("second_brain")
_logger = logs.get_logger("second_brain")
_propagator = TraceContextTextMapPropagator()


def _allowed(attributes: Mapping[str, Attribute | None]) -> dict[str, Attribute]:
    unknown = attributes.keys() - ALLOWED_ATTRIBUTES
    if unknown and strict:
        raise ValueError(f"atributos fora da lista: {sorted(unknown)}")
    return {
        name: value
        for name, value in attributes.items()
        if name in ALLOWED_ATTRIBUTES and value is not None
    }


def setup_telemetry() -> None:
    """Sem destino configurado, os rastros ficam desligados e os logs vão só para a saída."""
    if "OTEL_EXPORTER_OTLP_ENDPOINT" not in os.environ:
        return
    resource = Resource.create({"service.name": os.getenv("OTEL_SERVICE_NAME", "second-brain")})
    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(tracer_provider)
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    logs.set_logger_provider(logger_provider)


def flush() -> None:
    for provider in (trace.get_tracer_provider(), logs.get_logger_provider()):
        if isinstance(provider, TracerProvider | LoggerProvider):
            provider.force_flush()


def _mark_error(span: Span, error: Exception) -> None:
    span.set_status(StatusCode.ERROR)
    span.set_attributes({"error_type": type(error).__name__, "location": _location(error)})


def _location(error: BaseException) -> str:
    frames = traceback.extract_tb(error.__traceback__)
    own = [frame for frame in frames if "second_brain" in Path(frame.filename).parts]
    if not frames:
        return "unknown"
    frame = (own or frames)[-1]
    return f"{Path(frame.filename).name}:{frame.lineno}"


@contextmanager
def step(name: str, **attributes: Attribute | None) -> Generator[None]:
    """Um passo do rastro. Não use em volta de um `yield`: veja `traced`."""
    with _tracer.start_as_current_span(
        name,
        attributes=_allowed(attributes),
        # A mensagem da exceção pode conter texto do diário.
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield
        except Exception as error:
            _mark_error(span, error)
            raise


def traced[T](name: str, items: Generator[T], **attributes: Attribute | None) -> Generator[T]:
    """Um passo que dura o gerador inteiro, mesmo que cada pedaço rode em outra thread."""
    span = _tracer.start_span(name, attributes=_allowed(attributes))
    context = trace.set_span_in_context(span)
    try:
        while True:
            token = attach(context)
            try:
                item = next(items)
            except StopIteration:
                return
            except Exception as error:
                _mark_error(span, error)
                raise
            finally:
                detach(token)
            yield item
    finally:
        token = attach(context)
        try:
            items.close()
        finally:
            detach(token)
            span.end()


def annotate(**attributes: Attribute | None) -> None:
    trace.get_current_span().set_attributes(_allowed(attributes))


def log_event(
    event: str, error: Exception | None = None, /, **attributes: Attribute | None
) -> None:
    if error is not None:
        attributes |= {"error_type": type(error).__name__, "location": _location(error)}
    allowed = _allowed(attributes)
    print(json.dumps({"event": event, "trace_id": current_trace_id(), **allowed}), flush=True)
    is_problem = event != "llm_call"
    _logger.emit(
        body=event,
        attributes=allowed,
        severity_number=SeverityNumber.WARN if is_problem else SeverityNumber.INFO,
        severity_text="WARN" if is_problem else "INFO",
    )


def current_trace_id() -> str | None:
    context = trace.get_current_span().get_span_context()
    return trace.format_trace_id(context.trace_id) if context.is_valid else None


def trace_headers() -> dict[str, str]:
    """O que a fila precisa levar para o rastro continuar do outro lado."""
    headers: dict[str, str] = {}
    _propagator.inject(headers)
    return headers


@contextmanager
def continued_trace(headers: Mapping[str, str]) -> Generator[None]:
    token = attach(_propagator.extract(headers))
    try:
        yield
    finally:
        detach(token)
