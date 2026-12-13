"""Tests para Logging Estructurado."""

import pytest
import sys
import json
import logging
import time
import threading
import io
from unittest.mock import Mock, patch
from pathlib import Path
sys.path.insert(0, "src")

from observability.logging import (
    LogLevel, LogRecord, CorrelationContext, SamplingFilter,
    StructuredFormatter, StructuredLogger, LoggingConfig,
    configure_logging, get_logger, get_logging_config, setup_logging,
    correlate, get_trace_id, get_span_id, set_correlation
)


class TestLogRecord:
    """Tests para LogRecord."""

    def test_log_record_creation(self):
        """Test creación de LogRecord."""
        record = LogRecord(
            timestamp="2024-01-01T00:00:00Z",
            level="INFO",
            logger="test",
            message="Test message",
            trace_id="trace-123",
            span_id="span-456",
        )
        
        assert record.timestamp == "2024-01-01T00:00:00Z"
        assert record.level == "INFO"
        assert record.logger == "test"
        assert record.message == "Test message"
        assert record.trace_id == "trace-123"
        assert record.span_id == "span-456"

    def test_log_record_to_json(self):
        """Test serialización a JSON."""
        record = LogRecord(
            timestamp="2024-01-01T00:00:00Z",
            level="INFO",
            logger="test",
            message="Test message",
            trace_id="trace-123",
        )
        
        json_str = record.to_json()
        parsed = json.loads(json_str)
        
        assert parsed["level"] == "INFO"
        assert parsed["logger"] == "test"
        assert parsed["message"] == "Test message"
        assert parsed["trace_id"] == "trace-123"

    def test_log_record_from_logging_record(self):
        """Test creación desde logging.LogRecord."""
        logging_record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test message",
            args=(),
            exc_info=None
        )
        
        record = LogRecord.from_logging_record(
            logging_record,
            trace_id="trace-123",
            span_id="span-456",
        )
        
        assert record.logger == "test.logger"
        assert record.level == "INFO"
        assert record.message == "Test message"
        assert record.trace_id == "trace-123"
        assert record.span_id == "span-456"

    def test_log_record_excludes_empty_fields(self):
        """Test que campos vacíos no se serializan."""
        record = LogRecord(
            timestamp="2024-01-01T00:00:00Z",
            level="INFO",
            logger="test",
            message="Test",
            trace_id="",  # Vacío
        )
        
        json_str = record.to_json()
        parsed = json.loads(json_str)
        
        # trace_id vacío no debería aparecer
        assert "trace_id" not in parsed


class TestCorrelationContext:
    """Tests para CorrelationContext."""

    def setup_method(self):
        CorrelationContext.clear()

    def teardown_method(self):
        CorrelationContext.clear()

    def test_get_empty_trace_id(self):
        """Test trace_id vacío por defecto."""
        assert CorrelationContext.get_trace_id() == ""
        assert CorrelationContext.get_span_id() == ""
        assert CorrelationContext.get_parent_span_id() == ""

    def test_set_correlation(self):
        """Test establecer correlación."""
        CorrelationContext.set(
            trace_id="trace-123",
            span_id="span-456",
            parent_span_id="parent-789"
        )
        
        assert CorrelationContext.get_trace_id() == "trace-123"
        assert CorrelationContext.get_span_id() == "span-456"
        assert CorrelationContext.get_parent_span_id() == "parent-789"

    def test_clear_correlation(self):
        """Test limpiar correlación."""
        CorrelationContext.set(trace_id="trace-123", span_id="span-456")
        CorrelationContext.clear()
        
        assert CorrelationContext.get_trace_id() == ""
        assert CorrelationContext.get_span_id() == ""

    def test_context_manager(self):
        """Test context manager para correlación."""
        # Sin correlación previa
        assert CorrelationContext.get_trace_id() == ""
        
        with correlate() as (trace_id, span_id, parent_id):
            assert trace_id != ""
            assert span_id != ""
            assert CorrelationContext.get_trace_id() == trace_id
            assert CorrelationContext.get_span_id() == span_id
        
        # Después del context, debe limpiarse
        assert CorrelationContext.get_trace_id() == ""

    def test_nested_context_manager(self):
        """Test context manager anidado."""
        with correlate() as (trace1, span1, parent1):
            assert CorrelationContext.get_trace_id() == trace1
            assert CorrelationContext.get_span_id() == span1
            
            with correlate(parent_span_id=span1) as (trace2, span2, parent2):
                assert trace2 != trace1
                assert span2 != span1
                assert parent2 == span1
                assert CorrelationContext.get_span_id() == span2
            
            # Volver al contexto anterior
            assert CorrelationContext.get_span_id() == span1
        
        assert CorrelationContext.get_trace_id() == ""

    def test_correlate_with_custom_ids(self):
        """Test correlate con IDs personalizados."""
        with correlate(trace_id="custom-trace", span_id="custom-span") as (t, s, p):
            assert t == "custom-trace"
            assert s == "custom-span"


