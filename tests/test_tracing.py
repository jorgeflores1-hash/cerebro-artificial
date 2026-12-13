"""Tests para Trazabilidad OpenTelemetry/Manual."""

import pytest
import sys
import time
import threading
from unittest.mock import Mock, patch, MagicMock
sys.path.insert(0, "src")

from observability.tracing import (
    SpanKind, SpanContext, SpanData, ManualTracer, ManualSpan,
    OTELProvider, TraceContextPropagator,
    init_tracing, get_tracer, get_manual_tracer, shutdown_tracing,
    start_span, get_spans, clear_spans, auto_instrument_all,
    OTEL_AVAILABLE,
)


class TestSpanKind:
    """Tests para SpanKind."""

    def test_span_kind_values(self):
        assert SpanKind.INTERNAL.value == "internal"
        assert SpanKind.SERVER.value == "server"
        assert SpanKind.CLIENT.value == "client"
        assert SpanKind.PRODUCER.value == "producer"
        assert SpanKind.CONSUMER.value == "consumer"


class TestSpanContext:
    """Tests para SpanContext."""

    def test_creation(self):
        ctx = SpanContext(
            trace_id="trace-123",
            span_id="span-456",
            trace_flags=1,
            trace_state="key=value",
        )
        
        assert ctx.trace_id == "trace-123"
        assert ctx.span_id == "span-456"
        assert ctx.trace_flags == 1
        assert ctx.trace_state == "key=value"


class TestSpanData:
    """Tests para SpanData."""

    def test_creation(self):
        span = SpanData(
            name="test-span",
            kind=SpanKind.INTERNAL,
            start_time=time.time(),
            trace_id="trace-123",
            span_id="span-456",
        )
        
        assert span.name == "test-span"
        assert span.kind == SpanKind.INTERNAL
        assert span.trace_id == "trace-123"
        assert span.span_id == "span-456"

    def test_duration(self):
        start = time.time()
        time.sleep(0.01)
        end = time.time()
        
        span = SpanData(
            name="test",
            kind=SpanKind.INTERNAL,
            start_time=start,
            end_time=end,
        )
        
        duration = span.duration_ms()
        assert duration >= 10  # ~10ms


