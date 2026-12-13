"""
SLOs/SLIs Framework - Framework declarativo para Service Level Objectives
Definición de SLOs, error budgets, burn rate tracking, y visualización.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable
from enum import Enum
import time
import threading
import json
import math
from collections import defaultdict, deque
from datetime import datetime, timedelta
from abc import ABC, abstractmethod
import threading


class SLIType(Enum):
    """Tipos de SLI (Service Level Indicators)."""
    AVAILABILITY = "availability"      # Ratio de requests exitosos
    LATENCY = "latency"                # Latencia (p50, p95, p99)
    THROUGHPUT = "throughput"          # Requests per second
    ERROR_RATE = "error_rate"          # Ratio de errores
    DURABILITY = "durability"          # Durabilidad de datos
    CORRECTNESS = "correctness"        # Corrección de resultados


class ComparisonOp(Enum):
    """Operadores de comparación para targets."""
    GTE = "gte"   # >= target (para availability, throughput)
    LTE = "lte"   # <= target (para latency, error_rate)
    EQ = "eq"     # == target
    GT = "gt"     # > target
    LT = "lt"     # < target


class WindowUnit(Enum):
    SECONDS = "s"
    MINUTES = "m"
    HOURS = "h"
    DAYS = "d"
    WEEKS = "w"


@dataclass
class TimeWindow:
    """Ventana de tiempo para evaluación."""
    value: float
    unit: WindowUnit = WindowUnit.HOURS
    
    def to_seconds(self) -> float:
        multipliers = {
            WindowUnit.SECONDS: 1,
            WindowUnit.MINUTES: 60,
            WindowUnit.HOURS: 3600,
            WindowUnit.DAYS: 86400,
            WindowUnit.WEEKS: 604800,
        }
        return self.value * multipliers[self.unit]
    
    def __str__(self) -> str:
        return f"{self.value}{self.unit.value}"
    
    @classmethod
    def parse(cls, s: str) -> 'TimeWindow':
        """Parse string like '1h', '30m', '7d'."""
        import re
        match = re.match(r'^(\d+(?:\.\d+)?)([smhdw])$', s.strip().lower())
        if not match:
            raise ValueError(f"Invalid window format: {s}")
        return cls(float(match.group(1)), WindowUnit(match.group(2)))


@dataclass
class SLIDefinition:
    """Definición de un Service Level Indicator."""
    name: str
    description: str
    sli_type: SLIType
    # Query para obtener el valor (PromQL, SQL, function name, etc.)
    query: str
    # Labels para filtrar
    labels: Dict[str, str] = field(default_factory=dict)
    # Función de agregación: "rate", "histogram_quantile", "avg", "sum", etc.
    aggregation: str = "rate"
    # Parámetros adicionales para la query
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SLO:
    """Service Level Objective - Objetivo de Nivel de Servicio."""
    name: str
    description: str
    service: str
    # SLI que mide este SLO
    sli: SLIDefinition
    # Target value (e.g., 0.999 for 99.9% availability)
    target: float
    # Comparison operator
    comparison: ComparisonOp = ComparisonOp.GTE
    # Ventana de evaluación
    window: TimeWindow = field(default_factory=lambda: TimeWindow(24, WindowUnit.HOURS))
    # Burn rate thresholds por ventana
    burn_rate_thresholds: Dict[str, float] = field(default_factory=lambda: {
        "1h": 14.4,    # 2% budget in 1h
        "6h": 6.0,     # 5% budget in 6h
        "24h": 1.0,    # 100% budget in 24h
    })
    # Metadata
    owner: str = ""
    runbook_url: str = ""
    labels: Dict[str, str] = field(default_factory=dict)
    # Alerting
    alert_on_breach: bool = True
    alert_severity_map: Dict[str, str] = field(default_factory=lambda: {
        "1h": "critical",
        "6h": "warning",
        "24h": "info",
    })
    
    def calculate_budget_consumed(self, current_sli: float) -> float:
        """Calcula % de error budget consumido."""
        if self.comparison == ComparisonOp.GTE:
            # For availability/throughput: budget = target, consumed = (target - current) / target
            if self.target == 0:
                return 1.0
            consumed = max(0, (self.target - current_sli) / self.target)
        elif self.comparison == ComparisonOp.LTE:
            # For latency/error_rate: budget = 1 - target, consumed = (current - target) / (1 - target)
            if self.target >= 1:
                return 1.0
            consumed = max(0, (current_sli - self.target) / (1 - self.target))
        elif self.comparison == ComparisonOp.GT:
            consumed = max(0, (self.target - current_sli) / self.target) if self.target > 0 else 1.0
        elif self.comparison == ComparisonOp.LT:
            consumed = max(0, (current_sli - self.target) / (1 - self.target)) if self.target < 1 else 1.0
        else:  # EQ
            consumed = 0.0 if current_sli == self.target else 1.0
        return min(1.0, consumed)
    
    def get_error_budget(self) -> float:
        """Retorna el error budget total (1 - target para availability)."""
        if self.comparison in [ComparisonOp.GTE, ComparisonOp.GT]:
            return max(0, 1 - self.target)
        else:
            return self.target
    
    def get_error_budget_remaining(self, current_sli: float) -> float:
        """Retorna error budget restante."""
        return self.get_error_budget() * (1 - self.calculate_budget_consumed(current_sli))
    
    def is_burning(self, current_sli: float, window_seconds: float = None) -> bool:
        """Verifica si el SLO está quemando error budget."""
        budget_consumed = self.calculate_budget_consumed(current_sli)
        if window_seconds is None:
            window_seconds = self.window.to_seconds()
        if window_seconds <= 0:
            return False
        time_fraction = window_seconds / self.window.to_seconds()
        if time_fraction <= 0:
            return False
        burn_rate = budget_consumed / time_fraction if time_fraction > 0 else 0
        
        # Check against all thresholds (not just those <= window_seconds)
        for window_str, threshold in self.burn_rate_thresholds.items():
            if burn_rate >= threshold:
                return True
        return False


@dataclass
class SLOSnapshot:
    """Snapshot del estado de un SLO en un momento."""
    slo_name: str
    timestamp: float
    current_sli: float
    target: float
    budget_consumed: float
    error_budget_remaining: float
    burn_rate: float
    is_burning: bool
    window: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "slo_name": self.slo_name,
            "timestamp": datetime.fromtimestamp(self.timestamp).isoformat(),
            "current_sli": self.current_sli,
            "target": self.target,
            "budget_consumed_pct": self.budget_consumed * 100,
            "error_budget_remaining_pct": self.error_budget_remaining * 100,
            "burn_rate": self.burn_rate,
            "is_burning": self.is_burning,
            "window": self.window,
            "metadata": self.metadata,
        }


@dataclass
class ErrorBudgetPolicy:
    """Política de error budget para alerting y acciones."""
    slo_name: str
    # Acciones por nivel de burn
    actions: Dict[str, List[str]] = field(default_factory=lambda: {
        "1h": ["page_oncall"],
        "6h": ["notify_team"],
        "24h": ["create_incident"],
    })
    # Escalation
    escalation_delay: Dict[str, int] = field(default_factory=lambda: {
        "1h": 300,    # 5 min
        "6h": 3600,   # 1 hr
        "24h": 86400, # 24 hr
    })
    # Auto-remediation
    auto_remediation: bool = False
    remediation_actions: List[str] = field(default_factory=list)


class SLOManager:
    """Gestor de SLOs con tracking de error budgets y burn rate."""
    
    def __init__(self):
        self._slos: Dict[str, SLO] = {}
        self._sli_definitions: Dict[str, SLIDefinition] = {}
        self._snapshots: Dict[str, deque] = defaultdict(lambda: deque(maxlen=10000))
        self._sli_history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=10000))
        self._lock = threading.RLock()
        self._policies: Dict[str, ErrorBudgetPolicy] = {}
    
    def register_sli(self, sli: SLIDefinition):
        """Registra una definición de SLI."""
        with self._lock:
            self._sli_definitions[sli.name] = sli
    
    def register_slo(self, slo: SLO):
        """Registra un SLO."""
        with self._lock:
            self._slos[slo.name] = slo
            # Register the SLI if not already registered
            if slo.sli.name not in self._sli_definitions:
                self._sli_definitions[slo.sli.name] = slo.sli
    
    def register_policy(self, policy: ErrorBudgetPolicy):
        """Registra política de error budget."""
        with self._lock:
            self._policies[policy.slo_name] = policy
    
    def get_slo(self, name: str) -> Optional[SLO]:
        with self._lock:
            return self._slos.get(name)
    
    def get_sli(self, name: str) -> Optional[SLIDefinition]:
        with self._lock:
            return self._sli_definitions.get(name)
    
    def list_slos(self) -> List[SLO]:
        with self._lock:
            return list(self._slos.values())
    
    def list_slis(self) -> List[SLIDefinition]:
        with self._lock:
            return list(self._sli_definitions.values())
    
    def record_sli_value(self, sli_name: str, value: float, timestamp: float = None, labels: Dict[str, str] = None):
        """Registra un valor de SLI."""
        timestamp = timestamp or time.time()
        with self._lock:
            self._sli_history[sli_name].append({
                "timestamp": timestamp,
                "value": value,
                "labels": labels or {},
            })
            
            # Check if any SLO uses this SLI
            for slo in self._slos.values():
                if slo.sli.name == sli_name:
                    self._evaluate_slo(slo.name, value, timestamp)
    
    def _evaluate_slo(self, slo_name: str, current_sli: float, timestamp: float = None):
        """Evalúa un SLO y genera snapshots."""
        slo = self._slos.get(slo_name)
        if not slo:
            return
        
        timestamp = timestamp or time.time()
        budget_consumed = slo.calculate_budget_consumed(current_sli)
        error_budget_remaining = slo.get_error_budget_remaining(current_sli)
        
        # Calculate burn rate for 1h window
        window_seconds = 3600  # 1 hour
        time_fraction = window_seconds / slo.window.to_seconds()
        burn_rate = (slo.calculate_budget_consumed(current_sli) / time_fraction) if time_fraction > 0 else 0
        
        is_burning = slo.is_burning(current_sli, window_seconds)
        
        snapshot = SLOSnapshot(
            slo_name=slo_name,
            timestamp=timestamp,
            current_sli=current_sli,
            target=slo.target,
            budget_consumed=budget_consumed,
            error_budget_remaining=error_budget_remaining,
            burn_rate=burn_rate,
            is_burning=is_burning,
            window="1h",
            metadata={
                "service": slo.service,
                "comparison": slo.comparison.value,
            }
        )
        
        self._snapshots[slo_name].append(snapshot)
        
        # Check if burning and alert
        if is_burning:
            self._trigger_burn_alert(slo, current_sli, burn_rate, timestamp)
    
    def _trigger_burn_alert(self, slo: SLO, current_sli: float, burn_rate: float, timestamp: float):
        """Dispara alerta de burn rate."""
        # In a real implementation, this would integrate with AlertManager
        pass
    
    def get_slo_status(self, slo_name: str) -> Optional[Dict]:
        """Obtiene estado actual de un SLO."""
        with self._lock:
            slo = self._slos.get(slo_name)
            if not slo:
                return None
            
            # Get latest SLI value
            history = self._sli_history.get(slo.sli.name, deque())
            current_sli = history[-1]["value"] if history else 0.0
            
            budget_consumed = slo.calculate_budget_consumed(current_sli)
            error_budget_remaining = slo.get_error_budget_remaining(current_sli)
            error_budget = slo.get_error_budget()
            total_window_seconds = slo.window.to_seconds()
            
            # Calculate error rate and error budget based on comparison type
            if slo.comparison in [ComparisonOp.GTE, ComparisonOp.GT]:
                # Availability/throughput: error_rate = 1 - current_sli, error_budget = 1 - target
                error_rate = 1 - current_sli
                error_budget = 1 - slo.target
            else:
                # Latency/error_rate: error_rate = current_sli - target, error_budget = target
                error_rate = max(0, current_sli - slo.target)
                error_budget = slo.target
            
            # Calculate burn rates for different windows using standard formula:
            # burn_rate = (error_rate / error_budget) * (window / elapsed_time)
            burn_rates = {}
            for window_str, threshold in slo.burn_rate_thresholds.items():
                window_sec = TimeWindow.parse(window_str).to_seconds()
                if error_budget > 0 and window_sec > 0:
                    # burn_rate = (error_rate / error_budget) * (total_window / eval_window)
                    burn_rate = (error_rate / error_budget) * (total_window_seconds / window_sec)
                else:
                    burn_rate = 0
                burn_rates[window_str] = {
                    "burn_rate": burn_rate,
                    "threshold": threshold,
                    "is_burning": burn_rate >= threshold,
                }
            
            is_burning = any(b["is_burning"] for b in burn_rates.values())
            
            budget_consumed = slo.calculate_budget_consumed(current_sli)
            error_budget_remaining = slo.get_error_budget_remaining(current_sli)
            
            return {
                "slo_name": slo_name,
                "service": slo.service,
                "current_sli": current_sli,
                "target": slo.target,
                "comparison": slo.comparison.value,
                "budget_consumed_pct": budget_consumed * 100,
                "error_budget_remaining_pct": (error_budget_remaining / max(error_budget, 1e-10)) * 100,
                "burn_rates": {k: {"burn_rate": v["burn_rate"], "threshold": v["threshold"], "is_burning": v["is_burning"]} for k, v in burn_rates.items()},
                "is_burning": is_burning,
                "window": str(slo.window),
                "window_seconds": total_window_seconds,
                "window_24h_budget": slo.get_error_budget() * 100,
                "last_updated": time.time(),
            }
    
    def get_slo_history(self, slo_name: str, window_seconds: float = 3600) -> List[Dict]:
        """Obtiene historial de snapshots de un SLO."""
        with self._lock:
            snapshots = self._snapshots.get(slo_name, deque())
            cutoff = time.time() - window_seconds
            return [
                s.to_dict() for s in snapshots
                if s.timestamp >= cutoff
            ]
    
    def get_sli_history(self, sli_name: str, window_seconds: float = 3600) -> List[Dict]:
        """Obtiene historial de valores SLI."""
        with self._lock:
            history = self._sli_history.get(sli_name, deque())
            cutoff = time.time() - window_seconds
            return [
                {"timestamp": datetime.fromtimestamp(h["timestamp"]).isoformat(), "value": h["value"], "labels": h["labels"]}
                for h in history
                if h["timestamp"] >= cutoff
            ]
    
    def get_all_slo_status(self) -> Dict[str, Dict]:
        """Obtiene estado de todos los SLOs."""
        with self._lock:
            return {slo.name: self.get_slo_status(slo.name) for slo in self._slos.values()}
    
    def get_burning_slos(self) -> List[Dict]:
        """Obtiene SLOs que están quemando error budget."""
        all_status = self.get_all_slo_status()
        return [s for s in all_status.values() if s and s.get("is_burning", False)]
    
    def get_error_budget_report(self) -> Dict:
        """Genera reporte de error budgets."""
        with self._lock:
            report = {
                "timestamp": datetime.now().isoformat(),
                "slos": [],
                "summary": {
                    "total": len(self._slos),
                    "burning": 0,
                    "healthy": 0,
                    "critical": 0,
                }
            }
            
            for slo_name, status in self.get_all_slo_status().items():
                if not status:
                    continue
                is_burning = status.get("is_burning", False)
                budget_remaining = status.get("error_budget_remaining_pct", 0)
                
                if budget_remaining <= 0:
                    severity = "critical"
                elif budget_remaining < 10:
                    severity = "warning"
                else:
                    severity = "healthy"
                
                report["slos"].append({
                    "name": slo_name,
                    "status": status,
                    "severity": severity,
                })
                
                if status.get("is_burning", False):
                    report["summary"]["burning"] += 1
                if severity == "critical":
                    report["summary"]["critical"] += 1
                else:
                    report["summary"]["healthy"] += 1
            
            return report


# Predefined SLOs for common use cases
def create_availability_slo(name: str, service: str, target: float = 0.999, 
                           window: TimeWindow = None, **kwargs) -> SLO:
    """Crea SLO de disponibilidad."""
    return SLO(
        name=name,
        description=f"Availability for {service}",
        service=kwargs.get("service", name),
        sli=SLIDefinition(
            name=f"{name}_availability",
            description=f"Availability SLI for {service}",
            sli_type=SLIType.AVAILABILITY,
            query=kwargs.get("query", "up"),
            aggregation="rate",
        ),
        target=target,
        comparison=ComparisonOp.GTE,
        window=window or TimeWindow(24, WindowUnit.HOURS),
        **kwargs
    )


def create_latency_slo(name: str, service: str, target_seconds: float = 0.5,
                      percentile: float = 0.99, window: TimeWindow = None, **kwargs) -> SLO:
    """Crea SLO de latencia."""
    return SLO(
        name=name,
        description=f"Latency P{int(percentile*100)} for {service}",
        service=kwargs.get("service", name),
        sli=SLIDefinition(
            name=f"{name}_latency",
            description=f"Latency P{int(percentile*100)} SLI for {service}",
            sli_type=SLIType.LATENCY,
            query=f"histogram_quantile({percentile}, rate(http_request_duration_seconds_bucket[5m]))",
            aggregation="histogram_quantile",
            params={"percentile": percentile},
        ),
        target=target_seconds,
        comparison=ComparisonOp.LTE,
        window=window or TimeWindow(24, WindowUnit.HOURS),
        **kwargs
    )


def create_error_rate_slo(name: str, service: str, target: float = 0.01,
                         window: TimeWindow = None, **kwargs) -> SLO:
    """Crea SLO de tasa de errores."""
    return SLO(
        name=name,
        description=f"Error rate for {service}",
        service=kwargs.get("service", name),
        sli=SLIDefinition(
            name=f"{name}_error_rate",
            description=f"Error rate SLI for {service}",
            sli_type=SLIType.ERROR_RATE,
            query=kwargs.get("query", "rate(http_requests_total{status=~'5..'}[5m]) / rate(http_requests_total[5m])"),
            aggregation="rate",
        ),
        target=target,
        comparison=ComparisonOp.LTE,
        window=window or TimeWindow(24, WindowUnit.HOURS),
        **kwargs
    )


def create_throughput_slo(name: str, service: str, target_rps: float = 100,
                         window: TimeWindow = None, **kwargs) -> SLO:
    """Crea SLO de throughput."""
    return SLO(
        name=name,
        description=f"Throughput for {service}",
        service=kwargs.get("service", name),
        sli=SLIDefinition(
            name=f"{name}_throughput",
            description=f"Throughput SLI for {service}",
            sli_type=SLIType.THROUGHPUT,
            query=kwargs.get("query", "rate(http_requests_total[5m])"),
            aggregation="rate",
        ),
        target=target_rps,
        comparison=ComparisonOp.GTE,
        window=window or TimeWindow(24, WindowUnit.HOURS),
        **kwargs
    )


# Predefined SLOs for Cerebro
def get_cerebro_default_slos() -> List[SLO]:
    """SLOs por defecto para Cerebro."""
    return [
        create_availability_slo(
            name="api_availability",
            service="cerebro-api",
            target=0.999,
            owner="platform-team",
            runbook_url="https://runbooks.cerebro.ai/api-availability",
            labels={"team": "platform", "tier": "1"},
        ),
        create_latency_slo(
            name="api_latency_p99",
            service="cerebro-api",
            target_seconds=0.5,
            percentile=0.99,
            owner="platform-team",
            runbook_url="https://runbooks.cerebro.ai/api-latency",
            labels={"team": "platform", "tier": "1"},
        ),
        create_error_rate_slo(
            name="api_error_rate",
            service="cerebro-api",
            target=0.001,  # 0.1%
            owner="platform-team",
            runbook_url="https://runbooks.cerebro.ai/api-errors",
            labels={"team": "platform", "tier": "1"},
        ),
        create_availability_slo(
            name="paes_diagnostic_availability",
            service="cerebro-paes",
            target=0.9995,
            owner="paes-team",
            runbook_url="https://runbooks.cerebro.ai/paes-availability",
            labels={"team": "paes", "tier": "2"},
        ),
        SLO(
            name="paes_diagnostic_accuracy",
            description="PAES diagnostic accuracy",
            service="cerebro-paes",
            sli=SLIDefinition(
                name="paes_diagnostic_accuracy_sli",
                description="PAES diagnostic accuracy SLI",
                sli_type=SLIType.CORRECTNESS,
                query="avg(paes_diagnostic_accuracy)",
                aggregation="avg",
            ),
            target=0.85,  # 85%
            comparison=ComparisonOp.GTE,
            window=TimeWindow(7, WindowUnit.DAYS),
            burn_rate_thresholds={"1h": 14.4, "6h": 6.0, "24h": 1.0, "7d": 0.5},
            owner="paes-team",
            runbook_url="https://runbooks.cerebro.ai/paes-accuracy",
            labels={"team": "paes", "tier": "2"},
        ),
        create_availability_slo(
            name="gene_bank_availability",
            service="cerebro-gene-bank",
            target=0.9995,
            owner="platform-team",
            runbook_url="https://runbooks.cerebro.ai/gene-bank",
            labels={"team": "platform", "tier": "1"},
        ),
    ]


# Factory
_slo_manager: Optional['SLOManager'] = None
_slo_lock = threading.Lock()


def get_slo_manager() -> SLOManager:
    global _slo_manager
    with _slo_lock:
        if _slo_manager is None:
            _slo_manager = SLOManager()
            # Register default SLOs
            for slo in get_cerebro_default_slos():
                _slo_manager.register_slo(slo)
        return _slo_manager


def reset_slo_manager():
    global _slo_manager
    _slo_manager = None


def get_slo_manager_instance() -> SLOManager:
    """Obtiene instancia del SLOManager."""
    return get_slo_manager()


# =========================================================================
# SLO EXPORTERS (Prometheus, JSON, etc.)
# =========================================================================

class SLOExporter:
    """Exportador de métricas SLO para Prometheus/Grafana."""
    
    def __init__(self, manager: SLOManager = None):
        self.manager = manager or get_slo_manager()
    
    def export_prometheus(self) -> str:
        """Exporta métricas SLO en formato Prometheus."""
        lines = []
        statuses = self.manager.get_all_slo_status()
        
        for status in statuses.values():
            if not status:
                continue
            
            name = status.get("slo_name", "unknown")
            service = status.get("service", "unknown")
            
            # SLO current value
            lines.append(f'slo_current{{slo="{name}",service="{service}"}} {status.get("current_sli", 0)}')
            lines.append(f'slo_target{{slo="{name}",service="{service}"}} {status.get("target", 0)}')
            lines.append(f'slo_budget_consumed{{slo="{name}",service="{service}"}} {status.get("budget_consumed_pct", 0)}')
            lines.append(f'slo_error_budget_remaining{{slo="{name}",service="{service}"}} {status.get("error_budget_remaining_pct", 0)}')
            lines.append(f'slo_is_burning{{slo="{name}",service="{service}"}} {1 if status.get("is_burning", False) else 0}')
            
            # Burn rates
            burn_rates = status.get("burn_rates", {})
            for window, br in burn_rates.items():
                lines.append(f'slo_burn_rate{{slo="{name}",service="{service}",window="{window}"}} {br.get("burn_rate", 0)}')
                lines.append(f'slo_burn_rate_threshold{{slo="{name}",service="{service}",window="{window}"}} {br.get("threshold", 0)}')
                lines.append(f'slo_burning{{slo="{name}",service="{service}",window="{window}"}} {1 if br.get("is_burning", False) else 0}')
        
        return "\n".join(lines) + "\n"
    
    def export_json(self) -> str:
        """Exporta estado SLO en JSON."""
        statuses = self.manager.get_all_slo_status()
        report = {
            "timestamp": datetime.now().isoformat(),
            "slos": [s for s in statuses.values() if s],
        }
        return json.dumps(report, indent=2)
    
    def get_error_budget_report(self) -> Dict:
        return self.manager.get_error_budget_report()


# =========================================================================
# SLO DASHBOARD DATA PROVIDER
# =========================================================================

class SLODashboardProvider:
    """Proveedor de datos para dashboards de SLOs."""
    
    def __init__(self, manager: SLOManager = None):
        self.manager = manager or get_slo_manager()
    
    def get_slo_overview(self) -> Dict:
        """Resumen general para dashboard."""
        report = get_slo_manager().get_error_budget_report()
        return {
            "summary": report["summary"],
            "slos": report["slos"],
            "timestamp": report["timestamp"],
        }
    
    def get_slo_detail(self, slo_name: str) -> Optional[Dict]:
        """Detalle de un SLO específico."""
        manager = self.manager
        status = manager.get_slo_status(slo_name)
        if not status:
            return None
        
        history = manager.get_slo_history(slo_name, 86400)  # 24h
        sli_history = manager.get_sli_history(status.get("service", ""), 86400)
        
        return {
            "current": status,
            "history": history,
            "sli_history": sli_history,
        }
    
    def get_burning_slos(self) -> List[Dict]:
        """SLOs que están quemando budget."""
        return get_slo_manager().get_burning_slos()
    
    def get_error_budget_report(self) -> Dict:
        return get_slo_manager().get_error_budget_report()


# =========================================================================
# EXAMPLE USAGE
# =========================================================================

if __name__ == "__main__":
    # Demo
    manager = SLOManager()
    
    # Register default SLOs
    for slo in get_cerebro_default_slos():
        manager.register_slo(slo)
    
    # Simulate SLI values
    import random
    for i in range(100):
        # Simulate API availability
        avail = 0.999 if random.random() > 0.05 else 0.95
        manager.record_sli_value("api_availability", avail)
        
        # Simulate latency
        latency = random.uniform(0.1, 1.0)
        manager.record_sli_value("api_latency_p99", latency)
        
        # Simulate error rate
        error_rate = 0.001 if random.random() > 0.1 else 0.01
        manager.record_sli_value("api_error_rate", error_rate)
        
        time.sleep(0.01)
    
    # Get status
    for slo in manager.list_slos():
        status = manager.get_slo_status(slo.name)
        print(f"\n{slo.name}:")
        print(f"  Current SLI: {status['current_sli']:.4f}")
        print(f"  Target: {status['target']}")
        print(f"  Budget consumed: {status['budget_consumed_pct']:.2f}%")
        print(f"  Error budget remaining: {status['error_budget_remaining_pct']:.2f}%")
        print(f"  Is burning: {status['is_burning']}")
        for window, br in status.get("burn_rates", {}).items():
            print(f"  {window}: burn_rate={br['burn_rate']:.2f}x (threshold: {br['threshold']}) burning={br['is_burning']}")
    
    # Export Prometheus
    exporter = SLOExporter(manager)
    print("\n=== Prometheus Export ===")
    print(exporter.export_prometheus())
    
    # Error budget report
    report = manager.get_error_budget_report()
    print("\n=== Error Budget Report ===")
    print(json.dumps(report, indent=2))