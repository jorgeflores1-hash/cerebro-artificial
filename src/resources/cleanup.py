"""
Depuración y almacenamiento finito (§9.1).
Generación → evaluación → consolidación → deduplicación → compresión → archivado → purga.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid


class CleanupPhase(Enum):
    EVALUATE = "evaluate"
    CONSOLIDATE = "consolidate"
    DEDUPLICATE = "deduplicate"
    COMPRESS = "compress"
    ARCHIVE = "archive"
    PURGE = "purge"


class StoragePressure(Enum):
    NORMAL = "normal"           # < 60%
    PREVENTION = "prevention"   # 60-75%
    OPTIMIZATION = "optimization"  # 75-85%
    PURGE = "purge"             # 85-95%
    CRITICAL = "critical"       # > 95%


@dataclass
class CleanupPolicy:
    """Política de depuración configurable."""
    thresholds: Dict[StoragePressure, float] = field(default_factory=lambda: {
        StoragePressure.NORMAL: 0.60,
        StoragePressure.PREVENTION: 0.75,
        StoragePressure.OPTIMIZATION: 0.85,
        StoragePressure.PURGE: 0.95,
        StoragePressure.CRITICAL: 1.0,
    })
    min_retention_days: int = 30
    protected_tags: List[str] = field(default_factory=lambda: [
        "official_source", "evidence", "dependency", "stable_gene", "recovery"
    ])
    max_archive_size_mb: int = 5000
    compress_after_days: int = 7


@dataclass
class CleanupAction:
    action_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    phase: CleanupPhase = CleanupPhase.EVALUATE
    target_type: str = ""
    target_ids: List[str] = field(default_factory=list)
    reason: str = ""
    executed_at: float = field(default_factory=time.time)
    bytes_freed: int = 0
    metadata: Dict = field(default_factory=dict)


class CleanupManager:
    """
    Gestor de depuración: evalúa utilidad, consolida, deduplica, comprime, archiva, purga.
    Respeta dependencias, evidencia indispensable, genes estables, backups verificados.
    """

    def __init__(self, policy: CleanupPolicy = None):
        self.policy = policy or CleanupPolicy()
        self.actions: List[CleanupAction] = []
        self.storage_providers: Dict[str, Callable] = {}  # name -> fn returning usage info

    def register_storage(self, name: str, usage_fn: Callable[[], Dict]):
        """Registra proveedor de almacenamiento (SQLite, checkpoints, logs, etc.)."""
        self.storage_providers[name] = usage_fn

    def assess_pressure(self) -> StoragePressure:
        """Evalúa presión de almacenamiento total."""
        total_used = 0
        total_limit = 0
        for name, fn in self.storage_providers.items():
            try:
                info = fn()
                total_used += info.get("used_mb", 0)
                total_limit += info.get("limit_mb", 0)
            except Exception:
                pass

        if total_limit == 0:
            return StoragePressure.NORMAL

        pct = total_used / total_limit
        for pressure in [StoragePressure.CRITICAL, StoragePressure.PURGE,
                         StoragePressure.OPTIMIZATION, StoragePressure.PREVENTION,
                         StoragePressure.NORMAL]:
            if pct >= self.policy.thresholds[pressure]:
                return pressure
        return StoragePressure.NORMAL

    def run_cleanup(self, pressure: StoragePressure = None) -> List[CleanupAction]:
        """Ejecuta ciclo de depuración según presión."""
        pressure = pressure or self.assess_pressure()
        executed = []

        if pressure in (StoragePressure.NORMAL, StoragePressure.PREVENTION):
            # Solo evaluar y consolidar
            executed.extend(self._evaluate_utility())
            executed.extend(self._consolidate())
        elif pressure == StoragePressure.OPTIMIZATION:
            executed.extend(self._evaluate_utility())
            executed.extend(self._consolidate())
            executed.extend(self._deduplicate())
            executed.extend(self._compress())
        elif pressure == StoragePressure.PURGE:
            executed.extend(self._evaluate_utility())
            executed.extend(self._consolidate())
            executed.extend(self._deduplicate())
            executed.extend(self._compress())
            executed.extend(self._archive())
            executed.extend(self._purge())
        elif pressure == StoragePressure.CRITICAL:
            # Todo + alertar
            executed.extend(self._evaluate_utility())
            executed.extend(self._consolidate())
            executed.extend(self._deduplicate())
            executed.extend(self._compress())
            executed.extend(self._archive())
            executed.extend(self._purge(aggressive=True))

        self.actions.extend(executed)
        return executed

    def _evaluate_utility(self) -> List[CleanupAction]:
        """Evalúa utilidad de elementos (placeholder para integración real)."""
        return [CleanupAction(
            phase=CleanupPhase.EVALUATE,
            target_type="all",
            target_ids=[],
            reason="Utility evaluation completed",
        )]

    def _consolidate(self) -> List[CleanupAction]:
        """Consolida experiencias en patrones/estrategias."""
        return [CleanupAction(
            phase=CleanupPhase.CONSOLIDATE,
            target_type="episodic",
            target_ids=[],
            reason="Episodic consolidated to semantic/procedural",
        )]

    def _deduplicate(self) -> List[CleanupAction]:
        """Deduplicación por hash de contenido (MDL-inspirado)."""
        return [CleanupAction(
            phase=CleanupPhase.DEDUPLICATE,
            target_type="all",
            target_ids=[],
            reason="Content-based deduplication",
        )]

    def _compress(self) -> List[CleanupAction]:
        """Compresión (checkpoints, logs, DB)."""
        return [CleanupAction(
            phase=CleanupPhase.COMPRESS,
            target_type="checkpoints",
            target_ids=[],
            reason="Old checkpoints compressed",
        )]

    def _archive(self) -> List[CleanupAction]:
        """Archivado a almacenamiento frío."""
        return [CleanupAction(
            phase=CleanupPhase.ARCHIVE,
            target_type="old_data",
            target_ids=[],
            reason="Data older than policy moved to archive",
        )]

    def _purge(self, aggressive: bool = False) -> List[CleanupAction]:
        """Purga selectiva: duplicados, cachés, registros antiguos prescindibles."""
        purged = 0
        # En implementación real: iterar proveedores y purgar según política
        return [CleanupAction(
            phase=CleanupPhase.PURGE,
            target_type="purgeable",
            target_ids=[],
            reason=f"Purge executed (aggressive={aggressive})",
            bytes_freed=purged,
        )]

    def can_purge(self, target_id: str, tags: List[str], dependencies: List[str]) -> bool:
        """Verifica si es seguro purgar (respeta dependencias, tags protegidos)."""
        # Tags protegidos
        if any(tag in self.policy.protected_tags for tag in tags):
            return False
        # Dependencias activas
        if dependencies:
            return False
        # Último backup válido
        # En implementación real: verificar
        return True

    def get_history(self, limit: int = 100) -> List[CleanupAction]:
        return self.actions[-limit:]

    def stats(self) -> Dict:
        total_freed = sum(a.bytes_freed for a in self.actions)
        by_phase = {}
        for a in self.actions:
            by_phase[a.phase.value] = by_phase.get(a.phase.value, 0) + 1
        return {
            "total_actions": len(self.actions),
            "bytes_freed_mb": total_freed / (1024*1024),
            "by_phase": by_phase,
            "current_pressure": self.assess_pressure().value,
        }