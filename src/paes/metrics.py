"""
Métricas multidimensionales y metrología (§15, §23.9).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from enum import Enum
import time
import uuid


class MetricType(Enum):
    # Académicas
    COVERAGE = "coverage"                    # Cobertura temario (no dominio)
    MASTERY = "mastery"                      # Dominio
    RETENTION = "retention"                  # Retención
    AUTONOMY = "autonomy"                    # Autonomía sin ayuda
    TRANSFER = "transfer"                    # Transferencia a problemas nuevos
    SPEED = "speed"                          # Velocidad
    CONFIDENCE = "confidence"                # Confianza
    ESTIMATED_SCORE = "estimated_score"      # Puntaje estimado

    # Genéticas
    PEDAGOGICAL_EFFECTIVENESS = "pedagogical_effectiveness"
    GAIN_VS_BASELINE = "gain_vs_baseline"
    LEARNING_PER_HOUR = "learning_per_hour"
    COMPUTE_EFFICIENCY = "compute_efficiency"
    COMPATIBILITY = "compatibility"
    GENERALIZATION = "generalization"
    STABILITY = "stability"
    RELIABILITY = "reliability"

    # Salud del motor
    STORAGE_USAGE = "storage_usage"
    TOKEN_USAGE = "token_usage"
    LATENCY = "latency"
    REDUNDANCY = "redundancy"
    FAILURES = "failures"
    REGRESSIONS = "regressions"
    PENDING_TASKS = "pending_tasks"
    RECOVERY_STATUS = "recovery_status"


@dataclass
class MetricValue:
    """Valor de métrica con metadatos completos."""
    metric_type: MetricType
    value: float
    unit: str = ""
    denominator: Optional[float] = None
    formula_version: str = "1.0"
    context: Dict = field(default_factory=dict)
    uncertainty: float = 0.0
    source_data: List[str] = field(default_factory=list)  # IDs de datos origen
    timestamp: float = field(default_factory=time.time)


class PAESMetrics:
    """
    Sistema de métricas multidimensionales.
    Conserva unidades, denominador, versión de fórmula, contexto, incertidumbre.
    """

    def __init__(self):
        self.metrics: Dict[MetricType, List[MetricValue]] = {}
        self.formula_registry: Dict[MetricType, Callable] = {}

    def record(self, metric: MetricValue):
        self.metrics.setdefault(metric.metric_type, []).append(metric)

    def get_latest(self, metric_type: MetricType) -> Optional[MetricValue]:
        vals = self.metrics.get(metric_type, [])
        return vals[-1] if vals else None

    def get_history(self, metric_type: MetricType, limit: int = 100) -> List[MetricValue]:
        vals = self.metrics.get(metric_type, [])
        return vals[-limit:]

    def compute_autonomy_strict(self, total_attempts: int, autonomous_count: int,
                                mediated_count: int, assisted_count: int,
                                delegated_count: int, unclassifiable: int) -> MetricValue:
        """
        Autonomía estricta A = N_autónomas / N_totales (§23.9).
        N_totales = todos los intentos evaluables.
        Informar por separado mediadas, asistidas, delegadas, no clasificables.
        """
        total = total_attempts
        if total == 0:
            return MetricValue(
                metric_type=MetricType.AUTONOMY,
                value=0.0,
                unit="ratio",
                denominator=total,
                context={"note": "No attempts"},
            )

        autonomy = autonomous_count / total

        return MetricValue(
            metric_type=MetricType.AUTONOMY,
            value=autonomy,
            unit="ratio",
            denominator=total,
            formula_version="23.9",
            context={
                "autonomous": autonomous_count,
                "mediated": mediated_count,
                "assisted": assisted_count,
                "delegated": delegated_count,
                "unclassifiable": unclassifiable,
            },
            uncertainty=1.0 / (total ** 0.5) if total > 0 else 1.0,
        )

    def compute_pedagogical_gain(self, baseline: float, current: float,
                                  hours: float) -> MetricValue:
        """Ganancia pedagógica por hora."""
        if hours <= 0:
            gain_per_hour = 0
        else:
            gain_per_hour = (current - baseline) / hours

        return MetricValue(
            metric_type=MetricType.GAIN_VS_BASELINE,
            value=current - baseline,
            unit="score_points",
            formula_version="1.0",
            context={"baseline": baseline, "current": current, "hours": hours},
        )

    def compute_learning_efficiency(self, gain: float, compute_cost: float,
                                     storage_mb: float) -> MetricValue:
        """Eficiencia de aprendizaje: ganancia / (costo compute + almacenamiento)."""
        total_cost = compute_cost + storage_mb * 0.001
        efficiency = gain / total_cost if total_cost > 0 else 0

        return MetricValue(
            metric_type=MetricType.COMPUTE_EFFICIENCY,
            value=efficiency,
            unit="gain_per_cost_unit",
            context={"gain": gain, "compute_cost": compute_cost, "storage_mb": storage_mb},
        )

    def get_dashboard(self) -> Dict:
        """Resumen para dashboard."""
        dashboard = {}
        for mtype, vals in self.metrics.items():
            if vals:
                latest = vals[-1]
                dashboard[mtype.value] = {
                    "value": latest.value,
                    "unit": latest.unit,
                    "uncertainty": latest.uncertainty,
                    "timestamp": latest.timestamp,
                    "trend": self._compute_trend(vals[-10:]),
                }
        return dashboard

    def _compute_trend(self, values: List[MetricValue]) -> str:
        if len(values) < 2:
            return "stable"
        first = values[0].value
        last = values[-1].value
        if last > first * 1.02:
            return "improving"
        elif last < first * 0.98:
            return "declining"
        return "stable"