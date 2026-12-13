"""
Log Aggregation - Integración con Loki para agregación de logs
LogQL queries, retention policies, alerting desde logs
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable, Union
from enum import Enum
import time
import threading
import json
import re
from datetime import datetime, timedelta
from collections import deque
from abc import ABC, abstractmethod
import subprocess
import os


class LogLevel(Enum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class LogSource(Enum):
    APPLICATION = "application"
    SYSTEM = "system"
    AUDIT = "audit"
    SECURITY = "security"
    NETWORK = "network"
    DATABASE = "database"


@dataclass
class LogEntry:
    """Entrada de log individual."""
    timestamp: float
    level: LogLevel
    message: str
    source: LogSource
    labels: Dict[str, str] = field(default_factory=dict)
    trace_id: str = ""
    span_id: str = ""
    fields: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "timestamp": self.timestamp,
            "level": self.level.value,
            "message": self.message,
            "source": self.source.value,
            "labels": self.labels,
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "fields": self.fields,
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'LogEntry':
        return cls(
            timestamp=data["timestamp"],
            level=LogLevel(data["level"]),
            message=data["message"],
            source=LogSource(data["source"]),
            labels=data.get("labels", {}),
            trace_id=data.get("trace_id", ""),
            span_id=data.get("span_id", ""),
            fields=data.get("fields", {}),
        )


@dataclass
class LogQuery:
    """Query LogQL para Loki."""
    query: str
    start: float
    end: float
    limit: int = 100
    direction: str = "BACKWARD"  # FORWARD or BACKWARD
    regexp: str = ""
    
    def to_params(self) -> Dict:
        return {
            "query": self.query,
            "start": int(self.start * 1e9),  # nanoseconds
            "end": int(self.end * 1e9),
            "limit": self.limit,
            "direction": self.direction,
        }


@dataclass
class LogQueryResult:
    """Resultado de query de logs."""
    entries: List[Dict]
    stats: Dict = field(default_factory=dict)
    next_cursor: str = ""


class LokiClient:
    """Cliente para interactuar con Loki."""
    
    def __init__(self, url: str = "http://localhost:3100", 
                 username: str = "", password: str = "",
                 tenant_id: str = ""):
        self.url = url.rstrip("/") if isinstance(url, str) else url
        self.username = username
        self.password = password
        self.tenant_id = tenant_id
        self.session = None
        self._init_session()
    
    def _init_session(self):
        try:
            import requests
            self.session = requests.Session()
            if self.username and self.password:
                self.session.auth = (self.username, self.password)
        except ImportError:
            pass
    
    def _get_headers(self) -> Dict:
        headers = {"Content-Type": "application/json"}
        if self.tenant_id:
            headers["X-Scope-OrgID"] = self.tenant_id
        return headers
    
    def query(self, query: LogQuery) -> LogQueryResult:
        """Ejecuta query LogQL."""
        try:
            import requests
            
            params = query.to_params()
            url = f"{self.url}/loki/api/v1/query_range"
            
            response = requests.get(
                url,
                params=params,
                headers=self._get_headers(),
                timeout=30,
            )
            response.raise_for_status()
            
            data = response.json()
            
            entries = []
            for stream in data.get("data", {}).get("result", []):
                labels = stream.get("stream", {})
                for entry in stream.get("values", []):
                    timestamp = int(entry[0]) / 1e9
                    line = entry[1]
                    entries.append({
                        "timestamp": timestamp,
                        "line": line,
                        "labels": labels,
                    })
            
            return LogQueryResult(
                entries=entries,
                stats={"count": len(entries)},
            )
        except Exception as e:
            return LogQueryResult(
                entries=[],
                stats={"error": str(e)},
            )
    
    def query_instant(self, query: str, time: float = None) -> LogQueryResult:
        """Query instantánea."""
        time = time or time.time()
        query_obj = LogQuery(
            query=query,
            start=time - 60,
            end=time,
            limit=1,
        )
        return self.query(query)
    
    def label_names(self) -> List[str]:
        """Obtiene nombres de labels disponibles."""
        try:
            import requests
            response = requests.get(
                f"{self.url}/loki/api/v1/label",
                headers=self._get_headers(),
                timeout=10,
            )
            response.raise_for_status()
            return response.json().get("data", [])
        except Exception:
            return []
    
    def label_values(self, label: str) -> List[str]:
        """Obtiene valores para un label."""
        try:
            import requests
            response = requests.get(
                f"{self.url}/loki/api/v1/label/{label}/values",
                headers=self._get_headers(),
                timeout=10,
            )
            response.raise_for_status()
            return response.json().get("data", [])
        except Exception:
            return []
    
    def push_logs(self, entries: List[LogEntry]) -> bool:
        """Envía logs a Loki (formato JSON)."""
        try:
            import requests
            
            # Agrupar por labels
            streams = {}
            for entry in entries:
                labels_key = tuple(sorted(entry.labels.items()))
                if labels_key not in streams:
                    streams[labels_key] = {
                        "stream": entry.labels,
                        "values": [],
                    }
                streams[labels_key]["values"].append([
                    str(int(entry.timestamp * 1e9)),
                    json.dumps({
                        "level": entry.level.value,
                        "message": entry.message,
                        "source": entry.source.value,
                        "trace_id": entry.trace_id,
                        "span_id": entry.span_id,
                        **entry.fields,
                    }),
                ])
            
            payload = {
                "streams": list(streams.values()),
            }
            
            url = f"{self.url}/loki/api/v1/push"
            response = requests.post(
                url,
                headers=self._get_headers(),
                json=payload,
                timeout=10,
            )
            response.raise_for_status()
            return True
        except Exception as e:
            print(f"Error pushing logs: {e}")
            return False


# =========================================================================
# LOGQL QUERY BUILDER
# =========================================================================

class LogQLBuilder:
    """Builder fluido para queries LogQL."""
    
    def __init__(self):
        self._selector = ""
        self._filters = []
        self._pipeline = []
        self._aggregation = ""
        self._window = ""
        self._limit = 100
    
    def selector(self, labels: Dict[str, str]) -> 'LogQLBuilder':
        """Añade selector de labels (ej: {app="api", env="prod"})."""
        if not labels:
            self._selector = '{job=""}'
            return self
        
        label_parts = [f'{k}="{v}"' for k, v in labels.items()]
        self._selector = "{" + ",".join(label_parts) + "}"
        return self
    
    def filter_regex(self, pattern: str) -> 'LogQLBuilder':
        """Filtro regex en la línea del log."""
        self._filters.append(f'|~ "{pattern}"')
        return self
    
    def filter_not_regex(self, pattern: str) -> 'LogQLBuilder':
        """Filtro regex negativo."""
        self._filters.append(f'!~ "{pattern}"')
        return self
    
    def filter_json(self, json_path: str, value: Any) -> 'LogQLBuilder':
        """Filtro por campo JSON."""
        self._filters.append(f'| json | {json_path} = "{value}"')
        return self
    
    def filter_label(self, label: str, value: str) -> 'LogQLBuilder':
        """Filtro por label."""
        self._filters.append(f'| {label} = "{value}"')
        return self
    
    def filter_not_label(self, label: str, value: str) -> 'LogQLBuilder':
        """Filtro por label negativo."""
        self._filters.append(f'| {label} != "{value}"')
        return self
    
    def pipeline_json(self) -> 'LogQLBuilder':
        """Parsea línea como JSON."""
        self._pipeline.append("| json")
        return self
    
    def pipeline_regex(self, pattern: str) -> 'LogQLBuilder':
        """Extrae campos con regex."""
        self._pipeline.append(f'| regexp "{pattern}"')
        return self
    
    def pipeline_logfmt(self) -> 'LogQLBuilder':
        """Parsea formato logfmt."""
        self._pipeline.append("| logfmt")
        return self
    
    def aggregate_count(self, by: List[str] = None, window: str = "5m") -> 'LogQLBuilder':
        """Agregación count."""
        by_str = f"by ({', '.join(by)})" if by else ""
        self._aggregation = f"| count {by_str} over {window}"
        return self
    
    def aggregate_sum(self, field: str, by: List[str] = None, window: str = "5m") -> 'LogQLBuilder':
        """Agregación suma."""
        by_str = f"by ({', '.join(by)})" if by else ""
        self._aggregation = f"| sum {by_str} over {window} {field}"
        return self
    
    def aggregate_rate(self, window: str = "5m") -> 'LogQLBuilder':
        """Calcula rate."""
        self._aggregation = f"| rate({window})"
        return self
    
    def aggregate_quantile(self, quantile: float, window: str = "5m") -> 'LogQLBuilder':
        """Calcula cuantiles."""
        self._aggregation = f"| quantile({quantile}) over {window}"
        return self
    
    def window(self, window: str) -> 'LogQLBuilder':
        """Ventana de tiempo."""
        self._window = window
        return self
    
    def limit(self, limit: int) -> 'LogQLBuilder':
        self._limit = limit
        return self
    
    def build(self) -> str:
        """Construye query LogQL."""
        query = self._selector
        
        for f in self._filters:
            query += f" {f}"
        
        for p in self._pipeline:
            query += f" {p}"
        
        if self._aggregation:
            query += f" {self._aggregation}"
        
        return query
    
    def build_query(self, start: float = None, end: float = None, 
                    limit: int = 100, direction: str = "BACKWARD") -> Dict:
        """Construye query completo con parámetros."""
        return {
            "query": self.build(),
            "start": start or (time.time() - 3600),
            "end": time.time(),
            "limit": self._limit,
            "direction": "BACKWARD",
        }


# =========================================================================
# LOG RETENTION MANAGER
# =========================================================================

@dataclass
class RetentionPolicy:
    """Política de retención de logs."""
    name: str
    selector: str  # LogQL selector
    max_age_days: int = 30
    max_size_gb: float = 10.0
    compress_after_days: int = 7
    delete_after_days: int = 90


class RetentionManager:
    """Gestor de políticas de retención."""
    
    def __init__(self, loki_client: LokiClient = None):
        self.loki_client = loki_client or LokiClient()
        self._policies: List[RetentionPolicy] = []
        self._lock = threading.RLock()
    
    def add_policy(self, policy: RetentionPolicy):
        with self._lock:
            self._policies.append(policy)
    
    def remove_policy(self, name: str) -> bool:
        with self._lock:
            for i, p in enumerate(self._policies):
                if p.name == name:
                    del self._policies[i]
                    return True
        return False
    
    def get_policy(self, name: str) -> Optional[RetentionPolicy]:
        with self._lock:
            for p in self._policies:
                if p.name == name:
                    return p
        return None
    
    def list_policies(self) -> List[RetentionPolicy]:
        with self._lock:
            return list(self._policies)
    
    def apply_retention(self, dry_run: bool = True) -> Dict:
        """Aplica políticas de retención."""
        results = {
            "deleted_streams": 0,
            "freed_bytes": 0,
            "errors": [],
            "dry_run": dry_run,
        }
        
        # This would integrate with Loki's retention API or compactor
        # For now, return mock results
        for policy in self._policies:
            results["deleted_streams"] += 1
            results["freed_bytes"] += int(policy.max_size_gb * 1024 * 1024 * 1024)
        
        return results


# =========================================================================
# LOG ALERTING
# =========================================================================

@dataclass
class LogAlertRule:
    """Regla de alerta basada en logs."""
    name: str
    query: str  # LogQL query
    condition: str  # "rate > 10" or "count > 100"
    window: str = "5m"
    severity: str = "warning"
    labels: Dict[str, str] = field(default_factory=dict)
    annotations: Dict[str, str] = field(default_factory=dict)
    runbook_url: str = ""
    enabled: bool = True


class LogAlertEvaluator:
    """Evaluador de alertas basadas en logs."""
    
    def __init__(self, loki_client: LokiClient = None):
        self.loki_client = loki_client or LokiClient()
        self._rules: List[LogAlertRule] = []
        self._lock = threading.RLock()
    
    def add_rule(self, rule: LogAlertRule):
        with self._lock:
            self._rules.append(rule)
    
    def remove_rule(self, name: str) -> bool:
        with self._lock:
            for i, rule in enumerate(self._rules):
                if rule.name == name:
                    del self._rules[i]
                    return True
        return False
    
    def evaluate(self) -> List[Dict]:
        """Evalúa todas las reglas y retorna alertas disparadas."""
        alerts = []
        
        for rule in self._rules:
            if not rule.enabled:
                continue
            
            try:
                # Execute query
                end = time.time()
                start = end - self._parse_window(rule.window)
                
                query = LogQuery(
                    query=rule.query,
                    start=start,
                    end=time.time(),
                    limit=1000,
                )
                
                result = self.loki_client.query(query)
                
                # Evaluate condition
                if self._evaluate_condition(rule.condition, result):
                    alert = {
                        "name": rule.name,
                        "query": rule.query,
                        "condition": rule.condition,
                        "severity": rule.severity,
                        "labels": rule.labels,
                        "annotations": rule.annotations,
                        "runbook_url": rule.runbook_url,
                        "timestamp": time.time(),
                        "window": rule.window,
                        "result_count": len(result.entries),
                    }
                    alerts.append(alert)
                    
            except Exception as e:
                print(f"Error evaluating rule {rule.name}: {e}")
        
        return alerts
    
    def _parse_window(self, window: str) -> float:
        """Parse window string to seconds."""
        if window.endswith("s"):
            return float(window[:-1])
        elif window.endswith("m"):
            return float(window[:-1]) * 60
        elif window.endswith("h"):
            return float(window[:-1]) * 3600
        elif window.endswith("d"):
            return float(window[:-1]) * 86400
        return 300  # default 5m
    
    def _evaluate_condition(self, condition: str, result: LogQueryResult) -> bool:
        """Evalúa condición contra resultado de query."""
        # Simple evaluator: "count > 10", "rate > 10", "count > 100"
        try:
            count = len(result.entries)
            
            # Calculate rate per minute
            rate = len(result.entries) / 5  # per minute for 5m window
            
            # Simple condition evaluation
            condition = condition.lower().strip()
            
            if "count >" in condition:
                threshold = float(condition.split(">")[1].strip())
                return count > threshold
            elif "count <" in condition:
                threshold = float(condition.split("<")[1].strip())
                return count < threshold
            elif "rate >" in condition:
                threshold = float(condition.split(">")[1].strip())
                return rate > threshold
            elif "rate <" in condition:
                threshold = float(condition.split("<")[1].strip())
                return rate < threshold
            elif ">" in condition:
                threshold = float(condition.split(">")[1].strip())
                return len(result.entries) > threshold
            
            return False
        except Exception:
            return False


# =========================================================================
# LOG SHIPPER (Sidecar pattern)
# =========================================================================

class LogShipper:
    """Shipper para enviar logs a Loki."""
    
    def __init__(self, loki_client: LokiClient = None, 
                 loki_url: str = "http://localhost:3100",
                 batch_size: int = 100, flush_interval: float = 5.0):
        if loki_client:
            self.loki_client = loki_client
        else:
            self.loki_client = LokiClient(loki_url)
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        self._buffer: List[LogEntry] = []
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None
    
    @property
    def shipper(self):
        """Compatibilidad con IntegratedLogShipper interface."""
        return self
    
    def add_log(self, entry: LogEntry):
        """Añade log al buffer."""
        with self._lock:
            self._buffer.append(entry)
            if len(self._buffer) >= self.batch_size:
                self._flush()
    
    def _flush(self):
        """Envía buffer a Loki."""
        if not self._buffer:
            return
        
        entries = self._buffer[:self.batch_size]
        # Don't clear buffer until successfully sent
        try:
            success = self.loki_client.push_logs(entries)
            # Only remove from buffer on success
            if success:
                self._buffer = self._buffer[self.batch_size:]
            else:
                print(f"Log shipper push failed, retaining buffer")
        except Exception as e:
            # Re-queue on failure
            print(f"Log shipper error: {e}")
    
    def start(self):
        """Inicia flush periódico."""
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
    
    def stop(self):
        """Detiene shipper."""
        self._running = False
        self._flush()
        if self._thread:
            self._thread.join(timeout=5)
    
    def _run(self):
        while self._running:
            time.sleep(self.flush_interval)
            if self._running:
                self._flush()
    
    def log(self, level: LogLevel, message: str, source: LogSource = LogSource.APPLICATION,
            labels: Dict[str, str] = None, trace_id: str = "", span_id: str = "", **fields):
        """Log shortcut."""
        entry = LogEntry(
            timestamp=time.time(),
            level=level,
            message=message,
            source=source,
            labels=labels or {},
            trace_id=trace_id,
            span_id=span_id,
            fields=fields,
        )
        self.add_log(entry)


# =========================================================================
# LOG PARSER (para parsing de logs estructurados)
# =========================================================================

class LogParser:
    """Parser para diferentes formatos de log."""
    
    @staticmethod
    def parse_json(line: str) -> Optional[LogEntry]:
        """Parsea línea JSON."""
        try:
            data = json.loads(line)
            return LogEntry(
                timestamp=data.get("timestamp", time.time()),
                level=LogLevel(data.get("level", "info")),
                message=data.get("message", ""),
                source=LogSource(data.get("source", "application")),
                labels=data.get("labels", {}),
                trace_id=data.get("trace_id", ""),
                span_id=data.get("span_id", ""),
                fields={k: v for k, v in data.items() 
                       if k not in ["timestamp", "level", "message", "source", "labels", 
                                  "trace_id", "span_id"]},
            )
        except Exception:
            return None
    
    @staticmethod
    def parse_logfmt(line: str) -> Optional[LogEntry]:
        """Parsea formato logfmt (key=value key=value)."""
        try:
            fields = {}
            # Simple logfmt parser - handle quoted values
            # This is a simple parser that handles key="value" pairs
            import shlex
            try:
                # Use shlex to properly parse quoted values
                lexer = shlex.shlex(line, posix=True)
                lexer.whitespace_split = True
                lexer.whitespace = ' '
                tokens = list(lexer)
            except ValueError:
                # Fallback to simple split if shlex fails
                tokens = line.split()
            
            for token in tokens:
                if "=" in token:
                    k, v = token.split("=", 1)
                    # Remove surrounding quotes if present
                    if v.startswith('"') and v.endswith('"'):
                        v = v[1:-1]
                    elif v.startswith("'") and v.endswith("'"):
                        v = v[1:-1]
                    fields[k] = v
            
            return LogEntry(
                timestamp=time.time(),
                level=LogLevel(fields.get("level", "info")),
                message=fields.get("msg", line),
                source=LogSource(fields.get("source", "application")),
                labels={k: v for k, v in fields.items() 
                       if k not in ["level", "msg", "source", "timestamp"]},
            )
        except Exception:
            return None
    
    @staticmethod
    def parse_syslog(line: str) -> Optional[LogEntry]:
        """Parsea formato syslog."""
        # RFC 5424 / RFC 3164
        pattern = r'<(\d+)>(\d{1,2})\s+(\S+)\s+(\S+)\s+(\S+)\s+(.*)'
        match = re.match(pattern, line)
        if not match:
            return None
        
        priority, version, timestamp, hostname, app_name, msg = match.groups()
        severity = int(priority) & 7
        
        level_map = {
            0: LogLevel.CRITICAL, 1: LogLevel.CRITICAL, 2: LogLevel.CRITICAL,
            3: LogLevel.ERROR, 4: LogLevel.WARNING, 5: LogLevel.WARNING,
            6: LogLevel.INFO, 7: LogLevel.DEBUG,
        }
        
        return LogEntry(
            timestamp=time.time(),
            level=level_map.get(severity, LogLevel.INFO),
            message=msg,
            source=LogSource.SYSTEM,
            labels={"host": hostname, "app": app_name},
            fields={"priority": priority, "version": version},
        )


# =========================================================================
# LOG SHIPPER INTEGRATION
# =========================================================================

class IntegratedLogShipper:
    """Shipper integrado para envío automático de logs a Loki."""
    
    def __init__(self, loki_url: str = "http://localhost:3100",
                 batch_size: int = 100, flush_interval: float = 5.0,
                 labels: Dict[str, str] = None):
        self.loki_client = LokiClient(loki_url)
        self.shipper = LogShipper(self.loki_client, batch_size=100, flush_interval=5.0)
        self.default_labels = labels or {}
        self._running = False
    
    def start(self):
        self.shipper.start()
    
    def stop(self):
        self.shipper.stop()
    
    def log(self, level: LogLevel, message: str, 
            source: LogSource = LogSource.APPLICATION,
            labels: Dict[str, str] = None, **fields):
        """Log con envío automático."""
        labels = {**self.default_labels, **(labels or {})}
        entry = LogEntry(
            timestamp=time.time(),
            level=level,
            message=message,
            source=source,
            labels=labels,
            fields=fields,
        )
        self.shipper.add_log(entry)


# =========================================================================
# FACTORY FUNCTIONS
# =========================================================================

def create_loki_client(url: str = "http://localhost:3100", **kwargs) -> LokiClient:
    """Factory para LokiClient."""
    return LokiClient(url, **kwargs)


def create_log_shipper(loki_url: str = "http://localhost:3100", **kwargs) -> LogShipper:
    """Factory para LogShipper."""
    return LogShipper(loki_url, **kwargs)


def create_retention_manager(loki_url: str = "http://localhost:3100") -> RetentionManager:
    """Factory para RetentionManager."""
    client = LokiClient(url=loki_url)
    return RetentionManager(client)


def create_log_alert_evaluator(loki_url: str = "http://localhost:3100") -> LogAlertEvaluator:
    """Factory para LogAlertEvaluator."""
    client = LokiClient(url=loki_url)
    return LogAlertEvaluator(client)


def create_integrated_log_shipper(loki_url: str = "http://localhost:3100", **kwargs) -> IntegratedLogShipper:
    """Factory para LogShipper integrado."""
    return IntegratedLogShipper(loki_url, **kwargs)


# =========================================================================
# LOGQL HELPERS
# =========================================================================

def logql_selector(labels: Dict[str, str]) -> str:
    """Crea selector LogQL."""
    if not labels:
        return '{job=""}'
    parts = [f'{k}="{v}"' for k, v in labels.items()]
    return "{" + ",".join(parts) + "}"


def logql_filter_regex(query: str, pattern: str) -> str:
    return f'{query} |~ "{pattern}"'


def logql_filter_not_regex(query: str, pattern: str) -> str:
    return f'{query} !~ "{pattern}"'


def logql_json_parser(query: str) -> str:
    return f"{query} | json"


def logql_regex_extract(query: str, pattern: str) -> str:
    return f'{query} | regexp "{pattern}"'


def logql_count_by(query: str, by: List[str], window: str = "5m") -> str:
    by_str = f"by ({', '.join(by)})" if by else ""
    return f"{query} | count {by_str} over 5m"


def logql_sum_by(query: str, field: str, by: List[str], window: str = "5m") -> str:
    by_str = f"by ({', '.join(by)})" if by else ""
    return f"{query} | sum {by_str} over {window} {field}"


def logql_rate(query: str, window: str = "5m") -> str:
    return f"{query} | rate({window})"


def logql_quantile(query: str, quantile: float, window: str = "5m") -> str:
    return f"{query} | quantile({quantile}) over {window}"


# =========================================================================
# DEMO
# =========================================================================

if __name__ == "__main__":
    # Demo
    client = LokiClient()
    
    # LogQL Builder
    query = (LogQLBuilder()
        .selector({"app": "cerebro", "env": "prod"})
        .filter_regex("error")
        .pipeline_json()
        .aggregate_count(["level"], "5m")
        .build())
    
    print(f"Query: {query}")
    
    # LogQL Builder
    query2 = (LogQLBuilder()
        .selector({"app": "cerebro"})
        .pipeline_json()
        .filter_regex("error")
        .aggregate_count(["level"], "5m")
        .build())
    
    print(f"Query 2: {query2}")
    
    # Log shipper demo
    shipper = LogShipper(LokiClient())
    shipper.start()
    
    shipper.log(LogLevel.INFO, "Application started", 
                source=LogSource.APPLICATION,
                labels={"service": "demo"},
                version="1.0.0")
    
    shipper.log(LogLevel.ERROR, "Database connection failed",
                source=LogSource.DATABASE,
                labels={"db": "postgres", "host": "db-1"},
                error_code="CONN_REFUSED")
    
    time.sleep(1)
    shipper.stop()
    
    print("Log shipper demo completed")