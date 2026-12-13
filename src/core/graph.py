"""
Grafo cognitivo dinámico con relaciones tipadas (§23.2, §4.2).
K_t = (G_t, Z_t, P_t, D_t): grafo, vectores, procedimientos, evidencias.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid
import networkx as nx


class RelationType(Enum):
    """Tipos de relaciones iniciales (§4.2)."""
    INHERITS = "inherits"           # hereda de
    DEPENDS_ON = "depends_on"       # depende de
    PREREQUISITE = "prerequisite"   # prerrequisito
    COMPLEMENTS = "complements"     # complementa
    CONTRADICTS = "contradicts"     # contradice
    SUBSTITUTES = "substitutes"     # sustituye
    TRANSFERS = "transfers"         # transfiere
    VALIDATES = "validates"         # valida
    INVALIDATES = "invalidates"     # invalida
    RECOMBINES = "recombines"       # recombina


@dataclass
class Relation:
    """Relación tipada entre nodos del grafo."""
    relation_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    source: str = ""          # ID nodo origen
    target: str = ""          # ID nodo destino
    rel_type: RelationType = RelationType.DEPENDS_ON
    weight: float = 1.0       # Peso de la conexión
    confidence: float = 1.0   # Confianza (0-1)
    evidence: List[str] = field(default_factory=list)  # IDs de evidencias
    version: int = 1
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.source or not self.target:
            raise ValueError("Relación requiere source y target")


@dataclass
class Node:
    """Nodo del grafo cognitivo: unidad de conocimiento, habilidad, patrón, capacidad o estado."""
    node_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    content: Dict[str, Any] = field(default_factory=dict)  # Contenido semántico
    node_type: str = "concept"  # concept, skill, pattern, capacity, state
    version: int = 1
    epistemic_status: str = "hypothetical"  # observed, proven, verified, hypothetical, contradicted, unknown
    evidence_refs: List[str] = field(default_factory=list)
    activation: float = 0.0  # Activación actual (0-1)
    metadata: Dict[str, Any] = field(default_factory=dict)


class CognitiveGraph:
    """
    Grafo dirigido dinámico B_t = (V_t, E_t, W_t).
    Soporta relaciones jerárquicas y transversales.
    """

    def __init__(self):
        self.graph = nx.MultiDiGraph()
        self.nodes: Dict[str, Node] = {}
        self.relations: Dict[str, Relation] = {}
        self._version = 0

    def add_node(self, node: Node) -> str:
        """Añade nodo al grafo."""
        if node.node_id in self.nodes:
            raise ValueError(f"Nodo {node.node_id} ya existe")
        self.nodes[node.node_id] = node
        self.graph.add_node(node.node_id, **node.content)
        self._version += 1
        return node.node_id

    def remove_node(self, node_id: str) -> bool:
        """Elimina nodo y sus relaciones."""
        if node_id not in self.nodes:
            return False
        # Eliminar relaciones asociadas
        rels_to_remove = [r_id for r_id, r in self.relations.items()
                          if r.source == node_id or r.target == node_id]
        for r_id in rels_to_remove:
            self.remove_relation(r_id)
        del self.nodes[node_id]
        self.graph.remove_node(node_id)
        self._version += 1
        return True

    def add_relation(self, relation: Relation) -> str:
        """Añade relación entre nodos."""
        if relation.source not in self.nodes or relation.target not in self.nodes:
            raise ValueError("Nodos fuente/destino deben existir")
        if relation.relation_id in self.relations:
            raise ValueError(f"Relación {relation.relation_id} ya existe")

        self.relations[relation.relation_id] = relation
        self.graph.add_edge(
            relation.source, relation.target,
            key=relation.relation_id,
            rel_type=relation.rel_type.value,
            weight=relation.weight,
            confidence=relation.confidence
        )
        self._version += 1
        return relation.relation_id

    def remove_relation(self, relation_id: str) -> bool:
        """Elimina relación."""
        if relation_id not in self.relations:
            return False
        rel = self.relations[relation_id]
        self.graph.remove_edge(rel.source, rel.target, key=relation_id)
        del self.relations[relation_id]
        self._version += 1
        return True

    def get_node(self, node_id: str) -> Optional[Node]:
        return self.nodes.get(node_id)

    def get_relation(self, relation_id: str) -> Optional[Relation]:
        return self.relations.get(relation_id)

    def get_neighbors(self, node_id: str, rel_type: Optional[RelationType] = None,
                      direction: str = "both") -> List[Tuple[str, Relation]]:
        """Obtiene vecinos filtrados por tipo de relación."""
        neighbors = []
        if direction in ("out", "both"):
            for _, target, key in self.graph.out_edges(node_id, keys=True):
                rel = self.relations.get(key)
                if rel and (rel_type is None or rel.rel_type == rel_type):
                    neighbors.append((target, rel))
        if direction in ("in", "both"):
            for source, _, key in self.graph.in_edges(node_id, keys=True):
                rel = self.relations.get(key)
                if rel and (rel_type is None or rel.rel_type == rel_type):
                    neighbors.append((source, rel))
        return neighbors

    def get_subgraph(self, node_ids: Set[str]) -> "CognitiveGraph":
        """Extrae subgrafo inducido por nodos dados."""
        sub = CognitiveGraph()
        for nid in node_ids:
            if nid in self.nodes:
                sub.add_node(self.nodes[nid])
        for rel in self.relations.values():
            if rel.source in node_ids and rel.target in node_ids:
                sub.add_relation(rel)
        return sub

    def find_paths(self, source: str, target: str,
                   rel_types: Optional[List[RelationType]] = None,
                   max_depth: int = 5) -> List[List[Relation]]:
        """Encuentra caminos entre nodos (para razonamiento transversal)."""
        if source not in self.nodes or target not in self.nodes:
            return []

        allowed_types = set(rel_types) if rel_types else set(RelationType)
        paths = []

        def dfs(current: str, target: str, path: List[Relation], visited: Set[str], depth: int):
            if depth > max_depth:
                return
            if current == target:
                paths.append(path.copy())
                return
            if current in visited:
                return
            visited.add(current)
            for neighbor, rel in self.get_neighbors(current, direction="out"):
                if rel.rel_type in allowed_types:
                    path.append(rel)
                    dfs(neighbor, target, path, visited, depth + 1)
                    path.pop()
            visited.remove(current)

        dfs(source, target, [], set(), 0)
        return paths

    def check_cycles(self, rel_types: Optional[List[RelationType]] = None) -> List[List[str]]:
        """Detecta ciclos en el grafo (evitar en herencia/dependencias ejecutables)."""
        allowed = set(rel_types) if rel_types else set(RelationType)
        subgraph = nx.DiGraph()
        for rel in self.relations.values():
            if rel.rel_type in allowed:
                subgraph.add_edge(rel.source, rel.target)
        try:
            return list(nx.simple_cycles(subgraph))
        except Exception:
            return []

    def to_dict(self) -> Dict:
        """Serializa grafo."""
        return {
            "version": self._version,
            "nodes": {nid: {
                "node_id": n.node_id,
                "content": n.content,
                "node_type": n.node_type,
                "version": n.version,
                "epistemic_status": n.epistemic_status,
                "evidence_refs": n.evidence_refs,
                "activation": n.activation,
                "metadata": n.metadata,
            } for nid, n in self.nodes.items()},
            "relations": {rid: {
                "relation_id": r.relation_id,
                "source": r.source,
                "target": r.target,
                "rel_type": r.rel_type.value,
                "weight": r.weight,
                "confidence": r.confidence,
                "evidence": r.evidence,
                "version": r.version,
                "metadata": r.metadata,
            } for rid, r in self.relations.items()},
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "CognitiveGraph":
        """Deserializa grafo."""
        g = cls()
        g._version = data.get("version", 0)
        for nid, ndata in data.get("nodes", {}).items():
            node = Node(**ndata)
            g.add_node(node)
        for rid, rdata in data.get("relations", {}).items():
            rel = Relation(
                relation_id=rdata["relation_id"],
                source=rdata["source"],
                target=rdata["target"],
                rel_type=RelationType(rdata["rel_type"]),
                weight=rdata["weight"],
                confidence=rdata["confidence"],
                evidence=rdata["evidence"],
                version=rdata["version"],
                metadata=rdata["metadata"],
            )
            g.add_relation(rel)
        return g

    def __len__(self) -> int:
        return len(self.nodes)

    def __contains__(self, node_id: str) -> bool:
        return node_id in self.nodes