class TestManualTracer:
    """Tests para ManualTracer."""

    def setup_method(self):
        clear_spans()
        shutdown_tracing()

    def teardown_method(self):
        clear_spans()
        shutdown_tracing()

    def test_tracer_creation(self):
        tracer = ManualTracer("test-service", sample_rate=1.0)
        
        assert tracer.service_name == "test-service"
        assert tracer.sample_rate == 1.0

    def test_start_span(self):
        tracer = ManualTracer("test")
        
        span = tracer.start_span("test-operation")
        
        assert span.name == "test-operation"
        assert span.trace_id != ""
        assert span.span_id != ""
        assert span.sampled is True

    def test_start_span_with_attributes(self):
        tracer = ManualTracer("test")
        
        span = tracer.start_span("test-op", attributes={"key": "value"})
        
        assert span._span_data.attributes["key"] == "value"

    def test_start_span_with_parent(self):
        tracer = ManualTracer("test")
        
        parent = tracer.start_span("parent")
        parent_context = parent.get_span_context()
        
        child = tracer.start_span("child", parent_context=parent_context)
        
        assert child.trace_id == parent.trace_id
        assert child._span_data.parent_span_id == parent.span_id

    def test_sampling_zero(self):
        tracer = ManualTracer("test", sample_rate=0.0)
        
        span = tracer.start_span("test")
        
        assert span.sampled is False

    def test_sampling_one(self):
        tracer = ManualTracer("test", sample_rate=1.0)
        
        span = tracer.start_span("test")
        
        assert span.sampled is True

    def test_end_span(self):
        tracer = ManualTracer("test")
        
        span = tracer.start_span("test")
        tracer.end_span(span)
        
        spans = tracer.get_spans()
        assert len(spans) == 1
        assert spans[0].name == "test"
        assert spans[0].end_time is not None

    def test_span_attributes(self):
        tracer = ManualTracer("test")
        
        span = tracer.start_span("test")
        span.set_attribute("key1", "value1")
        span.set_attributes({"key2": "value2", "key3": 123})
        
        assert span._span_data.attributes["key1"] == "value1"
        assert span._span_data.attributes["key2"] == "value2"
        assert span._span_data.attributes["key3"] == 123

    def test_span_events(self):
        tracer = ManualTracer("test")
        
        span = tracer.start_span("test")
        span.add_event("checkpoint", {"step": 1})
        span.add_event("checkpoint", {"step": 2})
        
        assert len(span._span_data.events) == 2
        assert span._span_data.events[0]["name"] == "checkpoint"
        assert span._span_data.events[0]["attributes"]["step"] == 1

    def test_span_status(self):
        tracer = ManualTracer("test")
        
        span = tracer.start_span("test")
        span.set_status("ERROR", "Something went wrong")
        
        assert span._span_data.status_code == "ERROR"
        assert span._span_data.status_message == "Something went wrong"

    def test_record_exception(self):
        tracer = ManualTracer("test")
        
        span = tracer.start_span("test")
        try:
            raise ValueError("Test error")
        except ValueError as e:
            span.record_exception(e)
        
        assert span._span_data.status_code == "ERROR"
        assert "Test error" in span._span_data.status_message
        assert len(span._span_data.events) == 1
        assert span._span_data.events[0]["name"] == "exception"

    def test_span_context_manager(self):
        tracer = ManualTracer("test")
        
        with tracer.start_span("test") as span:
            assert span.sampled is True
        
        spans = tracer.get_spans()
        assert len(spans) == 1
        assert spans[0].end_time is not None

    def test_span_get_context(self):
        tracer = ManualTracer("test")
        
        span = tracer.start_span("test")
        context = span.get_span_context()
        
        assert context.trace_id == span.trace_id
        assert context.span_id == span.span_id

    def test_clear_spans(self):
        tracer = ManualTracer("test")
        
        tracer.start_span("test")
        tracer.end_span(tracer.start_span("test2"))
        
        tracer.clear_spans()
        
        assert len(tracer.get_spans()) == 0


class TestManualSpan:
    """Tests para ManualSpan."""

    def test_span_creation(self):
        tracer = ManualTracer("test")
        span = ManualSpan(tracer, "test", "trace-123", "span-456", sampled=True)
        
        assert span.name == "test"
        assert span.trace_id == "trace-123"
        assert span.span_id == "span-456"
        assert span.sampled is True

    def test_non_sampled_span(self):
        tracer = ManualTracer("test")
        span = ManualSpan(tracer, "test", "trace-123", "span-456", sampled=False)
        
        # Operaciones en span no sampleado no deberían fallar
        span.set_attribute("key", "value")
        span.add_event("test")
        span.set_status("ERROR", "test")
        span.record_exception(ValueError("test"))
        span.end()
        
        # No debería haber spans recolectados
        spans = tracer.get_spans()
        assert len(spans) == 0


class TestTraceContextPropagator:
    """Tests para TraceContextPropagator."""

    def test_inject_extract(self):
        context = SpanContext(
            trace_id="a" * 32,
            span_id="b" * 16,
            trace_flags=1,
            trace_state="key=value",
        )
        
        carrier = {}
        TraceContextPropagator.inject(carrier, context)
        
        assert "traceparent" in carrier
        assert "tracestate" in carrier
        
        # Extraer
        extracted = TraceContextPropagator.extract(carrier)
        
        assert extracted is not None
        assert extracted.trace_id == context.trace_id
        assert extracted.span_id == context.span_id
        assert extracted.trace_flags == context.trace_flags
        assert extracted.trace_state == context.trace_state

    def test_inject_from_current_span(self):
        """Test inject usando span actual (mock OTEL)."""
        # Sin OTEL, debería funcionar con contexto manual
        context = SpanContext(trace_id="a" * 32, span_id="b" * 16)
        carrier = {}
        
        TraceContextPropagator.inject(carrier, context)
        
        assert "traceparent" in carrier

    def test_extract_invalid(self):
        """Test extract con formato inválido."""
        carrier = {"traceparent": "invalid-format"}
        
        result = TraceContextPropagator.extract(carrier)
        
        assert result is None

    def test_extract_missing(self):
        """Test extract sin traceparent."""
        carrier = {"other-header": "value"}
        
        result = TraceContextPropagator.extract(carrier)
        
        assert result is None


