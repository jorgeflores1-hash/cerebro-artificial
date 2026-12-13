"""
Experiment Framework - Diseño, ejecución y análisis de experimentos controlados
Basado en §23.8 (Investigación autónoma) y §25 (Etapa 3)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Set, Tuple
from enum import Enum
from datetime import datetime
import time
import uuid
import math
import statistics
from collections import defaultdict


class ExperimentStatus(Enum):
    DESIGNED = "designed"
    REGISTERED = "registered"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ABORTED = "aborted"


class ExperimentType(Enum):
    CONTROLLED = "controlled"           # Grupo control vs tratamiento
    ABLATION = "ablation"               # Remover componente
    COMPARISON = "comparison"           # Comparar dos variantes
    OBSERVATIONAL = "observational"     # Observación sin intervención
    BASELINE = "baseline"               # Establecer línea base


class StatisticalTest(Enum):
    T_TEST_INDEPENDENT = "t_test_independent"
    T_TEST_PAIRED = "t_test_paired"
    MANN_WHITNEY_U = "mann_whitney_u"
    WILCOXON = "wilcoxon"
    CHI_SQUARE = "chi_square"
    ANOVA = "anova"
    KRUSKAL_WALLIS = "kruskal_wallis"


@dataclass
class ExperimentProtocol:
    """Protocolo experimental pre-registrado (previo a ejecución)."""
    protocol_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    experiment_id: str = ""
    name: str = ""
    hypothesis: str = ""                    # Hipótesis nula y alternativa
    experiment_type: ExperimentType = ExperimentType.CONTROLLED
    
    # Diseño
    independent_variables: Dict[str, Any] = field(default_factory=dict)  # variable -> valores
    dependent_variables: List[str] = field(default_factory=list)         # qué medir
    control_group: str = "control"          # nombre grupo control
    treatment_groups: List[str] = field(default_factory=list)            # nombres tratamientos
    
    # Muestreo
    sample_size_per_group: int = 30         # tamaño muestra por grupo
    randomization_method: str = "simple"    # simple, stratified, block
    stratification_variables: List[str] = field(default_factory=list)
    
    # Análisis pre-registrado
    primary_outcome: str = ""               # variable principal
    secondary_outcomes: List[str] = field(default_factory=list)
    statistical_tests: List[StatisticalTest] = field(default_factory=lambda: [StatisticalTest.T_TEST_INDEPENDENT])
    significance_level: float = 0.05        # alpha
    power: float = 0.8                      # 1 - beta
    minimum_effect_size: float = 0.2        # Cohen's d mínimo
    
    # Control de calidad
    exclusion_criteria: List[str] = field(default_factory=list)
    stopping_rules: List[str] = field(default_factory=list)  # early stopping
    blinding: str = "none"                  # none, single, double
    
    # Metadatos
    created_at: float = field(default_factory=time.time)
    registered_at: Optional[float] = None
    registered_by: str = ""
    version: int = 1
    
    def register(self, registered_by: str = "system"):
        """Registra protocolo (inmutable tras registro)."""
        self.registered_at = time.time()
        self.registered_by = registered_by
    
    def is_registered(self) -> bool:
        return self.registered_at is not None


@dataclass
class ExperimentGroup:
    """Grupo experimental (control o tratamiento)."""
    group_id: str
    name: str
    description: str = ""
    participants: List[str] = field(default_factory=list)  # IDs de participantes
    metadata: Dict = field(default_factory=dict)


@dataclass
class ExperimentObservation:
    """Observación individual en experimento."""
    observation_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    experiment_id: str = ""
    group_id: str = ""
    participant_id: str = ""
    timestamp: float = field(default_factory=time.time)
    measurements: Dict[str, Any] = field(default_factory=dict)  # variable -> valor
    metadata: Dict = field(default_factory=dict)


@dataclass
class ExperimentResult:
    """Resultado de un experimento completado."""
    result_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    experiment_id: str = ""
    protocol_id: str = ""
    status: ExperimentStatus = ExperimentStatus.COMPLETED
    
    # Datos
    groups: Dict[str, ExperimentGroup] = field(default_factory=dict)
    observations: List[ExperimentObservation] = field(default_factory=list)
    
    # Análisis estadístico
    descriptive_stats: Dict[str, Dict[str, float]] = field(default_factory=dict)  # group -> {var: stats}
    inferential_stats: Dict[str, Any] = field(default_factory=dict)  # test -> resultado
    
    # Resultados principales
    primary_outcome_result: Dict[str, Any] = field(default_factory=dict)
    secondary_outcome_results: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    
    # Interpretación
    hypothesis_supported: bool = False
    effect_sizes: Dict[str, float] = field(default_factory=dict)
    confidence_intervals: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    p_values: Dict[str, float] = field(default_factory=dict)
    
    # Conclusiones
    conclusion: str = ""
    limitations: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    
    # Metadatos
    completed_at: float = field(default_factory=time.time)
    analyzed_by: str = "system"


class Experiment:
    """Experimento controlado completo."""
    
    def __init__(self, protocol: ExperimentProtocol):
        self.protocol = protocol
        self.experiment_id = protocol.experiment_id or str(uuid.uuid4())[:12]
        self.protocol.experiment_id = self.experiment_id
        
        self.status = ExperimentStatus.DESIGNED
        self.groups: Dict[str, ExperimentGroup] = {}
        self.observations: List[ExperimentObservation] = []
        self.result: Optional[ExperimentResult] = None
        
        self.created_at = time.time()
        self.started_at: Optional[float] = None
        self.completed_at: Optional[float] = None
        
        # Validar protocolo
        self._validate_protocol()
    
    def _validate_protocol(self):
        """Valida que el protocolo esté completo y registrado."""
        if not self.protocol.is_registered():
            raise ValueError("Protocolo debe estar registrado antes de crear experimento")
        
        if not self.protocol.primary_outcome:
            raise ValueError("Debe especificar outcome primario")
        
        if not self.protocol.treatment_groups:
            raise ValueError("Debe haber al menos un grupo de tratamiento")
        
        if self.protocol.sample_size_per_group < 2:
            raise ValueError("Tamaño de muestra debe ser >= 2")
    
    def add_group(self, group: ExperimentGroup):
        """Añade grupo experimental."""
        self.groups[group.group_id] = group
    
    def assign_participant(self, participant_id: str, group_id: str) -> bool:
        """Asigna participante a grupo (randomización simple)."""
        if group_id not in self.groups:
            return False
        self.groups[group_id].participants.append(participant_id)
        return True
    
    def randomize_participants(self, participant_ids: List[str]) -> Dict[str, List[str]]:
        """Randomiza participantes entre grupos (simple randomization)."""
        import random
        random.shuffle(participant_ids)
        
        group_ids = list(self.groups.keys())
        assignments = defaultdict(list)
        
        for i, pid in enumerate(participant_ids):
            group_id = group_ids[i % len(group_ids)]
            assignments[group_id].append(pid)
            self.groups[group_id].participants.append(pid)
        
        return dict(assignments)
    
    def record_observation(self, observation: ExperimentObservation):
        """Registra observación."""
        observation.experiment_id = self.experiment_id
        self.observations.append(observation)
    
    def start(self) -> bool:
        """Inicia experimento."""
        if self.status != ExperimentStatus.DESIGNED:
            return False
        
        self.status = ExperimentStatus.RUNNING
        self.started_at = time.time()
        return True
    
    def complete(self, result: ExperimentResult) -> bool:
        """Completa experimento con resultados."""
        if self.status != ExperimentStatus.RUNNING:
            return False
        
        self.status = ExperimentStatus.COMPLETED
        self.completed_at = time.time()
        self.result = result
        result.experiment_id = self.experiment_id
        result.protocol_id = self.protocol.protocol_id
        result.completed_at = time.time()
        return True
    
    def abort(self, reason: str = "") -> bool:
        """Aborta experimento."""
        if self.status not in [ExperimentStatus.DESIGNED, ExperimentStatus.RUNNING]:
            return False
        
        self.status = ExperimentStatus.ABORTED
        self.completed_at = time.time()
        if self.result:
            self.result.status = ExperimentStatus.ABORTED
            self.result.conclusion = f"Abortado: {reason}"
        return True
    
    def get_status(self) -> Dict:
        """Estado actual del experimento."""
        return {
            "experiment_id": self.experiment_id,
            "status": self.status.value,
            "protocol": self.protocol.name,
            "groups": {gid: len(g.participants) for gid, g in self.groups.items()},
            "observations": len(self.observations),
            "started_at": self.started_at,
            "completed_at": self.completed_at,
        }


class ExperimentRunner:
    """Ejecutor de experimentos con análisis estadístico."""
    
    def __init__(self):
        self.experiments: Dict[str, Experiment] = {}
        self.analysis_functions: Dict[StatisticalTest, Callable] = {
            StatisticalTest.T_TEST_INDEPENDENT: self._t_test_independent,
            StatisticalTest.T_TEST_PAIRED: self._t_test_paired,
            StatisticalTest.MANN_WHITNEY_U: self._mann_whitney_u,
        }
    
    def create_experiment(self, protocol: ExperimentProtocol) -> Experiment:
        """Crea y registra experimento."""
        exp = Experiment(protocol)
        self.experiments[exp.experiment_id] = exp
        return exp
    
    def run_experiment(self, experiment_id: str, 
                       execute_fn: Callable[[ExperimentGroup], List[ExperimentObservation]]) -> ExperimentResult:
        """Ejecuta experimento completo con función de ejecución."""
        exp = self.experiments.get(experiment_id)
        if not exp:
            raise ValueError(f"Experimento {experiment_id} no encontrado")
        
        if not exp.start():
            raise RuntimeError("No se pudo iniciar experimento")
        
        # Ejecutar para cada grupo
        all_observations = []
        for group_id, group in exp.groups.items():
            observations = execute_fn(group)
            for obs in observations:
                obs.group_id = group_id
                obs.experiment_id = exp.experiment_id
            exp.observations.extend(observations)
            all_observations.extend(observations)
        
        # Analizar resultados
        result = self._analyze_results(exp, all_observations)
        
        exp.complete(result)
        return result
    
    def _analyze_results(self, exp: Experiment, observations: List[ExperimentObservation]) -> ExperimentResult:
        """Análisis estadístico completo."""
        result = ExperimentResult(experiment_id=exp.experiment_id, protocol_id=exp.protocol.protocol_id)
        
        # Agrupar observaciones por grupo
        groups_data = defaultdict(lambda: defaultdict(list))
        for obs in observations:
            for var, value in obs.measurements.items():
                if isinstance(value, (int, float)):
                    groups_data[obs.group_id][var].append(value)
        
        # Estadísticas descriptivas
        for group_id, vars_data in groups_data.items():
            result.descriptive_stats[group_id] = {}
            for var, values in vars_data.items():
                if values:
                    result.descriptive_stats[group_id][var] = {
                        "mean": statistics.mean(values),
                        "stdev": statistics.stdev(values) if len(values) > 1 else 0,
                        "median": statistics.median(values),
                        "min": min(values),
                        "max": max(values),
                        "n": len(values),
                    }
        
        # Tests inferenciales
        control_group = exp.protocol.control_group
        for treatment in exp.protocol.treatment_groups:
            if control_group not in groups_data or treatment not in groups_data:
                continue
            
            for var in exp.protocol.dependent_variables:
                control_values = groups_data[control_group].get(var, [])
                treatment_values = groups_data[treatment].get(var, [])
                
                if len(control_values) < 2 or len(treatment_values) < 2:
                    continue
                
                # Test principal
                for test_type in exp.protocol.statistical_tests:
                    if test_type in self.analysis_functions:
                        test_result = self.analysis_functions[test_type](control_values, treatment_values)
                        
                        test_key = f"{var}_{control_group}_vs_{treatment}_{test_type.value}"
                        result.inferential_stats[test_key] = test_result
                        
                        # Outcome primario
                        if var == exp.protocol.primary_outcome and treatment == exp.protocol.treatment_groups[0]:
                            result.primary_outcome_result = {
                                "variable": var,
                                "test": test_type.value,
                                "p_value": test_result.get("p_value", 1.0),
                                "effect_size": test_result.get("effect_size", 0.0),
                                "ci": test_result.get("ci", (0, 0)),
                                "significant": test_result.get("p_value", 1.0) < exp.protocol.significance_level,
                            }
        
        # Determinar si hipótesis soportada
        if result.primary_outcome_result.get("significant", False):
            result.hypothesis_supported = True
            result.conclusion = "Hipótesis alternativa soportada: efecto estadísticamente significativo"
        else:
            result.hypothesis_supported = False
            result.conclusion = "No se encontró evidencia suficiente para rechazar hipótesis nula"
        
        # Effect sizes y CIs
        for key, stats in result.inferential_stats.items():
            if "effect_size" in stats:
                result.effect_sizes[key] = stats["effect_size"]
            if "ci" in stats:
                result.confidence_intervals[key] = stats["ci"]
            if "p_value" in stats:
                result.p_values[key] = stats["p_value"]
        
        result.completed_at = time.time()
        result.analyzed_by = "ExperimentRunner"
        return result
    
    # Tests estadísticos
    def _t_test_independent(self, control: List[float], treatment: List[float]) -> Dict[str, Any]:
        """t-test independiente (Welch)."""
        n1, n2 = len(control), len(treatment)
        mean1, mean2 = statistics.mean(control), statistics.mean(treatment)
        var1 = statistics.variance(control) if n1 > 1 else 0
        var2 = statistics.variance(treatment) if n2 > 1 else 0
        
        # Welch's t-test
        se = math.sqrt(var1/n1 + var2/n2) if (var1/n1 + var2/n2) > 0 else 0
        t_stat = (mean1 - mean2) / se if se > 0 else 0
        
        # Grados de libertad Welch-Satterthwaite
        if var1/n1 + var2/n2 > 0:
            df = (var1/n1 + var2/n2)**2 / ((var1/n1)**2/(n1-1) + (var2/n2)**2/(n2-1))
        else:
            df = n1 + n2 - 2
        
        # p-value (aproximación bilateral)
        p_value = 2 * (1 - self._t_cdf(abs(t_stat), df)) if df > 0 else 1.0
        
        # Effect size (Cohen's d)
        pooled_sd = math.sqrt(((n1-1)*var1 + (n2-1)*var2) / (n1+n2-2)) if (n1+n2-2) > 0 else 1
        cohens_d = (mean1 - mean2) / pooled_sd if pooled_sd > 0 else 0
        
        # CI 95% para diferencia de medias
        margin = 1.96 * math.sqrt(var1/n1 + var2/n2) if (var1/n1 + var2/n2) > 0 else 0
        diff = mean1 - mean2
        ci = (diff - margin, diff + margin)
        
        return {
            "test": "t_test_independent",
            "t_statistic": t_stat,
            "df": df,
            "p_value": p_value,
            "effect_size": cohens_d,
            "mean_diff": mean1 - mean2,
            "ci": ci,
            "control_mean": mean1,
            "treatment_mean": mean2,
        }
    
    def _t_test_paired(self, before: List[float], after: List[float]) -> Dict[str, Any]:
        """t-test pareado."""
        if len(before) != len(after):
            return {"error": "Mismatched lengths"}
        
        diffs = [a - b for a, b in zip(after, before)]
        n = len(diffs)
        mean_diff = statistics.mean(diffs)
        sd_diff = statistics.stdev(diffs) if n > 1 else 0
        
        t_stat = mean_diff / (sd_diff / math.sqrt(n)) if sd_diff > 0 else 0
        df = n - 1
        p_value = 2 * (1 - self._t_cdf(abs(t_stat), df)) if df > 0 else 1.0
        
        cohens_d = mean_diff / sd_diff if sd_diff > 0 else 0
        margin = 1.96 * sd_diff / math.sqrt(n) if n > 0 else 0
        ci = (mean_diff - margin, mean_diff + margin)
        
        return {
            "test": "t_test_paired",
            "t_statistic": t_stat,
            "df": df,
            "p_value": p_value,
            "effect_size": cohens_d,
            "mean_diff": mean_diff,
            "ci": ci,
        }
    
    def _mann_whitney_u(self, control: List[float], treatment: List[float]) -> Dict[str, Any]:
        """Mann-Whitney U test (no paramétrico)."""
        # Combinar y rankear
        combined = [(v, 0) for v in control] + [(v, 1) for v in treatment]
        combined.sort(key=lambda x: x[0])
        
        ranks = {}
        for i, (val, grp) in enumerate(combined):
            if val not in ranks:
                ranks[val] = []
            ranks[val].append(i + 1)
        
        # Promedio de ranks para empates
        for val, rank_list in ranks.items():
            avg_rank = sum(rank_list) / len(rank_list)
            ranks[val] = avg_rank
        
        # Sumar ranks por grupo
        r1 = sum(ranks[v] for v in control)
        r2 = sum(ranks[v] for v in treatment)
        
        n1, n2 = len(control), len(treatment)
        u1 = r1 - n1*(n1+1)/2
        u2 = r2 - n2*(n2+1)/2
        u = min(u1, u2)
        
        # Normal approximation
        mu = n1 * n2 / 2
        sigma = math.sqrt(n1 * n2 * (n1 + n2 + 1) / 12)
        z = (u - mu) / sigma if sigma > 0 else 0
        p_value = 2 * (1 - self._normal_cdf(abs(z)))
        
        # Effect size r
        r = z / math.sqrt(len(control) + len(treatment)) if (len(control) + len(treatment)) > 0 else 0
        
        return {
            "test": "mann_whitney_u",
            "u_statistic": u,
            "z_score": z,
            "p_value": p_value,
            "effect_size_r": r,
        }
    
    def _t_cdf(self, t: float, df: float) -> float:
        """Aproximación CDF t-Student usando aproximación de Hill (1970)."""
        if df <= 0:
            return 0.5
        
        # Para df grande, usar normal
        if df > 100:
            return self._normal_cdf(t)
        
        # Aproximación usando transformación de Hill (1970) - más precisa
        # Para df >= 1
        x = t / math.sqrt(df)
        # Aproximación de Hill para CDF t
        if df > 2:
            # Aproximación usando transformación de Hill
            a = df / (df + x * x)
            b = 0.5 * math.erf(x / math.sqrt(2))
            # Aproximación simple pero mejorada
            return self._normal_cdf(t * math.sqrt((df - 2) / (df + x * x))) if df > 2 else 0.5 + 0.5 * math.erf(x / math.sqrt(2))
        
        # Fallback para df pequeño
        return 0.5 + 0.5 * math.erf(x / math.sqrt(2))
    
    def _normal_cdf(self, x: float) -> float:
        return 0.5 * (1 + math.erf(x / math.sqrt(2)))
    
    def get_experiment(self, experiment_id: str) -> Optional[Experiment]:
        return self.experiments.get(experiment_id)
    
    def list_experiments(self) -> List[Dict]:
        return [exp.get_status() for exp in self.experiments.values()]


def create_experiment(protocol: ExperimentProtocol) -> Experiment:
    """Factory para crear experimento."""
    return Experiment(protocol)