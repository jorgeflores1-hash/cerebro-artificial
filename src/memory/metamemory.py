"""
Metamemoria: fiabilidad, relevancia, redundancia, recuperación, retención y calidad.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Tuple
from enum import Enum
import time
import uuid


class MemoryState(Enum):
    ACTIVE = "active"
    LATENT = "latent"
    ARCHIVED = "archived"


@dataclass
class MemoryTrace:
    """Traza de un elemento de memoria para metamemoria."""
    trace_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    memory_type: str = ""  # working, episodic, semantic, procedural, genetic
    element_id: str = ""
    reliability: float = 1.0      # Fiabilidad (0-1)
    relevance: float = 1.0        # Relevancia actual (0-1)
    redundancy: float = 0.0       # Redundancia con otros elementos (0-1)
    accessibility: float = 1.0    # Facilidad de recuperación (0-1)
    retention_priority: float = 1.0  # Prioridad de retención (0-1)
    state: MemoryState = MemoryState.ACTIVE
    last_accessed: float = field(default_factory=time.time)
    access_count: int = 0
    consolidation_count: int = 0
    tags: List[str] = field(default_factory=list)


class Metamemory:
    """
    Metamemoria: monitoriza y gestiona la calidad de las otras 5 memorias.
    Funciones: consolidación, recuperación, optimización, detección de contradicciones.
    """

    def __init__(self):
        self.traces: Dict[str, MemoryTrace] = {}
        self.by_memory_type: Dict[str, List[str]] = {}
        self.consolidation_rules: List[Callable] = []
        self.contradiction_detectors: List[Callable] = []

    def register_trace(self, trace: MemoryTrace) -> str:
        self.traces[trace.trace_id] = trace
        self.by_memory_type.setdefault(trace.memory_type, []).append(trace.trace_id)
        return trace.trace_id

    def update_access(self, trace_id: str):
        if trace_id in self.traces:
            tr = self.traces[trace_id]
            tr.last_accessed = time.time()
            tr.access_count += 1
            # Aumentar relevancia por acceso
            tr.relevance = min(1.0, tr.relevance + 0.01)

    def update_reliability(self, trace_id: str, delta: float):
        if trace_id in self.traces:
            tr = self.traces[trace_id]
            tr.reliability = max(0.0, min(1.0, tr.reliability + delta))

    def detect_contradictions(self, memory_systems: Dict[str, Any]) -> List[Dict]:
        """Detecta contradicciones entre memorias."""
        contradictions = []
        for detector in self.contradiction_detectors:
            try:
                results = detector(memory_systems)
                contradictions.extend(results)
            except Exception as e:
                contradictions.append({"detector": detector.__name__, "error": str(e)})
        return contradictions

    def consolidate(self, memory_systems: Dict[str, Any]) -> Dict:
        """Ejecuta reglas de consolidación."""
        results = {"consolidated": 0, "archived": 0, "errors": []}
        for rule in self.consolidation_rules:
            try:
                result = rule(memory_systems, self)
                results["consolidated"] += result.get("consolidated", 0)
                results["archived"] += result.get("archived", 0)
            except Exception as e:
                results["errors"].append(str(e))
        return results

    def optimize_retention(self, max_active: int = 1000) -> Dict:
        """Optimiza retención: archiva elementos de baja prioridad."""
        # Ordenar por retention_priority * relevance * reliability
        active_traces = [
            (tid, tr) for tid, tr in self.traces.items()
            if tr.state == MemoryState.ACTIVE
        ]
        active_traces.sort(
            key=lambda x: x[1].retention_priority * x[1].relevance * x[1].reliability
        )

        archived = 0
        for tid, tr in active_traces[max_active:]:
            tr.state = MemoryState.ARCHIVED
            archived += 1

        return {"archived": archived, "remaining_active": len(active_traces) - archived}

    def get_redundant_pairs(self, threshold: float = 0.9) -> List[Tuple[str, str]]:
        """Encuentra pares de elementos redundantes."""
        redundant = []
        items = list(self.traces.items())
        for i, (id1, tr1) in enumerate(items):
            for id2, tr2 in items[i+1:]:
                if tr1.memory_type == tr2.memory_type:
                    # Simplificación: misma memoria, similaridad semántica alta
                    if tr1.redundancy > threshold and tr2.redundancy > threshold:
                        redundant.append((id1, id2))
        return redundant

    def get_quality_report(self, memory_type: str = None) -> Dict:
        """Reporte de calidad de memorias."""
        traces = self.traces.values()
        if memory_type:
            traces = [t for t in traces if t.memory_type == memory_type]
        traces = list(traces)

        if not traces:
            return {"count": 0}

        return {
            "count": len(traces),
            "avg_reliability": sum(t.reliability for t in traces) / len(traces),
            "avg_relevance": sum(t.relevance for t in traces) / len(traces),
            "avg_accessibility": sum(t.accessibility for t in traces) / len(traces),
            "by_state": {
                s.value: len([t for t in traces if t.state == s])
                for s in MemoryState
            },
            "total_accesses": sum(t.access_count for t in traces),
        }

    def add_consolidation_rule(self, rule: Callable):
        self.consolidation_rules.append(rule)

    def add_contradiction_detector(self, detector: Callable):
        self.contradiction_detectors.append(detector)