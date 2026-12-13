"""
Memoria genética: clases, familias, genes, versiones y genealogías.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set
from genetic.nodes import Node, Class, Subclass, Family
from genetic.gene import Gene, Generation, GeneBank


@dataclass
class GeneticMemory:
    """
    Memoria genética: wrapper sobre GeneBank con funcionalidades
    de genealogía, versionado y recuperación.
    """

    def __init__(self):
        self.bank = GeneBank()
        self.lineage: Dict[str, List[str]] = {}  # gene_id -> [ancestors]
        self.performance_history: Dict[str, List[Dict]] = {}  # gene_id -> [metrics over time]

    # Delegación a bank
    def add_node(self, node: Node) -> str:
        return self.bank.add_node(node)

    def add_class(self, cls: Class) -> str:
        return self.bank.add_class(cls)

    def add_subclass(self, sub: Subclass) -> str:
        return self.bank.add_subclass(sub)

    def add_family(self, family: Family) -> str:
        return self.bank.add_family(family)

    def add_gene(self, gene: Gene) -> str:
        gid = self.bank.add_gene(gene)
        if gene.parent_gene_id:
            self.lineage.setdefault(gid, []).append(gene.parent_gene_id)
            # Heredar linaje del padre
            if gene.parent_gene_id in self.lineage:
                self.lineage[gid].extend(self.lineage[gene.parent_gene_id])
        return gid

    def add_generation(self, gen: Generation) -> str:
        return self.bank.add_generation(gen)

    def record_performance(self, gene_id: str, metrics: Dict[str, float], context: Dict = None):
        """Registra métricas de rendimiento para un gen."""
        entry = {
            "timestamp": time.time(),
            "metrics": metrics,
            "context": context or {},
        }
        self.performance_history.setdefault(gene_id, []).append(entry)

    def get_lineage(self, gene_id: str) -> List[str]:
        """Obtiene linaje completo (antepasados)."""
        return self.lineage.get(gene_id, [])

    def get_performance_trend(self, gene_id: str, metric: str, window: int = 10) -> List[float]:
        """Obtiene tendencia de una métrica."""
        history = self.performance_history.get(gene_id, [])
        return [e["metrics"].get(metric, 0) for e in history[-window:]]

    def get_best_gene(self, gene_type: str = None, metric: str = "correctness") -> Optional[Gene]:
        """Obtiene mejor gen por métrica."""
        candidates = self.bank.get_genes_by_type(gene_type) if gene_type else list(self.bank.genes.values())
        if not candidates:
            return None
        return max(candidates, key=lambda g: g.metrics.get(metric, 0))

    def get_genealogy_tree(self, gene_id: str) -> Dict:
        """Construye árbol genealógico."""
        def build_tree(gid: str) -> Dict:
            gene = self.bank.get_gene(gid)
            if not gene:
                return {}
            children = [k for k, v in self.lineage.items() if gid in v]
            return {
                "gene": gene,
                "children": [build_tree(c) for c in children],
            }
        return build_tree(gene_id)

    def stats(self) -> Dict:
        base = self.bank.stats()
        base["lineage_entries"] = len(self.lineage)
        base["performance_records"] = sum(len(h) for h in self.performance_history.values())
        return base


# Import time
import time