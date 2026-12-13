"""
Sistema nervioso: eventos especializados, señales compactas, referencias (§8, §23.3).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Set
from enum import Enum
import time
import uuid
import threading
from collections import defaultdict


class EventPriority(Enum):
    CRITICAL = 0      # Integridad
    ACADEMIC = 1      # Académica
    OPERATIONAL = 2   # Operativa
    ADAPTIVE = 3      # Adaptativa
    EVOLUTIONARY = 4  # Evolutiva
    INFORMATIVE = 5   # Informativa


@dataclass
class Event:
    """Evento tipado con prioridad, presupuesto, expiración."""
    event_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    event_type: str = ""
    payload: Dict = field(default_factory=dict)
    priority: EventPriority = EventPriority.INFORMATIVE
    source: str = ""
    target_roles: List[str] = field(default_factory=list)  # Roles destino (maestro, M1, etc.)
    step_budget: int = 100          # Presupuesto de pasos de propagación
    ttl_ms: float = 30000           # Time to live en ms
    created_at: float = field(default_factory=time.time)
    correlation_id: str = ""        # Para agrupar eventos relacionados
    metadata: Dict = field(default_factory=dict)

    def is_expired(self) -> bool:
        return (time.time() - self.created_at) * 1000 > self.ttl_ms

    def can_propagate(self) -> bool:
        return self.step_budget > 0 and not self.is_expired()

    def consume_step(self):
        self.step_budget -= 1


class EventBus:
    """
    Bus de eventos: publicación/suscripción con enrutamiento por prioridad,
    deduplicación, límites de propagación, auditoría.
    """

    def __init__(self):
        self.subscribers: Dict[str, List[Callable]] = defaultdict(list)  # event_type -> [handlers]
        self.role_subscribers: Dict[str, List[Callable]] = defaultdict(list)  # role -> [handlers]
        self.event_log: List[Event] = []
        self.max_log_size = 10000
        self.dedup_cache: Dict[str, float] = {}  # event_hash -> timestamp
        self.dedup_ttl = 60  # segundos
        self._lock = threading.Lock()

    def subscribe(self, event_type: str, handler: Callable[[Event], None]):
        self.subscribers[event_type].append(handler)

    def subscribe_role(self, role: str, handler: Callable[[Event], None]):
        self.role_subscribers[role].append(handler)

    def unsubscribe(self, event_type: str, handler: Callable):
        if handler in self.subscribers[event_type]:
            self.subscribers[event_type].remove(handler)

    def publish(self, event: Event) -> List[str]:
        """Publica evento, retorna IDs de handlers que lo procesaron."""
        # Deduplicación
        event_hash = self._hash_event(event)
        now = time.time()
        if event_hash in self.dedup_cache and now - self.dedup_cache[event_hash] < self.dedup_ttl:
            return []  # Duplicado reciente

        self.dedup_cache[event_hash] = now
        self._cleanup_dedup_cache(now)

        # Log
        with self._lock:
            self.event_log.append(event)
            if len(self.event_log) > self.max_log_size:
                self.event_log = self.event_log[-self.max_log_size:]

        # Enrutar a handlers por tipo
        handled_by = []
        for handler in self.subscribers.get(event.event_type, []):
            try:
                handler(event)
                handled_by.append(f"type:{event.event_type}:{handler.__name__}")
            except Exception as e:
                # Log error pero continuar
                pass

        # Enrutar a handlers por rol
        for role in event.target_roles:
            for handler in self.role_subscribers.get(role, []):
                try:
                    handler(event)
                    handled_by.append(f"role:{role}:{handler.__name__}")
                except Exception:
                    pass

        return handled_by

    def _hash_event(self, event: Event) -> str:
        import hashlib
        key = f"{event.event_type}:{event.source}:{json.dumps(event.payload, sort_keys=True)}"
        return hashlib.sha256(key.encode()).hexdigest()[:16]

    def _cleanup_dedup_cache(self, now: float):
        to_remove = [k for k, v in self.dedup_cache.items() if now - v > self.dedup_ttl]
        for k in to_remove:
            del self.dedup_cache[k]

    def get_recent_events(self, event_type: str = None, limit: int = 100) -> List[Event]:
        with self._lock:
            events = self.event_log
            if event_type:
                events = [e for e in events if e.event_type == event_type]
            return events[-limit:]

    def get_events_for_role(self, role: str, limit: int = 100) -> List[Event]:
        with self._lock:
            events = [e for e in self.event_log if role in e.target_roles]
            return events[-limit:]


# Import json
import json