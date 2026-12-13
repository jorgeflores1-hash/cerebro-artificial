"""
Detector de anomalías, contradicciones, fallos, regresiones.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid


class AnomalyType(Enum):
    PERFORMANCE_DROP = "performance_drop"
    CONTRADICTION = "contradiction"
    REGRESSION = "regression"
    RESOURCE_EXHAUSTION = "resource_exhaustion"
    INVALID_STATE = "invalid_state"
    UNEXPECTED_BEHAVIOR = "unexpected_behavior"
    DATA_CORRUPTION = "data_corruption"


class Severity(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class Anomaly:
    anomaly_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    anomaly_type: AnomalyType = AnomalyType.UNEXPECTED_BEHAVIOR
    severity: Severity = Severity.MEDIUM
    source: str = ""           # Módulo/componente que detectó
    description: str = ""
    context: Dict = field(default_factory=dict)
    metrics: Dict = field(default_factory=dict)
    detected_at: float = field(default_factory=time.time)
    resolved_at: Optional[float] = None
    resolution: str = ""
    related_anomalies: List[str] = field(default_factory=list)


class AnomalyDetector:
    """
    Detector de anomalías con reglas configurables.
    Mantiene justificaciones y dependencias (inspirado en TMS).
    """

    def __init__(self):
        self.anomalies: Dict[str, Anomaly] = {}
        self.detection_rules: List[Callable] = []
        self.thresholds: Dict[str, float] = {
            "performance_drop_pct": 0.1,      # 10% caída
            "regression_pct": 0.05,           # 5% regresión
            "memory_usage_pct": 0.85,         # 85% memoria
            "error_rate": 0.05,               # 5% errores
            "latency_p99_ms": 5000,           # 5s latencia P99
        }

    def add_rule(self, rule: Callable[[Dict], List[Anomaly]]):
        """Añade regla de detección: recibe métricas, retorna lista de anomalías."""
        self.detection_rules.append(rule)

    def set_threshold(self, key: str, value: float):
        self.thresholds[key] = value

    def check(self, metrics: Dict[str, Any], context: Dict = None) -> List[Anomaly]:
        """Ejecuta todas las reglas de detección."""
        anomalies = []
        full_context = {"metrics": metrics, "context": context or {}, "thresholds": self.thresholds}

        for rule in self.detection_rules:
            try:
                results = rule(full_context)
                anomalies.extend(results)
            except Exception as e:
                anomalies.append(Anomaly(
                    anomaly_type=AnomalyType.UNEXPECTED_BEHAVIOR,
                    severity=Severity.LOW,
                    source=f"rule_{rule.__name__}",
                    description=f"Error en regla de detección: {e}",
                ))

        # Registrar anomalías
        for anomaly in anomalies:
            self.anomalies[anomaly.anomaly_id] = anomaly

        return anomalies

    def get_active_anomalies(self, severity: Severity = None) -> List[Anomaly]:
        active = [a for a in self.anomalies.values() if a.resolved_at is None]
        if severity:
            active = [a for a in active if a.severity == severity]
        return sorted(active, key=lambda x: x.detected_at, reverse=True)

    def resolve_anomaly(self, anomaly_id: str, resolution: str):
        if anomaly_id in self.anomalies:
            self.anomalies[anomaly_id].resolved_at = time.time()
            self.anomalies[anomaly_id].resolution = resolution

    # Reglas predefinidas
    @staticmethod
    def rule_performance_drop(context: Dict) -> List[Anomaly]:
        anomalies = []
        metrics = context.get("metrics", {})
        thresholds = context.get("thresholds", {})

        for key in ["correctness", "autonomy", "transfer", "stability"]:
            current = metrics.get(key, 1.0)
            baseline = metrics.get(f"{key}_baseline", 1.0)
            if baseline > 0:
                drop = (baseline - current) / baseline
                if drop > thresholds.get("performance_drop_pct", 0.1):
                    anomalies.append(Anomaly(
                        anomaly_type=AnomalyType.PERFORMANCE_DROP,
                        severity=Severity.HIGH if drop > 0.2 else Severity.MEDIUM,
                        source="performance_monitor",
                        description=f"Caída de {key}: {drop:.1%} (baseline: {baseline:.3f}, actual: {current:.3f})",
                        metrics={"drop": drop, "baseline": baseline, "current": current},
                    ))
        return anomalies

    @staticmethod
    def rule_resource_exhaustion(context: Dict) -> List[Anomaly]:
        anomalies = []
        metrics = context.get("metrics", {})
        thresholds = context.get("thresholds", {})

        mem_pct = metrics.get("memory_usage_pct", 0)
        if mem_pct > thresholds.get("memory_usage_pct", 0.85):
            anomalies.append(Anomaly(
                anomaly_type=AnomalyType.RESOURCE_EXHAUSTION,
                severity=Severity.CRITICAL if mem_pct > 0.95 else Severity.HIGH,
                source="resource_monitor",
                description=f"Uso de memoria alto: {mem_pct:.1%}",
                metrics={"memory_usage_pct": mem_pct},
            ))

        error_rate = metrics.get("error_rate", 0)
        if error_rate > thresholds.get("error_rate", 0.05):
            anomalies.append(Anomaly(
                anomaly_type=AnomalyType.RESOURCE_EXHAUSTION,
                severity=Severity.HIGH,
                source="error_monitor",
                description=f"Tasa de errores alta: {error_rate:.1%}",
                metrics={"error_rate": error_rate},
            ))
        return anomalies