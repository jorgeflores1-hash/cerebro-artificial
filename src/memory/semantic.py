"""
Memoria semántica: conocimientos, conceptos, relaciones y patrones interpretados.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set
import uuid
import time


@dataclass
class Concept:
    """Concepto en memoria semántica."""
    concept_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = ""
    description: str = ""
    subject: str = ""
    attributes: Dict[str, Any] = field(default_factory=dict)
    relationships: Dict[str, List[str]] = field(default_factory=dict)  # rel_type -> [concept_ids]
    confidence: float = 1.0
    source_refs: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    version: int = 1


class SemanticMemory:
    """
    Memoria semántica: red de conceptos con relaciones.
    Soporta consultas por similitud, navegación relacional, consolidación.
    """

    def __init__(self):
        self.concepts: Dict[str, Concept] = {}
        self.name_index: Dict[str, str] = {}  # name -> concept_id

    def add_concept(self, concept: Concept) -> str:
        if concept.name in self.name_index:
            existing = self.concepts[self.name_index[concept.name]]
            # Fusionar información
            existing.attributes.update(concept.attributes)
            for rel_type, targets in concept.relationships.items():
                existing.relationships.setdefault(rel_type, []).extend(targets)
            existing.updated_at = time.time()
            existing.version += 1
            return existing.concept_id

        self.concepts[concept.concept_id] = concept
        self.name_index[concept.name] = concept.concept_id
        return concept.concept_id

    def get_concept(self, concept_id: str) -> Optional[Concept]:
        return self.concepts.get(concept_id)

    def get_by_name(self, name: str) -> Optional[Concept]:
        cid = self.name_index.get(name)
        return self.concepts.get(cid) if cid else None

    def add_relationship(self, source_id: str, rel_type: str, target_id: str):
        if source_id in self.concepts and target_id in self.concepts:
            self.concepts[source_id].relationships.setdefault(rel_type, []).append(target_id)
            self.concepts[source_id].updated_at = time.time()

    def get_related(self, concept_id: str, rel_type: str = None) -> List[Concept]:
        concept = self.concepts.get(concept_id)
        if not concept:
            return []
        if rel_type:
            targets = concept.relationships.get(rel_type, [])
        else:
            targets = [t for targets in concept.relationships.values() for t in targets]
        return [self.concepts[tid] for tid in targets if tid in self.concepts]

    def find_by_attribute(self, attr_name: str, attr_value: Any) -> List[Concept]:
        return [c for c in self.concepts.values() if c.attributes.get(attr_name) == attr_value]

    def consolidate(self, other: "SemanticMemory"):
        """Consolida otra memoria semántica (merge)."""
        for concept in other.concepts.values():
            self.add_concept(concept)

    def stats(self) -> Dict:
        return {
            "concepts": len(self.concepts),
            "total_relationships": sum(len(r) for c in self.concepts.values() for r in c.relationships.values()),
            "subjects": list(set(c.subject for c in self.concepts.values())),
        }