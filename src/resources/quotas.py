"""
Gestión de cuotas: dinero, CPU, RAM, disco, BD, latencia, red, tokens, tiempo.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from enum import Enum
import time


class QuotaType(Enum):
    MONEY = "money"              # CLP
    CPU_SECONDS = "cpu_seconds"
    RAM_MB = "ram_mb"
    DISK_MB = "disk_mb"
    DB_OPS = "db_ops"
    LATENCY_MS = "latency_ms"
    NETWORK_MB = "network_mb"
    TOKENS = "tokens"            # LLM tokens
    API_CALLS = "api_calls"
    STUDENT_TIME_MIN = "student_time_min"


@dataclass
class Quota:
    """Cuota individual con límite y uso actual."""
    quota_type: QuotaType
    limit: float
    used: float = 0.0
    period: str = "daily"  # daily, weekly, monthly, total
    reset_at: float = 0.0
    alert_threshold: float = 0.8  # Alertar al 80%
    hard_limit: bool = True       # Si True, bloquea al llegar al límite

    def is_exceeded(self) -> bool:
        return self.used >= self.limit

    def is_near_limit(self) -> bool:
        return self.used >= self.limit * self.alert_threshold

    def remaining(self) -> float:
        return max(0, self.limit - self.used)

    def usage_pct(self) -> float:
        return self.used / self.limit if self.limit > 0 else 0


class QuotaManager:
    """
    Gestor de cuotas multidimensionales.
    Separa límites de dinero, CPU, RAM, disco, BD, latencia, red, tokens, tiempo.
    """

    def __init__(self):
        self.quotas: Dict[QuotaType, Quota] = {}
        self.history: List[Dict] = []

    def set_quota(self, quota: Quota):
        self.quotas[quota.quota_type] = quota

    def get_quota(self, qtype: QuotaType) -> Optional[Quota]:
        return self.quotas.get(qtype)

    def consume(self, qtype: QuotaType, amount: float) -> bool:
        """Consume cuota. Retorna False si excede límite hard."""
        if qtype not in self.quotas:
            return True  # Sin límite = permitido

        quota = self.quotas[qtype]
        if quota.hard_limit and quota.used + amount > quota.limit:
            return False

        quota.used += amount
        self.history.append({
            "timestamp": time.time(),
            "type": qtype.value,
            "amount": amount,
            "used": quota.used,
            "limit": quota.limit,
        })
        return True

    def check_all(self) -> Dict[QuotaType, bool]:
        """Verifica todas las cuotas. Retorna dict tipo -> ok."""
        return {qt: not q.is_exceeded() for qt, q in self.quotas.items()}

    def get_alerts(self) -> List[Dict]:
        """Obtiene cuotas cerca del límite."""
        alerts = []
        for qt, q in self.quotas.items():
            if q.is_near_limit() and not q.is_exceeded():
                alerts.append({
                    "type": qt.value,
                    "usage_pct": q.usage_pct(),
                    "remaining": q.remaining(),
                    "limit": q.limit,
                })
        return alerts

    def reset_period(self, qtype: QuotaType):
        """Resetea cuota periódica."""
        if qtype in self.quotas:
            self.quotas[qtype].used = 0.0
            self.quotas[qtype].reset_at = time.time()

    def get_status(self) -> Dict:
        return {
            qt.value: {
                "limit": q.limit,
                "used": q.used,
                "remaining": q.remaining(),
                "usage_pct": q.usage_pct(),
                "exceeded": q.is_exceeded(),
                "near_limit": q.is_near_limit(),
            }
            for qt, q in self.quotas.items()
        }

    # Configuración inicial $0 CLP
    @classmethod
    def create_zero_budget(cls) -> "QuotaManager":
        mgr = cls()
        mgr.set_quota(Quota(QuotaType.MONEY, 0, 0, "total", hard_limit=True))
        mgr.set_quota(Quota(QuotaType.CPU_SECONDS, 3600, 0, "daily"))  # 1h CPU/día
        mgr.set_quota(Quota(QuotaType.RAM_MB, 4096, 0, "concurrent", hard_limit=False))  # 4GB concurrentes
        mgr.set_quota(Quota(QuotaType.DISK_MB, 1024, 0, "total"))  # 1GB checkpoints
        mgr.set_quota(Quota(QuotaType.TOKENS, 0, 0, "daily", hard_limit=True))  # Sin API por defecto
        mgr.set_quota(Quota(QuotaType.API_CALLS, 0, 0, "daily", hard_limit=True))
        mgr.set_quota(Quota(QuotaType.STUDENT_TIME_MIN, 180, 0, "daily"))  # 3h estudio/día
        return mgr