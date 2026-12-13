"""Tests para Métricas Prometheus."""

import pytest
import sys
import time
import re
from unittest.mock import Mock, patch
sys.path.insert(0, "src")

from observability.metrics import (
    MetricsRegistry, Counter, Gauge, Histogram, Summary,
    MetricType, MetricSample, CardinalityLimiter,
    SystemMetricsCollector, HTTPMetricsMiddleware,
    PAESBusinessMetrics, get_registry, reset_metrics,
    track_duration, track_errors, CardinalityExceededError,
    get_paes_metrics, get_system_collector
)


class TestMetricsRegistry:
    """Tests para MetricsRegistry."""

    def setup_method(self):
        reset_metrics()

    def teardown_method(self):
        reset_metrics()

    def test_registry_creation(self):
        """Test creación de registry."""
        registry = MetricsRegistry()
        assert registry is not None
        assert registry.default_buckets is not None

    def test_counter_creation(self):
        """Test creación de counter."""
        registry = MetricsRegistry()
        counter = registry.counter("test_counter", "Test counter")
        
        assert isinstance(counter, Counter)
        assert counter.name == "test_counter"
        assert counter.metric_type == MetricType.COUNTER

    def test_gauge_creation(self):
        """Test creación de gauge."""
        registry = MetricsRegistry()
        gauge = registry.gauge("test_gauge", "Test gauge")
        
        assert isinstance(gauge, Gauge)
        assert gauge.name == "test_gauge"
        assert gauge.metric_type == MetricType.GAUGE

    def test_histogram_creation(self):
        """Test creación de histogram."""
        registry = MetricsRegistry()
        histogram = registry.histogram("test_hist", "Test histogram")
        
        assert isinstance(histogram, Histogram)
        assert histogram.name == "test_hist"
        assert histogram.metric_type == MetricType.HISTOGRAM

    def test_summary_creation(self):
        """Test creación de summary."""
        registry = MetricsRegistry()
        summary = registry.summary("test_summary", "Test summary")
        
        assert isinstance(summary, Summary)
        assert summary.name == "test_summary"
        assert summary.metric_type == MetricType.SUMMARY

    def test_metric_name_sanitization(self):
        """Test sanitización de nombres."""
        registry = MetricsRegistry()
        
        # Caracteres inválidos se reemplazan
        counter = registry.counter("test-metric.name", "Test")
        assert counter.name == "test_metric_name"
        
        # Empezar con número
        counter2 = registry.counter("123metric", "Test")
        assert counter2.name == "_123metric"

    def test_label_validation(self):
        """Test validación de labels."""
        registry = MetricsRegistry()
        counter = registry.counter("test", "Test")
        
        # Labels válidos
        labeled = counter.with_labels({"method": "GET", "path": "/api"})
        assert labeled.labels == {"method": "GET", "path": "/api"}
        
        # Label name sanitization
        labeled2 = counter.with_labels({"invalid-name": "value"})
        assert "invalid_name" in labeled2.labels

    def test_counter_increment(self):
        """Test incremento de counter."""
        registry = MetricsRegistry()
        counter = registry.counter("test_counter")
        
        counter.inc()
        counter.inc(5.0)
        
        samples = counter.collect()
        assert len(samples) == 1
        assert samples[0].value == 6.0

    def test_counter_negative_raises(self):
        """Test que counter no puede decrementar."""
        registry = MetricsRegistry()
        counter = registry.counter("test")
        
        with pytest.raises(ValueError):
            counter.inc(-1)

    def test_gauge_set_inc_dec(self):
        """Test gauge set/inc/dec."""
        registry = MetricsRegistry()
        gauge = registry.gauge("test_gauge")
        
        gauge.set(10.0)
        assert gauge.collect()[0].value == 10.0
        
        gauge.inc(5.0)
        assert gauge.collect()[0].value == 15.0
        
        gauge.dec(3.0)
        assert gauge.collect()[0].value == 12.0

    def test_histogram_observe(self):
        """Test histogram observe."""
        registry = MetricsRegistry()
        hist = registry.histogram("test_hist", buckets=[0.1, 0.5, 1.0])
        
        hist.observe(0.05)
        hist.observe(0.3)
        hist.observe(0.8)
        
        samples = hist.collect()
        bucket_samples = [s for s in samples if s.name.endswith("_bucket")]
        count_samples = [s for s in samples if s.name.endswith("_count")]
        sum_samples = [s for s in samples if s.name.endswith("_sum")]
        
        assert len(count_samples) == 1
        assert count_samples[0].value == 3
        assert len(sum_samples) == 1
        assert sum_samples[0].value == 1.15  # 0.05 + 0.3 + 0.8

    def test_histogram_buckets(self):
        """Test buckets de histogram."""
        registry = MetricsRegistry()
        hist = registry.histogram("test", buckets=[0.1, 0.5, 1.0])
        
        hist.observe(0.05)  # <= 0.1
        hist.observe(0.3)   # <= 0.5
        hist.observe(0.8)   # <= 1.0
        
        samples = hist.collect()
        bucket_samples = {s.labels.get("le"): s.value for s in samples if s.name.endswith("_bucket")}
        
        assert bucket_samples["0.1"] == 1
        assert bucket_samples["0.5"] == 2
        assert bucket_samples["1.0"] == 3
        assert bucket_samples["+Inf"] == 3

    def test_summary_quantiles(self):
        """Test summary quantiles."""
        registry = MetricsRegistry()
        summary = registry.summary("test_summary")
        
        for v in [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]:
            summary.observe(float(v))
        
        samples = summary.collect()
        quantile_samples = {s.labels.get("quantile"): s.value for s in samples if "quantile" in s.labels}
        
        assert "0.5" in quantile_samples  # median
        assert "0.9" in quantile_samples
        assert "0.95" in quantile_samples
        assert "0.99" in quantile_samples

    def test_prometheus_export_format(self):
        """Test exportación formato Prometheus."""
        registry = MetricsRegistry()
        counter = registry.counter("http_requests_total", "Total requests")
        counter.inc(labels={"method": "GET", "path": "/api"})
        counter.inc(labels={"method": "POST", "path": "/api"})
        
        output = registry.export_prometheus()
        
        assert "# TYPE http_requests_total counter" in output
        assert "# HELP http_requests_total Total requests" in output
        assert 'http_requests_total{method="GET",path="/api"} 1.0' in output
        assert 'http_requests_total{method="POST",path="/api"} 1.0' in output

    def test_metric_reset(self):
        """Test reset de métricas."""
        registry = MetricsRegistry()
        counter = registry.counter("test")
        counter.inc(5)
        
        # Also test with labeled counter
        labeled_counter = registry.counter("test_labeled", labels={"env": "test"})
        labeled_counter.inc(3)
        
        registry.reset()
        
        # Factory collect returns empty after reset (no labeled instances)
        samples = counter.collect()
        assert len(samples) == 0
        
        # Labeled counter also reset
        samples = registry.counter("test_labeled", labels={"env": "test"}).collect()
        assert samples[0].value == 0.0


