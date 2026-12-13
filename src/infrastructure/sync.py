"""
Sincronización idempotente, versionada, con detección de conflictos (§11.2).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid


class SyncStatus(Enum):
    PENDING = "pending"
    SYNCING = "syncing"
    COMPLETED = "completed"
    CONFLICT = "conflict"
    FAILED = "failed"


class ConflictResolution(Enum):
    LOCAL_WINS = "local_wins"
    REMOTE_WINS = "remote_wins"
    MERGE = "merge"
    MANUAL = "manual"


@dataclass
class SyncOperation:
    """Operación de sincronización pendiente."""
    op_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    entity_type: str = ""       # gene, memory, evaluation, etc.
    entity_id: str = ""
    operation: str = ""         # create, update, delete
    payload: Dict = field(default_factory=dict)  # Datos a sincronizar
    version: int = 1
    source: str = "local"       # local, remote
    status: SyncStatus = SyncStatus.PENDING
    created_at: float = field(default_factory=time.time)
    synced_at: Optional[float] = None
    conflict_resolution: ConflictResolution = ConflictResolution.MANUAL
    retry_count: int = 0
    error: str = ""


@dataclass
class SyncResult:
    """Resultado de sincronización."""
    op_id: str
    success: bool
    resolved_version: int = 0
    conflict: bool = False
    conflict_details: Dict = field(default_factory=dict)
    error: str = ""


class SyncManager:
    """
    Gestor de sincronización: operaciones idempotentes, versionadas,
    detección de conflictos, reconciliación con reglas explícitas.
    """

    def __init__(self, brain_id: str):
        self.brain_id = brain_id
        self.pending: Dict[str, SyncOperation] = {}
        self.history: List[SyncOperation] = []
        self.conflict_handlers: Dict[str, Callable] = {}
        self.remote_version_cache: Dict[str, int] = {}

    def register_conflict_handler(self, entity_type: str, handler: Callable):
        self.conflict_handlers[entity_type] = handler

    def queue_operation(self, op: SyncOperation) -> str:
        """Encola operación para sincronización."""
        # Idempotencia: si ya existe operación pendiente para misma entidad+versión, no duplicar
        existing = self._find_pending(op.entity_type, op.entity_id, op.version)
        if existing:
            return existing.op_id

        self.pending[op.op_id] = op
        return op.op_id

    def _find_pending(self, entity_type: str, entity_id: str, version: int) -> Optional[SyncOperation]:
        for op in self.pending.values():
            if (op.entity_type == entity_type and op.entity_id == entity_id
                and op.version == version and op.status == SyncStatus.PENDING):
                return op
        return None

    def process_pending(self, push_fn: Callable, pull_fn: Callable,
                        max_batch: int = 50) -> List[SyncResult]:
        """Procesa operaciones pendientes: push local, pull remote."""
        results = []
        pending_ops = [op for op in self.pending.values()
                       if op.status == SyncStatus.PENDING][:max_batch]

        for op in pending_ops:
            op.status = SyncStatus.SYNCING

            # Push
            push_result = self._push_operation(op, push_fn)
            if not push_result.success:
                if push_result.conflict:
                    # Intentar resolver conflicto
                    resolved = self._resolve_conflict(op, push_result, pull_fn)
                    if resolved:
                        push_result = self._push_operation(op, push_fn)

            if push_result.success:
                op.status = SyncStatus.COMPLETED
                op.synced_at = time.time()
                # Actualizar caché de versión remota
                self.remote_version_cache[f"{op.entity_type}:{op.entity_id}"] = push_result.resolved_version
            else:
                op.status = SyncStatus.FAILED
                op.error = push_result.error
                op.retry_count += 1

            results.append(push_result)

        # Pull cambios remotos
        pull_results = self._pull_changes(pull_fn)
        results.extend(pull_results)

        # Mover completados a historial
        completed = [op for op in self.pending.values() if op.status == SyncStatus.COMPLETED]
        for op in completed:
            del self.pending[op.op_id]
            self.history.append(op)

        return results

    def _push_operation(self, op: SyncOperation, push_fn: Callable) -> SyncResult:
        try:
            result = push_fn(op.entity_type, op.entity_id, op.payload, op.version)
            return SyncResult(
                op_id=op.op_id,
                success=result.get("success", False),
                resolved_version=result.get("version", op.version),
                conflict=result.get("conflict", False),
                conflict_details=result.get("conflict_details", {}),
                error=result.get("error", ""),
            )
        except Exception as e:
            return SyncResult(op_id=op.op_id, success=False, error=str(e))

    def _pull_changes(self, pull_fn: Callable) -> List[SyncResult]:
        results = []
        try:
            changes = pull_fn(self.brain_id, self.remote_version_cache)
            for change in changes:
                # Verificar conflicto local
                local_version = self._get_local_version(change["entity_type"], change["entity_id"])
                if local_version and local_version > change["version"]:
                    # Conflicto: local más nuevo que remoto
                    results.append(SyncResult(
                        op_id=str(uuid.uuid4())[:12],
                        success=False,
                        conflict=True,
                        conflict_details={"local_version": local_version, "remote_version": change["version"]},
                    ))
                else:
                    # Aplicar cambio remoto
                    results.append(SyncResult(
                        op_id=str(uuid.uuid4())[:12],
                        success=True,
                        resolved_version=change["version"],
                    ))
                    self.remote_version_cache[f"{change['entity_type']}:{change['entity_id']}"] = change["version"]
        except Exception as e:
            results.append(SyncResult(
                op_id=str(uuid.uuid4())[:12],
                success=False,
                error=f"Pull failed: {e}",
            ))
        return results

    def _resolve_conflict(self, op: SyncOperation, conflict_result: SyncResult,
                          pull_fn: Callable) -> bool:
        """Intenta resolver conflicto usando handler registrado."""
        handler = self.conflict_handlers.get(op.entity_type)
        if not handler:
            return False

        try:
            # Obtener versión remota
            remote_data = pull_fn(op.entity_type, op.entity_id)
            resolution = handler(op.payload, remote_data, conflict_result.conflict_details)

            if resolution == ConflictResolution.LOCAL_WINS:
                # Forzar push con versión incrementada
                op.version = conflict_result.resolved_version + 1
                return True
            elif resolution == ConflictResolution.REMOTE_WINS:
                # Aceptar versión remota, descartar local
                op.payload = remote_data
                op.version = conflict_result.resolved_version
                return True
            elif resolution == ConflictResolution.MERGE:
                # Merge manual (simplificado)
                merged = {**remote_data, **op.payload}
                op.payload = merged
                op.version = conflict_result.resolved_version + 1
                return True
        except Exception:
            pass
        return False

    def _get_local_version(self, entity_type: str, entity_id: str) -> Optional[int]:
        # En implementación real: consultar BD local
        return None

    def get_pending_count(self, status: SyncStatus = None) -> int:
        if status:
            return len([op for op in self.pending.values() if op.status == status])
        return len(self.pending)

    def get_conflicts(self) -> List[SyncOperation]:
        return [op for op in self.pending.values() if op.status == SyncStatus.CONFLICT]

    def clear_history(self, max_age_hours: float = 168):  # 1 semana
        cutoff = time.time() - max_age_hours * 3600
        self.history = [op for op in self.history if op.created_at > cutoff]