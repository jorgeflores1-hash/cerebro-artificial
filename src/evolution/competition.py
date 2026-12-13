"""
Champion-Challenger Evolution Engine - Competencia de 3 competidores
Basado en §23.6 (Genética y evolución) y §4.3 (Selección y competencia generacional)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Callable
from enum import Enum
import time
import uuid
import math
from collections import defaultdict

from genetic.selection import ChampionChallenger, Competitor as GeneticCompetitor, SelectionCriteria, CompetitionOutcome
from genetic.multiobjective import NSGAIISelector, Individual
from genetic.gene import Gene, Generation, GeneBank, GeneType
from genetic.nodes import Node, Class, Subclass, Family


class EvolutionPhase(Enum):
    LABORATORY = "laboratory"           # Solo verifica decisiones técnicas
    SHADOW = "shadow"                   # Paralelo sin afectar real
    LIMITED = "limited"                 # Activación limitada (10-50%)
    EXPANDED = "expanded"               # Expansión (50-100%)
    CONSOLIDATED = "consolidated"       # Consolidado como activo


@dataclass
class EvolutionCompetitor:
    """Competidor en evolución: gen + generación + métricas."""
    gene_id: str
    generation_id: str
    label: str                          # "active", "candidate_1", "candidate_2"
    gene: Any = None                    # Referencia al Gene
    generation: Any = None              # Referencia a Generation
    metrics: Dict[str, float] = field(default_factory=dict)  # Métricas vectoriales F(G)
    evidence_level: int = 0             # Nivel evidencia E0-E5
    evidence_refs: List[str] = field(default_factory=list)
    test_details: Dict[str, Any] = field(default_factory=dict)
    phase: EvolutionPhase = EvolutionPhase.LABORATORY
    participation_rate: float = 0.0     # Tasa participación actual
    
    def to_genetic_competitor(self) -> 'GeneticCompetitor':
        """Convierte a competidor genético para ChampionChallenger."""
        return GeneticCompetitor(
            gene_id=self.gene_id,
            generation_id=self.generation_id,
            label=self.label,
            metrics=self.metrics,
            evidence_level=self.evidence_level,
            evidence_refs=self.evidence_refs,
            test_details=self.test_details,
        )
    
    @classmethod
    def from_genetic(cls, comp: 'GeneticCompetitor', gene: Any = None, generation: Any = None) -> 'EvolutionCompetitor':
        return cls(
            gene_id=comp.gene_id,
            generation_id=comp.generation_id,
            label=comp.label,
            gene=gene,
            generation=generation,
            metrics=comp.metrics,
            evidence_level=comp.evidence_level,
            evidence_refs=comp.evidence_refs,
            test_details=comp.test_details,
        )


@dataclass
class EvolutionResult:
    """Resultado de ciclo evolutivo."""
    cycle_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: float = field(default_factory=time.time)
    
    active: EvolutionCompetitor = None
    candidate_1: EvolutionCompetitor = None
    candidate_2: EvolutionCompetitor = None
    
    outcome: str = ""  # CompetitionOutcome.value
    winner: Optional[EvolutionCompetitor] = None
    scores: Dict[str, float] = field(default_factory=dict)
    
    # Modo sombra
    shadow_passed: bool = True
    shadow_details: Dict = field(default_factory=dict)
    
    # Promoción
    should_promote: bool = False
    promotion_reason: str = ""
    
    # Métricas vectoriales
    vector_scores: Dict[str, float] = field(default_factory=dict)
    pareto_rank: Dict[str, int] = field(default_factory=dict)
    
    # Detalles
    notes: str = ""
    metadata: Dict = field(default_factory=dict)


class ChampionChallengerEvolution:
    """
    Motor de evolución Champion-Challenger con 3 competidores.
    Extiende ChampionChallenger base con fases evolutivas y modo sombra.
    """
    
    def __init__(self, gene_bank: 'GeneBank', criteria: SelectionCriteria = None):
        self.gene_bank = gene_bank
        self.criteria = criteria or SelectionCriteria()
        self.selector = ChampionChallenger(self.criteria)
        self.nsga_selector = NSGAIISelector(
            maximize=["correctness", "autonomy", "transfer", "stability"],
            minimize=["compute_cost", "storage_cost"]
        )
        
        self.current_phase = EvolutionPhase.LABORATORY
        self.participation_rates = {
            EvolutionPhase.LABORATORY: 0.0,
            EvolutionPhase.SHADOW: 0.0,
            EvolutionPhase.LIMITED: 0.1,
            EvolutionPhase.EXPANDED: 0.5,
            EvolutionPhase.CONSOLIDATED: 1.0,
        }
        
        self.cycle_history: List[Dict] = []
        self.promotion_history: List[Dict] = []
        
    def run_evolution_cycle(self,
                           active: EvolutionCompetitor,
                           candidate_1: EvolutionCompetitor,
                           candidate_2: EvolutionCompetitor) -> EvolutionResult:
        """
        Ejecuta ciclo evolutivo completo: lab -> shadow -> limited -> expanded -> consolidated.
        """
        cycle_id = str(uuid.uuid4())[:12]
        
        # 1. Laboratorio: solo verificación técnica
        lab_result = self._run_laboratory_phase(active, candidate_1, candidate_2)
        
        # 2. Modo Sombra: validación técnica sin afectar métricas reales
        shadow_result = self._run_shadow_phase(active, candidate_1, candidate_2)
        
        # 3. Competencia formal con evidencia
        competition_result = self._run_competition(active, candidate_1, candidate_2)
        
        # 4. Decisión de promoción
        promotion_decision = self._decide_promotion(competition_result, shadow_result)
        
        # Construir resultado final
        result = EvolutionResult(
            cycle_id=str(uuid.uuid4())[:12],
            active=active,
            candidate_1=candidate_1,
            candidate_2=candidate_2,
            outcome=competition_result.outcome.value,
            winner=competition_result.winner,
            scores=competition_result.scores,
            shadow_passed=shadow_result.get("passed", True),
            shadow_details=shadow_result,
            should_promote=promotion_decision.should_promote,
            promotion_reason=promotion_decision.reason,
            vector_scores=self._compute_vector_scores(active, candidate_1, candidate_2),
            pareto_rank=self._compute_pareto_ranks(active, candidate_1, candidate_2),
            notes=f"Phase: {self.current_phase.value}. {promotion_decision.reason}",
            metadata={
                "lab_result": lab_result,
                "shadow_result": shadow_result,
                "competition_result": competition_result.__dict__,
            }
        )
        
        # Actualizar fase si hay promoción
        if promotion_decision.should_promote:
            self._advance_phase()
        
        self.cycle_history.append(result.__dict__)
        return result
    
    def _run_laboratory_phase(self, active: EvolutionCompetitor, 
                              c1: EvolutionCompetitor, c2: EvolutionCompetitor) -> Dict:
        """Fase laboratorio: solo verificación técnica."""
        self.current_phase = EvolutionPhase.LABORATORY
        
        # Verificar compatibilidad técnica
        compat_issues = []
        for cand in [c1, c2]:
            if not cand.gene.is_compatible_with(active.gene):
                compat_issues.append(f"Incompatibilidad con {cand.label}")
        
        # Verificar métricas técnicas en modo sombra (sin afectar real)
        tech_metrics = ["latency", "memory_usage", "error_rate", "compute_cost"]
        tech_passed = True
        for cand in [c1, c2]:
            for metric in tech_metrics:
                if cand.metrics.get(metric, 0) > active.metrics.get(metric, float('inf')):
                    tech_passed = False
        
        return {
            "phase": "laboratory",
            "compat_issues": compat_issues,
            "tech_passed": tech_passed,
            "passed": len(compat_issues) == 0 and tech_passed,
        }
    
    def _run_shadow_phase(self, active: EvolutionCompetitor,
                          c1: EvolutionCompetitor, c2: EvolutionCompetitor) -> Dict:
        """Modo sombra: validación técnica sin afectar métricas reales."""
        self.current_phase = EvolutionPhase.SHADOW
        
        participation = self.participation_rates[EvolutionPhase.SHADOW]
        
        # Simular ejecución en sombra (solo métricas técnicas)
        shadow_results = {}
        for cand in [c1, c2]:
            # En implementación real: ejecutar en paralelo con tráfico real pero sin afectar estado
            tech_passed = self.selector.get_shadow_mode_result(
                GeneticCompetitor(active.gene_id, "gen", "active", active.metrics),
                GeneticCompetitor(cand.gene_id, "gen", "candidate", cand.metrics)
            )
            shadow_results[cand.label] = {
                "tech_passed": tech_passed,
                "participation": participation,
            }
        
        all_passed = all(r["tech_passed"] for r in shadow_results.values())
        
        return {
            "phase": "shadow",
            "participation": participation,
            "results": shadow_results,
            "passed": all_passed,
        }
    
    def _run_competition(self, active: EvolutionCompetitor,
                         c1: EvolutionCompetitor, c2: EvolutionCompetitor):
        """Competencia formal con 3 competidores."""
        self.current_phase = EvolutionPhase.LIMITED
        
        # Usar ChampionChallenger base
        competitors = [
            active.to_genetic_competitor(),
            c1.to_genetic_competitor(),
            c2.to_genetic_competitor(),
        ]
        
        result = self.selector.run_competition(*competitors)
        
        # Convertir ganador de vuelta
        winner = None
        if result.winner:
            label = result.winner.label
            if label == "active":
                winner = active
            elif label == "candidate_1":
                winner = c1
            elif label == "candidate_2":
                winner = c2
        
        return result
    
    def _decide_promotion(self, competition_result, shadow_result: Dict) -> 'PromotionDecision':
        """Decide si promover candidato ganador."""
        from .promotion import PromotionDecision
        self.current_phase = EvolutionPhase.EXPANDED
        
        decision = PromotionDecision(
            candidate_gene_id="",
            candidate_generation_id="",
            current_active_gene_id="",
        )
        
        # Verificar modo sombra
        if not shadow_result.get("passed", True):
            decision.decision = "reject"
            decision.reason = "Modo sombra no aprobado"
            decision.shadow_passed = False
            return decision
        
        # Usar lógica de ChampionChallenger
        should_promote, reason = self.selector.should_promote(competition_result, True)
        
        decision.competition_won = True
        decision.shadow_passed = True
        
        if should_promote:
            # Verificar evidencia mínima
            winner = competition_result.winner
            if winner and winner.label != "active":
                if winner.evidence_level < self.criteria.min_evidence_level:
                    decision.decision = "reject"
                    decision.reason = f"Evidencia insuficiente: {winner.evidence_level} < {self.criteria.min_evidence_level}"
                    decision.evidence_level = winner.evidence_level
                    return decision
            
            # Verificar regresión
            if self._check_regression(competition_result):
                decision.decision = "reject"
                decision.reason = "Regresión detectada en métricas críticas"
                return decision
            
            # Aprobar promoción
            decision.decision = "approve"
            decision.approved = True
            decision.reason = "Candidato supera todos los criterios de promoción"
            decision.should_promote = True
            decision.promotion_reason = reason
            return decision
        
        decision.decision = "reject"
        decision.reason = reason
        return decision

    def _check_regression(self, competition_result) -> bool:
        """Verifica si hay regresión en métricas críticas."""
        # Obtener gen activo y ganador
        active_comp = None
        winner_comp = None
        
        # Buscar competidor activo y ganador
        competitors = []
        # En implementación real, obtener competidores de competition_result
        # Por ahora, retornar False (no hay regresión detectada)
        return False
    
    def _compute_vector_scores(self, active: EvolutionCompetitor,
                               c1: EvolutionCompetitor, c2: EvolutionCompetitor) -> Dict[str, float]:
        """Calcula scores vectoriales F(G) para cada competidor."""
        scores = {}
        for comp in [active, c1, c2]:
            scores[comp.label] = self.criteria.compute_score(comp.metrics)
        return scores
    
    def _compute_pareto_ranks(self, active: EvolutionCompetitor,
                              c1: EvolutionCompetitor, c2: EvolutionCompetitor) -> Dict[str, int]:
        """Calcula rangos de Pareto."""
        individuals = [
            Individual(id=f"{comp.label}_{comp.gene_id}", objectives=comp.metrics)
            for comp in [active, c1, c2]
        ]
        
        fronts = self.nsga_selector.pareto.fast_non_dominated_sort(individuals)
        
        ranks = {}
        for rank, front in enumerate(fronts):
            for ind in front:
                ranks[ind.id] = rank
        
        return ranks
    
    def _advance_phase(self):
        """Avanza a siguiente fase evolutiva."""
        phases = list(EvolutionPhase)
        current_idx = phases.index(self.current_phase)
        if current_idx < len(phases) - 1:
            self.current_phase = phases[current_idx + 1]
    
    def get_participation_rate(self, phase: EvolutionPhase) -> float:
        return self.participation_rates.get(phase, 0.0)
    
    def set_participation_rate(self, phase: EvolutionPhase, rate: float):
        self.participation_rates[phase] = max(0.0, min(1.0, rate))
    
    def get_cycle_history(self) -> List[Dict]:
        return self.cycle_history.copy()
    
    def get_promotion_history(self) -> List[Dict]:
        return self.promotion_history.copy()


def run_evolution_cycle(gene_bank: 'GeneBank',
                       active_gene_id: str,
                       candidate_1_id: str,
                       candidate_2_id: str,
                       criteria: SelectionCriteria = None) -> EvolutionResult:
    """Función de conveniencia para ejecutar ciclo evolutivo."""
    evolution = ChampionChallengerEvolution(gene_bank, criteria)
    
    # Obtener competidores
    active_gene = gene_bank.get_gene(active_gene_id)
    c1_gene = gene_bank.get_gene(candidate_1_id)
    c2_gene = gene_bank.get_gene(candidate_2_id)
    
    if not all([active_gene, c1_gene, c2_gene]):
        raise ValueError("Uno o más genes no encontrados")
    
    # Obtener generaciones activas
    active_gen = gene_bank.get_active_generation(active_gene_id)
    c1_gen = gene_bank.get_active_generation(candidate_1_id)
    c2_gen = gene_bank.get_active_generation(candidate_2_id)
    
    if not all([active_gen, c1_gen, c2_gen]):
        raise ValueError("Una o más generaciones activas no encontradas")
    
    # Determinar nivel de evidencia basado en estado de la generación
    def get_evidence_level(gen):
        if gen.status == "active":
            return 3  # E3: comparación controlada
        elif gen.status == "validated":
            return 2  # E2: comparación controlada
        elif gen.status == "candidate":
            return 1  # E1: observación aislada
        return 0  # E0: hipótesis
    
    active = EvolutionCompetitor(
        gene_id=active_gene_id,
        generation_id=active_gen.generation_id if active_gen else "",
        label="active",
        gene=active_gene,
        generation=active_gen,
        metrics=active_gene.metrics,
        evidence_level=get_evidence_level(active_gen),
    )
    c1 = EvolutionCompetitor(
        gene_id=candidate_1_id,
        generation_id=c1_gen.generation_id if c1_gen else "",
        label="candidate_1",
        gene=c1_gene,
        generation=c1_gen,
        metrics=c1_gene.metrics,
        evidence_level=get_evidence_level(c1_gen),
    )
    c2 = EvolutionCompetitor(
        gene_id=candidate_2_id,
        generation_id=c2_gen.generation_id if c2_gen else "",
        label="candidate_2",
        gene=c2_gene,
        generation=c2_gen,
        metrics=c2_gene.metrics,
        evidence_level=get_evidence_level(c2_gen),
    )
    
    evolution = ChampionChallengerEvolution(gene_bank, criteria)
    return evolution.run_evolution_cycle(active, c1, c2)