class TestCardinalityLimiter:
    """Tests para CardinalityLimiter."""

    def test_limit_per_metric(self):
        """Test límite por métrica."""
        limiter = CardinalityLimiter(max_series=5)
        
        for i in range(5):
            assert limiter.check_and_increment("metric", {"label": f"value{i}"}) is True
        
        # 6to debería fallar
        assert limiter.check_and_increment("metric", {"label": "value5"}) is False

    def test_different_metrics_independent(self):
        """Test métricas diferentes independientes."""
        limiter = CardinalityLimiter(max_series=2)
        
        assert limiter.check_and_increment("metric_a", {"v": "1"}) is True
        assert limiter.check_and_increment("metric_a", {"v": "2"}) is True
        assert limiter.check_and_increment("metric_a", {"v": "3"}) is False
        
        # metric_b independiente
        assert limiter.check_and_increment("metric_b", {"v": "1"}) is True
        assert limiter.check_and_increment("metric_b", {"v": "2"}) is True
        assert limiter.check_and_increment("metric_b", {"v": "3"}) is False

    def test_decrement(self):
        """Test decrement."""
        limiter = CardinalityLimiter(max_series=2)
        
        limiter.check_and_increment("metric", {"v": "1"})
        limiter.check_and_increment("metric", {"v": "2"})
        assert limiter.check_and_increment("metric", {"v": "3"}) is False
        
        limiter.decrement("metric")
        assert limiter.check_and_increment("metric", {"v": "3"}) is True

    def test_max_labels_per_metric(self):
        """Test límite de labels por métrica."""
        limiter = CardinalityLimiter(max_labels_per_metric=3)
        
        # 3 labels OK
        assert limiter.check_and_increment("metric", {"a": "1", "b": "2", "c": "3"}) is True
        # 4 labels FAIL
        assert limiter.check_and_increment("metric", {"a": "1", "b": "2", "c": "3", "d": "4"}) is False


