"""
Structured Logging - JSON logging con correlation IDs, rotación, sampling, niveles configurables
12-factor app compliant: logs a stdout/stderr, sin archivos de log directos (salvo configuración)
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any, Callable, TextIO
from enum import Enum
import json
import logging
import sys
import time
import threading
import uuid
import os
import gzip
import shutil
from datetime import datetime
from contextlib import contextmanager
from pathlib import Path
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
import random


class LogLevel(Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


@dataclass
class LogRecord:
    """Registro de log estructurado."""
    timestamp: str
    level: str
    logger: str
    message: str
    trace_id: str = ""
    span_id: str = ""
    parent_span_id: str = ""
    service: str = "cerebro"
    environment: str = "development"
    version: str = "1.0.0"
    fields: Dict[str, Any] = field(default_factory=dict)
    
    def to_json(self) -> str:
        """Serializa a JSON."""
        data = asdict(self)
        # Filtrar campos vacíos
        return json.dumps({k: v for k, v in data.items() if v}, separators=(',', ':'))
    
    @classmethod
    def from_logging_record(cls, record: logging.LogRecord, 
                            trace_id: str = "", span_id: str = "",
                            parent_span_id: str = "", service: str = "cerebro",
                            environment: str = "development", version: str = "1.0.0") -> 'LogRecord':
        """Crea LogRecord desde logging.LogRecord."""
        return cls(
            timestamp=datetime.utcfromtimestamp(record.created).isoformat() + "Z",
            level=record.levelname,
            logger=record.name,
            message=record.getMessage(),
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
            service=service,
            environment=environment,
            version=version,
            fields=getattr(record, 'structured_fields', {}),
        )


class CorrelationContext:
    """Context manager para correlation IDs."""
    
    _local = threading.local()
    
    @classmethod
    def get_trace_id(cls) -> str:
        return getattr(cls._local, 'trace_id', '')
    
    @classmethod
    def get_span_id(cls) -> str:
        return getattr(cls._local, 'span_id', '')
    
    @classmethod
    def get_parent_span_id(cls) -> str:
        return getattr(cls._local, 'parent_span_id', '')
    
    @classmethod
    def set(cls, trace_id: str = None, span_id: str = None, parent_span_id: str = None):
        if trace_id is not None:
            cls._local.trace_id = trace_id
        if span_id is not None:
            cls._local.span_id = span_id
        if parent_span_id is not None:
            cls._local.parent_span_id = parent_span_id
    
    @classmethod
    def clear(cls):
        cls._local.trace_id = ''
        cls._local.span_id = ''
        cls._local.parent_span_id = ''
    
    @classmethod
    @contextmanager
    def context(cls, trace_id: str = None, span_id: str = None, parent_span_id: str = None):
        old_trace = cls.get_trace_id()
        old_span = cls.get_span_id()
        old_parent = cls.get_parent_span_id()
        
        new_trace = trace_id or str(uuid.uuid4())[:16]
        new_span = span_id or str(uuid.uuid4())[:8]
        new_parent = parent_span_id or old_span
        
        cls.set(new_trace, new_span, new_parent)
        try:
            yield new_trace, new_span, new_parent
        finally:
            if old_trace:
                cls.set(old_trace, old_span, old_parent)
            else:
                cls.clear()


class SamplingFilter:
    """Filtro de sampling para logs de alto volumen."""
    
    def __init__(self, rate: float = 1.0, max_per_second: int = 0):
        self.rate = rate  # 0.0 - 1.0
        self.max_per_second = max_per_second
        self._count = 0
        self._window_start = time.time()
        self._lock = threading.Lock()
    
    def should_log(self, level: int) -> bool:
        # Siempre loggear ERROR y CRITICAL
        if level >= logging.ERROR:
            return True
        
        if self.rate >= 1.0:
            if self.max_per_second > 0:
                with self._lock:
                    now = time.time()
                    if now - self._window_start >= 1.0:
                        self._count = 0
                        self._window_start = now
                    
                    if self._count >= self.max_per_second:
                        return False
                    self._count += 1
            return True
        
        if self.rate <= 0.0:
            return False
        
        with self._lock:
            now = time.time()
            if now - self._window_start >= 1.0:
                self._count = 0
                self._window_start = now
            
            if self.max_per_second > 0 and self._count >= self.max_per_second:
                return False
            
            self._count += 1
            return random.random() < self.rate


class StructuredFormatter(logging.Formatter):
    """Formatter que produce JSON estructurado."""
    
    def __init__(self, service: str = "cerebro", environment: str = "development", 
                 version: str = "1.0.0", include_extra: bool = True):
        super().__init__()
        self.service = service
        self.environment = environment
        self.version = version
        self.include_extra = include_extra
    
    def format(self, record: logging.LogRecord) -> str:
        # Obtener correlation IDs del context
        trace_id = CorrelationContext.get_trace_id()
        span_id = CorrelationContext.get_span_id()
        parent_span_id = CorrelationContext.get_parent_span_id()
        
        log_record = LogRecord.from_logging_record(
            record, trace_id, span_id, parent_span_id,
            self.service, self.environment, self.version
        )
        
        # Handle exception traceback
        if record.exc_info:
            import traceback
            log_record.fields['exception'] = {
                'type': record.exc_info[0].__name__,
                'message': str(record.exc_info[1]),
                'traceback': ''.join(traceback.format_exception(*record.exc_info))
            }
        
        # Agregar campos extra del record si existen
        if self.include_extra:
            extra = {}
            for key, value in record.__dict__.items():
                if key not in {'name', 'msg', 'args', 'levelname', 'levelno', 
                               'pathname', 'filename', 'module', 'lineno',
                               'funcName', 'created', 'msecs', 'relativeCreated',
                               'thread', 'threadName', 'processName', 'process',
                               'getMessage', 'exc_info', 'exc_text', 'stack_info',
                               'structured_fields', '_exc_info'}:
                    extra[key] = value
            
            if extra:
                log_record.fields.update(extra)
        
        return log_record.to_json()


class StructuredLogger:
    """Logger estructurado con contexto de correlación."""
    
    def __init__(self, name: str, logger: logging.Logger = None):
        self.name = name
        self._logger = logger or logging.getLogger(name)
    
    def _log(self, level: int, message: str, **kwargs):
        """Log con campos estructurados."""
        # Separar exc_info de los campos estructurados
        exc_info = kwargs.pop('exc_info', None)
        extra = {'structured_fields': kwargs} if kwargs else {}
        if exc_info is not None:
            self._logger.log(level, message, exc_info=exc_info, extra=extra)
        else:
            self._logger.log(level, message, extra=extra)
    
    def debug(self, message: str, **kwargs):
        self._log(logging.DEBUG, message, **kwargs)
    
    def info(self, message: str, **kwargs):
        self._log(logging.INFO, message, **kwargs)
    
    def warning(self, message: str, **kwargs):
        self._log(logging.WARNING, message, **kwargs)
    
    def error(self, message: str, **kwargs):
        self._log(logging.ERROR, message, **kwargs)
    
    def critical(self, message: str, **kwargs):
        self._log(logging.CRITICAL, message, **kwargs)
    
    def exception(self, message: str, **kwargs):
        """Log exception with traceback."""
        # Don't pass the exception message as the message, use the provided message
        # The exc_info=True will add the traceback to the log record
        self._log(logging.ERROR, message, exc_info=True, **kwargs)
    
    @contextmanager
    def correlate(self, trace_id: str = None, span_id: str = None):
        """Context manager para correlación."""
        with CorrelationContext.context() as (tid, sid, pid):
            yield tid, sid, pid


def get_structured_logger(name: str) -> StructuredLogger:
    """Factory para StructuredLogger."""
    return StructuredLogger(name)


# =========================================================================
# LOGGING CONFIGURATION
# =========================================================================

@dataclass
class LoggingConfig:
    """Configuración de logging."""
    level: LogLevel = LogLevel.INFO
    format_json: bool = True
    service: str = "cerebro"
    environment: str = "development"
    version: str = "1.0.0"
    
    # Output
    output_stdout: bool = True
    output_stderr: bool = False
    output_file: Optional[str] = None
    
    # File rotation
    max_file_size: int = 100 * 1024 * 1024  # 100MB
    max_files: int = 10
    rotation_interval: str = "midnight"  # daily
    
    # Sampling
    sampling_rate: float = 1.0  # 1.0 = 100%
    max_per_second: int = 0  # 0 = unlimited
    
    # Levels por logger
    logger_levels: Dict[str, LogLevel] = field(default_factory=dict)
    
    # Correlation
    auto_correlation: bool = True
    
    # Extra fields siempre incluidos
    default_fields: Dict[str, Any] = field(default_factory=dict)


def configure_logging(config: LoggingConfig = None) -> logging.Logger:
    """
    Configura logging estructurado global.
    """
    config = config or LoggingConfig()
    
    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(config.level.value)
    
    # Limpiar handlers existentes
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Formatter
    if config.format_json:
        formatter = StructuredFormatter(
            service=config.service,
            environment=config.environment,
            version=config.version
        )
    else:
        formatter = logging.Formatter(
            '%(asctime)s %(levelname)s %(name)s %(message)s'
        )
    
    # Sampling filter
    sampling_filter = SamplingFilter(
        rate=config.sampling_rate,
        max_per_second=config.max_per_second
    )
    
    # Handlers
    if config.output_stdout:
        stdout_handler = logging.StreamHandler(sys.stdout)
        stdout_handler.setFormatter(formatter)
        stdout_handler.addFilter(sampling_filter)
        root_logger.addHandler(stdout_handler)
    
    if config.output_stderr:
        stderr_handler = logging.StreamHandler(sys.stderr)
        stderr_handler.setFormatter(formatter)
        stderr_handler.addFilter(sampling_filter)
        stderr_handler.setLevel(logging.WARNING)
        root_logger.addHandler(stderr_handler)
    
    if config.output_file:
        file_handler = TimedRotatingFileHandler(
            config.output_file,
            when=config.rotation_interval,
            backupCount=config.max_files,
            encoding='utf-8'
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(sampling_filter)
        root_logger.addHandler(file_handler)
    
    # Configurar niveles por logger
    for logger_name, level in config.logger_levels.items():
        logging.getLogger(logger_name).setLevel(level.value)
    
    # Default fields
    if config.default_fields:
        old_factory = logging.getLogRecordFactory()
        def record_factory(*args, **kwargs):
            record = old_factory(*args, **kwargs)
            record.structured_fields = config.default_fields
            return record
        logging.setLogRecordFactory(record_factory)
    
    return root_logger


def get_logger(name: str) -> StructuredLogger:
    """Obtiene logger estructurado."""
    return StructuredLogger(name)


# =========================================================================
# CONTEXT VARIABLES PARA ASYNC
# =========================================================================

try:
    import contextvars
    
    trace_id_var = contextvars.ContextVar('trace_id', default='')
    span_id_var = contextvars.ContextVar('span_id', default='')
    parent_span_id_var = contextvars.ContextVar('parent_span_id', default='')
    
    class AsyncCorrelationContext:
        @classmethod
        def get_trace_id(cls) -> str:
            return trace_id_var.get()
        
        @classmethod
        def get_span_id(cls) -> str:
            return span_id_var.get()
        
        @classmethod
        def get_parent_span_id(cls) -> str:
            return parent_span_id_var.get()
        
        @classmethod
        def set(cls, trace_id: str = None, span_id: str = None, parent_span_id: str = None):
            if trace_id is not None:
                trace_id_var.set(trace_id)
            if span_id is not None:
                span_id_var.set(span_id)
            if parent_span_id is not None:
                parent_span_id_var.set(parent_span_id)
        
        @classmethod
        @contextmanager
        def context(cls, trace_id: str = None, span_id: str = None, parent_span_id: str = None):
            old_trace = trace_id_var.get()
            old_span = span_id_var.get()
            old_parent = parent_span_id_var.get()
            
            new_trace = trace_id or str(uuid.uuid4())[:16]
            new_span = span_id or str(uuid.uuid4())[:8]
            new_parent = parent_span_id or old_span
            
            trace_id_var.set(new_trace)
            span_id_var.set(new_span)
            parent_span_id_var.set(new_parent)
            try:
                yield new_trace, new_span, new_parent
            finally:
                trace_id_var.set(old_trace)
                span_id_var.set(old_span)
                parent_span_id_var.set(old_parent)

except ImportError:
    # Python < 3.7 fallback
    AsyncCorrelationContext = CorrelationContext


# =========================================================================
# INTEGRACIÓN CON OTEL (OPENTELEMETRY)
# =========================================================================

class OTELLoggingHandler(logging.Handler):
    """Handler que exporta logs a OpenTelemetry."""
    
    def __init__(self, exporter=None):
        super().__init__()
        self.exporter = exporter
    
    def emit(self, record: logging.LogRecord):
        try:
            if self.exporter:
                # Exportar a OTEL
                pass
        except Exception:
            self.handleError(record)


# =========================================================================
# FACTORY & GLOBAL CONFIG
# ==================================================================_______

_default_config: Optional[LoggingConfig] = None
_config_lock = threading.Lock()


def get_logging_config() -> LoggingConfig:
    global _default_config
    with _config_lock:
        if _default_config is None:
            _default_config = LoggingConfig()
        return _default_config


def setup_logging(config: LoggingConfig = None) -> logging.Logger:
    """Configura logging global."""
    global _default_config
    config = config or get_logging_config()
    with _config_lock:
        _default_config = config
    return configure_logging(config)


def get_logger(name: str) -> StructuredLogger:
    return StructuredLogger(name)


def correlate(trace_id: str = None, span_id: str = None, parent_span_id: str = None):
    """Context manager para correlación (thread-safe)."""
    return CorrelationContext.context(trace_id, span_id, parent_span_id)


def async_correlate(trace_id: str = None, span_id: str = None, parent_span_id: str = None):
    """Context manager para correlación (async-safe)."""
    return AsyncCorrelationContext.context(trace_id, span_id, parent_span_id)


def get_trace_id() -> str:
    return CorrelationContext.get_trace_id()


def get_span_id() -> str:
    return CorrelationContext.get_span_id()


def set_correlation(trace_id: str = None, span_id: str = None, parent_span_id: str = None):
    CorrelationContext.set(trace_id, span_id, parent_span_id)


# =========================================================================
# EXAMPLE USAGE
# =========================================================================

if __name__ == "__main__":
    # Configuración básica
    config = LoggingConfig(
        level=LogLevel.DEBUG,
        format_json=True,
        service="cerebro-demo",
        environment="development",
        output_stdout=True,
        output_file="logs/cerebro.log",
        sampling_rate=1.0,
        logger_levels={
            "urllib3": LogLevel.WARNING,
            "asyncio": LogLevel.WARNING,
        }
    )
    
    root = setup_logging(config)
    
    # Logger estructurado
    logger = get_logger("demo")
    
    # Logs básicos
    logger.info("Application started", version="1.0.0", pid=os.getpid())
    logger.debug("Debug message", extra_field="value")
    logger.warning("Warning message", count=5)
    logger.error("Error occurred", error_code=500)
    
    # Con correlación
    with correlate() as (trace_id, span_id, parent_id):
        logger.info("Request started", trace_id=trace_id, span_id=span_id)
        
        # Sub-operación con nuevo span
        with correlate(parent_span_id=span_id) as (t2, s2, p2):
            logger.info("Sub-operation", trace_id=t2, span_id=s2, parent_span_id=p2)
            logger.info("Sub-operation complete")
        
        logger.info("Request completed", trace_id=trace_id)
    
    # Exception logging
    try:
        raise ValueError("Demo error")
    except Exception:
        logger.exception("Exception caught", error_type="ValueError")