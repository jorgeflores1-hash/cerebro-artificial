"""
Sistema inmunológico: detección, cuarentena, recuperación (§6, §23.9).
"""

from .detector import AnomalyDetector, AnomalyType
from .quarantine import QuarantineManager
from .recovery import RecoveryManager, RecoveryLevel

__all__ = [
    "AnomalyDetector", "AnomalyType",
    "QuarantineManager",
    "RecoveryManager", "RecoveryLevel",
]