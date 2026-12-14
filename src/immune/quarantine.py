"""
Gestión de cuarentena de variantes anómalas.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid


class QuarantineReason(Enum):
    ANOMALY_DETECTED = "anomaly_detected"
    REGRESSION = "regression"
    SECURITY_VIOLATION = "security_violation"
    RESOURCE_ABUSE = "resource_abuse"
    MANUAL = "manual"


@dataclass
class QuarantinedItem:
    item_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    target_type: str = ""       # gene, family, procedure, module
    target_id: str = ""
    reason: QuarantineReason = QuarantineReason.ANOMALY_DETECTED
    anomaly_ids: List[str] = field(default_factory=list)
    quarantined_at: float = field(default_factory=time.time)
    released_at: Optional[float] = None
    release_reason: str = ""
    metadata: Dict = field(default_factory=dict)


class QuarantineManager:
    """
    Gestor de cuarentena: aísla variantes problemáticas,
    permite análisis y liberación controlada.
    """

    def __init__(self):
        self.quarantined: Dict[str, QuarantinedItem] = {}
        self.isolation_handlers: Dict[str, Callable] = {}

    def register_handler(self, target_type: str, handler: Callable):
        """Registra handler para aislar/restaurar tipo de objetivo."""
        self.isolation_handlers[target_type] = handler

    def quarantine(self,
                   target_type: str,
                   target_id: str,
                   reason: QuarantineReason,
                   anomaly_ids: List[str] = None,
                   metadata: Dict = None) -> str:
        """Pone en cuarentena un objetivo."""
        item = QuarantinedItem(
            target_type=target_type,
            target_id=target_id,
            reason=reason,
            anomaly_ids=anomaly_ids or [],
            metadata=metadata or {},
        )
        self.quarantined[item.item_id] = item

        # Ejecutar handler de aislamiento
        if target_type in self.isolation_handlers:
            try:
                self.isolation_handlers[target_type]("isolate", target_id)
            except Exception as e:
                item.metadata["isolation_error"] = str(e)

        return item.item_id

    def release(self, item_id: str, reason: str = "") -> bool:
        """Libera de cuarentena."""
        if item_id not in self.quarantined:
            return False

        item = self.quarantined[item_id]
        item.released_at = time.time()
        item.release_reason = reason

        # Ejecutar handler de restauración
        if item.target_type in self.isolation_handlers:
            try:
                self.isolation_handlers[item.target_type]("restore", item.target_id)
            except Exception as e:
                item.metadata["restore_error"] = str(e)
                return False

        return True

    def get_quarantined(self, target_type: str = None, active_only: bool = True) -> List[QuarantinedItem]:
        items = list(self.quarantined.values())
        if target_type:
            items = [i for i in items if i.target_type == target_type]
        if active_only:
            items = [i for i in items if i.released_at is None]
        return sorted(items, key=lambda x: x.quarantined_at, reverse=True)

    def auto_release_check(self, max_age_hours: float = 24) -> List[str]:
        """Verifica items en cuarentena por tiempo prolongado."""
        now = time.time()
        max_age_sec = max_age_hours * 3600
        candidates = []
        for item in self.quarantined.values():
            if item.released_at is None and (now - item.quarantined_at) > max_age_sec:
                candidates.append(item.item_id)
        return candidates

    def stats(self) -> Dict:
        active = [i for i in self.quarantined.values() if i.released_at is None]
        return {
            "total": len(self.quarantined),
            "active": len(active),
            "by_type": {},
            "by_reason": {},
        }