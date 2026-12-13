"""
Baseline Comparison - Comparación con línea base y prueba de mejora
Basado en §23.6 (Genética y evolución) y §25 (Etapa 3)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Callable
from enum import Enum
import time
import uuid
import math
import statistics
from collections import defaultdict

from paes.metrics import PAESMetrics, MetricType
from paes.examinator import estimate_paes_with_uncertainty
from genetic.selection import SelectionCriteria, ChampionChallenger, Competitor
from genetic.multiobjective import NSGAIISelector


class ComparisonType(Enum):
    STATISTICAL = "statistical"           # Test estadístico formal
    PRACTICAL = "practical"               # Significancia práctica (effect size)
    CLINICAL = "clinical"                 # Significancia clínica/educativa
    COMBINED = "combined"                 # Combinado


@dataclass
class ComparisonConfig:
    """Configuración de comparación con línea base."""
    # Tipos de comparación
    comparison_types: List = field(default_factory=lambda: [
        ComparisonType.STATISTICAL,
        ComparisonType.PRACTICAL,
    ])
    
    # Umbrales significancia
    significance_level: float = 0.05        # alpha
    minimum_effect_size: float = 0.2        # Cohen's d mínimo
    minimum_practical_improvement: float = 0.05  # 5% mejora práctica
    
    # Potencia estadística
    required_power: float = 0.8             # 1 - beta
    minimum_sample_size: int = 30
    
    # Corrección múltiples comparaciones
    multiple_comparison_correction: str = "bonferroni"  # bonferroni, holm, benjamini_hochberg
    
    # Ventanas temporales
    baseline_window_days: int = 30          # Ventana para línea base
    comparison_window_days: int = 14        # Ventana para comparación
    
    # Métricas a comparar
    metrics_to_compare: List[str] = field(default_factory=lambda: [
        "correctness", "autonomy", "transfer", "stability",
        "compute_cost", "storage_cost", "estimated_score"
    ])
    
    # Corrección múltiples pruebas
    max_comparisons: int = 10


@dataclass
class ComparisonResult:
    """Resultado de comparación con línea base."""
    comparison_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: float = field(default_factory=time.time)
    
    # Identificadores
    baseline_id: str = ""           # ID de la línea base
    candidate_id: str = ""          # ID del candidato
    metric_name: str = ""           # Métrica comparada
    
    # Valores
    baseline_value: float = 0.0
    candidate_value: float = 0.0
    absolute_difference: float = 0.0
    relative_difference_pct: float = 0.0
    
    # Estadísticas
    p_value: float = 1.0
    effect_size: float = 0.0        # Cohen's d
    confidence_interval: Tuple[float, float] = (0.0, 0.0)
    statistical_power: float = 0.0
    
    # Significancia
    statistically_significant: bool = False
    practically_significant: bool = False
    clinically_significant: bool = False
    
    # Efecto
    effect_direction: str = "neutral"  # "positive", "negative", "neutral"
    effect_magnitude: str = "negligible"  # negligible, small, medium, large
    
    # Confianza
    confidence_level: float = 0.95
    ci_lower: float = 0.0
    ci_upper: float = 0.0
    confidence_interval: Tuple[float, float] = (0.0, 0.0)
    
    # Conclusión
    overall_significant: bool = False
    conclusion: str = ""
    recommendation: str = ""
    
    # Metadatos
    comparison_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    test_used: str = ""
    sample_sizes: Dict[str, int] = field(default_factory=dict)
    metadata: Dict = field(default_factory=dict)


class BaselineComparator:
    """
    Comparador de línea base para evaluación de mejoras.
    Implementa pruebas estadísticas y análisis de significancia práctica.
    """
    
    def __init__(self, config: ComparisonConfig = None):
        self.config = config or ComparisonConfig()
        self.baselines: Dict[str, Dict] = {}  # baseline_id -> {metric: values}
        self.comparison_history: List[ComparisonResult] = []
        self.baseline_metadata: Dict[str, Dict] = {}
    
    def register_baseline(self, 
                         baseline_id: str,
                         metrics: Dict[str, List[float]],
                         metadata: Dict = None) -> str:
        """Registra una línea base para comparación futura."""
        baseline_id = baseline_id or str(uuid.uuid4())[:12]
        
        self.baselines[baseline_id] = {
            metric: list(values) for metric, values in metrics.items()
        }
        self.baseline_metadata[baseline_id] = {
            "created_at": time.time(),
            "sample_sizes": {k: len(v) for k, v in metrics.items()},
            "metadata": metadata or {},
        }
        return baseline_id
    
    def register_baseline_from_metrics(self, 
                                       baseline_id: str,
                                       test_type: str,
                                       brain: Any) -> str:
        """Registra línea base desde métricas del cerebro."""
        if hasattr(brain, 'paes_metrics'):
            metrics = {}
            for metric_type in [MetricType.CORRECTNESS, MetricType.AUTONOMY, 
                               MetricType.TRANSFER, MetricType.STABILITY,
                               MetricType.COMPUTE_EFFICIENCY, MetricType.LEARNING_PER_HOUR]:
                history = brain.pae_metrics.get_history(metric_type, limit=100)
                if history:
                    metrics[metric_type.value] = [h.value for h in history]
            
            if metrics:
                return self.register_baseline(baseline_id, metrics, {
                    "test_type": test_type,
                    "source": "paes_metrics",
                })
        return baseline_id
    
    def get_baseline(self, baseline_id: str) -> Optional[Dict]:
        return self.baselines.get(baseline_id)
    
    def list_baselines(self) -> List[Dict]:
        return [
            {
                "baseline_id": bid,
                "metrics": list(data.keys()),
                "sample_sizes": self.baseline_metadata[bid]["sample_sizes"],
                "created_at": self.baseline_metadata[bid]["created_at"],
            }
            for bid, data in self.baselines.items()
        ]
    
    def compare_with_baseline(self,
                             baseline_id: str,
                             candidate_metrics: Dict[str, List[float]],
                             candidate_id: str = "") -> List[ComparisonResult]:
        """Compara métricas de candidato contra línea base."""
        if baseline_id not in self.baselines:
            raise ValueError(f"Línea base {baseline_id} no registrada")
        
        baseline_data = self.baselines[baseline_id]
        results = []
        
        for metric_name in self.config.metrics_to_compare:
            if metric_name not in baseline_data or metric_name not in candidate_metrics:
                continue
            
            baseline_values = baseline_data[metric_name]
            candidate_values = candidate_metrics[metric_name]
            
            if len(baseline_values) < self.config.minimum_sample_size or len(candidate_values) < self.config.minimum_sample_size:
                continue
            
            result = self._compare_metric(
                baseline_id=baseline_id,
                candidate_id=candidate_id,
                metric_name=metric_name,
                baseline_values=baseline_values,
                candidate_values=candidate_values,
            )
            results.extend(result)
        
        return results
    
    def _compare_metric(self,
                       baseline_id: str,
                       candidate_id: str,
                       metric_name: str,
                       baseline_values: List[float],
                       candidate_values: List[float]) -> ComparisonResult:
        """Compara una métrica específica contra línea base."""
        
        baseline_mean = statistics.mean(baseline_values)
        candidate_mean = statistics.mean(candidate_values)
        
        absolute_diff = candidate_mean - baseline_mean
        relative_diff = (absolute_diff / baseline_mean) if baseline_mean != 0 else 0
        
        # Test estadístico apropiado
        test_result = self._statistical_test(baseline_values, candidate_values)
        
        # Effect size (Cohen's d)
        pooled_sd = self._pooled_std(baseline_values, candidate_values)
        cohens_d = (statistics.mean(candidate_values) - statistics.mean(baseline_values)) / pooled_sd if pooled_sd > 0 else 0
        
        # Intervalo de confianza para la diferencia
        ci = self._confidence_interval_difference(baseline_values, candidate_values)
        
        # Significancia estadística
        stat_sig = test_result.get("p_value", 1.0) < self.config.significance_level
        
        # Significancia práctica (effect size) - solo mejoras positivas
        pract_sig = cohens_d >= self.config.minimum_effect_size
        
        # Significancia clínica/educativa (mejora práctica) - solo mejoras positivas
        relative_improvement = (statistics.mean(candidate_values) - statistics.mean(baseline_values)) / abs(statistics.mean(baseline_values)) if statistics.mean(baseline_values) != 0 else 0
        clinical_sig = relative_improvement >= self.config.minimum_practical_improvement
        
        # Calcular diferencia absoluta
        absolute_difference = statistics.mean(candidate_values) - statistics.mean(baseline_values)
        relative_difference = relative_diff
        
        # Direction y magnitude
        if cohens_d > 0.8:
            magnitude = "large"
        elif cohens_d > 0.5:
            magnitude = "medium"
        elif cohens_d > 0.2:
            magnitude = "small"
        else:
            magnitude = "negligible"
        
        direction = "positive" if absolute_difference > 0 else "negative" if absolute_difference < 0 else "neutral"
        
        # Significancia combinada
        overall_sig = stat_sig and (pract_sig or clinical_sig)
        
        result = ComparisonResult(
            baseline_id=baseline_id,
            candidate_id=candidate_id,
            metric_name=metric_name,
            baseline_value=statistics.mean(baseline_values),
            candidate_value=statistics.mean(candidate_values),
            absolute_difference=absolute_difference,
            relative_difference_pct=relative_diff * 100,
            p_value=test_result.get("p_value", 1.0),
            effect_size=cohens_d,
            ci_lower=test_result.get("ci", (0, 0))[0],
            ci_upper=test_result.get("ci", (0, 0))[1],
            confidence_interval=test_result.get("ci", (0, 0)),
            statistical_power=test_result.get("power", 0.0),
            statistically_significant=stat_sig,
            practically_significant=pract_sig,
            clinically_significant=clinical_sig,
            overall_significant=overall_sig,
            conclusion=self._generate_conclusion(stat_sig, pract_sig, clinical_sig, cohens_d),
            recommendation=self._generate_recommendation(overall_sig, relative_difference, cohens_d),
            test_used=test_result.get("test", ""),
            sample_sizes={"baseline": len(baseline_values), "candidate": len(candidate_values)},
        )
        
        self.comparison_history.append(result)
        return [result]
    
    def _pooled_std(self, sample1: List[float], sample2: List[float]) -> float:
        """Calcula desviación estándar combinada (pooled)."""
        n1, n2 = len(sample1), len(sample2)
        if n1 < 2 or n2 < 2:
            return 1.0
        var1 = statistics.variance(sample1)
        var2 = statistics.variance(sample2)
        pooled_var = ((n1 - 1) * var1 + (n2 - 1) * var2) / (n1 + n2 - 2)
        return math.sqrt(max(0, pooled_var))
    
    def _confidence_interval_difference(self, sample1: List[float], sample2: List[float]) -> Tuple[float, float]:
        """IC 95% para diferencia de medias."""
        n1, n2 = len(sample1), len(sample2)
        mean1, mean2 = statistics.mean(sample1), statistics.mean(sample2)
        var1 = statistics.variance(sample1) if n1 > 1 else 0
        var2 = statistics.variance(sample2) if n2 > 1 else 0
        
        se = math.sqrt(var1/n1 + var2/n2)
        margin = 1.96 * se
        diff = mean2 - mean1
        return (diff - margin, diff + margin)
    
    def _statistical_test(self, baseline: List[float], candidate: List[float]) -> Dict:
        """Selecciona y ejecuta test estadístico apropiado."""
        # Verificar normalidad (simplificado)
        # En producción: Shapiro-Wilk test
        
        # Usar Welch's t-test (no asume varianzas iguales)
        return self._t_test_independent(baseline, candidate)
    
    def _t_test_independent(self, sample1: List[float], sample2: List[float]) -> Dict:
        """Welch's t-test independiente."""
        n1, n2 = len(sample1), len(sample2)
        mean1, mean2 = statistics.mean(sample1), statistics.mean(sample2)
        var1 = statistics.variance(sample1) if n1 > 1 else 0
        var2 = statistics.variance(sample2) if n2 > 1 else 0
        
        se = math.sqrt(var1/n1 + var2/n2) if (var1/n1 + var2/n2) > 0 else 0
        t_stat = (mean1 - mean2) / se if se > 0 else 0
        
        # Welch-Satterthwaite df
        if var1/n1 + var2/n2 > 0:
            df = (var1/n1 + var2/n2)**2 / ((var1/n1)**2/(n1-1) + (var2/n2)**2/(n2-1))
        else:
            df = n1 + n2 - 2
        
        # p-value bilateral
        p_value = 2 * (1 - self._t_cdf(abs(t_stat), df)) if df > 0 else 1.0
        
        # Effect size Cohen's d
        pooled_sd = self._pooled_std([], [])
        # Recalculate with actual pooled
        pooled_var = ((len(sample1)-1)*statistics.variance(sample1) + (len(sample2)-1)*statistics.variance(sample2)) / (len(sample1) + len(sample2) - 2) if (len(sample1) + len(sample2) - 2) > 0 else 0
        pooled_sd = math.sqrt(max(0, pooled_var))
        cohens_d = (statistics.mean(sample1) - statistics.mean(sample2)) / pooled_sd if pooled_sd > 0 else 0
        
        # CI para diferencia
        margin = 1.96 * math.sqrt(statistics.variance(sample1)/len(sample1) + statistics.variance(sample2)/len(sample2)) if len(sample1) > 1 and len(sample2) > 1 else 0
        diff = statistics.mean(sample1) - statistics.mean(sample2)
        ci = (diff - margin, diff + margin)
        
        return {
            "test": "t_test_independent_welch",
            "t_statistic": t_stat,
            "df": df,
            "p_value": p_value,
            "effect_size": cohens_d,
            "mean_diff": statistics.mean(sample1) - statistics.mean(sample2),
            "ci": ci,
        }
    
    def _t_cdf(self, t: float, df: float) -> float:
        """Aproximación CDF t-Student."""
        if df <= 0:
            return 0.5
        if df > 30:
            return self._normal_cdf(t)
        # Aproximación
        x = t / math.sqrt(df)
        return 0.5 + 0.5 * math.erf(x / math.sqrt(2))
    
    def _normal_cdf(self, x: float) -> float:
        return 0.5 * (1 + math.erf(x / math.sqrt(2)))
    
    def _effect_magnitude(self, cohens_d: float) -> str:
        abs_d = abs(cohens_d)
        if abs_d >= 0.8:
            return "large"
        elif abs_d >= 0.5:
            return "medium"
        elif abs_d >= 0.2:
            return "small"
        return "negligible"
    
    def _generate_conclusion(self, stat_sig: bool, pract_sig: bool, clinical_sig: bool, cohens_d: float) -> str:
        if stat_sig and (pract_sig or clinical_sig):
            direction = "mejora" if cohens_d > 0 else "empeora"
            return f"Diferencia estadísticamente significativa y {direction} práctica"
        elif stat_sig:
            return "Diferencia estadísticamente significativa pero no prácticamente relevante"
        else:
            return "Sin evidencia de diferencia significativa"
    
    def _generate_recommendation(self, overall_sig: bool, relative_diff: float, cohens_d: float) -> str:
        if overall_sig and cohens_d > 0:
            return "Adoptar candidato: mejora significativa y práctica"
        elif overall_sig and cohens_d < 0:
            return "Rechazar candidato: empeora significativamente"
        else:
            return "Mantener línea base: sin evidencia de mejora práctica"
    
    def get_comparison_history(self, limit: int = 50) -> List[ComparisonResult]:
        return self.comparison_history[-limit:]
    
    def get_baseline_summary(self, baseline_id: str) -> Optional[Dict]:
        if baseline_id not in self.baselines:
            return None
        data = self.baselines[baseline_id]
        meta = self.baseline_metadata.get(baseline_id, {})
        return {
            "baseline_id": baseline_id,
            "metrics": {k: {"mean": statistics.mean(v), "stdev": statistics.stdev(v) if len(v) > 1 else 0, "n": len(v)} for k, v in data.items()},
            "metadata": meta,
        }
    
    def clear_baseline(self, baseline_id: str) -> bool:
        if baseline_id in self.baselines:
            del self.baselines[baseline_id]
            if baseline_id in self.baseline_metadata:
                del self.baseline_metadata[baseline_id]
            return True
        return False


def create_comparison_config(preset: str = "standard") -> ComparisonConfig:
    presets = {
        "strict": ComparisonConfig(
            significance_level=0.01,
            minimum_effect_size=0.3,
            minimum_practical_improvement=0.1,
            multiple_comparison_correction="bonferroni",
            baseline_window_days=60,
            comparison_window_days=30,
        ),
        "standard": ComparisonConfig(
            significance_level=0.05,
            minimum_effect_size=0.2,
            minimum_practical_improvement=0.05,
            multiple_comparison_correction="holm",
            baseline_window_days=30,
            comparison_window_days=14,
        ),
        "lenient": ComparisonConfig(
            significance_level=0.1,
            minimum_effect_size=0.15,
            minimum_practical_improvement=0.03,
            multiple_comparison_correction="none",
            baseline_window_days=14,
            comparison_window_days=7,
        ),
    }
    return presets.get(preset, ComparisonConfig())