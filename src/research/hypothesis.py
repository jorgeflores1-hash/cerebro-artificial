"""
Gestión de hipótesis científicas.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid


class HypothesisStatus(Enum):
    PROPOSED = "proposed"
    TESTING = "testing"
    SUPPORTED = "supported"
    REFUTED = "refuted"
    INCONCLUSIVE = "inconclusive"


@dataclass
class Hypothesis:
    """Hipótesis científica con protocolo previo."""
    hypothesis_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    statement: str = ""
    domain: str = ""           # academic, pedagogical, meta-learning
    variables: Dict[str, Any] = field(default_factory=dict)  # Variables independientes/dependientes
    predictions: List[str] = field(default_factory=list)     # Predicciones comprobables
    protocol: Dict = field(default_factory=dict)             # Protocolo experimental previo
    status: HypothesisStatus = HypothesisStatus.PROPOSED
    evidence_for: List[str] = field(default_factory=list)    # Evidencia a favor
    evidence_against: List[str] = field(default_factory=list)  # Evidencia en contra
    confidence: float = 0.5
    created_at: float = field(default_factory=time.time)
    tested_at: Optional[float] = None
    metadata: Dict = field(default_factory=dict)


class HypothesisManager:
    """Gestor de hipótesis: propone, rastrea, evalúa."""

    def __init__(self):
        self.hypotheses: Dict[str, Hypothesis] = {}
        self.by_domain: Dict[str, List[str]] = {}
        self.by_status: Dict[str, List[str]] = {}

    def propose(self, hypothesis: Hypothesis) -> str:
        self.hypotheses[hypothesis.hypothesis_id] = hypothesis
        self.by_domain.setdefault(hypothesis.domain, []).append(hypothesis.hypothesis_id)
        self.by_status.setdefault(hypothesis.status.value, []).append(hypothesis.hypothesis_id)
        return hypothesis.hypothesis_id

    def get(self, hypothesis_id: str) -> Optional[Hypothesis]:
        return self.hypotheses.get(hypothesis_id)

    def update_status(self, hypothesis_id: str, status: HypothesisStatus,
                      evidence_for: List[str] = None, evidence_against: List[str] = None):
        if hypothesis_id in self.hypotheses:
            h = self.hypotheses[hypothesis_id]
            # Actualizar índices
            if h.status.value in self.by_status:
                self.by_status[h.status.value].remove(hypothesis_id)
            h.status = status
            h.tested_at = time.time()
            if evidence_for:
                h.evidence_for.extend(evidence_for)
            if evidence_against:
                h.evidence_against.extend(evidence_against)
            self.by_status.setdefault(status.value, []).append(hypothesis_id)

    def get_by_domain(self, domain: str) -> List[Hypothesis]:
        ids = self.by_domain.get(domain, [])
        return [self.hypotheses[hid] for hid in ids if hid in self.hypotheses]

    def get_by_status(self, status: HypothesisStatus) -> List[Hypothesis]:
        ids = self.by_status.get(status.value, [])
        return [self.hypotheses[hid] for hid in ids if hid in self.hypotheses]

    def compute_priority(self, hypothesis: Hypothesis, utility_fn: Callable = None) -> float:
        """Calcula prioridad orientativa J(e) = E[ΔU_e] - λC_e - μR_e (§23.8)."""
        if utility_fn:
            return utility_fn(hypothesis)
        # Heurística simple
        base = hypothesis.confidence
        cost_penalty = len(hypothesis.protocol.get("steps", [])) * 0.01
        risk_penalty = len(hypothesis.evidence_against) * 0.1
        return max(0, base - cost_penalty - risk_penalty)