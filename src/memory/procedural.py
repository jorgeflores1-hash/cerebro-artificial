"""
Memoria procedimental: estrategias pedagógicas, resolución y procedimientos.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
import uuid
import time


@dataclass
class Procedure:
    """Procedimiento en memoria procedimental."""
    proc_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = ""
    description: str = ""
    subject: str = ""
    skill_tags: List[str] = field(default_factory=list)
    steps: List[Dict] = field(default_factory=list)  # Paso a paso
    preconditions: List[str] = field(default_factory=list)
    postconditions: List[str] = field(default_factory=list)
    applicability: Dict[str, float] = field(default_factory=dict)  # contexto -> score
    success_rate: float = 0.0
    usage_count: int = 0
    avg_duration_ms: float = 0.0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    version: int = 1
    source: str = "learned"  # learned, manual, dreamcoder, recombined


class ProceduralMemory:
    """
    Memoria procedimental: almacena y recupera procedimientos/estrategias.
    Soporta composición, especialización y evaluación de efectividad.
    """

    def __init__(self):
        self.procedures: Dict[str, Procedure] = {}
        self.by_subject: Dict[str, List[str]] = {}
        self.by_skill: Dict[str, List[str]] = {}

    def add_procedure(self, proc: Procedure) -> str:
        self.procedures[proc.proc_id] = proc
        self.by_subject.setdefault(proc.subject, []).append(proc.proc_id)
        for skill in proc.skill_tags:
            self.by_skill.setdefault(skill, []).append(proc.proc_id)
        return proc.proc_id

    def get_procedure(self, proc_id: str) -> Optional[Procedure]:
        return self.procedures.get(proc_id)

    def get_by_subject(self, subject: str) -> List[Procedure]:
        ids = self.by_subject.get(subject, [])
        return [self.procedures[pid] for pid in ids if pid in self.procedures]

    def get_by_skill(self, skill: str) -> List[Procedure]:
        ids = self.by_skill.get(skill, [])
        return [self.procedures[pid] for pid in ids if pid in self.procedures]

    def find_applicable(self, context: Dict[str, Any], threshold: float = 0.5) -> List[Procedure]:
        """Encuentra procedimientos aplicables al contexto."""
        applicable = []
        for proc in self.procedures.values():
            score = 0.0
            for ctx_key, ctx_weight in proc.applicability.items():
                if ctx_key in context:
                    score += ctx_weight
            if score >= threshold:
                applicable.append((proc, score))
        applicable.sort(key=lambda x: x[1], reverse=True)
        return [p for p, s in applicable]

    def record_execution(self, proc_id: str, success: bool, duration_ms: float):
        if proc_id in self.procedures:
            proc = self.procedures[proc_id]
            proc.usage_count += 1
            proc.avg_duration_ms = (
                (proc.avg_duration_ms * (proc.usage_count - 1) + duration_ms) / proc.usage_count
            )
            # Actualizar success rate (media móvil)
            proc.success_rate = (proc.success_rate * (proc.usage_count - 1) + (1.0 if success else 0.0)) / proc.usage_count
            proc.updated_at = time.time()

    def specialize(self, proc_id: str, new_name: str, modifications: Dict) -> str:
        """Crea versión especializada de un procedimiento."""
        if proc_id not in self.procedures:
            raise ValueError(f"Procedimiento {proc_id} no existe")
        base = self.procedures[proc_id]
        new_proc = Procedure(
            name=new_name,
            description=base.description,
            subject=base.subject,
            skill_tags=base.skill_tags.copy(),
            steps=base.steps.copy(),
            preconditions=base.preconditions.copy(),
            postconditions=base.postconditions.copy(),
            applicability=base.applicability.copy(),
            source=f"specialized_from_{proc_id}",
        )
        # Aplicar modificaciones
        for key, value in modifications.items():
            if hasattr(new_proc, key):
                setattr(new_proc, key, value)
        return self.add_procedure(new_proc)

    def stats(self) -> Dict:
        return {
            "total": len(self.procedures),
            "by_subject": {k: len(v) for k, v in self.by_subject.items()},
            "by_skill": {k: len(v) for k, v in self.by_skill.items()},
            "avg_success_rate": sum(p.success_rate for p in self.procedures.values()) / max(1, len(self.procedures)),
        }