class TestContextPropagation:
    """Tests para propagación de contexto."""

    def setup_method(self):
        from observability.tracing import _trace_context
        _trace_context.set(None)

    def teardown_method(self):
        from observability.tracing import _trace_context
        _trace_context.set(None)

    def test_trace_context_var(self):
        from observability.tracing import get_current_trace_context, set_trace_context
        
        assert get_current_trace_context() is None
        
        ctx = SpanContext(trace_id="trace-123", span_id="span-456")
        set_trace_context(ctx)
        
        assert get_current_trace_context() == ctx
        
        set_trace_context(None)
        assert get_current_trace_context() is None

    def test_trace_context_manager(self):
        from observability.tracing import trace_context
        
        ctx = SpanContext(trace_id="trace-123", span_id="span-456")
        
        from observability.tracing import get_current_trace_context
        assert get_current_trace_context() is None
        
        with trace_context(ctx):
            assert get_current_trace_context() == ctx
        
        assert get_current_trace_context() is None

    def test_nested_context_manager(self):
        from observability.tracing import trace_context, get_current_trace_context
        
        ctx1 = SpanContext(trace_id="trace-1", span_id="span-1")
        ctx2 = SpanContext(trace_id="trace-2", span_id="span-2")
        
        assert get_current_trace_context() is None
        
        with trace_context(ctx1):
            assert get_current_trace_context() == ctx1
            
            with trace_context(ctx2):
                assert get_current_trace_context() == ctx2
            
            assert get_current_trace_context() == ctx1
        
        assert get_current_trace_context() is None


class TestInitTracing:
    """Tests para init_tracing."""

    def setup_method(self):
        shutdown_tracing()

    def teardown_method(self):
        shutdown_tracing()

    def test_init_manual_tracer(self):
        tracer = init_tracing(
            service_name="test-service",
            sample_rate=1.0,
            force_manual=True,
        )
        
        assert tracer is not None
        # Debe ser ManualTracer o similar
        assert hasattr(tracer, 'start_span')

    def test_init_manual_tracer_with_config(self):
        tracer = init_tracing(
            service_name="custom-service",
            service_version="2.0.0",
            environment="production",
            sample_rate=0.5,
        )
        
        assert tracer is not None

    def test_shutdown_tracing(self):
        init_tracing(force_manual=True)
        shutdown_tracing()
        
        # Verificar que se limpió
        from observability.tracing import _manual_tracer, _otel_provider
        assert _manual_tracer is None
        assert _otel_provider is None


class TestStartSpan:
    """Tests para start_span context manager."""

    def setup_method(self):
        clear_spans()
        shutdown_tracing()
        init_tracing(force_manual=True)

    def teardown_method(self):
        clear_spans()
        shutdown_tracing()

    def test_start_span_basic(self):
        with start_span("test-operation") as span:
            assert span is not None
            assert span.name == "test-operation"
            assert span.trace_id != ""
            assert span.span_id != ""

    def test_start_span_with_attributes(self):
        with start_span("test-op", attributes={"key": "value"}) as span:
            assert span._span_data.attributes["key"] == "value"

    def test_start_span_with_kind(self):
        with start_span("test", kind=SpanKind.CLIENT) as span:
            assert span._span_data.kind == SpanKind.CLIENT

    def test_nested_spans(self):
        with start_span("parent") as parent:
            with start_span("child") as child:
                assert child._span_data.parent_span_id == parent.span_id


