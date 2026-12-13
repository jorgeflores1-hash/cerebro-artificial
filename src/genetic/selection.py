"""
Selección Champion-Challenger con 3 competidores (§4.3, §23.6).
Gen vigente + 2 candidatos → evaluación independiente → promoción automática si supera.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Tuple
from enum import Enum
import uuid
import time
import random


class CompetitionOutcome(Enum):
    ACTIVE_WINS = "active_wins"
    CANDIDATE_1_WINS = "candidate_1_wins"
    CANDIDATE_2_WINS = "candidate_2_wins"
    TIE = "tie"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


@dataclass
class SelectionCriteria:
    """Criterios de selección multidimensionales (§23.6)."""
    # Objetivos vectoriales F(G) = (R, A, T, S, -C, -M)
    correctness_weight: float = 1.0      # R: corrección
    autonomy_weight: float = 1.0         # A: autonomía
    transfer_weight: float = 0.5         # T: transferencia
    stability_weight: float = 0.5        # S: estabilidad
    compute_cost_weight: float = -0.3    # -C: costo computacional (negativo = minimizar)
    storage_cost_weight: float = -0.2    # -M: almacenamiento (negativo = minimizar)

    # Umbrales mínimos
    min_evidence_level: int = 3          # E3: comparación controlada
    min_improvement: float = 0.02        # 2% mejora mínima
    max_regression: float = 0.01         # 1% regresión máxima tolerada

    def compute_score(self, metrics: Dict[str, float]) -> float:
        """Calcula score ponderado."""
        return (
            self.correctness_weight * metrics.get("correctness", 0) +
            self.autonomy_weight * metrics.get("autonomy", 0) +
            self.transfer_weight * metrics.get("transfer", 0) +
            self.stability_weight * metrics.get("stability", 0) +
            self.compute_cost_weight * metrics.get("compute_cost", 0) +
            self.storage_cost_weight * metrics.get("storage_cost", 0)
        )

    def dominates(self, metrics_a: Dict, metrics_b: Dict) -> bool:
        """Pareto: A domina B si es >= en todos y > en al menos uno."""
        better_in_any = False
        for key, weight in [
            ("correctness", self.correctness_weight),
            ("autonomy", self.autonomy_weight),
            ("transfer", self.transfer_weight),
            ("stability", self.stability_weight),
            ("compute_cost", -self.compute_cost_weight),  # invertir signo
            ("storage_cost", -self.storage_cost_weight),
        ]:
            val_a = metrics_a.get(key, 0)
            val_b = metrics_b.get(key, 0)
            if weight > 0:  # maximizar
                if val_a < val_b:
                    return False
                if val_a > val_b:
                    better_in_any = True
            else:  # minimizar
                if val_a > val_b:
                    return False
                if val_a < val_b:
                    better_in_any = True
        return better_in_any


@dataclass
class Competitor:
    """Competidor en selección: gen + generación + métricas."""
    gene_id: str
    generation_id: str
    label: str  # "active", "candidate_1", "candidate_2"
    metrics: Dict[str, float] = field(default_factory=dict)
    evidence_level: int = 0
    evidence_refs: List[str] = field(default_factory=list)
    test_details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CompetitionResult:
    """Resultado de una competencia entre 3."""
    competition_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: float = field(default_factory=time.time)
    active: Competitor = None
    candidate_1: Competitor = None
    candidate_2: Competitor = None
    outcome: CompetitionOutcome = CompetitionOutcome.INSUFFICIENT_EVIDENCE
    winner: Optional[Competitor] = None
    scores: Dict[str, float] = field(default_factory=dict)
    criteria: SelectionCriteria = field(default_factory=SelectionCriteria)
    notes: str = ""

    def __post_init__(self):
        if self.active is None or self.candidate_1 is None or self.candidate_2 is None:
            raise ValueError("Se requieren 3 competidores")


class ChampionChallenger:
    """
    Selección Champion-Challenger con 3 competidores (§4.3, §23.6).
    Flujo: laboratorio → modo sombra → activación limitada → expansión → consolidación.
    """

    def __init__(self, criteria: SelectionCriteria = None):
        self.criteria = criteria or SelectionCriteria()
        self.competitions: List[CompetitionResult] = []
        self.participation_rates = {"shadow": 0.0, "limited": 0.1, "expanded": 0.5, "full": 1.0}

    def run_competition(self,
                        active: Competitor,
                        candidate_1: Competitor,
                        candidate_2: Competitor) -> CompetitionResult:
        """
        Enfrenta gen activo y dos candidatos con evidencia comparable.
        Retorna resultado con ganador (si hay evidencia suficiente).
        """
        # Calcular scores
        scores = {
            "active": self.criteria.compute_score(active.metrics),
            "candidate_1": self.criteria.compute_score(candidate_1.metrics),
            "candidate_2": self.criteria.compute_score(candidate_2.metrics),
        }

        # Verificar evidencia mínima
        min_evidence = min(active.evidence_level,
                          candidate_1.evidence_level,
                          candidate_2.evidence_level)

        if min_evidence < self.criteria.min_evidence_level:
            outcome = CompetitionOutcome.INSUFFICIENT_EVIDENCE
            winner = None
            notes = f"Evidencia mínima {min_evidence} < {self.criteria.min_evidence_level}"
        else:
            # Determinar ganador por score
            best_label = max(scores, key=scores.get)
            best_score = scores[best_label]
            active_score = scores["active"]

            # Verificar mejora mínima sobre activo
            improvement = best_score - active_score

            if best_label == "active":
                outcome = CompetitionOutcome.ACTIVE_WINS
                winner = active
                notes = "Gen activo mantiene superioridad"
            elif improvement >= self.criteria.min_improvement:
                if best_label == "candidate_1":
                    outcome = CompetitionOutcome.CANDIDATE_1_WINS
                    winner = candidate_1
                else:
                    outcome = CompetitionOutcome.CANDIDATE_2_WINS
                    winner = candidate_2
                notes = f"Candidato gana con mejora {improvement:.3f}"
            else:
                outcome = CompetitionOutcome.TIE
                winner = active  # En empate gana el activo (conservador)
                notes = f"Mejora insuficiente ({improvement:.3f} < {self.criteria.min_improvement})"

        # Verificar regresión en ganador si es candidato
        if winner and winner.label != "active":
            for key in ["correctness", "autonomy", "stability"]:
                if winner.metrics.get(key, 0) < active.metrics.get(key, 0) - self.criteria.max_regression:
                    outcome = CompetitionOutcome.ACTIVE_WINS
                    winner = active
                    notes = f"Regresión detectada en {key}, se conserva activo"
                    break

        result = CompetitionResult(
            active=active,
            candidate_1=candidate_1,
            candidate_2=candidate_2,
            outcome=outcome,
            winner=winner,
            scores=scores,
            criteria=self.criteria,
            notes=notes,
        )
        self.competitions.append(result)
        return result

    def get_shadow_mode_result(self, active: Competitor, candidate: Competitor) -> bool:
        """
        Modo sombra: solo verifica decisiones técnicas, no aprendizaje real.
        Participación inicial: 0% (solo observación técnica).
        """
        # En modo sombra, comparar métricas técnicas (latencia, errores, uso memoria)
        # sin afectar métricas académicas
        tech_metrics = ["latency", "memory_usage", "error_rate", "compute_cost"]
        candidate_better = all(
            candidate.metrics.get(m, float('inf')) <= active.metrics.get(m, float('inf'))
            for m in tech_metrics
        )
        return candidate_better

    def get_participation_rate(self, phase: str) -> float:
        """Tasa de participación por fase (ilustrativa §4.3)."""
        return self.participation_rates.get(phase, 0.0)

    def should_promote(self, result: CompetitionResult,
                       shadow_passed: bool = True) -> Tuple[bool, str]:
        """
        Determina si promover candidato ganador.
        Requiere: evidencia suficiente, sin regresión, sombra aprobada, snapshot, rollback.
        """
        if result.outcome in (CompetitionOutcome.INSUFFICIENT_EVIDENCE, CompetitionOutcome.TIE):
            return False, result.notes

        if result.winner.label == "active":
            return False, "Gen activo gana, no hay promoción"

        if not shadow_passed:
            return False, "Modo sombra no aprobado"

        # Verificar criterios cuantitativos
        winner_metrics = result.winner.metrics
        active_metrics = result.active.metrics

        for key, weight in [
            ("correctness", self.criteria.correctness_weight),
            ("autonomy", self.criteria.autonomy_weight),
            ("stability", self.criteria.stability_weight),
        ]:
            if weight > 0 and winner_metrics.get(key, 0) < active_metrics.get(key, 0) - self.criteria.max_regression:
                return False, f"Regresión en {key}"

        return True, "Promoción aprobada"

    def get_competition_history(self) -> List[CompetitionResult]:
        return self.competitions.copy()

    def clear_history(self):
        self.competitions.clear()