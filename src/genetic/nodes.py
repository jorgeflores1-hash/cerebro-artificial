"""
Definiciones genéticas: Nodo, Clase, Subclase, Familia (§4.1, §4.4).
Definiciones consolidadas inmutables; versiones y descendientes para cambios.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Callable
from enum import Enum
import uuid
import hashlib
import json
import time


class NodeType(Enum):
    """Tipos de nodos genéticos."""
    KNOWLEDGE = "knowledge"       # Unidad de conocimiento
    SKILL = "skill"               # Habilidad
    PATTERN = "pattern"           # Patrón
    CAPACITY = "capacity"         # Capacidad
    STATE = "state"               # Estado


@dataclass(frozen=True)
class Node:
    """
    Nodo: unidad de conocimiento, habilidad, patrón, capacidad o estado
    representable en el grafo. Inmutable (frozen=True).
    """
    node_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    node_type: NodeType = NodeType.KNOWLEDGE
    definition: Dict[str, Any] = field(default_factory=dict)  # Definición semántica
    behavior_ref: str = ""        # Referencia a código/reglas (hash o ID)
    parameters: Dict[str, Any] = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)     # IDs de nodos requeridos
    evidence_refs: List[str] = field(default_factory=list)    # Evidencias soportando
    metrics: Dict[str, float] = field(default_factory=dict)   # Métricas de rendimiento
    cost_estimate: float = 1.0
    compatibility: Dict[str, float] = field(default_factory=dict)  # Compatibilidad con otros
    version: int = 1
    content_hash: str = field(default="", init=False)

    def __post_init__(self):
        # Calcular hash de contenido para deduplicación
        content = {
            "type": self.node_type.value,
            "definition": self.definition,
            "behavior": self.behavior_ref,
            "params": self.parameters,
            "deps": sorted(self.dependencies),
        }
        object.__setattr__(self, 'content_hash', hashlib.sha256(
            json.dumps(content, sort_keys=True).encode()
        ).hexdigest()[:16])

    def is_compatible_with(self, other: "Node") -> bool:
        """Verifica compatibilidad básica (sin ciclos en herencia/dependencias)."""
        # Verificar que no hay dependencia mutua directa
        if self.node_id in other.dependencies and other.node_id in self.dependencies:
            return False
        return True


@dataclass(frozen=True)
class Class:
    """
    Clase: definición consolidada e inmutable de una capacidad, algoritmo
    o conjunto de propiedades. No se sobrescribe; se crean versiones nuevas.
    """
    class_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = ""
    description: str = ""
    node_ids: List[str] = field(default_factory=list)         # Nodos que componen la clase
    behavior_spec: Dict[str, Any] = field(default_factory=dict)  # Especificación de comportamiento
    parameters: Dict[str, Any] = field(default_factory=dict)
    invariants: List[str] = field(default_factory=list)       # Invariantes que debe cumplir
    version: int = 1
    ancestors: List[str] = field(default_factory=list)        # IDs de clases antecesoras
    content_hash: str = field(default="", init=False)

    def __post_init__(self):
        content = {
            "name": self.name,
            "nodes": sorted(self.node_ids),
            "behavior": self.behavior_spec,
            "params": self.parameters,
            "invariants": sorted(self.invariants),
            "ancestors": sorted(self.ancestors),
        }
        object.__setattr__(self, 'content_hash', hashlib.sha256(
            json.dumps(content, sort_keys=True).encode()
        ).hexdigest()[:16])


@dataclass(frozen=True)
class Subclass:
    """
    Subclase: descendiente que referencia antecesores y expresa cambios
    o especializaciones. Inmutable.
    """
    subclass_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    parent_class_id: str = ""
    name: str = ""
    specialization: Dict[str, Any] = field(default_factory=dict)  # Cambios respecto a padre
    added_nodes: List[str] = field(default_factory=list)
    modified_params: Dict[str, Any] = field(default_factory=dict)
    version: int = 1
    content_hash: str = field(default="", init=False)

    def __post_init__(self):
        content = {
            "parent": self.parent_class_id,
            "name": self.name,
            "spec": self.specialization,
            "added": sorted(self.added_nodes),
            "modified": self.modified_params,
        }
        object.__setattr__(self, 'content_hash', hashlib.sha256(
            json.dumps(content, sort_keys=True).encode()
        ).hexdigest()[:16])


@dataclass(frozen=True)
class Family:
    """
    Familia: conjunto de clases y subclases relacionadas que cooperan
    para una capacidad. Inmutable.
    """
    family_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = ""
    class_ids: List[str] = field(default_factory=list)
    subclass_ids: List[str] = field(default_factory=list)
    activation_rules: Dict[str, Any] = field(default_factory=dict)  # Reglas de activación
    cooperation_protocol: str = ""  # Referencia a protocolo de cooperación
    version: int = 1
    content_hash: str = field(default="", init=False)
    created_at: float = field(default_factory=time.time)

    def __post_init__(self):
        content = {
            "name": self.name,
            "classes": sorted(self.class_ids),
            "subclasses": sorted(self.subclass_ids),
            "activation": self.activation_rules,
            "protocol": self.cooperation_protocol,
        }
        object.__setattr__(self, 'content_hash', hashlib.sha256(
            json.dumps(content, sort_keys=True).encode()
        ).hexdigest()[:16])

    def get_all_node_ids(self, class_registry: Dict[str, Class],
                         subclass_registry: Dict[str, Subclass]) -> Set[str]:
        """Obtiene todos los nodos de la familia (clases + subclases)."""
        nodes = set()
        for cid in self.class_ids:
            if cid in class_registry:
                nodes.update(class_registry[cid].node_ids)
        for scid in self.subclass_ids:
            if scid in subclass_registry:
                sc = subclass_registry[scid]
                nodes.update(sc.added_nodes)
                # También nodos del padre (heredados)
                if sc.parent_class_id in class_registry:
                    nodes.update(class_registry[sc.parent_class_id].node_ids)
        return nodes