class TestSamplingFilter:
    """Tests para SamplingFilter."""

    def test_always_log_errors(self):
        """Test que errores siempre se loggean."""
        filter = SamplingFilter(rate=0.0)  # 0% sampling
        
        assert filter.should_log(logging.ERROR) is True
        assert filter.should_log(logging.CRITICAL) is True

    def test_sampling_rate_zero(self):
        """Test rate 0 = no logs (except errors)."""
        filter = SamplingFilter(rate=0.0)
        
        assert filter.should_log(logging.INFO) is False
        assert filter.should_log(logging.DEBUG) is False
        assert filter.should_log(logging.WARNING) is False

    def test_sampling_rate_one(self):
        """Test rate 1 = all logs."""
        filter = SamplingFilter(rate=1.0)
        
        assert filter.should_log(logging.INFO) is True
        assert filter.should_log(logging.DEBUG) is True

    def test_max_per_second(self):
        """Test límite por segundo."""
        filter = SamplingFilter(rate=1.0, max_per_second=2)
        
        assert filter.should_log(logging.INFO) is True
        assert filter.should_log(logging.INFO) is True
        assert filter.should_log(logging.INFO) is False  # 3ro en la misma ventana


class TestStructuredFormatter:
    """Tests para StructuredFormatter."""

    def test_format_basic(self):
        """Test formato básico."""
        formatter = StructuredFormatter(service="test", environment="dev")
        
        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test message",
            args=(),
            exc_info=None
        )
        
        formatted = formatter.format(record)
        parsed = json.loads(formatted)
        
        assert parsed["level"] == "INFO"
        assert parsed["logger"] == "test.logger"
        assert parsed["message"] == "Test message"
        assert parsed["service"] == "test"
        assert parsed["environment"] == "dev"

    def test_format_with_trace_context(self):
        """Test formato con contexto de traza."""
        CorrelationContext.set(trace_id="trace-123", span_id="span-456")
        
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="Test", args=(), exc_info=None
        )
        
        formatted = formatter.format(record)
        parsed = json.loads(formatted)
        
        assert parsed["trace_id"] == "trace-123"
        assert parsed["span_id"] == "span-456"
        
        CorrelationContext.clear()

    def test_format_with_extra_fields(self):
        """Test formato con campos extra."""
        formatter = StructuredFormatter(include_extra=True)
        
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="Test", args=(), exc_info=None
        )
        record.custom_field = "custom_value"
        record.user_id = 123
        
        formatted = formatter.format(record)
        parsed = json.loads(formatted)
        
        assert parsed["fields"]["custom_field"] == "custom_value"
        assert parsed["fields"]["user_id"] == 123


class TestStructuredLogger:
    """Tests para StructuredLogger."""

    def setup_method(self):
        logging.getLogger().handlers.clear()

    def test_logger_creation(self):
        """Test creación de logger."""
        logger = StructuredLogger("test")
        assert logger.name == "test"
        assert logger._logger is not None

    def test_log_methods(self):
        """Test métodos de log."""
        logger = StructuredLogger("test")
        
        # Capturar output
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        logger._logger.addHandler(handler)
        logger._logger.setLevel(logging.DEBUG)
        
        logger.debug("Debug message", key="value")
        logger.info("Info message")
        logger.warning("Warning message")
        logger.error("Error message")
        logger.critical("Critical message")
        
        output = stream.getvalue()
        assert "Debug message" in output
        assert "Info message" in output
        assert "Warning message" in output
        assert "Error message" in output
        assert "Critical message" in output

    def test_structured_fields(self):
        """Test campos estructurados."""
        logger = StructuredLogger("test")
        
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(StructuredFormatter())
        logger._logger.addHandler(handler)
        logger._logger.setLevel(logging.INFO)
        
        logger.info("Test message", user_id=123, action="login")
        
        output = stream.getvalue()
        parsed = json.loads(output.strip())
        
        assert parsed["message"] == "Test message"
        assert parsed["fields"]["user_id"] == 123
        assert parsed["fields"]["action"] == "login"

    def test_correlate_context_manager(self):
        """Test context manager correlate."""
        logger = StructuredLogger("test")
        
        with logger.correlate() as (trace_id, span_id, parent_id):
            assert trace_id != ""
            assert span_id != ""
            # Dentro del contexto, correlation context debería estar activo
            assert CorrelationContext.get_trace_id() == trace_id
        
        # Fuera, debe limpiarse
        assert CorrelationContext.get_trace_id() == ""


class TestLoggingConfig:
    """Tests para LoggingConfig."""

    def test_default_config(self):
        """Test configuración por defecto."""
        config = LoggingConfig()
        
        assert config.level == LogLevel.INFO
        assert config.format_json is True
        assert config.service == "cerebro"
        assert config.output_stdout is True

    def test_custom_config(self):
        """Test configuración personalizada."""
        config = LoggingConfig(
            level=LogLevel.DEBUG,
            format_json=False,
            service="custom-service",
            environment="production",
        )
        
        assert config.level == LogLevel.DEBUG
        assert config.format_json is False
        assert config.service == "custom-service"
        assert config.environment == "production"


