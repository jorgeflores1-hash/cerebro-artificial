"""
Ejecución de experimentos controlados.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid


class ExperimentStatus(Enum):
    DESIGNED = "designed"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ABORTED = "aborted"


@dataclass
class Experiment:
    """Experimento con protocolo previo registrado."""
    experiment_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    hypothesis_id: str = ""
    name: str = ""
    design: Dict = field(default_factory=dict)  # Diseño experimental
    groups: Dict[str, List[str]] = field(default_factory=dict)  # group -> [subject_ids]
    interventions: Dict[str, Any] = field(default_factory=dict)  # group -> intervention
    measurements: List[str] = field(default_factory=list)  # Qué medir
    status: ExperimentStatus = ExperimentStatus.DESIGNED
    results: Dict = field(default_factory=dict)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    metadata: Dict = field(default_factory=dict)


class ExperimentRunner:
    """Ejecuta experimentos y registra resultados."""

    def __init__(self):
        self.experiments: Dict[str, Experiment] = {}
        self.measurement_fns: Dict[str, Callable] = {}

    def register_measurement(self, name: str, fn: Callable):
        self.measurement_fns[name] = fn

    def run(self, experiment: Experiment, execute_fn: Callable) -> Dict:
        """Ejecuta experimento completo."""
        experiment.status = ExperimentStatus.RUNNING
        experiment.started_at = time.time()
        self.experiments[experiment.experiment_id] = experiment

        results = {"groups": {}}

        try:
            for group_name, subjects in experiment.groups.items():
                intervention = experiment.interventions.get(group_name)
                group_results = []

                for subject_id in subjects:
                    # Ejecutar intervención
                    outcome = execute_fn(subject_id, intervention)
                    group_results.append(outcome)

                # Medir
                measurements = {}
                for measure_name in experiment.measurements:
                    if measure_name in self.measurement_fns:
                        measurements[measure_name] = self.measurement_fns[measure_name](group_results)

                results["groups"][group_name] = {
                    "n": len(subjects),
                    "measurements": measurements,
                    "raw": group_results,
                }

            experiment.results = results
            experiment.status = ExperimentStatus.COMPLETED
            experiment.completed_at = time.time()

        except Exception as e:
            experiment.status = ExperimentStatus.FAILED
            experiment.completed_at = time.time()
            results["error"] = str(e)

        return results

    def analyze(self, experiment_id: str, analysis_fn: Callable) -> Dict:
        """Análisis posterior de resultados."""
        exp = self.experiments.get(experiment_id)
        if not exp:
            return {"error": "Experimento no encontrado"}
        return analysis_fn(exp.results)

    def compare_groups(self, experiment_id: str, group_a: str, group_b: str,
                       metric: str, test_fn: Callable = None) -> Dict:
        """Compara dos grupos en una métrica."""
        exp = self.experiments.get(experiment_id)
        if not exp or exp.status != ExperimentStatus.COMPLETED:
            return {"error": "Experimento no completado"}

        a_data = exp.results["groups"].get(group_a, {}).get("measurements", {}).get(metric)
        b_data = exp.results["groups"].get(group_b, {}).get("measurements", {}).get(metric)

        if a_data is None or b_data is None:
            return {"error": f"Métrica {metric} no disponible para ambos grupos"}

        if test_fn:
            return test_fn(a_data, b_data)

        # Test t simple (aproximación)
        import math
        mean_a = sum(a_data) / len(a_data) if a_data else 0
        mean_b = sum(b_data) / len(b_data) if b_data else 0
        diff = mean_a - mean_b

        return {
            "group_a": group_a,
            "group_b": group_b,
            "metric": metric,
            "mean_a": mean_a,
            "mean_b": mean_b,
            "difference": diff,
            "significant": abs(diff) > 0.05,  # Umbral simple
        }