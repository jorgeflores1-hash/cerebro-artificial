"""
Regulador de recursos: elige recurso de menor costo capaz de lograr calidad requerida.
Algoritmo determinista → modelo local → Gemini/NVIDIA (si autorizado).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time


class ResourceType(Enum):
    DETERMINISTIC = "deterministic"      # Algoritmo determinista
    LOCAL_MODEL = "local_model"          # Modelo local (Ollama)
    GEMINI_API = "gemini_api"            # Gemini API
    NVIDIA_API = "nvidia_api"            # NVIDIA API
    ANTIGRAVITY = "antigravity"          # Solo emergencias


class TaskType(Enum):
    TEACHING = "teaching"
    RESEARCH = "research"
    CONSOLIDATION = "consolidation"
    EVOLUTION = "evolution"
    PROTECTION = "protection"


@dataclass
class ResourceBudget:
    """Presupuesto de recursos por estado (distribución conceptual §9)."""
    cpu_pct: float = 0.0
    memory_mb: float = 0.0
    api_calls: int = 0
    max_latency_ms: float = 0.0
    priority: int = 0


# Distribución conceptual inicial (§9)
DEFAULT_BUDGETS = {
    TaskType.TEACHING: ResourceBudget(cpu_pct=70, memory_mb=2000, api_calls=0, max_latency_ms=2000, priority=1),
    TaskType.RESEARCH: ResourceBudget(cpu_pct=10, memory_mb=3000, api_calls=50, max_latency_ms=30000, priority=2),
    TaskType.CONSOLIDATION: ResourceBudget(cpu_pct=8, memory_mb=1000, api_calls=0, max_latency_ms=60000, priority=3),
    TaskType.EVOLUTION: ResourceBudget(cpu_pct=7, memory_mb=2000, api_calls=20, max_latency_ms=120000, priority=4),
    TaskType.PROTECTION: ResourceBudget(cpu_pct=5, memory_mb=500, api_calls=0, max_latency_ms=5000, priority=0),
}

# Para estado reposo
REST_BUDGETS = {
    TaskType.TEACHING: ResourceBudget(cpu_pct=0, memory_mb=500, api_calls=0, max_latency_ms=0, priority=1),
    TaskType.RESEARCH: ResourceBudget(cpu_pct=15, memory_mb=2000, api_calls=20, max_latency_ms=60000, priority=2),
    TaskType.CONSOLIDATION: ResourceBudget(cpu_pct=55, memory_mb=3000, api_calls=0, max_latency_ms=120000, priority=3),
    TaskType.EVOLUTION: ResourceBudget(cpu_pct=20, memory_mb=2000, api_calls=10, max_latency_ms=120000, priority=4),
    TaskType.PROTECTION: ResourceBudget(cpu_pct=10, memory_mb=1000, api_calls=0, max_latency_ms=10000, priority=0),
}


@dataclass
class ResourceRequest:
    """Solicitud de recurso para una tarea."""
    task_type: TaskType
    required_quality: float = 0.8  # 0-1
    estimated_complexity: float = 0.5
    preferred_resources: List[ResourceType] = field(default_factory=list)
    max_cost: float = 0.0          # Costo máximo (0 = sin límite)
    deadline_ms: Optional[float] = None


@dataclass
class ResourceAllocation:
    """Asignación de recurso."""
    resource: ResourceType
    estimated_quality: float
    estimated_cost: float
    estimated_latency_ms: float
    reason: str


class ResourceRegulator:
    """
    Regulador que elige recurso óptimo según costo/calidad.
    Aprende y adapta presupuestos sin superar límites externos.
    """

    def __init__(self):
        self.budgets = DEFAULT_BUDGETS.copy()
        self.rest_budgets = REST_BUDGETS.copy()
        self.current_state = TaskType.TEACHING
        self.resource_performance: Dict[ResourceType, Dict] = {}
        self.api_limits: Dict[ResourceType, Dict] = {}
        self.usage_history: List[Dict] = []

    def set_state(self, state: TaskType):
        self.current_state = state

    def get_budget(self, state: TaskType = None) -> ResourceBudget:
        state = state or self.current_state
        return self.budgets.get(state, DEFAULT_BUDGETS[TaskType.TEACHING])

    def request_resource(self, request: ResourceRequest) -> ResourceAllocation:
        """Selecciona mejor recurso para la solicitud."""
        candidates = self._get_candidates(request)

        # Filtrar por límites duros
        viable = []
        for c in candidates:
            if self._check_limits(c, request):
                viable.append(c)

        if not viable:
            # Fallback a determinista
            return ResourceAllocation(
                resource=ResourceType.DETERMINISTIC,
                estimated_quality=0.5,
                estimated_cost=0.0,
                estimated_latency_ms=100,
                reason="Fallback: no viable resources",
            )

        # Seleccionar mejor ratio calidad/costo
        best = max(viable, key=lambda x: x.estimated_quality / max(x.estimated_cost, 0.001))
        return best

    def _get_candidates(self, request: ResourceRequest) -> List[ResourceAllocation]:
        candidates = []

        # Siempre disponible: determinista
        candidates.append(ResourceAllocation(
            resource=ResourceType.DETERMINISTIC,
            estimated_quality=min(0.7, request.required_quality),
            estimated_cost=0.0,
            estimated_latency_ms=50,
            reason="Algoritmo determinista local",
        ))

        # Modelo local si disponible
        if ResourceType.LOCAL_MODEL in request.preferred_resources or not request.preferred_resources:
            candidates.append(ResourceAllocation(
                resource=ResourceType.LOCAL_MODEL,
                estimated_quality=0.75,
                estimated_cost=0.0,  # Costo energético/hardware
                estimated_latency_ms=2000,
                reason="Modelo local (Ollama)",
            ))

        # APIs externas si autorizadas y dentro de cuota
        for api_type in [ResourceType.GEMINI_API, ResourceType.NVIDIA_API]:
            if api_type in request.preferred_resources:
                limit = self.api_limits.get(api_type, {})
                if limit.get("remaining", 0) > 0:
                    candidates.append(ResourceAllocation(
                        resource=api_type,
                        estimated_quality=0.9,
                        estimated_cost=limit.get("cost_per_call", 0.0),
                        estimated_latency_ms=3000,
                        reason=f"{api_type.value} (cuota: {limit.get('remaining', '?')})",
                    ))

        return candidates

    def _check_limits(self, allocation: ResourceAllocation, request: ResourceRequest) -> bool:
        # Verificar presupuesto actual
        budget = self.get_budget()
        if allocation.estimated_cost > request.max_cost and request.max_cost > 0:
            return False
        if allocation.estimated_latency_ms > (request.deadline_ms or float('inf')):
            return False
        # Verificar límites de API
        if allocation.resource in [ResourceType.GEMINI_API, ResourceType.NVIDIA_API]:
            limit = self.api_limits.get(allocation.resource, {})
            if limit.get("remaining", 0) <= 0:
                return False
        return True

    def record_usage(self, resource: ResourceType, quality_achieved: float,
                     cost: float, latency_ms: float):
        """Registra uso real para aprendizaje."""
        self.usage_history.append({
            "timestamp": time.time(),
            "resource": resource.value,
            "quality": quality_achieved,
            "cost": cost,
            "latency_ms": latency_ms,
        })

        # Actualizar performance
        if resource not in self.resource_performance:
            self.resource_performance[resource] = {"total": 0, "quality_sum": 0, "cost_sum": 0}
        perf = self.resource_performance[resource]
        perf["total"] += 1
        perf["quality_sum"] += quality_achieved
        perf["cost_sum"] += cost

    def set_api_limit(self, resource: ResourceType, remaining: int, cost_per_call: float = 0.0,
                      reset_at: float = None):
        self.api_limits[resource] = {
            "remaining": remaining,
            "cost_per_call": cost_per_call,
            "reset_at": reset_at,
        }

    def adapt_budgets(self):
        """Adapta presupuestos basándose en historial (simplificado)."""
        # En implementación real: ajustar según efectividad medida
        pass

    def get_status(self) -> Dict:
        return {
            "current_state": self.current_state.value,
            "budget": self.get_budget().__dict__,
            "api_limits": {k.value: v for k, v in self.api_limits.items()},
            "usage_count": len(self.usage_history),
        }