class TestSystemMetricsCollector:
    """Tests para SystemMetricsCollector."""

    def setup_method(self):
        reset_metrics()

    def teardown_method(self):
        reset_metrics()

    def test_collect_once(self):
        """Test recolección única."""
        registry = MetricsRegistry()
        collector = SystemMetricsCollector(registry, interval=1.0)
        
        # No debería fallar
        collector.collect_once()
        
        # Verificar que métricas existen
        output = registry.export_prometheus()
        assert "system_cpu_usage_percent" in output
        assert "system_memory_usage_percent" in output
        assert "system_disk_usage_percent" in output

    def test_start_stop(self):
        """Test inicio/parada."""
        registry = MetricsRegistry()
        collector = SystemMetricsCollector(registry, interval=0.1)
        
        collector.start()
        time.sleep(0.2)
        collector.stop()
        
        # Debería haber recolectado al menos una vez
        output = registry.export_prometheus()
        assert "system_cpu_usage_percent" in output


class TestHTTPMetricsMiddleware:
    """Tests para HTTPMetricsMiddleware."""

    def setup_method(self):
        reset_metrics()

    def teardown_method(self):
        reset_metrics()

    def test_middleware_creation(self):
        """Test creación de middleware."""
        registry = MetricsRegistry()
        middleware = HTTPMetricsMiddleware(registry)
        
        assert middleware is not None
        assert "/metrics" in middleware.excluded_paths

    def test_middleware_excluded_paths(self):
        """Test paths excluidos."""
        registry = MetricsRegistry()
        middleware = HTTPMetricsMiddleware(registry, excluded_paths=["/health"])
        
        # Mock handler que retorna response
        def handler(request):
            class Response:
                status_code = 200
                body = b"OK"
            return Response()
        
        class MockRequest:
            path = "/health"
            method = "GET"
        
        wrapped = middleware(handler)
        request = MockRequest()
        response = wrapped(request)
        
        # No debería incrementar métricas para /health
        output = get_registry().export_prometheus()
        assert "http_requests_total" not in output or "health" not in output


class TestPAESBusinessMetrics:
    """Tests para PAESBusinessMetrics."""

    def setup_method(self):
        reset_metrics()

    def teardown_method(self):
        reset_metrics()

    def test_metrics_creation(self):
        """Test creación de métricas PAES."""
        registry = MetricsRegistry()
        paes = PAESBusinessMetrics(registry)
        
        # Verificar que se crearon métricas
        paes.exams_created.inc(labels={"subject": "M1"})
        paes.students_active.set(100)
        paes.diagnostic_accuracy.set(0.85)
        
        output = registry.export_prometheus()
        assert "paes_exams_created_total" in output
        assert "paes_students_active" in output
        assert "paes_diagnostic_accuracy" in output


class TestDecorators:
    """Tests para decoradores de instrumentación."""

    def setup_method(self):
        reset_metrics()

    def teardown_method(self):
        reset_metrics()

    def test_track_duration(self):
        """Test decorator track_duration."""
        registry = MetricsRegistry()
        
        @track_duration("test_function_duration", registry=registry)
        def slow_function():
            time.sleep(0.01)
            return "done"
        
        result = slow_function()
        assert result == "done"
        
        output = registry.export_prometheus()
        assert "test_function_duration" in output

    def test_track_errors(self):
        """Test decorator track_errors."""
        registry = MetricsRegistry()
        
        @track_errors("test_function_errors", registry=registry)
        def failing_function():
            raise ValueError("test error")
        
        with pytest.raises(ValueError):
            failing_function()
        
        output = registry.export_prometheus()
        assert "test_function_errors" in output
        assert "ValueError" in output


class TestGlobalRegistry:
    """Tests para registry global."""

    def teardown_method(self):
        reset_metrics()

    def test_get_registry_singleton(self):
        """Test singleton global registry."""
        r1 = get_registry()
        r2 = get_registry()
        assert r1 is r2

    def test_get_paes_metrics(self):
        """Test get_paes_metrics."""
        paes1 = get_paes_metrics()
        paes2 = get_paes_metrics()
        assert paes1 is paes2

    def test_get_system_collector(self):
        """Test get_system_collector."""
        c1 = get_system_collector()
        c2 = get_system_collector()
        assert c1 is c2

    def test_reset_clears_globals(self):
        """Test reset limpia globals."""
        get_registry().counter("test").inc()
        reset_metrics()
        output = get_registry().export_prometheus()
        assert "test" not in output


if __name__ == "__main__":
    pytest.main([__file__, "-v"])