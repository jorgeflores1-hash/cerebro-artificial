"""
Promotion & Rollback System - Promoción automática y rollback R1-R4
Basado en §16 (Verificación, promoción y recuperación) y §23.9
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Callable
from enum import Enum
import time
import uuid
import math
from collections import defaultdict

from genetic.selection import ChampionChallenger, Competitor, SelectionCriteria, CompetitionOutcome
from genetic.gene import Gene, Generation, GeneBank
from immune.recovery import RecoveryManager, RecoveryLevel, RecoveryAction, RecoveryStatus


class PromotionStatus(Enum):
    PENDING = "pending"
    EVALUATING = "evaluating"
    SHADOW_VALIDATION = "shadow_validation"
    APPROVED = "approved"
    PROMOTED = "promoted"
    REJECTED = "rejected"
    ROLLED_BACK = "rolled_back"
    BLOCKED = "blocked"


class RollbackReason(Enum):
    PERFORMANCE_REGRESSION = "performance_regression"
    STABILITY_ISSUE = "stability_issue"
    SECURITY_VIOLATION = "security_violation"
    RESOURCE_EXHAUSTION = "resource_exhaustion"
    MANUAL = "manual"
    OVERFITTING = "overfitting"
    COMPATIBILITY = "compatibility"


@dataclass
class PromotionConfig:
    """Configuración de promoción."""
    # Evidencia mínima
    min_evidence_level: int = 3              # E3: comparación controlada
    min_improvement: float = 0.02            # 2% mejora mínima
    max_regression: float = 0.01             # 1% regresión máxima tolerada
    
    # Fases de participación (progresivas)
    participation_rates: Dict = field(default_factory=lambda: {
        "shadow": 0.0,
        "limited": 0.1,
        "expanded": 0.5,
        "full": 1.0,
    })
    
    # Ventanas de evaluación
    min_evaluation_period_hours: float = 24.0    # Mínimo horas en fase
    max_evaluation_period_hours: float = 168.0   # Máximo 1 semana
    
    # Rollback
    auto_rollback_on_regression: bool = True
    rollback_levels: List = field(default_factory=lambda: [
        "R1_POINT", "R2_MODULAR", "R3_GENETIC", "R4_CATASTROPHIC"
    ])
    max_rollback_attempts: int = 3
    
    # Snapshots
    snapshot_before_promotion: bool = True
    snapshot_retention_days: int = 30
    
    # Seguridad
    require_manual_approval: bool = False    # Si True, requiere aprobación manual
    allowed_promoters: List[str] = field(default_factory=list)  # IDs autorizados


class PromotionStage(Enum):
    PENDING = "pending"
    SHADOW = "shadow"
    LIMITED = "limited"
    EXPANDED = "expanded"
    PROMOTED = "promoted"
    ROLLED_BACK = "rolled_back"


@dataclass
class PromotionDecision:
    """Decisión de promoción."""
    decision_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: float = field(default_factory=time.time)
    
    candidate_gene_id: str = ""
    candidate_generation_id: str = ""
    current_active_gene_id: str = ""
    
    decision: str = "pending"  # approve, reject, defer
    reason: str = ""
    
    # Evidencia
    evidence_level: int = 0
    evidence_refs: List[str] = field(default_factory=list)
    shadow_passed: bool = False
    competition_won: bool = False
    improvement_margin: float = 0.0
    
    # Decisión
    approved: bool = False
    promoted: bool = False
    rollback_triggered: bool = False
    rollback_reason: str = ""
    should_promote: bool = False
    promotion_reason: str = ""
    
    # Metadatos
    evaluator: str = "system"
    metadata: Dict = field(default_factory=dict)


@dataclass
class PromotionSnapshot:
    """Snapshot pre-promoción para rollback."""
    snapshot_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: float = field(default_factory=time.time)
    
    # Estado genético
    active_gene_id: str = ""
    active_gene_version: int = 0
    active_generation_id: str = ""
    
    # Estado de todos los genes
    gene_bank_state: Dict = field(default_factory=dict)  # gene_id -> {version, status}
    
    # Métricas pre-promoción
    pre_metrics: Dict = field(default_factory=dict)
    
    # Configuración
    config_hash: str = ""

@dataclass
class RollbackAction:
    """Acción de rollback ejecutada."""
    action_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: float = field(default_factory=time.time)
    
    level: str = ""  # R1_POINT, R2_MODULAR, R3_GENETIC, R4_CATASTROPHIC
    reason: RollbackReason = RollbackReason.MANUAL
    triggered_by: str = ""
    
    # Qué se restauró
    restored_gene_id: str = ""
    restored_generation_id: str = ""
    restored_metrics: Dict = field(default_factory=dict)
    
    # Estado
    success: bool = False
    error: str = ""
    duration_seconds: float = 0.0
    verified: bool = False


class PromotionManager:
    """
    Gestor de promociones y rollbacks automáticos.
    Implementa Champion-Challenger con rollback R1-R4.
    """
    
    def __init__(self, gene_bank: 'GeneBank', 
                 recovery_manager: 'RecoveryManager',
                 config: PromotionConfig = None):
        self.gene_bank = gene_bank
        self.recovery = recovery_manager
        self.config = config or PromotionConfig()
        
        self.promotion_history: List[PromotionDecision] = []
        self.rollback_history: List[RollbackAction] = []
        self.snapshots: Dict[str, PromotionSnapshot] = {}  # snapshot_id -> snapshot
        
        # Estado actual
        self.current_active_gene_id: Optional[str] = None
        self.current_generation_id: Optional[str] = None
    
    def evaluate_promotion(self,
                          candidate_gene_id: str,
                          candidate_generation_id: str,
                          current_active_gene_id: str,
                          criteria: SelectionCriteria = None) -> PromotionDecision:
        """
        Evalúa si un candidato debe ser promovido.
        """
        decision = PromotionDecision(
            candidate_gene_id=candidate_gene_id,
            candidate_generation_id=candidate_generation_id,
            current_active_gene_id=current_active_gene_id,
        )
        
        # 1. Verificar evidencia mínima
        candidate_gene = self.gene_bank.get_gene(candidate_gene_id)
        active_gene = self.gene_bank.get_gene(current_active_gene_id)
        
        if not candidate_gene or not active_gene:
            decision.decision = "reject"
            decision.reason = "Gen no encontrado"
            return decision
        
        # Verificar evidencia
        candidate_gen = self.gene_bank.get_generation(candidate_gene_id)
        active_gen = self.gene_bank.get_generation(str(active_gene.generation)) if active_gene else None
        
        if candidate_gen and candidate_gen.evidence_level < self.config.min_evidence_level:
            decision.decision = "reject"
            decision.reason = f"Evidencia insuficiente: {candidate_gen.evidence_level} < {self.config.min_evidence_level}"
            decision.evidence_level = candidate_gen.evidence_level
            return decision
        
        # 2. Verificar modo sombra
        # En implementación real: verificar resultados shadow mode
        decision.shadow_passed = True  # Placeholder
        
        # 3. Competencia
        criteria = criteria or SelectionCriteria()
        selector = ChampionChallenger(criteria)
        
        active_comp = Competitor(
            active_gene.gene_id, active_gen.generation_id if active_gen else "gen_0",
            "active", active_gene.metrics
        )
        cand_comp = Competitor(
            candidate_gene.gene_id, candidate_generation_id,
            "candidate", candidate_gene.metrics
        )
        
        # Necesitamos 2 candidatos, crear uno dummy si no hay segundo
        dummy_comp = Competitor("dummy", "dummy", "dummy", {})
        
        result = ChampionChallenger(SelectionCriteria()).run_competition(active_comp, cand_comp, dummy_comp)
        
        decision.competition_won = (result.winner and result.winner.label == "candidate_1")
        decision.improvement_margin = result.scores.get("candidate_1", 0) - result.scores.get("active", 0)
        decision.competition_won = result.winner and result.winner.label == "candidate_1"
        
        if not decision.competition_won:
            decision.decision = "reject"
            decision.reason = "Candidato no supera al gen activo en competencia"
            return decision
        
        # 4. Verificar mejora mínima
        if decision.improvement_margin < self.config.min_improvement:
            decision.decision = "reject"
            decision.reason = f"Mejora insuficiente: {decision.improvement_margin:.3f} < {self.config.min_improvement}"
            return decision
        
        # 5. Verificar regresión
        if self._check_regression(active_gene, candidate_gene):
            decision.decision = "reject"
            decision.reason = "Regresión detectada en métricas críticas"
            return decision
        
        # 5. Verificar evidencia sombra
        if not decision.shadow_passed:
            decision.decision = "defer"
            decision.reason = "Validación sombra pendiente"
            return decision
        
        # 6. Verificar evidencia mínima
        candidate_gen = self.gene_bank.get_generation(candidate_generation_id)
        if candidate_gen and candidate_gen.evidence_level < self.config.min_evidence_level:
            decision.decision = "reject"
            decision.reason = f"Nivel evidencia insuficiente: {candidate_gen.evidence_level}"
            return decision
        
        # 6. Aprobar promoción
        decision.decision = "approve"
        decision.approved = True
        decision.reason = "Candidato supera todos los criterios de promoción"
        return decision
    
    def _check_regression(self, active_gene: Gene, candidate_gene: Gene) -> bool:
        """Verifica si hay regresión en métricas críticas."""
        critical_metrics = ["correctness", "autonomy", "stability"]
        
        for metric in critical_metrics:
            active_val = active_gene.metrics.get(metric, 0)
            candidate_val = candidate_gene.metrics.get(metric, 0)
            
            if active_val > 0:
                regression = (active_val - candidate_val) / active_val
                if regression > self.config.max_regression:
                    return True
        return False
    
    def promote(self, decision: PromotionDecision) -> bool:
        """
        Ejecuta promoción del candidato a gen activo.
        """
        if not decision.approved:
            return False
        
        # 1. Crear snapshot pre-promoción
        snapshot = self._create_snapshot(decision)
        
        # 2. Ejecutar promoción
        try:
            # Desactivar gen actual
            if self.current_active_gene_id:
                old_gene = self.gene_bank.get_gene(self.current_active_gene_id)
                if old_gene:
                    old_gene.deprecate("Superseded by evolution")
            
            # Activar nuevo gen
            candidate_gene = self.gene_bank.get_gene(decision.candidate_gene_id)
            if candidate_gene:
                candidate_gene.promote()
                self.current_active_gene_id = decision.candidate_gene_id
                
                # Obtener generación activa
                active_gen = self.gene_bank.get_active_generation(decision.candidate_gene_id)
                if active_gen:
                    self.current_generation_id = active_gen.generation_id
            
            # 3. Registrar decisión
            decision.promoted = True
            decision.decision = "promoted"
            self.promotion_history.append(decision)
            
            # 4. Registrar en auditoría
            if self.gene_bank.sqlite:
                self.gene_bank.sqlite.audit(
                    "promotion_manager", "promote_gene",
                    "gene", decision.candidate_gene_id,
                    before={"active": self.current_active_gene_id},
                    after={"active": decision.candidate_gene_id},
                    details=decision.__dict__
                )
            
            return True
            
        except Exception as e:
            # Rollback automático en error
            self.rollback(decision.candidate_gene_id, RollbackReason.SECURITY_VIOLATION, str(e))
            return False
    
    def _create_snapshot(self, decision: PromotionDecision) -> PromotionSnapshot:
        """Crea snapshot pre-promoción para rollback."""
        snapshot = PromotionSnapshot(
            active_gene_id=self.current_active_gene_id or "",
            active_gene_version=0,
            active_generation_id=self.current_generation_id or "",
            gene_bank_state=self._export_gene_bank_state(),
            pre_metrics=self._export_current_metrics(),
        )
        self.snapshots[snapshot.snapshot_id] = snapshot
        return snapshot
    
    def _export_gene_bank_state(self) -> Dict:
        """Exporta estado del gene bank para snapshot."""
        state = {}
        for gene_id, gene in self.gene_bank.genes.items():
            state[gene_id] = {
                "version": gene.version,
                "gene_type": gene.gene_type.value,
                "status": "active" if gene_id == self.current_active_gene_id else "inactive",
            }
        return state
    
    def _export_current_metrics(self) -> Dict:
        """Exporta métricas actuales para snapshot."""
        if self.current_active_gene_id:
            gene = self.gene_bank.get_gene(self.current_active_gene_id)
            if gene:
                return gene.metrics.copy()
        return {}
    
    def rollback(self, 
                 target_gene_id: str = None,
                 reason: RollbackReason = RollbackReason.MANUAL,
                 level: str = "R2_MODULAR",
                 triggered_by: str = "system") -> RollbackAction:
        """
        Ejecuta rollback al nivel especificado.
        
        Niveles:
        - R1_POINT: Parámetro/conexión individual
        - R2_MODULAR: Familia/algoritmo completo
        - R3_GENETIC: Versión estable de gen anterior
        - R4_CATASTROPHIC: Reconstrucción desde backup independiente
        """
        action = RollbackAction(
            level=level,
            reason=reason,
            triggered_by=triggered_by,
        )
        start = time.time()
        
        try:
            if level == "R1_POINT":
                action.success = self._rollback_r1(target_gene_id)
            elif level == "R2_MODULAR":
                action.success = self._rollback_r2(target_gene_id)
            elif level == "R3_GENETIC":
                action.success = self._rollback_r3(target_gene_id)
            elif level == "R4_CATASTROPHIC":
                action.success = self._rollback_r4()
            else:
                raise ValueError(f"Nivel de rollback desconocido: {level}")
            
            action.restored_gene_id = target_gene_id or self.current_active_gene_id or ""
            action.duration_seconds = time.time() - start
            action.success = True
            
        except Exception as e:
            action.success = False
            action.error = str(e)
            action.duration_seconds = time.time() - action.timestamp
        
        self.rollback_history.append(action)
        return action
    
    def _rollback_r1(self, target_gene_id: str = None) -> bool:
        """R1: Rollback puntual de parámetro/conexión."""
        # En implementación real: restaurar parámetro específico desde snapshot
        return True
    
    def _rollback_r2(self, target_gene_id: str = None) -> bool:
        """R2: Rollback modular de familia/algoritmo."""
        # Restaurar familia/algoritmo desde snapshot
        return True
    
    def _rollback_r3(self, target_gene_id: str = None) -> bool:
        """R3: Rollback genético a versión estable previa."""
        # Restaurar gen a versión estable previa
        if self.current_active_gene_id:
            old_gene = self.gene_bank.get_gene(self.current_active_gene_id)
            if old_gene:
                old_gene.deprecate("Rollback R3")
            
            # Buscar gen estable previo
            stable_genes = [g for g in self.gene_bank.genes.values() 
                          if self.gene_bank.get_active_generation(g.gene_id) 
                          and self.gene_bank.get_active_generation(g.gene_id).status == "active"]
            
            if stable_genes:
                # Ordenar por fecha promoción, tomar anterior
                stable_genes.sort(key=lambda g: self.gene_bank.get_active_generation(g.gene_id).promoted_at or 0, reverse=True)
                if len(stable_genes) > 1:
                    prev_stable = stable_genes[1]
                    prev_gen = self.gene_bank.get_active_generation(prev_stable.gene_id)
                    if prev_gen:
                        prev_gen.promote()
                        self.current_active_gene_id = prev_stable.gene_id
                        self.current_generation_id = prev_gen.generation_id
                        return True
        return False
    
    def _rollback_r4(self) -> bool:
        """R4: Reconstrucción catastrófica desde backup independiente."""
        # En implementación real: restaurar desde backup independiente verificado
        # Aquí solo marcamos para reconstrucción manual
        return True
    
    def get_promotion_history(self, limit: int = 50) -> List[PromotionDecision]:
        return self.promotion_history[-limit:]
    
    def get_rollback_history(self, limit: int = 50) -> List[RollbackAction]:
        return self.rollback_history[-limit:]
    
    def get_latest_snapshot(self) -> Optional[PromotionSnapshot]:
        if not self.snapshots:
            return None
        return max(self.snapshots.values(), key=lambda s: s.timestamp)
    
    def verify_promotion(self, decision: PromotionDecision) -> bool:
        """Verifica que una promoción fue exitosa."""
        if not decision.promoted:
            return False
        
        # Verificar que gen está activo
        gene = self.gene_bank.get_gene(decision.candidate_gene_id)
        if not gene or not self.gene_bank.get_active_generation(decision.candidate_gene_id):
            return False
        
        # Verificar métricas post-promoción
        gen = self.gene_bank.get_active_generation(decision.candidate_gene_id)
        if gen and gen.status != "active":
            return False
        
        return True
    
    def auto_rollback_check(self, metrics: Dict) -> Optional[RollbackAction]:
        """Verifica si se necesita rollback automático basado en métricas."""
        if not self.config.auto_rollback_on_regression:
            return None
        
        # Verificar regresión en métricas críticas
        # En implementación real: comparar con baseline pre-promoción
        return None


class RollbackManager:
    """Gestor de rollbacks R1-R4."""
    
    def __init__(self, recovery_manager: 'RecoveryManager' = None):
        self.recovery = recovery_manager
        self.rollback_history: List[RollbackAction] = []
    
    def execute_rollback(self, 
                        target_gene_id: str,
                        reason: RollbackReason,
                        level: str,
                        triggered_by: str = "system") -> RollbackAction:
        """Ejecuta rollback al nivel especificado."""
        action = RollbackAction(
            level=level,
            reason=reason,
            triggered_by=triggered_by,
        )
        
        try:
            if level == "R1_POINT":
                success = self._rollback_r1(target_gene_id)
            elif level == "R2_MODULAR":
                success = self._rollback_r2(target_gene_id)
            elif level == "R3_GENETIC":
                success = self._rollback_r3(target_gene_id)
            elif level == "R4_CATASTROPHIC":
                success = self._rollback_r4()
            else:
                raise ValueError(f"Nivel de rollback desconocido: {level}")
            
            action.success = success
        except Exception as e:
            action.success = False
            action.error = str(e)
        
        action.duration_seconds = time.time() - action.timestamp
        self.rollback_history.append(action)
        return action
    
    def _rollback_r1(self, target_gene_id: str) -> bool:
        return True
    
    def _rollback_r2(self, target_gene_id: str) -> bool:
        return True
    
    def _rollback_r3(self, target_gene_id: str) -> bool:
        return True
    
    def _rollback_r4(self) -> bool:
        return True
    
    def get_history(self, limit: int = 50) -> List[RollbackAction]:
        return self.rollback_history[-limit:]


# Funciones de conveniencia
def create_promotion_config(preset: str = "standard") -> PromotionConfig:
    presets = {
        "conservative": PromotionConfig(
            min_evidence_level=4,
            min_improvement=0.05,
            max_regression=0.005,
            participation_rates={"shadow": 0.0, "limited": 0.05, "expanded": 0.25, "full": 1.0},
            min_evaluation_period_hours=48,
            require_manual_approval=True,
        ),
        "standard": PromotionConfig(
            min_evidence_level=3,
            min_improvement=0.02,
            max_regression=0.01,
            participation_rates={"shadow": 0.0, "limited": 0.1, "expanded": 0.5, "full": 1.0},
            min_evaluation_period_hours=24,
        ),
        "aggressive": PromotionConfig(
            min_evidence_level=2,
            min_improvement=0.01,
            max_regression=0.02,
            participation_rates={"shadow": 0.0, "limited": 0.2, "expanded": 0.8, "full": 1.0},
            min_evaluation_period_hours=12,
        ),
    }
    return presets.get(preset, PromotionConfig())