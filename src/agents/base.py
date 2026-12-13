"""
Agente base con rol, permisos, estado compartido solo dentro del cerebro.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import uuid


class AgentRole(Enum):
    MAESTRO = "maestro"
    PROFESOR_M1 = "profesor_m1"
    PROFESOR_CIENCIAS = "profesor_ciencias"
    PROFESOR_LENGUAJE = "profesor_lenguaje"
    EXAMINADOR = "examinador"
    SUPERVISOR = "supervisor"


@dataclass
class AgentPermissions:
    """Permisos por rol (§3)."""
    can_read_memories: List[str] = field(default_factory=list)
    can_write_memories: List[str] = field(default_factory=list)
    can_access_genetic: bool = False
    can_access_reserved_bank: bool = False
    can_modify_calendar: bool = False
    can_promote_genes: bool = False
    can_quarantine: bool = False
    can_trigger_recovery: bool = False

    @classmethod
    def for_role(cls, role: AgentRole) -> "AgentPermissions":
        perms = {
            AgentRole.MAESTRO: cls(
                can_read_memories=["working", "episodic", "semantic", "procedural", "genetic", "metamemory"],
                can_write_memories=["working", "episodic"],
                can_modify_calendar=True,
            ),
            AgentRole.PROFESOR_M1: cls(
                can_read_memories=["working", "episodic", "semantic", "procedural"],
                can_write_memories=["working", "episodic", "procedural"],
            ),
            AgentRole.PROFESOR_CIENCIAS: cls(
                can_read_memories=["working", "episodic", "semantic", "procedural"],
                can_write_memories=["working", "episodic", "procedural"],
            ),
            AgentRole.PROFESOR_LENGUAJE: cls(
                can_read_memories=["working", "episodic", "semantic", "procedural"],
                can_write_memories=["working", "episodic", "procedural"],
            ),
            AgentRole.EXAMINADOR: cls(
                can_read_memories=["episodic", "semantic"],
                can_write_memories=["episodic"],
                can_access_reserved_bank=True,
            ),
            AgentRole.SUPERVISOR: cls(
                can_read_memories=["working", "episodic", "semantic", "procedural", "genetic", "metamemory"],
                can_write_memories=["working"],
                can_access_genetic=True,
                can_promote_genes=True,
                can_quarantine=True,
                can_trigger_recovery=True,
            ),
        }
        return perms.get(role, cls())


class BaseAgent:
    """
    Agente base: coordinación, estado compartido solo dentro de su cerebro.
    Los chats son interfaces reemplazables; se recupera estado desde almacenamiento persistente.
    """

    def __init__(self, brain_id: str, role: AgentRole, storage: Any = None, event_bus: Any = None):
        self.brain_id = brain_id
        self.role = role
        self.permissions = AgentPermissions.for_role(role)
        self.storage = storage
        self.event_bus = event_bus
        self.agent_id = f"{role.value}_{str(uuid.uuid4())[:8]}"

    def can_read(self, memory_type: str) -> bool:
        return memory_type in self.permissions.can_read_memories

    def can_write(self, memory_type: str) -> bool:
        return memory_type in self.permissions.can_write_memories

    def emit_event(self, event_type: str, payload: Dict, priority: int = 3,
                   target_roles: List[str] = None):
        """Emite evento al bus del sistema nervioso."""
        if self.event_bus:
            from ..infrastructure.events import Event, EventPriority
            event = Event(
                event_type=event_type,
                payload=payload,
                priority=EventPriority(priority),
                source=self.agent_id,
                target_roles=target_roles or [],
            )
            self.event_bus.publish(event)

    def ask_user(self, question: str, context: Dict = None) -> str:
        """Hace pregunta concreta al usuario (interfaz reemplazable)."""
        # En implementación real: delegar a interfaz
        return ""

    def log_action(self, operation: str, entity_type: str = None, entity_id: str = None,
                   before: Dict = None, after: Dict = None, details: Dict = None):
        """Registra acción en auditoría (si storage soporta)."""
        if self.storage and hasattr(self.storage, 'audit'):
            self.storage.audit(self.agent_id, operation, entity_type, entity_id, before, after, details)

    def get_shared_state(self) -> Dict:
        """Recupera estado compartido del cerebro (solo memorias permitidas)."""
        # En implementación real: consultar storage
        return {}

    def update_shared_state(self, updates: Dict):
        """Actualiza estado compartido (solo memorias permitidas)."""
        # En implementación real: escribir en storage
        pass