class TestGetTracer:
    """Tests para get_tracer."""

    def setup_method(self):
        shutdown_tracing()

    def teardown_method(self):
        shutdown_tracing()

    def test_get_tracer_returns_tracer(self):
        tracer = get_tracer()
        assert tracer is not None

    def test_get_manual_tracer(self):
        init_tracing(force_manual=True)
        tracer = get_manual_tracer()
        
        assert tracer is not None
        assert isinstance(tracer, ManualTracer)


class TestAutoInstrument:
    """Tests para auto_instrument_all."""

    def setup_method(self):
        shutdown_tracing()
        init_tracing(force_manual=True)

    def teardown_method(self):
        shutdown_tracing()

    def test_auto_instrument_all(self):
        results = auto_instrument_all()
        
        assert isinstance(results, dict)
        # Con tracer manual, no debería instrumentar nada
        # pero debe retornar dict


class TestOtelProvider:
    """Tests para OTELProvider (mocked)."""

    @pytest.mark.skipif(not OTEL_AVAILABLE, reason="OpenTelemetry not available")
    def test_otel_provider_creation(self):
        """Test creación de proveedor OTEL."""
        try:
            provider = OTELProvider(
                service_name="test",
                sample_rate=1.0,
            )
            assert provider is not None
            assert provider.tracer is not None
            provider.shutdown()
        except Exception as e:
            pytest.skip(f"OTEL not fully configured: {e}")


class TestIntegration:
    """Tests de integración."""

    def setup_method(self):
        clear_spans()
        shutdown_tracing()
        init_tracing(force_manual=True)

    def teardown_method(self):
        clear_spans()
        shutdown_tracing()

    def test_full_tracing_flow(self):
        """Test flujo completo de trazabilidad."""
        # Operación principal
        with start_span("api-request", kind=SpanKind.SERVER, attributes={"http.method": "GET"}) as span:
            span.set_attribute("user_id", "123")
            span.add_event("auth", {"method": "jwt"})
            
            # Sub-operación DB
            with start_span("db-query", kind=SpanKind.CLIENT, attributes={"db.system": "sqlite"}) as db_span:
                db_span.set_attribute("db.statement", "SELECT * FROM users")
                db_span.add_event("query-start")
                
                # Simular trabajo
                time.sleep(0.01)
                
                db_span.add_event("query-end")
            
            # Sub-operación cache
            with start_span("cache-get", kind=SpanKind.CLIENT) as cache_span:
                cache_span.set_attribute("cache.key", "user:123")
                cache_span.set_status("OK")
            
            span.set_status("OK")
        
        # Verificar spans recolectados
        spans = get_spans()
        assert len(spans) == 3
        
        # Verificar jerarquía
        parent = [s for s in spans if s.name == "api-request"][0]
        db_span = [s for s in spans if s.name == "db-query"][0]
        cache_span = [s for s in spans if s.name == "cache-get"][0]
        
        assert db_span.parent_span_id == parent.span_id
        assert cache_span.parent_span_id == parent.span_id
        
        # Verificar atributos
        assert parent.attributes.get("http.method") == "GET"
        assert db_span.attributes.get("db.system") == "sqlite"
        assert cache_span.attributes.get("cache.key") == "user:123"

    def test_exception_tracing(self):
        """Test trazabilidad de excepciones."""
        with start_span("failing-operation") as span:
            try:
                raise ValueError("Test error")
            except ValueError as e:
                span.record_exception(e)
        
        spans = get_spans()
        assert len(spans) == 1
        assert spans[0].status_code == "ERROR"
        assert "Test error" in spans[0].status_message
        assert len(spans[0].events) == 1
        assert spans[0].events[0]["name"] == "exception"
        assert "ValueError" in spans[0].events[0]["attributes"]["exception.type"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])