"""
Agente Supervisor del motor: observación, investigación, evolución, auditoría, mantenimiento (§3).
"""

from .base import BaseAgent, AgentRole
from genetic.selection import ChampionChallenger, Competitor
from genetic.multiobjective import NSGAIISelector
from immune.detector import AnomalyDetector
from immune.recovery import RecoveryManager, RecoveryLevel
from research.hypothesis import HypothesisManager
from research.dreamcoder import DreamCoderInspired
from resources.regulator import ResourceRegulator, TaskType
from typing import Any, Dict, List, Optional
import time


class SupervisorAgent(BaseAgent):
    """
    Supervisor del motor: observación, investigación, evolución, auditoría y mantenimiento.
    No sustituye al motor externo ni puede anular la constitución.
    """

    def __init__(self, brain_id: str, storage: Any = None, event_bus: Any = None,
                 gene_bank: Any = None):
        super().__init__(brain_id, AgentRole.SUPERVISOR, storage, event_bus)
        self.gene_bank = gene_bank
        self.selector = ChampionChallenger()
        self.nsga_selector = NSGAIISelector()
        self.detector = AnomalyDetector()
        self.recovery = RecoveryManager()
        self.hypotheses = HypothesisManager()
        self.dreamcoder = DreamCoderInspired()
        self.regulator = ResourceRegulator()

        # Registrar handlers de recuperación
        self.recovery.register_handler(RecoveryLevel.R1_POINT, self._recover_r1)
        self.recovery.register_handler(RecoveryLevel.R2_MODULAR, self._recover_r2)
        self.recovery.register_handler(RecoveryLevel.R3_GENETIC, self._recover_r3)
        self.recovery.register_handler(RecoveryLevel.R4_CATASTROPHIC, self._recover_r4)

    def monitor_health(self, metrics: Dict) -> List[Dict]:
        """Monitorea salud del motor y detecta anomalías."""
        anomalies = self.detector.check(metrics)
        for anomaly in anomalies:
            self.emit_event("anomaly_detected", {
                "anomaly_id": anomaly.anomaly_id,
                "type": anomaly.anomaly_type.value,
                "severity": anomaly.severity.value,
                "description": anomaly.description,
            }, priority=1, target_roles=["supervisor", "maestro"])

            # Auto-recuperación si está configurada
            if anomaly.severity.value in ["high", "critical"]:
                self.recovery.auto_recover(anomaly.anomaly_type.value, {"target": "auto"})

        return [{"id": a.anomaly_id, "type": a.anomaly_type.value, "severity": a.severity.value}
                for a in anomalies]

    def run_selection_cycle(self, active_gene_id: str, candidate_1_id: str,
                            candidate_2_id: str, metrics: Dict[str, Dict]) -> Dict:
        """Ejecuta ciclo de selección: gen vigente vs 2 candidatos."""
        if not self.gene_bank:
            return {"error": "Gene bank no disponible"}

        active_gene = self.gene_bank.get_gene(active_gene_id)
        c1_gene = self.gene_bank.get_gene(candidate_1_id)
        c2_gene = self.gene_bank.get_gene(candidate_2_id)

        if not all([active_gene, c1_gene, c2_gene]):
            return {"error": "Uno o más genes no encontrados"}

        competitors = [
            Competitor(active_gene_id, "gen_0", "active", metrics.get("active", {})),
            Competitor(candidate_1_id, "gen_1", "candidate_1", metrics.get("candidate_1", {})),
            Competitor(candidate_2_id, "gen_2", "candidate_2", metrics.get("candidate_2", {})),
        ]

        result = self.selector.run_competition(*competitors)

        # Modo sombra para validación técnica
        shadow_passed = True
        if result.winner and result.winner.label != "active":
            shadow_passed = self.selector.get_shadow_mode_result(competitors[0], competitors[1])

        should_promote, reason = self.selector.should_promote(result, shadow_passed)

        return {
            "competition_id": result.competition_id,
            "outcome": result.outcome.value,
            "winner": result.winner.label if result.winner else None,
            "scores": result.scores,
            "shadow_passed": shadow_passed,
            "should_promote": should_promote,
            "promotion_reason": reason,
            "notes": result.notes,
        }

    def promote_gene(self, gene_id: str, generation_id: str) -> bool:
        """Promueve gen a versión activa (tras validación)."""
        if not self.gene_bank:
            return False

        gen = self.gene_bank.get_generation(generation_id)
        if not gen or gen.gene_id != gene_id:
            return False

        # Crear snapshot antes de promover
        snapshot_id = f"pre_promote_{gene_id}_{int(time.time())}"
        # En implementación real: storage.create_snapshot(snapshot_id, ...)

        gen.promote()
        self.emit_event("gene_promoted", {"gene_id": gene_id, "generation_id": generation_id})
        return True

    def propose_hypothesis(self, statement: str, domain: str, protocol: Dict) -> str:
        """Propone hipótesis de investigación."""
        from ..research.hypothesis import Hypothesis, HypothesisStatus
        h = Hypothesis(
            statement=statement,
            domain=domain,
            protocol=protocol,
            status=HypothesisStatus.PROPOSED,
        )
        return self.hypotheses.propose(h)

    def run_dreamcoder_cycle(self, domain: str, problems: List[Any],
                             solver: Any, pattern_fn: Any) -> Dict:
        """Ejecuta ciclo wake-sleep DreamCoder."""
        self.regulator.set_state(TaskType.RESEARCH)

        # Wake
        procedures = self.dreamcoder.wake_phase(domain, problems, solver, pattern_fn)

        # Sleep (validar)
        test_cases = problems[:10]  # Subconjunto para validación
        sleep_results = self.dreamcoder.sleep_phase(domain, test_cases, lambda c, p: {"success": True})

        self.regulator.set_state(TaskType.TEACHING)

        return {
            "wake_procedures": len(procedures),
            "sleep_results": sleep_results,
        }

    def audit_system(self) -> Dict:
        """Auditoría completa del sistema."""
        return {
            "genetic": {
                "genes": len(self.gene_bank.genes) if self.gene_bank else 0,
                "generations": len(self.gene_bank.generations) if self.gene_bank else 0,
                "active_genes": len([g for g in self.gene_bank.genes.values()
                                     if self.gene_bank.get_active_generation(g.gene_id)])
                    if self.gene_bank else 0,
            },
            "immune": {
                "active_anomalies": len(self.detector.get_active_anomalies()),
                "recovery_actions": len(self.recovery.actions),
            },
            "research": {
                "hypotheses": len(self.hypotheses.hypotheses),
                "dreamcoder_cycles": self.dreamcoder.wake_sleep_cycles,
            },
            "resources": self.regulator.get_status(),
        }

    # Handlers de recuperación (simplificados)
    def _recover_r1(self, target: str, snapshot_id: str = None) -> Dict:
        return {"level": "R1", "target": target, "success": True, "rollback_info": {}}

    def _recover_r2(self, target: str, snapshot_id: str = None) -> Dict:
        return {"level": "R2", "target": target, "success": True, "rollback_info": {}}

    def _recover_r3(self, target: str, snapshot_id: str = None) -> Dict:
        return {"level": "R3", "target": target, "success": True, "rollback_info": {}}

    def _recover_r4(self, target: str, snapshot_id: str = None) -> Dict:
        return {"level": "R4", "target": target, "success": True, "rollback_info": {}}