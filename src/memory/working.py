"""
Memoria de trabajo: contexto inmediato de sesión y tareas activas.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import time
import uuid


@dataclass
class WorkingMemoryItem:
    """Elemento en memoria de trabajo."""
    item_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    content: Any = None
    priority: int = 0
    created_at: float = field(default_factory=time.time)
    accessed_at: float = field(default_factory=time.time)
    ttl: Optional[float] = None  # Time to live en segundos
    metadata: Dict = field(default_factory=dict)

    def is_expired(self) -> bool:
        if self.ttl is None:
            return False
        return time.time() - self.created_at > self.ttl

    def touch(self):
        self.accessed_at = time.time()


class WorkingMemory:
    """
    Memoria de trabajo: contexto inmediato, capacidad limitada.
    Implementa evicción por prioridad + TTL + LRU.
    """

    def __init__(self, capacity: int = 100, default_ttl: float = 3600):
        self.capacity = capacity
        self.default_ttl = default_ttl
        self.items: Dict[str, WorkingMemoryItem] = {}
        self.access_order: List[str] = []  # Para LRU

    def add(self, content: Any, priority: int = 0, ttl: float = None,
            item_id: str = None, metadata: Dict = None) -> str:
        """Añade item a memoria de trabajo."""
        # Evicción si lleno
        if len(self.items) >= self.capacity:
            self._evict()

        item = WorkingMemoryItem(
            item_id=item_id or str(uuid.uuid4())[:8],
            content=content,
            priority=priority,
            ttl=ttl or self.default_ttl,
            metadata=metadata or {},
        )
        self.items[item.item_id] = item
        self.access_order.append(item.item_id)
        return item.item_id

    def get(self, item_id: str) -> Optional[Any]:
        """Obtiene item y actualiza acceso."""
        if item_id not in self.items:
            return None
        item = self.items[item_id]
        if item.is_expired():
            self.remove(item_id)
            return None
        item.touch()
        # Mover al final (MRU)
        self.access_order.remove(item_id)
        self.access_order.append(item_id)
        return item.content

    def remove(self, item_id: str) -> bool:
        if item_id in self.items:
            del self.items[item_id]
            if item_id in self.access_order:
                self.access_order.remove(item_id)
            return True
        return False

    def _evict(self):
        """Evict item de menor prioridad (y más antiguo si empate)."""
        # Limpiar expirados primero
        expired = [iid for iid, item in self.items.items() if item.is_expired()]
        for eid in expired:
            self.remove(eid)

        if len(self.items) >= self.capacity:
            # Ordenar por prioridad ascendente, luego por acceso ascendente
            candidates = sorted(
                self.items.keys(),
                key=lambda x: (self.items[x].priority, self.items[x].accessed_at)
            )
            self.remove(candidates[0])

    def clear_expired(self):
        expired = [iid for iid, item in self.items.items() if item.is_expired()]
        for eid in expired:
            self.remove(eid)

    def get_all(self) -> List[Tuple[str, Any]]:
        self.clear_expired()
        return [(iid, item.content) for iid, item in self.items.items()]

    def size(self) -> int:
        self.clear_expired()
        return len(self.items)

    def get_context_summary(self) -> Dict:
        return {
            "size": self.size(),
            "capacity": self.capacity,
            "items": [
                {"id": iid, "priority": item.priority, "age": time.time() - item.created_at}
                for iid, item in self.items.items()
            ],
        }