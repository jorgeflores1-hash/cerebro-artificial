"""
Evolution Metrics - Métricas de evolución genética
Basado en §23.6 (Genética y evolución) y §15 (Métricas multidimensionales)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Callable
from enum import Enum
import time
import uuid
import math
import statistics
from collections import defaultdict

from paes.metrics import PAESMetrics, MetricType


class EvolutionMetricType(Enum):
    """Tipos de métricas de evolución."""
    # Métricas vectoriales F(G) = (R, A, T, S, -C, -M)
    CORRECTNESS = "correctness"           # R: corrección
    AUTONOMY = "autonomy"                 # A: autonomía
    TRANSFER = "transfer"                 # T: transferencia
    STABILITY = "stability"               # S: estabilidad
    COMPUTE_COST = "compute_cost"         # -C: costo computacional (negativo = minimizar)
    STORAGE_COST = "storage_cost"         # -M: almacenamiento (negativo = minimizar)
    
    # Métricas derivadas
    VECTOR_MAGNITUDE = "vector_magnitude"  # Magnitud vectorial F(G)
    PARETO_RANK = "pareto_rank"            # Rango en frente Pareto
    
    # Métricas de evolución
    GENERATION = "generation"              # Generación actual
    PROMOTION_COUNT = "promotion_count"    # Número de promociones
    ROLLBACK_COUNT = "rollback_count"      # Número de rollbacks
    EVOLUTION_RATE = "evolution_rate"      # Tasa de evolución (promociones/tiempo)
    
    # Métricas de diversidad
    GENETIC_DIVERSITY = "genetic_diversity"    # Diversidad genética
    FAMILY_COUNT = "family_count"              # Número de familias
    GENE_COUNT = "gene_count"                  # Número de genes
    
    # Métricas de estabilidad
    REGRESSION_RATE = "regression_rate"    # Tasa de regresión
    STABILITY_INDEX = "stability_index"    # Índice de estabilidad
    
    # Métricas de eficiencia
    LEARNING_EFFICIENCY = "learning_efficiency"  # Mejora por unidad tiempo
    COMPUTE_EFFICIENCY = "compute_efficiency"    # Mejora por unidad cómputo


@dataclass
class MetricVector:
    """Vector de métricas multidimensionales F(G)."""
    correctness: float = 0.0
    autonomy: float = 0.0
    transfer: float = 0.0
    stability: float = 0.0
    compute_cost: float = 0.0
    storage_cost: float = 0.0
    
    # Pesos para combinación (personalizables)
    weights: Dict[str, float] = field(default_factory=lambda: {
        "correctness": 1.0,
        "autonomy": 1.0,
        "transfer": 0.5,
        "stability": 0.5,
        "compute_cost": -0.3,
        "storage_cost": -0.2,
    })
    
    def magnitude(self) -> float:
        """Magnitud euclidiana del vector."""
        return math.sqrt(
            self.correctness**2 +
            self.autonomy**2 +
            self.transfer**2 +
            self.stability**2 +
            self.compute_cost**2 +
            self.storage_cost**2
        )
    
    def weighted_score(self) -> float:
        """Score ponderado según pesos."""
        return sum(
            getattr(self, k) * v for k, v in self.weights.items()
        )
    
    def dominates(self, other: 'MetricVector') -> bool:
        """Pareto dominance: self domina a other si es >= en todos y > en al menos uno."""
        better_in_any = False
        for attr in ["correctness", "autonomy", "transfer", "stability"]:
            self_val = getattr(self, attr)
            other_val = getattr(other, attr)
            if self_val < other_val:
                return False
            if self_val > other_val:
                better_in_any = True
        
        # Para costos (menor es mejor)
        for attr in ["compute_cost", "storage_cost"]:
            self_val = getattr(self, attr)
            other_val = getattr(other, attr)
            if self_val > other_val:
                return False
            if self_val < other_val:
                better_in_any = True
        
        return better_in_any
    
    def to_dict(self) -> Dict:
        return {
            "correctness": self.correctness,
            "autonomy": self.autonomy,
            "transfer": self.transfer,
            "stability": self.stability,
            "compute_cost": self.compute_cost,
            "storage_cost": self.storage_cost,
            "magnitude": self.magnitude(),
            "weighted_score": self.weighted_score(),
        }


@dataclass
class EvolutionSnapshot:
    """Snapshot del estado evolutivo en un momento."""
    snapshot_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: float = field(default_factory=time.time)
    
    # Estado genético
    generation: int = 0
    active_gene_id: str = ""
    active_generation_id: str = ""
    gene_count: int = 0
    family_count: int = 0
    
    # Vector métrico
    metrics: MetricVector = field(default_factory=MetricVector)
    
    # Estado evolutivo
    promotion_count: int = 0
    rollback_count: int = 0
    current_phase: str = "laboratory"
    
    # Métricas de rendimiento
    recent_promotions: List[Dict] = field(default_factory=list)
    recent_rollbacks: List[Dict] = field(default_factory=list)
    
    # Contexto
    context: Dict = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "snapshot_id": self.snapshot_id,
            "timestamp": self.timestamp,
            "generation": self.generation,
            "active_gene_id": self.active_gene_id,
            "metrics": self.metrics.to_dict(),
            "promotion_count": self.promotion_count,
            "rollback_count": self.rollback_count,
            "phase": self.current_phase,
        }


@dataclass
class EvolutionMetrics:
    """
    Motor de métricas de evolución.
    Rastrea, analiza y reporta métricas de evolución genética.
    """
    
    def __init__(self, gene_bank: 'GeneBank' = None, 
                 recovery_manager: 'RecoveryManager' = None,
                 promotion_manager: 'PromotionManager' = None):
        self.gene_bank = gene_bank
        self.recovery = recovery_manager
        self.promotion = promotion_manager
        
        self.snapshots: List[EvolutionSnapshot] = []
        self.current_snapshot: Optional[EvolutionSnapshot] = None
        
        # Configuración
        self.max_snapshots = 1000
        self.snapshot_interval_seconds = 300  # 5 minutos
        self.last_snapshot_time = 0
        
        # Callbacks para integración
        self.gene_bank = gene_bank
        
    def take_snapshot(self, 
                     gene_bank: 'GeneBank' = None,
                     promotion_manager: 'PromotionManager' = None,
                     recovery_manager: 'RecoveryManager' = None,
                     context: Dict = None) -> EvolutionSnapshot:
        """Toma snapshot del estado evolutivo actual."""
        
        gene_bank = gene_bank or self.gene_bank
        
        # Contar genes y familias
        gene_count = len(gene_bank.genes) if gene_bank else 0
        family_count = len(gene_bank.families) if gene_bank else 0
        
        # Generación actual
        active_gene_id = ""
        active_gen_id = ""
        generation = 0
        
        if gene_bank:
            for gene in gene_bank.genes.values():
                gen = gene_bank.get_active_generation(gene.gene_id)
                if gen and gen.status == "active":
                    if gen.gene_version > generation:
                        generation = gen.gene_version
                        active_gene_id = gene.gene_id
                        active_gen_id = gen.generation_id
        
        # Calcular métricas vectoriales
        metrics = self._compute_metric_vector(gene_bank)
        
        # Contar promociones/rollbacks recientes
        recent_promos = []
        recent_rollbacks = []
        
        # En implementación real: obtener de PromotionManager y RecoveryManager
        
        snapshot = EvolutionSnapshot(
            generation=generation,
            active_gene_id=active_gene_id or "",
            active_generation_id=active_gen_id or "",
            gene_count=gene_count,
            family_count=family_count,
            metrics=metrics,
            promotion_count=0,  # Placeholder
            rollback_count=0,   # Placeholder
            current_phase="active",
            recent_promotions=[],
            recent_rollbacks=[],
            context={"snapshot_reason": "periodic"},
        )
        
        self.snapshots.append(snapshot)
        self.current_snapshot = snapshot
        self.last_snapshot_time = time.time()
        
        # Mantener límite de snapshots
        if len(self.snapshots) > self.max_snapshots:
            self.snapshots = self.snapshots[-self.max_snapshots:]
        
        return snapshot
    
    def _compute_metric_vector(self, gene_bank: 'GeneBank') -> 'MetricVector':
        """Calcula vector métrico F(G) promedio ponderado."""
        if not gene_bank or not gene_bank.genes:
            return MetricVector()
        
        # Obtener genes activos
        active_genes = []
        for gene in gene_bank.genes.values():
            gen = gene_bank.get_active_generation(gene.gene_id)
            if gen and gen.status == "active":
                active_genes.append((gene, gen))
        
        if not active_genes:
            return MetricVector()
        
        # Promedio ponderado por generación (más reciente = más peso)
        total_weight = 0
        weighted_sum = defaultdict(float)
        
        for gene, gen in active_genes:
            weight = gen.gene_version  # Generación más alta = más peso
            total_weight += weight
            
            for attr in ["correctness", "autonomy", "transfer", "stability", 
                        "compute_cost", "storage_cost"]:
                weighted_sum[attr] += gene.metrics.get(attr, 0) * weight
        
        if total_weight == 0:
            return MetricVector()
        
        metrics = MetricVector()
        for attr in ["correctness", "autonomy", "transfer", "stability",
                     "compute_cost", "storage_cost"]:
            setattr(metrics, attr, weighted_sum[attr] / total_weight)
        
        return metrics
    
    def get_current_metrics(self) -> Optional[MetricVector]:
        if self.current_snapshot:
            return self.current_snapshot.metrics
        return None
    
    def get_history(self, limit: int = 100) -> List[EvolutionSnapshot]:
        return self.snapshots[-limit:]
    
    def get_metric_history(self, metric_name: str, limit: int = 100) -> List[Tuple[float, float]]:
        """Historial de una métrica específica: [(timestamp, value), ...]"""
        history = []
        for snap in self.snapshots:
            if hasattr(snap.metrics, metric_name):
                history.append((snap.timestamp, getattr(snap.metrics, metric_name)))
        return history[-limit:]
    
    def compute_evolution_rate(self, window_hours: float = 24.0) -> float:
        """Calcula tasa de evolución (promociones/hora) en ventana."""
        cutoff = time.time() - window_hours * 3600
        recent = [s for s in self.snapshots if s.timestamp > cutoff]
        
        if len(recent) < 2:
            return 0.0
        
        promotions = sum(1 for s in recent if s.promotion_count > 0)
        hours = (recent[-1].timestamp - recent[0].timestamp) / 3600
        
        return promotions / max(hours, 1)
    
    def get_stability_index(self) -> float:
        """Calcula índice de estabilidad (1 - tasa regresión)."""
        if len(self.snapshots) < 2:
            return 1.0
        
        # Calcular regresiones en métricas clave
        regressions = 0
        total_comparisons = 0
        
        for i in range(1, len(self.snapshots)):
            prev = self.snapshots[i-1].metrics
            curr = self.snapshots[i].metrics
            
            for attr in ["correctness", "autonomy", "stability"]:
                if getattr(curr, attr) < getattr(prev, attr) - 0.01:  # 1% threshold
                    regressions += 1
                total_comparisons += 1
        
        regression_rate = regressions / max(total_comparisons, 1)
        return 1.0 - regression_rate
    
    def get_genetic_diversity(self, gene_bank: 'GeneBank') -> float:
        """Calcula diversidad genética (simplificado: 1 - similitud promedio)."""
        if not gene_bank or len(gene_bank.genes) < 2:
            return 1.0
        
        genes = list(gene_bank.genes.values())
        total_pairs = 0
        total_similarity = 0.0
        
        for i in range(len(genes)):
            for j in range(i+1, len(genes)):
                # Similitud por hash de contenido
                sim = 1.0 if genes[i].content_hash == genes[j].content_hash else 0.0
                total_similarity += sim
                total_pairs += 1
        
        avg_similarity = total_similarity / max(total_pairs, 1)
        return 1.0 - avg_similarity  # Diversidad = 1 - similitud
    
    def get_efficiency_metrics(self, gene_bank: 'GeneBank') -> Dict:
        """Calcula métricas de eficiencia evolutiva."""
        if not gene_bank:
            return {}
        
        # Learning efficiency: mejora en score / tiempo
        snapshots = self.snapshots
        if len(snapshots) < 2:
            return {"learning_efficiency": 0, "compute_efficiency": 0}
        
        first = snapshots[0]
        last = snapshots[-1]
        
        time_diff = (last.timestamp - first.timestamp) / 3600  # horas
        score_diff = last.metrics.weighted_score() - first.metrics.weighted_score()
        
        learning_efficiency = score_diff / max(time_diff, 0.001)  # puntos/hora
        
        # Compute efficiency: score / (compute_cost + storage_cost)
        avg_compute = statistics.mean([s.metrics.compute_cost for s in self.snapshots])
        avg_storage = statistics.mean([s.metrics.storage_cost for s in self.snapshots])
        total_cost = avg_compute + avg_storage
        
        compute_efficiency = last.metrics.weighted_score() / max(total_cost, 0.001)
        
        return {
            "learning_efficiency": learning_efficiency,
            "compute_efficiency": compute_efficiency,
            "time_span_hours": time_diff,
            "score_improvement": score_diff,
        }
    
    def get_dashboard_data(self, gene_bank: 'GeneBank' = None) -> Dict:
        """Datos completos para dashboard de evolución."""
        current = self.get_current_metrics()
        
        return {
            "current_metrics": current.to_dict() if current else {},
            "evolution_rate": self.compute_evolution_rate(),
            "stability_index": self.get_stability_index(),
            "genetic_diversity": self.get_genetic_diversity(gene_bank) if gene_bank else 0,
            "efficiency": self.get_efficiency_metrics(gene_bank) if gene_bank else {},
            "snapshots_count": len(self.snapshots),
            "generation": self.current_snapshot.generation if self.current_snapshot else 0,
            "active_gene_id": self.current_snapshot.active_gene_id if self.current_snapshot else "",
            "phase": self.current_snapshot.current_phase if self.current_snapshot else "unknown",
            "snapshots": [s.to_dict() for s in self.snapshots[-10:]],  # Últimos 10
        }
    
    def export_snapshots(self, filepath: str) -> bool:
        """Exporta snapshots a JSON."""
        try:
            data = [s.to_dict() for s in self.snapshots]
            with open(filepath, 'w') as f:
                json.dump(data, f, indent=2)
            return True
        except Exception:
            return False
    
    def import_snapshots(self, filepath: str) -> bool:
        """Importa snapshots desde JSON."""
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            
            self.snapshots = []
            for d in data:
                snap = EvolutionSnapshot(
                    snapshot_id=d["snapshot_id"],
                    timestamp=d["timestamp"],
                    generation=d["generation"],
                    active_gene_id=d["active_gene_id"],
                    active_generation_id=d["active_generation_id"],
                    gene_count=d["gene_count"],
                    family_count=d["family_count"],
                    metrics=MetricVector(**d["metrics"]),
                    promotion_count=d["promotion_count"],
                    rollback_count=d["rollback_count"],
                    current_phase=d["current_phase"],
                    recent_promotions=d.get("recent_promotions", []),
                    recent_rollbacks=d.get("recent_rollbacks", []),
                    context=d.get("context", {}),
                )
                self.snapshots.append(snap)
            
            self.current_snapshot = self.snapshots[-1] if self.snapshots else None
            self.last_snapshot_time = self.current_snapshot.timestamp if self.current_snapshot else 0
            return True
        except Exception:
            return False


def create_evolution_metrics(gene_bank: 'GeneBank' = None,
                            recovery_manager: 'RecoveryManager' = None,
                            promotion_manager: 'PromotionManager' = None) -> EvolutionMetrics:
    return EvolutionMetrics(gene_bank, recovery_manager, promotion_manager)