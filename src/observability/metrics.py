"""
Prometheus Metrics Exporter - Métricas RED/USE y PAES Business
Exportador nativo Prometheus sin dependencias externas pesadas
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Callable, Any, Union
from enum import Enum
import time
import threading
import functools
import re
from collections import defaultdict
from contextlib import contextmanager
import psutil
import sys


class MetricType(Enum):
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    SUMMARY = "summary"


@dataclass
class MetricLabel:
    """Etiqueta de métrica con validación de cardinalidad."""
    name: str
    value: str
    
    def __post_init__(self):
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', self.name):
            raise ValueError(f"Invalid label name: {self.name}")
        if len(self.value) > 256:
            raise ValueError(f"Label value too long: {self.value[:50]}...")


@dataclass
class MetricSample:
    """Muestra individual de métrica."""
    name: str
    metric_type: MetricType
    labels: Dict[str, str]
    value: float
    timestamp: float = field(default_factory=time.time)
    exemplar: Optional[Dict] = None


class CardinalityLimiter:
    """Limita cardinalidad de series temporales."""
    
    def __init__(self, max_series: int = 10000, max_labels_per_metric: int = 10):
        self.max_series = max_series
        self.max_labels_per_metric = max_labels_per_metric
        self._series_count: Dict[str, int] = defaultdict(int)
        self._lock = threading.Lock()
    
    def check_and_increment(self, metric_name: str, labels: Dict[str, str]) -> bool:
        with self._lock:
            if len(labels) > self.max_labels_per_metric:
                return False
            current = self._series_count[metric_name]
            if current >= self.max_series:
                return False
            self._series_count[metric_name] = current + 1
            return True
    
    def decrement(self, metric_name: str):
        with self._lock:
            if self._series_count[metric_name] > 0:
                self._series_count[metric_name] -= 1
    
    def get_stats(self) -> Dict:
        with self._lock:
            return {
                "total_series": sum(self._series_count.values()),
                "by_metric": dict(self._series_count),
            }


class Metric:
    """Clase base para métricas - factory con with_labels."""
    
    def __init__(self, name: str, metric_type: MetricType, description: str, registry: 'MetricsRegistry'):
        self.name = name
        self.metric_type = metric_type
        self.description = description
        self.registry = registry
        self._label_sets: Dict[str, 'LabeledMetric'] = {}
        self._lock = threading.Lock()
    
    def with_labels(self, labels: Dict[str, str]) -> 'LabeledMetric':
        """Retorna versión con etiquetas fijas."""
        labels = self.registry._validate_labels(labels)
        label_key = ",".join(f"{k}={v}" for k, v in sorted(labels.items()))
        
        with self._lock:
            if label_key not in self._label_sets:
                if not self.registry.cardinality_limiter.check_and_increment(self.name, labels):
                    raise CardinalityExceededError(
                        f"Cardinality limit exceeded for metric {self.name}"
                    )
                self._label_sets[label_key] = self._create_labeled(labels)
            return self._label_sets[label_key]
    
    def _create_labeled(self, labels: Dict[str, str]) -> 'LabeledMetric':
        raise NotImplementedError
    
    def collect(self) -> List['MetricSample']:
        samples = []
        with self._lock:
            for labeled in self._label_sets.values():
                samples.extend(labeled.collect())
        return samples
    
    def reset(self):
        with self._lock:
            for labeled in self._label_sets.values():
                labeled.reset()
            self._label_sets.clear()


class LabeledMetric:
    """Métrica con etiquetas fijas - almacena valor actual."""
    
    def __init__(self, name: str, metric_type: MetricType, labels: Dict[str, str], registry: 'MetricsRegistry'):
        self.name = name
        self.metric_type = metric_type
        self.labels = labels
        self.registry = registry
        self._description = ""
    
    def collect(self) -> List['MetricSample']:
        raise NotImplementedError
    
    def reset(self):
        raise NotImplementedError


class Counter(Metric):
    """Contador monotonically increasing."""
    
    def __init__(self, name: str, description: str, registry: 'MetricsRegistry'):
        super().__init__(name, MetricType.COUNTER, description, registry)
    
    def _create_labeled(self, labels: Dict[str, str]) -> 'CounterValue':
        return CounterValue(self.name, labels, self.registry)
    
    def inc(self, value: float = 1.0, labels: Dict[str, str] = None):
        """Incrementa counter con labels opcionales."""
        labeled = self.with_labels(labels or {})
        labeled.inc(value)


class CounterValue:
    """Valor concreto de counter con labels fijos."""
    
    def __init__(self, name: str, labels: Dict[str, str], registry: 'MetricsRegistry'):
        self.name = name
        self.labels = labels
        self.registry = registry
        self._value = 0.0
        self._lock = threading.Lock()
    
    def inc(self, value: float = 1.0):
        if value < 0:
            raise ValueError("Counter cannot decrease")
        with self._lock:
            self._value += value
    
    def collect(self) -> List['MetricSample']:
        with self._lock:
            return [MetricSample(
                name=self.name,
                metric_type=MetricType.COUNTER,
                labels=self.labels,
                value=self._value,
            )]
    
    def reset(self):
        with self._lock:
            self._value = 0.0


class Gauge(Metric):
    """Valor que puede subir y bajar."""
    
    def __init__(self, name: str, description: str, registry: 'MetricsRegistry'):
        super().__init__(name, MetricType.GAUGE, description, registry)
    
    def _create_labeled(self, labels: Dict[str, str]) -> 'GaugeValue':
        return GaugeValue(self.name, labels, self.registry)
    
    def set(self, value: float, labels: Dict[str, str] = None):
        labeled = self.with_labels(labels or {})
        labeled.set(value)
    
    def inc(self, value: float = 1.0, labels: Dict[str, str] = None):
        labeled = self.with_labels(labels or {})
        labeled.inc(value)
    
    def dec(self, value: float = 1.0, labels: Dict[str, str] = None):
        labeled = self.with_labels(labels or {})
        labeled.dec(value)


class GaugeValue:
    """Valor concreto de gauge con labels fijos."""
    
    def __init__(self, name: str, labels: Dict[str, str], registry: 'MetricsRegistry'):
        self.name = name
        self.labels = labels
        self.registry = registry
        self._value = 0.0
        self._lock = threading.Lock()
    
    def set(self, value: float):
        with self._lock:
            self._value = float(value)
    
    def inc(self, value: float = 1.0):
        with self._lock:
            self._value += value
    
    def dec(self, value: float = 1.0):
        with self._lock:
            self._value -= value
    
    def collect(self) -> List['MetricSample']:
        with self._lock:
            return [MetricSample(
                name=self.name,
                metric_type=MetricType.GAUGE,
                labels=self.labels,
                value=self._value,
            )]
    
    def reset(self):
        with self._lock:
            self._value = 0.0


class Histogram(Metric):
    """Histograma de observaciones con buckets."""
    
    def __init__(self, name: str, description: str, registry: 'MetricsRegistry', 
                 buckets: List[float]):
        super().__init__(name, MetricType.HISTOGRAM, description, registry)
        self.buckets = sorted(buckets)
    
    def _create_labeled(self, labels: Dict[str, str]) -> 'HistogramValue':
        return HistogramValue(self.name, labels, self.registry, self.buckets)
    
    def observe(self, value: float, labels: Dict[str, str] = None):
        labeled = self.with_labels(labels or {})
        labeled.observe(value)


class HistogramValue:
    """Valor concreto de histogram con labels fijos."""
    
    def __init__(self, name: str, labels: Dict[str, str], registry: 'MetricsRegistry', 
                 buckets: List[float]):
        self.name = name
        self.labels = labels
        self.registry = registry
        self.buckets = sorted(buckets)
        self._count = 0
        self._sum = 0.0
        self._bucket_counts: Dict[float, int] = {b: 0 for b in self.buckets}
        self._lock = threading.Lock()
    
    def observe(self, value: float):
        with self._lock:
            self._count += 1
            self._sum += value
            for bucket in self.buckets:
                if value <= bucket:
                    self._bucket_counts[bucket] += 1
    
    def collect(self) -> List['MetricSample']:
        samples = []
        with self._lock:
            for bucket, count in self._bucket_counts.items():
                labels = dict(self.labels)
                labels["le"] = str(bucket)
                samples.append(MetricSample(
                    name=f"{self.name}_bucket",
                    metric_type=MetricType.COUNTER,
                    labels=labels,
                    value=float(count),
                ))
            
            labels = dict(self.labels)
            labels["le"] = "+Inf"
            samples.append(MetricSample(
                name=f"{self.name}_bucket",
                metric_type=MetricType.COUNTER,
                labels=labels,
                value=float(self._count),
            ))
            
            samples.append(MetricSample(
                name=f"{self.name}_count",
                metric_type=MetricType.COUNTER,
                labels=dict(self.labels),
                value=float(self._count),
            ))
            
            samples.append(MetricSample(
                name=f"{self.name}_sum",
                metric_type=MetricType.COUNTER,
                labels=dict(self.labels),
                value=self._sum,
            ))
        return samples
    
    def reset(self):
        with self._lock:
            self._count = 0
            self._sum = 0.0
            self._bucket_counts = {b: 0 for b in self.buckets}


class Summary(Metric):
    """Summary con cuantiles (φ-quantiles)."""
    
    def __init__(self, name: str, description: str, registry: 'MetricsRegistry'):
        super().__init__(name, MetricType.SUMMARY, description, registry)
    
    def _create_labeled(self, labels: Dict[str, str]) -> 'SummaryValue':
        return SummaryValue(self.name, labels, self.registry)
    
    def observe(self, value: float, labels: Dict[str, str] = None):
        labeled = self.with_labels(labels or {})
        labeled.observe(value)


class SummaryValue:
    """Valor concreto de summary con labels fijos."""
    
    def __init__(self, name: str, labels: Dict[str, str], registry: 'MetricsRegistry'):
        self.name = name
        self.labels = labels
        self.registry = registry
        self._count = 0
        self._sum = 0.0
        self._values: List[float] = []
        self._max_values = 1000
        self._lock = threading.Lock()
    
    def observe(self, value: float):
        with self._lock:
            self._count += 1
            self._sum += value
            self._values.append(value)
            if len(self._values) > self._max_values:
                self._values.pop(0)
    
    def _quantile(self, q: float) -> float:
        if not self._values:
            return 0.0
        sorted_vals = sorted(self._values)
        idx = int(q * (len(sorted_vals) - 1))
        return sorted_vals[idx]
    
    def collect(self) -> List['MetricSample']:
        samples = []
        with self._lock:
            for q in [0.5, 0.9, 0.95, 0.99]:
                labels = dict(self.labels)
                labels["quantile"] = str(q)
                samples.append(MetricSample(
                    name=self.name,
                    metric_type=MetricType.SUMMARY,
                    labels=labels,
                    value=self._quantile(q),
                ))
            
            samples.append(MetricSample(
                name=f"{self.name}_count",
                metric_type=MetricType.COUNTER,
                labels=dict(self.labels),
                value=float(self._count),
            ))
            
            samples.append(MetricSample(
                name=f"{self.name}_sum",
                metric_type=MetricType.COUNTER,
                labels=dict(self.labels),
                value=self._sum,
            ))
        return samples
    
    def reset(self):
        with self._lock:
            self._count = 0
            self._sum = 0.0
            self._values.clear()


class CardinalityExceededError(Exception):
    pass


# =========================================================================
# METRICS REGISTRY
# =========================================================================

class MetricsRegistry:
    """Registro de métricas estilo Prometheus."""
    
    def __init__(self, 
                 max_series_per_metric: int = 1000,
                 default_buckets: List[float] = None):
        self._metrics: Dict[str, Metric] = {}
        self._lock = threading.RLock()
        self.cardinality_limiter = CardinalityLimiter(max_series_per_metric)
        self.default_buckets = default_buckets or [
            0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0
        ]
        self._process_start_time = time.time()
    
    def _sanitize_name(self, name: str) -> str:
        name = re.sub(r'[^a-zA-Z0-9_:]', '_', name)
        if name and not re.match(r'^[a-zA-Z_]', name):
            name = '_' + name
        return name
    
    def _validate_labels(self, labels: Dict[str, str]) -> Dict[str, str]:
        validated = {}
        for k, v in labels.items():
            k = re.sub(r'[^a-zA-Z0-9_]', '_', k)
            if not re.match(r'^[a-zA-Z_]', k):
                k = '_' + k
            v = str(v)
            if len(v) > 256:
                v = v[:253] + "..."
            validated[k] = v
        return validated
    
    def counter(self, name: str, description: str = "", 
                labels: Optional[Dict[str, str]] = None) -> Union[Counter, 'CounterValue']:
        name = self._sanitize_name(name)
        with self._lock:
            if name not in self._metrics:
                self._metrics[name] = Counter(name, description, self)
            if labels is None:
                return self._metrics[name]  # Return factory (Counter)
            return self._metrics[name].with_labels(labels)
    
    def gauge(self, name: str, description: str = "",
              labels: Optional[Dict[str, str]] = None) -> Union[Gauge, 'GaugeValue']:
        name = self._sanitize_name(name)
        with self._lock:
            if name not in self._metrics:
                self._metrics[name] = Gauge(name, description, self)
            if labels is None:
                return self._metrics[name]  # Return factory
            return self._metrics[name].with_labels(labels)
    
    def histogram(self, name: str, description: str = "",
                  labels: Optional[Dict[str, str]] = None,
                  buckets: List[float] = None) -> Union[Histogram, 'HistogramValue']:
        name = self._sanitize_name(name)
        with self._lock:
            if name not in self._metrics:
                self._metrics[name] = Histogram(name, description, self, buckets or self.default_buckets)
            if labels is None:
                return self._metrics[name]  # Return factory
            return self._metrics[name].with_labels(labels)
    
    def summary(self, name: str, description: str = "",
                labels: Optional[Dict[str, str]] = None) -> Union[Summary, 'SummaryValue']:
        name = self._sanitize_name(name)
        with self._lock:
            if name not in self._metrics:
                self._metrics[name] = Summary(name, description, self)
            if labels is None:
                return self._metrics[name]  # Return factory
            return self._metrics[name].with_labels(labels)
    
    def get_metric(self, name: str) -> Optional[Metric]:
        name = self._sanitize_name(name)
        with self._lock:
            return self._metrics.get(name)
    
    def collect(self) -> List['MetricSample']:
        samples = []
        with self._lock:
            for metric in self._metrics.values():
                samples.extend(metric.collect())
        return samples
    
    def export_prometheus(self) -> str:
        lines = []
        samples = self.collect()
        
        by_metric: Dict[str, List['MetricSample']] = defaultdict(list)
        for s in samples:
            by_metric[s.name].append(s)
        
        for name, metric_samples in by_metric.items():
            if not metric_samples:
                continue
            
            metric_type = metric_samples[0].metric_type.value
            lines.append(f"# TYPE {name} {metric_type}")
            
            # Add HELP from metric description
            base_name = name.replace("_bucket", "").replace("_count", "").replace("_sum", "")
            metric = self._metrics.get(base_name)
            if metric and metric.description:
                lines.append(f"# HELP {name} {metric.description}")
            
            for sample in metric_samples:
                labels_str = ""
                if sample.labels:
                    label_pairs = [f'{k}="{v}"' for k, v in sorted(sample.labels.items())]
                    labels_str = "{" + ",".join(label_pairs) + "}"
                
                ts_ms = int(sample.timestamp * 1000)
                lines.append(f"{name}{labels_str} {sample.value} {ts_ms}")
        
        return "\n".join(lines) + "\n"
    
    def reset(self):
        with self._lock:
            for metric in self._metrics.values():
                metric.reset()
            self.cardinality_limiter = CardinalityLimiter()


class CardinalityExceededError(Exception):
    pass


# =========================================================================
# SYSTEM METRICS COLLECTOR
# =========================================================================

class SystemMetricsCollector:
    """Recolector de métricas del sistema (USE metrics)."""
    
    def __init__(self, registry: MetricsRegistry, interval: float = 15.0):
        self.registry = registry
        self.interval = interval
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        
        self.cpu_usage = registry.gauge("system_cpu_usage_percent", "CPU usage percentage")
        self.cpu_cores = registry.gauge("system_cpu_cores", "Number of CPU cores")
        self.cpu_load_1m = registry.gauge("system_cpu_load_1m", "1-minute load average")
        self.cpu_load_5m = registry.gauge("system_cpu_load_5m", "5-minute load average")
        self.cpu_load_15m = registry.gauge("system_cpu_load_15m", "15-minute load average")
        
        self.mem_total = registry.gauge("system_memory_total_bytes", "Total memory in bytes")
        self.mem_used = registry.gauge("system_memory_used_bytes", "Used memory in bytes")
        self.mem_available = registry.gauge("system_memory_available_bytes", "Available memory in bytes")
        self.mem_usage_pct = registry.gauge("system_memory_usage_percent", "Memory usage percentage")
        
        self.disk_total = registry.gauge("system_disk_total_bytes", "Total disk space in bytes")
        self.disk_used = registry.gauge("system_disk_used_bytes", "Used disk space in bytes")
        self.disk_free = registry.gauge("system_disk_free_bytes", "Free disk space in bytes")
        self.disk_usage_pct = registry.gauge("system_disk_usage_percent", "Disk usage percentage")
        
        self.net_bytes_sent = registry.counter("system_network_bytes_sent_total", "Total bytes sent")
        self.net_bytes_recv = registry.counter("system_network_bytes_received_total", "Total bytes received")
        self.net_packets_sent = registry.counter("system_network_packets_sent_total", "Total packets sent")
        self.net_packets_recv = registry.counter("system_network_packets_received_total", "Total packets received")
        self.net_errors = registry.counter("system_network_errors_total", "Total network errors")
        self.net_dropped = registry.counter("system_network_dropped_total", "Total dropped packets")
        
        self._last_bytes_sent = 0
        self._last_bytes_recv = 0
        self._last_packets_sent = 0
        self._last_packets_recv = 0
        self._last_errors = 0
        self._last_dropped = 0
    
    def collect_once(self):
        try:
            self.cpu_usage.set(psutil.cpu_percent(interval=None))
            self.cpu_cores.set(psutil.cpu_count())
            load = psutil.getloadavg()
            self.cpu_load_1m.set(load[0])
            self.cpu_load_5m.set(load[1])
            self.cpu_load_15m.set(load[2])
            
            mem = psutil.virtual_memory()
            self.mem_total.set(mem.total)
            self.mem_used.set(mem.used)
            self.mem_available.set(mem.available)
            self.mem_usage_pct.set(mem.percent)
            
            disk = psutil.disk_usage('/')
            self.disk_total.set(disk.total)
            self.disk_used.set(disk.used)
            self.disk_free.set(disk.free)
            self.disk_usage_pct.set((disk.used / disk.total) * 100)
            
            net = psutil.net_io_counters()
            self.net_bytes_sent.inc(net.bytes_sent - self._last_bytes_sent)
            self.net_bytes_recv.inc(net.bytes_recv - self._last_bytes_recv)
            self.net_packets_sent.inc(net.packets_sent - self._last_packets_sent)
            self.net_packets_recv.inc(net.packets_recv - self._last_packets_recv)
            self.net_errors.inc(net.errin + net.errout - self._last_errors)
            self.net_dropped.inc(net.dropin + net.dropout - self._last_dropped)
            
            self._last_bytes_sent = net.bytes_sent
            self._last_bytes_recv = net.bytes_recv
            self._last_packets_sent = net.packets_sent
            self._last_packets_recv = net.packets_recv
            self._last_errors = net.errin + net.errout
            self._last_dropped = net.dropin + net.dropout
            
        except Exception:
            pass
    
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
    
    def stop(self):
        if hasattr(self, '_stop'):
            self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
    
    def _run(self):
        while not self._stop.wait(self.interval):
            self.collect_once()


# =========================================================================
# HTTP MIDDLEWARE METRICS (RED)
# =========================================================================

class HTTPMetricsMiddleware:
    """Middleware para métricas RED (Rate, Errors, Duration) en HTTP."""
    
    def __init__(self, registry: MetricsRegistry, 
                 excluded_paths: List[str] = None):
        self.registry = registry
        self.excluded_paths = excluded_paths or ["/metrics", "/health", "/ready", "/live", "/favicon.ico"]
        
        self.requests_total = registry.counter(
            "http_requests_total",
            "Total HTTP requests",
        )
        self.request_duration = registry.histogram(
            "http_request_duration_seconds",
            "HTTP request duration in seconds",
            buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
        )
        self.requests_in_progress = registry.gauge(
            "http_requests_in_progress",
            "HTTP requests currently in progress",
        )
        self.response_size = registry.histogram(
            "http_response_size_bytes",
            "HTTP response size in bytes",
            buckets=[100, 1000, 10000, 100000, 1000000]
        )
    
    def __call__(self, handler: Callable) -> Callable:
        @functools.wraps(handler)
        def wrapped(*args, **kwargs):
            request = args[0] if args else kwargs.get('request')
            path = getattr(request, 'path', '/') if request else '/'
            method = getattr(request, 'method', 'UNKNOWN') if request else 'UNKNOWN'
            
            if path in self.excluded_paths:
                return handler(*args, **kwargs)
            
            normalized_path = self._normalize_path(path)
            labels = {"method": method, "path": normalized_path}
            start_time = time.time()
            self.requests_in_progress.inc(labels=labels)
            
            try:
                response = handler(*args, **kwargs)
                status = getattr(response, 'status_code', 200)
                return response
            except Exception:
                status = 500
                raise
            finally:
                duration = time.time() - start_time
                self.requests_in_progress.dec(labels=labels)
                
                status_labels = {**labels, "status": str(status)}
                self.requests_total.inc(labels=status_labels)
                self.request_duration.observe(duration, labels=labels)
                
                if hasattr(response, 'body'):
                    size = len(response.body) if isinstance(response.body, (bytes, str)) else 0
                    self.response_size.observe(size, labels=labels)
        
        return wrapped
    
    def _normalize_path(self, path: str) -> str:
        path = re.sub(r'/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', '/:uuid', path)
        path = re.sub(r'/\d+', '/:id', path)
        if len(path) > 100:
            path = path[:100] + "..."
        return path


# =========================================================================
# PAES BUSINESS METRICS
# =========================================================================

class PAESBusinessMetrics:
    """Métricas de negocio específicas para PAES."""
    
    def __init__(self, registry: MetricsRegistry):
        self.registry = registry
        
        self.exams_created = registry.counter("paes_exams_created_total", "Total exams created")
        self.exams_completed = registry.counter("paes_exams_completed_total", "Total exams completed")
        self.exams_abandoned = registry.counter("paes_exams_abandoned_total", "Total exams abandoned")
        self.exam_duration = registry.histogram(
            "paes_exam_duration_seconds",
            "Exam duration in seconds",
            buckets=[60, 300, 600, 1800, 3600, 7200, 14400]
        )
        
        self.students_active = registry.gauge("paes_students_active", "Currently active students")
        self.students_registered = registry.counter("paes_students_registered_total", "Total registered students")
        self.student_sessions = registry.counter("paes_student_sessions_total", "Total student sessions")
        
        self.questions_served = registry.counter("paes_questions_served_total", "Total questions served")
        self.question_latency = registry.histogram(
            "paes_question_latency_seconds",
            "Question serving latency",
            buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0]
        )
        
        self.diagnostic_accuracy = registry.gauge("paes_diagnostic_accuracy", "Diagnostic accuracy (0-1)")
        self.diagnostic_confidence = registry.histogram(
            "paes_diagnostic_confidence",
            "Diagnostic confidence score",
            buckets=[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
        )
        
        self.adaptation_events = registry.counter("paes_adaptation_events_total", "Total adaptation events")
        self.learning_efficiency = registry.gauge("paes_learning_efficiency", "Learning efficiency score")
        
        self.genes_registered = registry.counter("paes_genes_registered_total", "Total genes registered")
        self.generations_evolved = registry.counter("paes_generations_evolved_total", "Total generations evolved")
        self.champion_promotions = registry.counter("paes_champion_promotions_total", "Champion promotions")
        self.rollbacks = registry.counter("paes_rollbacks_total", "Rollback events")


# =========================================================================
# FACTORY & GLOBAL REGISTRY
# =========================================================================

_default_registry: Optional[MetricsRegistry] = None
_system_collector: Optional[SystemMetricsCollector] = None
_paes_metrics: Optional[PAESBusinessMetrics] = None
_http_middleware: Optional[HTTPMetricsMiddleware] = None
_registry_lock = threading.Lock()


def get_registry() -> MetricsRegistry:
    global _default_registry
    with _registry_lock:
        if _default_registry is None:
            _default_registry = MetricsRegistry()
        return _default_registry


def get_system_collector(registry: MetricsRegistry = None) -> SystemMetricsCollector:
    global _system_collector
    registry = registry or get_registry()
    with _registry_lock:
        if _system_collector is None:
            _system_collector = SystemMetricsCollector(registry)
        return _system_collector


def get_paes_metrics(registry: MetricsRegistry = None) -> PAESBusinessMetrics:
    global _paes_metrics
    registry = registry or get_registry()
    with _registry_lock:
        if _paes_metrics is None:
            _paes_metrics = PAESBusinessMetrics(registry)
        return _paes_metrics


def get_http_middleware(registry: MetricsRegistry = None, 
                        excluded_paths: List[str] = None) -> HTTPMetricsMiddleware:
    global _http_middleware
    registry = registry or get_registry()
    with _registry_lock:
        if _http_middleware is None:
            _http_middleware = HTTPMetricsMiddleware(registry, excluded_paths)
        return _http_middleware


def start_system_collection(registry: MetricsRegistry = None, interval: float = 15.0):
    collector = get_system_collector(registry)
    collector.interval = interval
    collector.start()


def stop_system_collection():
    global _system_collector
    with _registry_lock:
        if _system_collector:
            _system_collector.stop()
            _system_collector = None


def export_metrics(registry: MetricsRegistry = None) -> str:
    registry = registry or get_registry()
    return registry.export_prometheus()


def reset_metrics(registry: MetricsRegistry = None):
    registry = registry or get_registry()
    registry.reset()
    global _system_collector, _paes_metrics, _http_middleware
    with _registry_lock:
        _system_collector = None
        _paes_metrics = None
        _http_middleware = None


# =========================================================================
# DECORATORS
# =========================================================================

def track_duration(metric_name: str, labels: Dict[str, str] = None, 
                   registry: MetricsRegistry = None):
    registry = registry or get_registry()
    histogram = registry.histogram(metric_name, f"Duration of {metric_name}")
    
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            start = time.time()
            try:
                return func(*args, **kwargs)
            finally:
                duration = time.time() - start
                histogram.observe(duration, labels=labels or {})
        return wrapper
    return decorator


def track_errors(metric_name: str, labels: Dict[str, str] = None,
                 registry: MetricsRegistry = None):
    registry = registry or get_registry()
    counter = registry.counter(metric_name, f"Errors in {metric_name}")
    
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                error_labels = dict(labels or {})
                error_labels["error_type"] = type(e).__name__
                counter.inc(labels=error_labels)
                raise
        return wrapper
    return decorator


# =========================================================================
# DEMO
# =========================================================================

if __name__ == "__main__":
    registry = MetricsRegistry()
    
    requests = registry.counter("http_requests_total", "Total HTTP requests")
    requests.inc(labels={"method": "GET", "path": "/api/users"})
    requests.inc(labels={"method": "POST", "path": "/api/users"})
    
    latency = registry.histogram("http_request_duration_seconds", "Request latency")
    latency.observe(0.123, labels={"method": "GET", "path": "/api/users"})
    latency.observe(0.456, labels={"method": "POST", "path": "/api/users"})
    
    gauge = registry.gauge("active_connections", "Active connections")
    gauge.set(42)
    
    print("=== Prometheus Export ===")
    print(registry.export_prometheus())
    
    collector = SystemMetricsCollector(registry)
    collector.collect_once()
    print("\n=== System Metrics ===")
    print(registry.export_prometheus())
    
    paes = PAESBusinessMetrics(registry)
    paes.exams_created.inc(labels={"subject": "M1"})
    paes.exams_completed.inc(labels={"subject": "M1", "status": "passed"})
    paes.diagnostic_accuracy.set(0.87)
    print("\n=== PAES Metrics ===")
    print(registry.export_prometheus())