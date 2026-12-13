"""
Sistema de recuperación R1-R4 (§16, §23.9).
R1 puntual, R2 modular, R3 genética, R4 catastrófica.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid


class RecoveryLevel(Enum):
    R1_POINT = "r1_point"           # Parámetro/conexión
    R2_MODULAR = "r2_modular"       # Familia/algoritmo
    R3_GENETIC = "r3_genetic"       # Versión estable de gen
    R4_CATASTROPHIC = "r4_catastrophic"  # Reconstrucción desde backup


class RecoveryStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


@dataclass
class RecoveryAction:
    action_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    level: RecoveryLevel = RecoveryLevel.R1_POINT
    target: str = ""              # Qué recuperar
    description: str = ""
    status: RecoveryStatus = RecoveryStatus.PENDING
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    snapshot_before: Optional[str] = None  # ID de snapshot previo
    rollback_info: Dict = field(default_factory=dict)
    error: str = ""


class RecoveryManager:
    """
    Gestor de recuperación multi-nivel.
    Usa nivel mínimo suficiente. Snapshots previos a promociones/migraciones.
    """

    def __init__(self):
        self.actions: Dict[str, RecoveryAction] = {}
        self.snapshots: Dict[str, Dict] = {}  # snapshot_id -> data
        self.recovery_handlers: Dict[RecoveryLevel, Callable] = {}
        self.backup_locations: List[str] = []

    def register_handler(self, level: RecoveryLevel, handler: Callable):
        """Registra handler para nivel de recuperación."""
        self.recovery_handlers[level] = handler

    def add_backup_location(self, path: str):
        self.backup_locations.append(path)

    def create_snapshot(self, snapshot_id: str, data: Dict) -> str:
        """Crea snapshot para recuperación."""
        self.snapshots[snapshot_id] = {
            "data": data,
            "created_at": time.time(),
            "size_estimate": len(str(data)),
        }
        return snapshot_id

    def get_snapshot(self, snapshot_id: str) -> Optional[Dict]:
        return self.snapshots.get(snapshot_id)

    def recover(self,
                level: RecoveryLevel,
                target: str,
                description: str = "",
                snapshot_id: str = None) -> RecoveryAction:
        """Ejecuta recuperación en nivel especificado."""
        action = RecoveryAction(
            level=level,
            target=target,
            description=description,
            snapshot_before=snapshot_id,
        )
        self.actions[action.action_id] = action

        if level not in self.recovery_handlers:
            action.status = RecoveryStatus.FAILED
            action.error = f"No handler para nivel {level.value}"
            return action

        action.status = RecoveryStatus.IN_PROGRESS
        action.started_at = time.time()

        try:
            handler = self.recovery_handlers[level]
            result = handler(target, snapshot_id)

            action.completed_at = time.time()
            action.status = RecoveryStatus.COMPLETED
            action.rollback_info = result.get("rollback_info", {})
        except Exception as e:
            action.completed_at = time.time()
            action.status = RecoveryStatus.FAILED
            action.error = str(e)

        return action

    def auto_recover(self, anomaly_type: str, context: Dict) -> List[RecoveryAction]:
        """Determina y ejecuta nivel mínimo de recuperación basado en anomalía."""
        # Mapeo simple anomalía -> nivel
        level_map = {
            "performance_drop": RecoveryLevel.R1_POINT,
            "regression": RecoveryLevel.R2_MODULAR,
            "contradiction": RecoveryLevel.R2_MODULAR,
            "data_corruption": RecoveryLevel.R3_GENETIC,
            "resource_exhaustion": RecoveryLevel.R1_POINT,
            "security_violation": RecoveryLevel.R4_CATASTROPHIC,
        }

        level = level_map.get(anomaly_type, RecoveryLevel.R1_POINT)
        target = context.get("target", "unknown")

        return [self.recover(level, target, f"Auto-recovery for {anomaly_type}")]

    def verify_recovery(self, action_id: str, verification_fn: Callable) -> bool:
        """Verifica que la recuperación fue exitosa."""
        action = self.actions.get(action_id)
        if not action or action.status != RecoveryStatus.COMPLETED:
            return False

        try:
            result = verification_fn(action.target)
            if not result:
                action.status = RecoveryStatus.ROLLED_BACK
            return result
        except Exception:
            action.status = RecoveryStatus.ROLLED_BACK
            return False

    def get_recovery_history(self, level: RecoveryLevel = None) -> List[RecoveryAction]:
        actions = list(self.actions.values())
        if level:
            actions = [a for a in actions if a.level == level]
        return sorted(actions, key=lambda x: x.started_at or 0, reverse=True)

    def stats(self) -> Dict:
        by_level = {}
        by_status = {}
        for a in self.actions.values():
            by_level[a.level.value] = by_level.get(a.level.value, 0) + 1
            by_status[a.status.value] = by_status.get(a.status.value, 0) + 1
        return {
            "total_actions": len(self.actions),
            "by_level": by_level,
            "by_status": by_status,
            "snapshots": len(self.snapshots),
        }