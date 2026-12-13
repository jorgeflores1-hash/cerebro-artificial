"""
Dashboard de Métricas PAES y Objetivo >800 (§15, §25).
Métricas académicas multidimensionales, tracking histórico, objetivo >800.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
from datetime import datetime, timedelta
from collections import defaultdict
import time
import uuid
import json
import math
from pathlib import Path

from .examinator import ExamResult, EvaluationState
from .diagnosis import DiagnosticResult, SkillAssessment
from .questions import PAESQuestionBank, BankType
from core.engine import CerebroArtificial


class MetricCategory(Enum):
    """Categorías de métricas académicas."""
    COVERAGE = "coverage"                    # Cobertura temario (%)
    MASTERY = "mastery"                      # Dominio por habilidad (%)
    RETENTION = "retention"                  # Retención a N días (%)
    AUTONOMY = "autonomy"                    # Autonomía sin ayuda (%)
    TRANSFER = "transfer"                    # Transferencia a problemas nuevos (%)
    SPEED = "speed"                          # Velocidad (preguntas/min)
    CONFIDENCE = "confidence"                # Confianza calibrada (%)
    ESTIMATED_SCORE = "estimated_score"      # Puntaje PAES estimado


class TimeWindow(Enum):
    """Ventanas temporales para agregación."""
    DAILY = "daily"
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"
    MONTHLY = "monthly"
    ALL_TIME = "all_time"


@dataclass
class MetricSnapshot:
    """Snapshot de una métrica en un momento dado."""
    timestamp: float
    metric_category: MetricCategory
    test_type: str
    value: float
    unit: str
    confidence: float = 1.0
    sample_size: int = 0
    context: Dict = field(default_factory=dict)


@dataclass
class SkillMetric:
    """Métrica detallada por habilidad."""
    skill: str
    test_type: str
    mastery: float = 0.0              # 0-1
    mastery_ci_lower: float = 0.0     # IC 95% inferior
    mastery_ci_upper: float = 1.0     # IC 95% superior
    retention_7d: float = 0.0         # Retención a 7 días
    retention_30d: float = 0.0        # Retención a 30 días
    autonomy_rate: float = 0.0        # % resueltas autónomas
    transfer_score: float = 0.0       # Score en problemas de transferencia
    speed_qpm: float = 0.0            # Preguntas por minuto
    confidence_calibration: float = 0.0  # Diferencia confianza vs accuracy
    total_attempts: int = 0
    last_updated: float = 0.0
    trend: str = "stable"             # improving, stable, declining

    def _update_ci(self):
        """Actualiza intervalos de confianza usando Wilson score interval."""
        if self.total_attempts <= 0:
            self.mastery_ci_lower = 0.0
            self.mastery_ci_upper = 1.0
            return
        
        n = self.total_attempts
        p = self.mastery
        z = 1.96  # 95% CI
        denominator = 1 + z**2 / n
        centre = (p + z**2 / (2 * n)) / denominator
        half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denominator
        self.mastery_ci_lower = max(0.0, centre - half)
        self.mastery_ci_upper = min(1.0, centre + half)

    def _update_trend(self):
        """Actualiza tendencia basada en mastery."""
        if self.mastery >= 0.8:
            self.trend = "improving"
        elif self.mastery <= 0.5:
            self.trend = "declining"
        else:
            self.trend = "stable"


@dataclass
class TestTypeMetrics:
    """Métricas agregadas por tipo de prueba."""
    test_type: str
    estimated_score: float = 0.0
    score_ci_lower: float = 0.0
    score_ci_upper: float = 0.0
    coverage: float = 0.0
    avg_mastery: float = 0.0
    autonomy_rate: float = 0.0
    retention_7d: float = 0.0
    retention_30d: float = 0.0
    speed_qpm: float = 0.0
    evaluation_state: str = "in_development"
    skills_count: int = 0
    skills_mastered: int = 0
    skills_developing: int = 0
    skills_critical: int = 0
    last_exam_date: Optional[float] = None
    exams_completed: int = 0
    target_800_probability: float = 0.0


@dataclass
class PAESDashboard:
    """Dashboard completo de métricas PAES."""
    brain_id: str
    last_updated: float = field(default_factory=time.time)
    global_estimated_score: float = 0.0
    global_800_probability: float = 0.0
    test_types: Dict[str, TestTypeMetrics] = field(default_factory=dict)
    skill_metrics: Dict[str, SkillMetric] = field(default_factory=dict)
    snapshots: List[MetricSnapshot] = field(default_factory=list)
    snapshots_by_window: Dict[str, List[MetricSnapshot]] = field(default_factory=lambda: defaultdict(list))
    
    # Metas
    target_score: float = 800.0
    target_autonomy: float = 0.8
    target_retention_30d: float = 0.75
    target_coverage: float = 1.0
    
    def to_dict(self) -> Dict:
        return {
            "brain_id": self.brain_id,
            "last_updated": self.last_updated,
            "global_estimated_score": self.global_estimated_score,
            "global_800_probability": self.global_800_probability,
            "test_types": {k: v.__dict__ for k, v in self.test_types.items()},
            "skill_metrics": {k: v.__dict__ for k, v in self.skill_metrics.items()},
            "targets": {
                "score": self.target_score,
                "autonomy": self.target_autonomy,
                "retention_30d": self.target_retention_30d,
                "coverage": self.target_coverage,
            }
        }


class PAESMetricsEngine:
    """
    Motor de métricas PAES: cálculo, agregación, tracking histórico, dashboard.
    """
    
    def __init__(self, brain: CerebroArtificial):
        self.brain = brain
        self.dashboard = PAESDashboard(brain_id=brain.brain_id)
        self._load_persisted_metrics()
    
    def _load_persisted_metrics(self):
        """Carga métricas persistidas desde SQLite."""
        if not self.brain.sqlite:
            return
        # En implementación completa: leer de tabla metrics_snapshots
        pass
    
    def _persist_snapshot(self, snapshot: MetricSnapshot):
        """Persiste snapshot en SQLite."""
        if not self.brain.sqlite:
            return
        # En implementación completa: INSERT en metrics_snapshots
        pass
    
    def update_from_exam(self, result: ExamResult):
        """Actualiza métricas tras completar un examen."""
        test_type = result.test_type
        raw_score = result.correct
        total = len(result.exposure_log) if hasattr(result, 'exposure_log') else 55
        
        # 1. Actualizar estimated_score con incertidumbre
        from paes.examinator import estimate_paes_with_uncertainty
        conversion = estimate_paes_with_uncertainty(result.correct, test_type)
        
        # 2. Obtener/crear métricas del test_type
        if test_type not in self.dashboard.test_types:
            self.dashboard.test_types[test_type] = TestTypeMetrics(test_type=test_type)
        metrics = self.dashboard.test_types[test_type]
        
        # Actualizar score
        metrics.estimated_score = conversion["paes_score"]
        metrics.score_ci_lower = conversion["ci_lower"]
        metrics.score_ci_upper = conversion["ci_upper"]
        metrics.last_exam_date = time.time()
        metrics.exams_completed += 1
        
        # 3. Actualizar estado de evaluación
        from paes.examinator import EvaluationState
        eval_state = self.brain.get_paes_state(test_type)
        metrics.evaluation_state = eval_state.value
        
        # 4. Actualizar probabilidad >800
        prob_800 = self._calculate_800_probability(test_type)
        metrics.target_800_probability = prob_800
        
        # 5. Recalcular global
        self._recalculate_global()
        
        # 6. Registrar snapshot
        self._record_snapshot(
            MetricCategory.ESTIMATED_SCORE,
            test_type,
            conversion["paes_score"],
            {"percentile": conversion["percentile"], "uncertainty": conversion["uncertainty_95"]}
        )
        
        # 7. Actualizar coverage (requiere mapeo skill->questions)
        self._update_coverage(test_type)
    
    def update_from_diagnostic(self, diagnostic: DiagnosticResult):
        """Actualiza métricas tras diagnóstico."""
        test_type = diagnostic.test_type
        
        for skill, assessment in diagnostic.skill_assessments.items():
            skill_key = f"{test_type}:{skill}"
            
            if skill_key not in self.dashboard.skill_metrics:
                self.dashboard.skill_metrics[skill_key] = SkillMetric(
                    skill=skill,
                    test_type=diagnostic.test_type
                )
            
            sm = self.dashboard.skill_metrics[skill_key]
            sm.mastery = assessment.mastery
            sm.mastery_ci_lower = max(0, assessment.mastery - assessment.uncertainty/2)
            sm.mastery_ci_upper = min(1, assessment.mastery + assessment.uncertainty/2)
            sm.autonomy_rate = 1.0 - (assessment.help_level_avg / 3.0) if assessment.help_level_avg else 1.0
            sm.total_attempts = assessment.total
            sm.last_updated = time.time()
            
            # Determinar tendencia
            if sm.mastery >= 0.8:
                sm.trend = "improving"
            elif sm.mastery <= 0.5:
                sm.trend = "declining"
            else:
                sm.trend = "stable"
        
        # Actualizar debilidades y baseline
        if test_type not in self.dashboard.test_types:
            self.dashboard.test_types[test_type] = TestTypeMetrics(test_type=test_type)
        
        metrics = self.dashboard.test_types[test_type]
        metrics.avg_mastery = sum(diagnostic.baseline.values()) / len(diagnostic.baseline) if diagnostic.baseline else 0
        metrics.skills_count = len(diagnostic.skill_assessments)
        metrics.skills_mastered = sum(1 for v in diagnostic.baseline.values() if v >= 0.8)
        metrics.skills_developing = sum(1 for v in diagnostic.baseline.values() if 0.5 <= v < 0.8)
        metrics.skills_critical = sum(1 for v in diagnostic.baseline.values() if v < 0.5)
        
        # Registrar snapshots
        for skill, value in diagnostic.baseline.items():
            self._record_snapshot(
                MetricCategory.MASTERY,
                diagnostic.test_type,
                value,
                {"skill": skill}
            )
    
    def update_from_battery(self, battery_result: BatteryResult):
        """Actualiza métricas tras batería de autonomía."""
        # Registrar autonomía
        self._record_snapshot(
            MetricCategory.AUTONOMY,
            "global",
            battery_result.autonomy_rate,
            {"accuracy_by_class": battery_result.accuracy_by_class}
        )
        
        # Actualizar autonomía global
        self._recalculate_global()
    
    def _calculate_800_probability(self, test_type: str) -> float:
        """Calcula probabilidad de alcanzar >800."""
        if test_type not in self.dashboard.test_types:
            return 0.0
        
        metrics = self.dashboard.test_types[test_type]
        
        if metrics.estimated_score <= 0:
            return 0.0
        
        # Modelo simplificado: normal con media=score, sd=uncertainty
        from paes.examinator import estimate_paes_with_uncertainty
        # Usar último examen para uncertainty
        if metrics.estimated_score > 0:
            conversion = estimate_paes_with_uncertainty(
                int(metrics.estimated_score * 55 / 850),  # reverse estimate
                test_type
            )
            uncertainty = conversion["uncertainty_95"] / 1.96  # SEM
            if uncertainty > 0:
                z = (800 - metrics.estimated_score) / uncertainty
                # CDF normal estándar
                prob = 1 - self._normal_cdf(z)
                return max(0.0, min(1.0, prob))
        return 0.0
    
    def _normal_cdf(self, z: float) -> float:
        """CDF normal estándar aproximada."""
        return 0.5 * (1 + math.erf(z / math.sqrt(2)))
    
    def _recalculate_global(self):
        """Recalcula métricas globales."""
        total_score = 0
        total_weight = 0
        prob_800_sum = 0
        
        for test_type, metrics in self.dashboard.test_types.items():
            if metrics.estimated_score > 0:
                # Peso igual para las 3 pruebas
                weight = 1.0
                total_score += metrics.estimated_score * weight
                total_weight += weight
                prob_800_sum += metrics.target_800_probability * weight
        
        if total_weight > 0:
            self.dashboard.global_estimated_score = total_score / total_weight
            self.dashboard.global_800_probability = prob_800_sum / total_weight
        else:
            self.dashboard.global_estimated_score = 0.0
            self.dashboard.global_800_probability = 0.0
    
    def _update_coverage(self, test_type: str):
        """Actualiza cobertura temática."""
        if test_type not in self.dashboard.test_types:
            return
        
        # Cobertura = skills evaluadas / total skills en temario
        if hasattr(self.brain, 'paes_sources'):
            syllabus = self.brain.paes_sources.get_syllabus(test_type)
            total_topics = len(syllabus)
            if total_topics > 0:
                # Skills evaluadas (con al menos 1 intento)
                evaluated = sum(1 for k, v in self.dashboard.skill_metrics.items() 
                               if k.startswith(f"{test_type}:") and v.total_attempts > 0)
                self.dashboard.test_types[test_type].coverage = evaluated / total_topics
    
    def _record_snapshot(self, category: MetricCategory, test_type: str, value: float, context: Dict = None):
        """Registra snapshot de métrica."""
        snapshot = MetricSnapshot(
            timestamp=time.time(),
            metric_category=category,
            test_type=test_type,
            value=value,
            unit=self._get_unit(category),
            context=context or {}
        )
        self.dashboard.snapshots.append(snapshot)
        self.dashboard.snapshots_by_window["all_time"].append(snapshot)
        
        # También por ventana temporal
        self._assign_to_windows(snapshot)
        
        self._persist_snapshot(snapshot)
    
    def _assign_to_windows(self, snapshot: MetricSnapshot):
        """Asigna snapshot a ventanas temporales."""
        ts = snapshot.timestamp
        now = time.time()
        
        # Daily
        if now - ts < 86400:
            self.dashboard.snapshots_by_window["daily"].append(snapshot)
        # Weekly
        if now - ts < 604800:
            self.dashboard.snapshots_by_window["weekly"].append(snapshot)
        # Biweekly
        if now - ts < 1209600:
            self.dashboard.snapshots_by_window["biweekly"].append(snapshot)
        # Monthly
        if now - ts < 2592000:
            self.dashboard.snapshots_by_window["monthly"].append(snapshot)
    
    def _get_unit(self, category: MetricCategory) -> str:
        units = {
            MetricCategory.COVERAGE: "%",
            MetricCategory.MASTERY: "%",
            MetricCategory.RETENTION: "%",
            MetricCategory.AUTONOMY: "%",
            MetricCategory.TRANSFER: "%",
            MetricCategory.SPEED: "q/min",
            MetricCategory.CONFIDENCE: "%",
            MetricCategory.ESTIMATED_SCORE: "pts",
        }
        return units.get(category, "")
    
    def get_dashboard_data(self, test_type: str = None) -> Dict:
        """Obtiene datos para dashboard."""
        if test_type and test_type in self.dashboard.test_types:
            return self.dashboard.test_types[test_type].__dict__
        
        return self.dashboard.to_dict()
    
    def get_skill_progress(self, test_type: str, skill: str) -> Optional[SkillMetric]:
        """Obtiene progreso de una habilidad."""
        key = f"{test_type}:{skill}"
        return self.dashboard.skill_metrics.get(key)
    
    def get_trends(self, test_type: str = None, window: TimeWindow = TimeWindow.BIWEEKLY) -> Dict:
        """Obtiene tendencias de métricas."""
        window_key = window.value
        snapshots = self.dashboard.snapshots_by_window.get(window_key, [])
        
        if test_type:
            snapshots = [s for s in snapshots if s.test_type == test_type]
        
        trends = {}
        for category in MetricCategory:
            cat_snapshots = [s for s in snapshots if s.metric_category == category]
            if len(cat_snapshots) < 2:
                continue
            
            # Ordenar por timestamp
            cat_snapshots.sort(key=lambda s: s.timestamp)
            first = cat_snapshots[0].value
            last = cat_snapshots[-1].value
            
            if first > 0:
                change_pct = (last - first) / first * 100
            else:
                change_pct = 0
            
            if change_pct > 5:
                trend = "improving"
            elif change_pct < -5:
                trend = "declining"
            else:
                trend = "stable"
            
            trends[category.value] = {
                "first": first,
                "last": last,
                "change_pct": round(change_pct, 1),
                "trend": trend,
                "data_points": len(cat_snapshots)
            }
        
        return trends
    
    def get_800_trajectory(self, test_type: str) -> Dict:
        """Proyecta trayectoria hacia objetivo >800."""
        if test_type not in self.dashboard.test_types:
            return {"error": "No data"}
        
        metrics = self.dashboard.test_types[test_type]
        current = metrics.estimated_score
        prob = metrics.target_800_probability
        
        if current <= 0:
            return {"error": "No exam data"}
        
        gap = 800 - current
        
        # Estimación simple: asumir mejora lineal de 10 pts/semana con estudio
        weeks_to_target = max(0, gap / 10) if gap > 0 else 0
        
        return {
            "current_score": current,
            "target": 800,
            "gap": gap,
            "probability_800": prob,
            "weeks_to_target_est": round(weeks_to_target, 1),
            "on_track": prob > 0.5,
            "recommended_action": self._get_recommendation(current, prob)
        }
    
    def _get_recommendation(self, score: float, prob: float) -> str:
        if score >= 800:
            return "Mantener nivel y consolidar"
        elif prob > 0.5:
            return "En buen camino, intensificar práctica en debilidades"
        elif score > 700:
            return "Cerca del objetivo, intensificar debilidades críticas"
        elif score > 600:
            return "Necesita plan intensivo de 8-12 semanas"
        else:
            return "Plan de refuerzo fundamental, 12+ semanas"


# Función de conveniencia
def create_metrics_engine(brain: CerebroArtificial) -> PAESMetricsEngine:
    return PAESMetricsEngine(brain)


# Import math at top
import math