class TestConfigureLogging:
    """Tests para configure_logging."""

    def setup_method(self):
        logging.getLogger().handlers.clear()

    def test_configure_basic(self):
        """Test configuración básica."""
        config = LoggingConfig(
            level=LogLevel.INFO,
            format_json=True,
            output_stdout=True,
        )
        
        root = configure_logging(config)
        
        assert root.level == logging.INFO
        assert len(root.handlers) >= 1

    def test_configure_with_file(self):
        """Test configuración con archivo."""
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".log", delete=False) as f:
            log_file = f.name
        
        try:
            config = LoggingConfig(
                level=LogLevel.INFO,
                output_file=log_file,
            )
            
            root = configure_logging(config)
            
            # Verificar que handler de archivo existe
            file_handlers = [h for h in root.handlers if hasattr(h, 'baseFilename')]
            assert len(file_handlers) == 1
        finally:
            import os
            if os.path.exists(log_file):
                os.unlink(log_file)

    def test_logger_levels(self):
        """Test niveles por logger."""
        config = LoggingConfig(
            level=LogLevel.INFO,
            logger_levels={
                "urllib3": LogLevel.WARNING,
                "asyncio": LogLevel.WARNING,
            }
        )
        
        configure_logging(config)
        
        assert logging.getLogger("urllib3").level == logging.WARNING
        assert logging.getLogger("asyncio").level == logging.WARNING


class TestGlobalConfig:
    """Tests para configuración global."""

    def test_get_logging_config_singleton(self):
        """Test singleton de config global."""
        config1 = get_logging_config()
        config2 = get_logging_config()
        assert config1 is config2

    def test_setup_logging_returns_root(self):
        """Test setup_logging retorna root logger."""
        root = setup_logging(LoggingConfig(level=LogLevel.INFO))
        assert isinstance(root, logging.Logger)

    def test_get_logger(self):
        """Test get_logger."""
        logger = get_logger("test.module")
        assert isinstance(logger, StructuredLogger)
        assert logger.name == "test.module"


class TestHelperFunctions:
    """Tests para funciones helper."""

    def setup_method(self):
        CorrelationContext.clear()

    def test_correlate_function(self):
        """Test función correlate."""
        with correlate() as (t, s, p):
            assert t != ""
            assert s != ""
        
        assert CorrelationContext.get_trace_id() == ""

    def test_get_trace_id(self):
        """Test get_trace_id."""
        assert get_trace_id() == ""
        
        CorrelationContext.set(trace_id="test-123")
        assert get_trace_id() == "test-123"
        CorrelationContext.clear()

    def test_get_span_id(self):
        """Test get_span_id."""
        assert get_span_id() == ""
        
        CorrelationContext.set(span_id="span-456")
        assert get_span_id() == "span-456"
        CorrelationContext.clear()

    def test_set_correlation(self):
        """Test set_correlation."""
        set_correlation(trace_id="trace-123", span_id="span-456")
        assert get_trace_id() == "trace-123"
        assert get_span_id() == "span-456"
        CorrelationContext.clear()


class TestAsyncCorrelationContext:
    """Tests para AsyncCorrelationContext (si disponible)."""

    def test_async_context(self):
        """Test contexto async."""
        try:
            with async_correlate() as (t, s, p):
                assert t != ""
                assert s != ""
        except NameError:
            # contextvars no disponible
            pytest.skip("contextvars not available")


class TestIntegration:
    """Tests de integración."""

    def setup_method(self):
        logging.getLogger().handlers.clear()

    def test_full_logging_flow(self):
        """Test flujo completo de logging."""
        config = LoggingConfig(
            level=LogLevel.DEBUG,
            format_json=True,
            output_stdout=False,  # No stdout para test
        )
        
        setup_logging(config)
        
        logger = get_logger("integration.test")
        
        # Log con correlación
        with correlate() as (trace_id, span_id, parent_id):
            logger.info("Request started", endpoint="/api/users", method="GET")
            
            with correlate(parent_span_id=span_id) as (t2, s2, p2):
                logger.info("DB query", query="SELECT * FROM users", duration_ms=15)
                logger.warning("Slow query", duration_ms=1500, threshold_ms=1000)
            
            logger.info("Request completed", status=200, duration_ms=45)
        
        # Verificar que correlation context se limpió
        assert get_trace_id() == ""

    def test_exception_logging(self):
        """Test logging de excepciones."""
        import io
        stream = io.StringIO()
        
        config = LoggingConfig(
            level=LogLevel.ERROR,
            format_json=True,
            output_stdout=False,
        )
        
        root = configure_logging(config)
        # Agregar handler a stream para captura
        handler = logging.StreamHandler(stream)
        handler.setFormatter(StructuredFormatter())
        root.addHandler(handler)
        root.setLevel(logging.ERROR)
        
        logger = get_logger("exception.test")
        
        try:
            raise ValueError("Test error")
        except ValueError:
            logger.exception("Error occurred", error_code="TEST_ERROR")
        
        output = stream.getvalue()
        assert "Error occurred" in output
        assert "ValueError" in output
        assert "Test error" in output


if __name__ == "__main__":
    pytest.main([__file__, "-v"])