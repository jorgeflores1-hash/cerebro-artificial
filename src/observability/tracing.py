"""
OpenTelemetry Tracing - Trazabilidad distribuida con context propagation, spans automáticos, OTLP export
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable, Iterator
from enum import Enum
import time
import threading
import uuid
import contextlib
import sys
import os
from contextvars import ContextVar, copy_context

# Thread-local storage for current span
_thread_local = threading.local()

# OpenTelemetry imports (optional)
try:
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import (
        BatchSpanProcessor,
        ConsoleSpanExporter,
        SimpleSpanExporter,
    )
    from opentelemetry.sdk.resources import Resource, SERVICE_NAME, SERVICE_VERSION
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter as OTLPHTTPExporter
    from opentelemetry.propagate import set_global_textmap
    from opentelemetry.propagators.w3c import TraceContextTextMapPropagator
    from opentelemetry.trace import Status, StatusCode, SpanKind
    from opentelemetry.sdk.trace.sampling import TraceIdRatioBased, ParentBased
    OTEL_AVAILABLE = True
except ImportError:
    OTEL_AVAILABLE = False
    trace = None
    TracerProvider = None
    BatchSpanProcessor = None
    ConsoleSpanExporter = None
    SimpleSpanExporter = None
    Resource = None
    SERVICE_NAME = None
    SERVICE_VERSION = None
    OTLPSpanExporter = None
    OTLPHTTPExporter = None
    set_global_textmap = None
    TraceContextTextMapPropagator = None
    Status = None
    StatusCode = None
    SpanKind = None
    TraceIdRatioBased = None
    ParentBased = None


class SpanKind(Enum):
    INTERNAL = "internal"
    SERVER = "server"
    CLIENT = "client"
    PRODUCER = "producer"
    CONSUMER = "consumer"


@dataclass
class SpanContext:
    """Contexto de span para propagación manual."""
    trace_id: str
    span_id: str
    trace_flags: int = 1  # sampled
    trace_state: str = ""


@dataclass
class SpanData:
    """Datos de un span para exportación manual."""
    name: str
    kind: SpanKind
    start_time: float
    end_time: Optional[float] = None
    attributes: Dict[str, Any] = field(default_factory=dict)
    events: List[Dict] = field(default_factory=list)
    links: List[Dict] = field(default_factory=list)
    status_code: str = "OK"
    status_message: str = ""
    trace_id: str = ""
    span_id: str = ""
    parent_span_id: str = ""
    
    def duration_ms(self) -> float:
        if self.end_time:
            return (self.end_time - self.start_time) * 1000
        return 0.0


class ManualTracer:
    """Tracer manual para cuando OpenTelemetry no está disponible."""
    
    def __init__(self, service_name: str = "cerebro", sample_rate: float = 1.0):
        self.service_name = service_name
        self.sample_rate = sample_rate
        self._spans: List[SpanData] = []
        self._active_spans: Dict[str, SpanData] = {}
        self._lock = threading.Lock()
    
    def _generate_trace_id(self) -> str:
        return uuid.uuid4().hex[:32]
    
    def _generate_span_id(self) -> str:
        return uuid.uuid4().hex[:16]
    
    def start_span(
        self,
        name: str,
        kind: SpanKind = SpanKind.INTERNAL,
        attributes: Dict[str, Any] = None,
        parent_context: Optional[SpanContext] = None,
    ) -> 'ManualSpan':
        """Inicia un nuevo span."""
        trace_id = parent_context.trace_id if parent_context else self._generate_trace_id()
        span_id = self._generate_span_id()
        parent_span_id = parent_context.span_id if parent_context else ""
        
        # Sampling decision
        if self.sample_rate < 1.0:
            # Simple trace-id based sampling
            import hashlib
            hash_val = int(hashlib.md5(trace_id.encode()).hexdigest(), 16)
            if (hash_val / (2**128)) > self.sample_rate:
                # Not sampled - return no-op span
                return ManualSpan(self, name, trace_id, span_id, sampled=False)
        
        span_data = SpanData(
            name=name,
            kind=kind,
            start_time=time.time(),
            attributes=attributes or {},
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
        )
        
        with self._lock:
            self._active_spans[span_id] = span_data
        
        return ManualSpan(self, name, trace_id, span_id, sampled=True, span_data=span_data)
    
    def end_span(self, span: 'ManualSpan'):
        if not span.sampled:
            return
        
        with self._lock:
            if span.span_id in self._active_spans:
                span_data = self._active_spans.pop(span.span_id)
                span_data.end_time = time.time()
                self._spans.append(span_data)
    
    def get_spans(self) -> List[SpanData]:
        with self._lock:
            return list(self._spans)
    
    def clear_spans(self):
        with self._lock:
            self._spans.clear()


class ManualSpan:
    """Span manual para trazabilidad sin OTEL."""
    
    def __init__(
        self,
        tracer: ManualTracer,
        name: str,
        trace_id: str,
        span_id: str,
        sampled: bool = True,
        span_data: Optional[SpanData] = None,
    ):
        self.tracer = tracer
        self.name = name
        self.trace_id = trace_id
        self.span_id = span_id
        self.sampled = sampled
        self._span_data = span_data
        self._ended = False
    
    def set_attribute(self, key: str, value: Any):
        if self.sampled and self._span_data:
            self._span_data.attributes[key] = value
    
    def set_attributes(self, attributes: Dict[str, Any]):
        if self.sampled and self._span_data:
            self._span_data.attributes.update(attributes)
    
    def add_event(self, name: str, attributes: Dict[str, Any] = None):
        if self.sampled and self._span_data:
            self._span_data.events.append({
                "name": name,
                "timestamp": time.time(),
                "attributes": attributes or {},
            })
    
    def set_status(self, status_code: str, message: str = ""):
        if self.sampled and self._span_data:
            self._span_data.status_code = status_code
            self._span_data.status_message = message
    
    def record_exception(self, exception: Exception):
        if self.sampled and self._span_data:
            import traceback
            self._span_data.events.append({
                "name": "exception",
                "timestamp": time.time(),
                "attributes": {
                    "exception.type": type(exception).__name__,
                    "exception.message": str(exception),
                    "exception.traceback": ''.join(traceback.format_exception(
                        type(exception), exception, exception.__traceback__
                    )),
                },
            })
            self._span_data.status_code = "ERROR"
            self._span_data.status_message = str(exception)
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.end()
        return False
    
    def end(self):
        if self._ended:
            return
        self._ended = True
        
        if self.sampled and self._span_data:
            # Auto-set error status if exception occurred
            if hasattr(self, '_exception'):
                pass  # Already handled by record_exception
        
        self.tracer.end_span(self)
    
    def get_span_context(self) -> SpanContext:
        return SpanContext(
            trace_id=self.trace_id,
            span_id=self.span_id,
        )


# =========================================================================
# OPENTELEMETRY INTEGRATION
# =========================================================================

class OTELProvider:
    """Proveedor de OpenTelemetry configurado para Cerebro."""
    
    def __init__(
        self,
        service_name: str = "cerebro",
        service_version: str = "1.0.0",
        environment: str = "development",
        otlp_endpoint: str = "",
        otlp_insecure: bool = True,
        sample_rate: float = 1.0,
        enable_console_export: bool = False,
    ):
        if not OTEL_AVAILABLE:
            raise RuntimeError("OpenTelemetry no está instalado. Instalar con: pip install opentelemetry-api opentelemetry-sdk opentelemetry-exporter-otlp")
        
        self.service_name = service_name
        self.service_version = service_version
        self.environment = environment
        self.otlp_endpoint = otlp_endpoint
        self.otlp_insecure = otlp_insecure
        self.sample_rate = sample_rate
        
        # Configurar Resource
        resource = Resource.create({
            SERVICE_NAME: service_name,
            SERVICE_VERSION: service_version,
            "deployment.environment": environment,
        })
        
        # Configurar sampler
        sampler = ParentBased(TraceIdRatioBased(sample_rate))
        
        # Provider
        self.provider = TracerProvider(resource=resource, sampler=sampler)
        trace.set_tracer_provider(self.provider)
        
        # Configurar propagador W3C TraceContext
        set_global_textmap(TraceContextTextMapPropagator())
        
        # Console exporter (para debugging)
        if enable_console_export:
            console_exporter = ConsoleSpanExporter()
            self.provider.add_span_processor(SimpleSpanExporter(console_exporter))
        
        # OTLP Exporter
        if otlp_endpoint:
            if otlp_endpoint.startswith("http"):
                otlp_exporter = OTLPHTTPExporter(
                    endpoint=otlp_endpoint,
                    insecure=otlp_insecure,
                )
            else:
                otlp_exporter = OTLPSpanExporter(
                    endpoint=otlp_endpoint,
                    insecure=otlp_insecure,
                )
            self.provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
        
        self.tracer = trace.get_tracer(__name__)
    
    def get_tracer(self, name: str = None):
        return self.tracer
    
    def shutdown(self):
        self.provider.shutdown()


# =========================================================================
# CONTEXT PROPAGATION
# =========================================================================

class TraceContextPropagator:
    """Propagador de contexto W3C TraceContext."""
    
    @staticmethod
    def inject(carrier: Dict[str, str], context: Optional[SpanContext] = None) -> Dict[str, str]:
        """Inyecta trace context en carrier (headers)."""
        if context is None:
            # Obtener del contexto actual
            current_span = trace.get_current_span()
            if current_span and current_span.get_span_context().is_valid:
                span_context = current_span.get_span_context()
                carrier["traceparent"] = (
                    f"00-{span_context.trace_id:032x}-{span_context.span_id:016x}-"
                    f"{format(span_context.trace_flags, '02x')}"
                )
                if span_context.trace_state:
                    carrier["tracestate"] = str(span_context.trace_state)
        else:
            carrier["traceparent"] = (
                f"00-{context.trace_id}-{context.span_id}-"
                f"{format(context.trace_flags, '02x')}"
            )
            if context.trace_state:
                carrier["tracestate"] = context.trace_state
        return carrier
    
    @staticmethod
    def extract(carrier: Dict[str, str]) -> Optional[SpanContext]:
        """Extrae trace context de carrier (headers)."""
        traceparent = carrier.get("traceparent") or carrier.get("Traceparent")
        if not traceparent:
            return None
        
        try:
            # Formato: version-trace-id-parent-id-flags
            parts = traceparent.split("-")
            if len(parts) != 4:
                return None
            
            version = parts[0]
            trace_id = parts[1]
            span_id = parts[2]
            flags = parts[3]
            
            trace_state = carrier.get("tracestate") or carrier.get("Tracestate")
            
            return SpanContext(
                trace_id=trace_id,
                span_id=span_id,
                trace_flags=int(flags, 16),
                trace_state=trace_state or "",
            )
        except Exception:
            return None


# Context variables para propagación async
_trace_context: ContextVar = ContextVar("trace_context", default=None)


def get_current_trace_context() -> Optional[SpanContext]:
    return _trace_context.get()


def set_trace_context(context: Optional[SpanContext]):
    _trace_context.set(context)


@contextlib.contextmanager
def trace_context(context: SpanContext):
    token = _trace_context.set(context)
    try:
        yield
    finally:
        _trace_context.reset(token)


# =========================================================================
# AUTO-INSTRUMENTATION HELPERS
# =========================================================================

def create_traced_function(
    tracer,
    name: str,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: Dict[str, Any] = None,
    record_exception: bool = True,
):
    """Decorator para crear función trazada automáticamente."""
    def decorator(func: Callable) -> Callable:
        def wrapper(*args, **kwargs):
            with tracer.start_as_current_span(
                name, kind=kind, attributes=attributes
            ) as span:
                try:
                    result = func(*args, **kwargs)
                    if hasattr(result, '__dict__') or isinstance(result, (dict, list)):
                        span.set_attribute("result.type", type(result).__name__)
                    return result
                except Exception as e:
                    if record_exception:
                        span.record_exception(e)
                    span.set_status(StatusCode.ERROR, str(e))
                    raise
        return wrapper
    return decorator


def trace_method(
    tracer,
    name: str = None,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: Dict[str, Any] = None,
):
    """Decorator para métodos de clase."""
    def decorator(method: Callable) -> Callable:
        span_name = name or f"{method.__qualname__}"
        
        def wrapper(self, *args, **kwargs):
            with tracer.start_as_current_span(
                span_name, kind=kind, attributes=attributes
            ) as span:
                try:
                    return method(self, *args, **kwargs)
                except Exception as e:
                    span.record_exception(e)
                    span.set_status(StatusCode.ERROR, str(e))
                    raise
        return wrapper
    return decorator


# =========================================================================
# HTTP CLIENT INSTRUMENTATION
# =========================================================================

def create_http_client_instrumentation(tracer):
    """Crea instrumentation para cliente HTTP (requests/httpx/aiohttp)."""
    
    def instrument_requests():
        try:
            import requests
            from requests.adapters import HTTPAdapter
            
            original_send = HTTPAdapter.send
            
            def traced_send(self, request, **kwargs):
                url = request.url
                method = request.method
                
                with tracer.start_as_current_span(
                    f"HTTP {method}",
                    kind=SpanKind.CLIENT,
                    attributes={
                        "http.method": method,
                        "http.url": url,
                        "http.target": url,
                    }
                ) as span:
                    # Inject trace context headers
                    headers = {}
                    if OTEL_AVAILABLE:
                        from opentelemetry.propagate import inject
                        inject(headers)
                    request.headers.update(headers)
                    
                    try:
                        response = original_send(self, request, **kwargs)
                        span.set_attribute("http.status_code", response.status_code)
                        if response.status_code >= 400:
                            span.set_status(StatusCode.ERROR, f"HTTP {response.status_code}")
                        return response
                    except Exception as e:
                        span.record_exception(e)
                        span.set_status(StatusCode.ERROR, str(e))
                        raise
            
            HTTPAdapter.send = traced_send
            return True
        except ImportError:
            return False
    
    def instrument_httpx():
        try:
            import httpx
            
            original_send = httpx.Client.send
            
            def traced_send(self, request, **kwargs):
                with tracer.start_as_current_span(
                    f"HTTP {request.method}",
                    kind=SpanKind.CLIENT,
                    attributes={
                        "http.method": request.method,
                        "http.url": str(request.url),
                    }
                ) as span:
                    # Inject trace context
                    if OTEL_AVAILABLE:
                        from opentelemetry.propagate import inject
                        inject(request.headers)
                    
                    try:
                        response = original_send(self, request, **kwargs)
                        span.set_attribute("http.status_code", response.status_code)
                        if response.status_code >= 400:
                            span.set_status(StatusCode.ERROR, f"HTTP {response.status_code}")
                        return response
                    except Exception as e:
                        span.record_exception(e)
                        span.set_status(StatusCode.ERROR, str(e))
                        raise
            
            httpx.Client.send = traced_send
            return True
        except ImportError:
            return False
    
    return {
        "requests": instrument_requests,
        "httpx": instrument_httpx,
    }


# =========================================================================
# DATABASE INSTRUMENTATION
# =========================================================================

def create_db_instrumentation(tracer):
    """Crea instrumentation para base de datos (sqlite3, psycopg2, etc.)."""
    
    def instrument_sqlite3():
        try:
            import sqlite3
            
            # Check if we can monkey-patch (Python < 3.12 typically allows this)
            try:
                sqlite3.Cursor.execute = lambda self, *args, **kwargs: None
            except (TypeError, AttributeError):
                # Can't monkey-patch in this Python version
                return False
            
            original_execute = sqlite3.Cursor.execute
            original_executemany = sqlite3.Cursor.executemany
            
            def traced_execute(self, query, params=None):
                with tracer.start_as_current_span(
                    "sqlite3.execute",
                    kind=SpanKind.CLIENT,
                    attributes={
                        "db.system": "sqlite",
                        "db.operation": "execute",
                        "db.statement": query[:200] if query else "",
                    }
                ) as span:
                    try:
                        return original_execute(self, query, params)
                    except Exception as e:
                        span.record_exception(e)
                        span.set_status(StatusCode.ERROR, str(e))
                        raise
            
            def traced_executemany(self, query, params_list=None):
                with tracer.start_as_current_span(
                    "sqlite3.executemany",
                    kind=SpanKind.CLIENT,
                    attributes={
                        "db.system": "sqlite",
                        "db.operation": "executemany",
                        "db.statement": query[:200] if query else "",
                    }
                ) as span:
                    try:
                        return original_executemany(self, query, params_list)
                    except Exception as e:
                        span.record_exception(e)
                        span.set_status(StatusCode.ERROR, str(e))
                        raise
            
            sqlite3.Cursor.execute = traced_execute
            sqlite3.Cursor.executemany = traced_executemany
            return True
        except (ImportError, TypeError, AttributeError):
            return False
        
    return {
        "sqlite3": instrument_sqlite3,
    }


# =========================================================================
# FACTORY & GLOBAL STATE
# =========================================================================

_otel_provider: Optional[OTELProvider] = None
_manual_tracer: Optional[ManualTracer] = None
_tracer_lock = threading.Lock()


def init_tracing(
    service_name: str = "cerebro",
    service_version: str = "1.0.0",
    environment: str = "development",
    otlp_endpoint: str = "",
    otlp_insecure: bool = True,
    sample_rate: float = 1.0,
    enable_console_export: bool = False,
    force_manual: bool = False,
) -> Any:
    """Inicializa trazabilidad (OTEL o manual)."""
    global _otel_provider, _manual_tracer
    
    with _tracer_lock:
        if not force_manual and OTEL_AVAILABLE and (otlp_endpoint or enable_console_export):
            try:
                _otel_provider = OTELProvider(
                    service_name=service_name,
                    service_version=service_version,
                    environment=environment,
                    otlp_endpoint=otlp_endpoint,
                    otlp_insecure=otlp_insecure,
                    sample_rate=sample_rate,
                    enable_console_export=enable_console_export,
                )
                return _otel_provider.get_tracer()
            except Exception as e:
                print(f"Warning: OTEL initialization failed, falling back to manual tracer: {e}")
        
        # Fallback a tracer manual
        _manual_tracer = ManualTracer(service_name, sample_rate)
        return _manual_tracer


def get_tracer():
    """Obtiene tracer actual."""
    global _otel_provider, _manual_tracer
    with _tracer_lock:
        if _otel_provider:
            return _otel_provider.get_tracer()
        if _manual_tracer is None:
            _manual_tracer = ManualTracer()
        return _manual_tracer


def get_manual_tracer() -> Optional[ManualTracer]:
    global _manual_tracer
    return _manual_tracer


def shutdown_tracing():
    global _otel_provider, _manual_tracer
    with _tracer_lock:
        if _otel_provider:
            _otel_provider.shutdown()
            _otel_provider = None
        _manual_tracer = None


def get_spans() -> List[SpanData]:
    """Obtiene spans recolectados (solo manual tracer)."""
    if _manual_tracer:
        return _manual_tracer.get_spans()
    return []


def clear_spans():
    """Limpia spans recolectados."""
    if _manual_tracer:
        _manual_tracer.clear_spans()


# =========================================================================
# CONTEXT MANAGERS
# =========================================================================

@contextlib.contextmanager
def start_span(
    name: str,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: Dict[str, Any] = None,
):
    """Context manager para iniciar span. Automatically passes parent context."""
    tracer = get_tracer()
    
    # Get current active span as parent
    parent_span = getattr(_thread_local, 'current_span', None)
    parent_context = parent_span.get_span_context() if parent_span else None
    
    if hasattr(tracer, 'start_span'):  # ManualTracer
        span = tracer.start_span(name, kind, attributes, parent_context)
        # Set as current span
        old_span = getattr(_thread_local, 'current_span', None)
        _thread_local.current_span = span
        try:
            yield span
        finally:
            _thread_local.current_span = old_span
            if hasattr(span, 'end'):
                span.end()
    else:  # OTEL Tracer
        with tracer.start_as_current_span(name, kind=kind, attributes=attributes) as span:
            yield span


# =========================================================================
# AUTO-INSTRUMENTATION ON INIT
# =========================================================================

def auto_instrument_all(tracer=None):
    """Auto-instrumenta librerías comunes."""
    tracer = tracer or get_tracer()
    
    results = {}
    
    # HTTP clients
    if hasattr(tracer, 'start_as_current_span'):  # OTEL tracer
        http_instrumentation = create_http_client_instrumentation(tracer)
        results["requests"] = http_instrumentation["requests"]()
        results["httpx"] = http_instrumentation["httpx"]()
    
    # Database
    db_instrumentation = create_db_instrumentation(tracer)
    results["sqlite3"] = db_instrumentation["sqlite3"]()
    
    return results


# =========================================================================
# DEMO
# =========================================================================

if __name__ == "__main__":
    # Demo con tracer manual
    print("=== Manual Tracer Demo ===")
    tracer = init_tracing(
        service_name="cerebro-demo",
        sample_rate=1.0,
        enable_console_export=True,
    )
    
    # Span simple
    with start_span("demo-operation", attributes={"demo": True}) as span:
        span.set_attribute("key", "value")
        span.add_event("checkpoint", {"step": 1})
        
        # Sub-span
        with start_span("sub-operation", attributes={"sub": True}) as sub_span:
            sub_span.set_attribute("sub_key", "sub_value")
        
        print(f"Trace ID: {span.trace_id}")
        print(f"Span ID: {span.span_id}")
    
    # Ver spans recolectados
    spans = get_spans()
    print(f"\nCollected {len(spans)} spans:")
    for span in spans:
        print(f"  {span.name}: {span.duration_ms():.2f}ms")
        for key, value in span.attributes.items():
            print(f"    {key}: {value}")