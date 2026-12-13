"""
Gen, Generación y Banco Genético (§4.1, §4.3, §4.4).
Gen = combinación seleccionada y versionada de familias + reglas de activación/cooperación.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Callable
from enum import Enum
import uuid
import hashlib
import json
import time


class GeneType(Enum):
    """Tipos de genes."""
    MASTER = "master"           # Gen maestro global
    SPECIALIZED = "specialized" # Gen especializado (M1, Ciencias, Lenguaje)
    FUNCTIONAL = "functional"   # Gen funcional (metamemoria, inmunidad, etc.)


@dataclass(frozen=True)
class Gene:
    """
    Gen: combinación seleccionada y versionada de familias y sus reglas
    de activación y cooperación. Inmutable.
    """
    gene_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    gene_type: GeneType = GeneType.FUNCTIONAL
    name: str = ""
    family_ids: List[str] = field(default_factory=list)
    activation_rules: Dict[str, Any] = field(default_factory=dict)
    cooperation_rules: Dict[str, Any] = field(default_factory=dict)
    parameters: Dict[str, Any] = field(default_factory=dict)
    version: int = 1
    parent_gene_id: Optional[str] = None
    generation: int = 1
    created_at: float = field(default_factory=time.time)
    metrics: Dict[str, float] = field(default_factory=dict)  # Métricas de evaluación
    evidence_refs: List[str] = field(default_factory=list)
    compatibility: Dict[str, float] = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)  # Dependencias genéticas
    cost_estimate: float = 0.0
    content_hash: str = field(default="", init=False)
    status: str = "candidate"  # candidate, active, deprecated, quarantined

    def __post_init__(self):
        content = {
            "type": self.gene_type.value,
            "name": self.name,
            "families": sorted(self.family_ids),
            "activation": self.activation_rules,
            "cooperation": self.cooperation_rules,
            "params": self.parameters,
            "parent": self.parent_gene_id,
        }
        object.__setattr__(self, 'content_hash', hashlib.sha256(
            json.dumps(content, sort_keys=True).encode()
        ).hexdigest()[:16])

    def get_active_families(self, context: Dict[str, Any],
                           family_registry: Dict[str, "Family"]) -> List[str]:
        """Determina qué familias activar según contexto (inspirado en MoE)."""
        active = []
        for fid in self.family_ids:
            if fid in family_registry:
                family = family_registry[fid]
                # Evaluar reglas de activación
                should_activate = True
                for rule_name, rule_spec in family.activation_rules.items():
                    if callable(rule_spec):
                        try:
                            should_activate = rule_spec(context)
                        except Exception:
                            should_activate = False
                    elif isinstance(rule_spec, dict):
                        # Regla simple: {key: expected_value}
                        for k, v in rule_spec.items():
                            if context.get(k) != v:
                                should_activate = False
                                break
                if should_activate:
                    active.append(fid)
        return active

    def is_compatible_with(self, other: "Gene") -> bool:
        """Verifica compatibilidad básica con otro gen."""
        # Compatibilidad básica: mismo tipo o compatible
        if self.gene_type != other.gene_type:
            return False
        # No hay dependencias circulares directas
        if self.gene_id in other.dependencies and other.gene_id in self.dependencies:
            return False
        return True
    
    
@dataclass
class Generation:
    """
    Generación: versión consolidada de un gen que ha superado validaciones.
    Mutable: se actualizan métricas y estado operativo.
    """
    generation_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    gene_id: str = ""
    gene_version: int = 1
    status: str = "candidate"  # candidate, validated, active, deprecated, quarantined
    validated_at: Optional[float] = None
    promoted_at: Optional[float] = None
    deprecated_at: Optional[float] = None
    metrics: Dict[str, float] = field(default_factory=dict)
    evidence_refs: List[str] = field(default_factory=list)
    test_results: Dict[str, Any] = field(default_factory=dict)
    rollback_info: Dict[str, Any] = field(default_factory=dict)

    def promote(self):
        """Promueve a versión activa."""
        self.status = "active"
        self.promoted_at = time.time()

    def deprecate(self, reason: str = ""):
        """Marca como deprecada."""
        self.status = "deprecated"
        self.deprecated_at = time.time()
        self.rollback_info["deprecation_reason"] = reason

    def quarantine(self, reason: str = ""):
        """Pone en cuarentena."""
        self.status = "quarantined"
        self.rollback_info["quarantine_reason"] = reason
        self.rollback_info["quarantine_at"] = time.time()


class GeneBank:
    """
    Banco genético persistente de familias, clases, genes reutilizables,
    evidencia, relaciones, resultados e historial útil (§4.4).
    """

    def __init__(self):
        self.nodes: Dict[str, "Node"] = {}
        self.classes: Dict[str, "Class"] = {}
        self.subclasses: Dict[str, "Subclass"] = {}
        self.families: Dict[str, "Family"] = {}
        self.genes: Dict[str, Gene] = {}
        self.generations: Dict[str, Generation] = {}
        self.evidence: Dict[str, Any] = {}
        self.relationships: Dict[str, List[str]] = {}  # gene_id -> [related_gene_ids]

    # --- Nodos ---
    def add_node(self, node: "Node") -> str:
        if node.node_id in self.nodes:
            existing = self.nodes[node.node_id]
            if existing.content_hash == node.content_hash:
                return node.node_id  # Deduplicado por hash
            raise ValueError(f"Nodo {node.node_id} ya existe con contenido diferente")
        self.nodes[node.node_id] = node
        return node.node_id

    def get_node(self, node_id: str) -> Optional["Node"]:
        return self.nodes.get(node_id)

    # --- Clases ---
    def add_class(self, cls: "Class") -> str:
        if cls.class_id in self.classes:
            existing = self.classes[cls.class_id]
            if existing.content_hash == cls.content_hash:
                return cls.class_id
            raise ValueError(f"Clase {cls.class_id} ya existe con contenido diferente")
        self.classes[cls.class_id] = cls
        return cls.class_id

    def get_class(self, class_id: str) -> Optional["Class"]:
        return self.classes.get(class_id)

    # --- Subclases ---
    def add_subclass(self, sub: "Subclass") -> str:
        if sub.subclass_id in self.subclasses:
            existing = self.subclasses[sub.subclass_id]
            if existing.content_hash == sub.content_hash:
                return sub.subclass_id
            raise ValueError(f"Subclase {sub.subclass_id} ya existe con contenido diferente")
        self.subclasses[sub.subclass_id] = sub
        return sub.subclass_id

    def get_subclass(self, subclass_id: str) -> Optional["Subclass"]:
        return self.subclasses.get(subclass_id)

    # --- Familias ---
    def add_family(self, family: "Family") -> str:
        if family.family_id in self.families:
            existing = self.families[family.family_id]
            if existing.content_hash == family.content_hash:
                return family.family_id
            raise ValueError(f"Familia {family.family_id} ya existe con contenido diferente")
        self.families[family.family_id] = family
        return family.family_id

    def get_family(self, family_id: str) -> Optional["Family"]:
        return self.families.get(family_id)

    # --- Genes ---
    def add_gene(self, gene: Gene) -> str:
        # Deduplicación por hash de contenido
        for existing_id, existing in self.genes.items():
            if existing.content_hash == gene.content_hash:
                return existing_id
        # Si no existe, usar el ID del gen (generado automáticamente si no se proporcionó)
        self.genes[gene.gene_id] = gene
        return gene.gene_id

    def get_gene(self, gene_id: str) -> Optional[Gene]:
        return self.genes.get(gene_id)

    def get_genes_by_type(self, gene_type: GeneType) -> List[Gene]:
        return [g for g in self.genes.values() if g.gene_type == gene_type]

    # --- Generaciones ---
    def add_generation(self, gen: Generation) -> str:
        self.generations[gen.generation_id] = gen
        return gen.generation_id

    def get_generation(self, gen_id: str) -> Optional[Generation]:
        return self.generations.get(gen_id)

    def get_generations_for_gene(self, gene_id: str) -> List[Generation]:
        return [g for g in self.generations.values() if g.gene_id == gene_id]

    def get_active_generation(self, gene_id: str) -> Optional[Generation]:
        for g in self.generations.values():
            if g.gene_id == gene_id and g.status == "active":
                return g
        return None

    # --- Evidencia ---
    def add_evidence(self, evidence_id: str, data: Any):
        self.evidence[evidence_id] = data

    def get_evidence(self, evidence_id: str) -> Optional[Any]:
        return self.evidence.get(evidence_id)

    # --- Relaciones ---
    def add_relationship(self, gene_id: str, related_gene_id: str):
        self.relationships.setdefault(gene_id, []).append(related_gene_id)

    def get_related_genes(self, gene_id: str) -> List[str]:
        return self.relationships.get(gene_id, [])

    # --- Estadísticas ---
    def stats(self) -> Dict:
        return {
            "nodes": len(self.nodes),
            "classes": len(self.classes),
            "subclasses": len(self.subclasses),
            "families": len(self.families),
            "genes": len(self.genes),
            "generations": len(self.generations),
            "evidence_items": len(self.evidence),
            "by_gene_type": {t.value: len(self.get_genes_by_type(t)) for t in GeneType},
        }


# Importaciones forward para type hints
from .nodes import Node, Class, Subclass, Family