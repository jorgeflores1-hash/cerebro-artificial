"""
Health Checks - Verificaciones de salud del sistema
Comprueba: SQLite, Gene Bank, NetBird, disco, memoria, CPU, red, artefactos, enrolamiento
"""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid
import psutil
import sqlite3
import socket
import shutil
import threading
import os
from pathlib import Path


class HealthStatus(Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


@dataclass
class ComponentHealth:
    """Salud de un componente individual."""
    component_id: str
    name: str
    status: HealthStatus
    message: str = ""
    details: Dict = field(default_factory=dict)
    checked_at: float = field(default_factory=time.time)
    latency_ms: float = 0.0

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["status"] = self.status.value
        return d


@dataclass
class SystemHealth:
    """Salud general del sistema."""
    overall_status: HealthStatus
    components: List[ComponentHealth]
    checked_at: float = field(default_factory=time.time)
    uptime_seconds: float = 0.0
    details: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["overall_status"] = self.overall_status.value
        d["components"] = [c.to_dict() for c in self.components]
        return d

    def is_healthy(self) -> bool:
        return self.overall_status == HealthStatus.HEALTHY

    def is_degraded(self) -> bool:
        return self.overall_status == HealthStatus.DEGRADED

    def is_unhealthy(self) -> bool:
        return self.overall_status == HealthStatus.UNHEALTHY


class HealthChecker:
    """
    Verificador de salud del sistema.
    
    Checks disponibles:
    - sqlite: Base de datos SQLite
    - gene_bank: Gene Bank
    - netbird: Conectividad NetBird
    - disk_space: Espacio en disco
    - memory: Uso de memoria
    - cpu: Uso de CPU
    - network: Conectividad a Internet
    - artifacts: Artefactos verificados
    - enrollment: Sistema de enrolamiento
    """

    def __init__(self, 
                 brain=None,
                 db_paths: List[str] = None,
                 gene_bank=None,
                 netbird_auth=None,
                 artifact_manager=None,
                 enrollment_manager=None):
        self.brain = brain
        self.db_paths = db_paths or ["data/cerebro.db", "data/enrollment.db", "data/artifacts.db"]
        self.gene_bank = gene_bank
        self.netbird_auth = netbird_auth
        self.artifact_manager = artifact_manager
        self.enrollment_manager = enrollment_manager
        self.checks: Dict[str, Callable] = {}
        self.last_check: Optional[float] = None
        self._lock = threading.Lock()
        self._register_default_checks()

    def _register_default_checks(self):
        """Registra checks por defecto."""
        self.checks = {
            "sqlite": self._check_sqlite,
            "gene_bank": self._check_gene_bank,
            "netbird": self._check_netbird,
            "disk_space": self._check_disk_space,
            "memory": self._check_memory,
            "cpu": self._check_cpu,
            "network": self._check_network,
            "artifacts": self._check_artifacts,
            "enrollment": self._check_enrollment,
        }

    def register_check(self, component_id: str, check_fn: Callable, name: str = None):
        """Registra un check personalizado."""
        self.checks[component_id] = check_fn
        if name:
            # El check_fn debe retornar ComponentHealth con el nombre correcto
            pass

    def check_all(self) -> SystemHealth:
        """Ejecuta todos los health checks."""
        with self._lock:
            start = time.time()
            components = []

            for check_id, check_fn in self.checks.items():
                check_start = time.time()
                try:
                    component = check_fn()
                    component.latency_ms = (time.time() - check_start) * 1000
                    component.component_id = check_id
                except Exception as e:
                    component = ComponentHealth(
                        component_id=check_id,
                        name=check_id.replace("_", " ").title(),
                        status=HealthStatus.UNHEALTHY,
                        message=f"Check failed: {e}",
                        latency_ms=(time.time() - check_start) * 1000,
                    )
                components.append(component)

            # Determinar estado general
            unhealthy = sum(1 for c in components if c.status == HealthStatus.UNHEALTHY)
            degraded = sum(1 for c in components if c.status == HealthStatus.DEGRADED)

            if unhealthy > 0:
                overall = HealthStatus.UNHEALTHY
            elif degraded > 0:
                overall = HealthStatus.DEGRADED
            else:
                overall = HealthStatus.HEALTHY

            self.last_check = time.time()
            return SystemHealth(
                overall_status=overall,
                components=components,
                uptime_seconds=time.time() - psutil.boot_time(),
                details={"check_duration_ms": (time.time() - start) * 1000},
            )

    def check_component(self, component_id: str) -> Optional[ComponentHealth]:
        """Verifica un componente específico."""
        if component_id not in self.checks:
            return None
        try:
            start = time.time()
            component = self.checks[component_id]()
            component.latency_ms = (time.time() - start) * 1000
            component.component_id = component_id
            return component
        except Exception as e:
            return ComponentHealth(
                component_id=component_id,
                name=component_id.replace("_", " ").title(),
                status=HealthStatus.UNHEALTHY,
                message=f"Check failed: {e}",
            )

    def get_component_names(self) -> List[str]:
        """Retorna lista de nombres de componentes disponibles."""
        return list(self.checks.keys())

    # ===== CHECKS INDIVIDUALES =====

    def _check_sqlite(self) -> ComponentHealth:
        """Verifica bases de datos SQLite."""
        start = time.time()
        details = {"databases": []}
        all_healthy = True
        
        for db_path in self.db_paths:
            db_status = "healthy"
            db_msg = ""
            try:
                if os.path.exists(db_path):
                    conn = sqlite3.connect(db_path, timeout=5)
                    conn.execute("SELECT 1")
                    cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                    tables = cursor.fetchall()
                    conn.close()
                    db_msg = f"OK ({len(tables)} tablas)"
                else:
                    db_status = "degraded"
                    db_msg = "Archivo no existe"
                    all_healthy = False
            except Exception as e:
                db_status = "unhealthy"
                db_msg = f"Error: {e}"
                all_healthy = False
            
            details["databases"].append({
                "path": db_path,
                "status": db_status,
                "message": db_msg,
            })
        
        overall_status = HealthStatus.HEALTHY if all_healthy else HealthStatus.DEGRADED
        msg = "Todas las BD OK" if all_healthy else "Algunas BD con problemas"
        
        return ComponentHealth(
            component_id="sqlite",
            name="SQLite Databases",
            status=overall_status,
            message=msg,
            details=details,
            latency_ms=(time.time() - start) * 1000,
        )

    def _check_gene_bank(self) -> ComponentHealth:
        """Verifica Gene Bank."""
        start = time.time()
        if self.gene_bank is None:
            return ComponentHealth(
                component_id="gene_bank",
                name="Gene Bank",
                status=HealthStatus.UNKNOWN,
                message="Gene Bank no configurado",
                latency_ms=(time.time() - start) * 1000,
            )
        
        try:
            # Verificar que el gene bank responde
            stats = self.gene_bank.get_stats() if hasattr(self.gene_bank, 'get_stats') else {}
            return ComponentHealth(
                component_id="gene_bank",
                name="Gene Bank",
                status=HealthStatus.HEALTHY,
                message="Gene Bank operativo",
                details=stats,
                latency_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return ComponentHealth(
                component_id="gene_bank",
                name="Gene Bank",
                status=HealthStatus.UNHEALTHY,
                message=f"Gene Bank error: {e}",
                latency_ms=(time.time() - start) * 1000,
            )

    def _check_netbird(self) -> ComponentHealth:
        """Verifica conectividad NetBird."""
        start = time.time()
        
        # Si hay netbird_auth, verificar estado de autenticación
        if self.netbird_auth:
            try:
                status = self.netbird_auth.get_status()
                if status.get("authenticated"):
                    return ComponentHealth(
                        component_id="netbird",
                        name="NetBird",
                        status=HealthStatus.HEALTHY,
                        message=f"Autenticado: {status.get('device_name', 'unknown')}",
                        details=status,
                        latency_ms=(time.time() - start) * 1000,
                    )
                else:
                    return ComponentHealth(
                        component_id="netbird",
                        name="NetBird",
                        status=HealthStatus.DEGRADED,
                        message="No autenticado",
                        details=status,
                        latency_ms=(time.time() - start) * 1000,
                    )
            except Exception as e:
                return ComponentHealth(
                    component_id="netbird",
                    name="NetBird",
                    status=HealthStatus.UNHEALTHY,
                    message=f"Error consultando estado: {e}",
                    latency_ms=(time.time() - start) * 1000,
                )
        
        # Fallback: verificar conectividad a API
        try:
            socket.create_connection(("api.netbird.io", 443), timeout=5)
            return ComponentHealth(
                component_id="netbird",
                name="NetBird Connectivity",
                status=HealthStatus.HEALTHY,
                message="NetBird API accesible",
                latency_ms=(time.time() - start) * 1000,
            )
        except Exception:
            return ComponentHealth(
                component_id="netbird",
                name="NetBird Connectivity",
                status=HealthStatus.DEGRADED,
                message="NetBird API no accesible",
                latency_ms=(time.time() - start) * 1000,
            )

    def _check_disk_space(self) -> ComponentHealth:
        """Verifica espacio en disco."""
        start = time.time()
        usage = shutil.disk_usage("/")
        free_gb = usage.free / (1024**3)
        total_gb = usage.total / (1024**3)
        used_percent = (usage.used / usage.total) * 100

        if free_gb >= 10 and used_percent < 85:
            status = HealthStatus.HEALTHY
            msg = f"Disco OK: {free_gb:.1f} GB libres ({used_percent:.1f}% usado)"
        elif free_gb >= 5 and used_percent < 95:
            status = HealthStatus.DEGRADED
            msg = f"Espacio bajo: {free_gb:.1f} GB libres ({used_percent:.1f}% usado)"
        else:
            status = HealthStatus.UNHEALTHY
            msg = f"Espacio crítico: {free_gb:.1f} GB libres ({used_percent:.1f}% usado)"

        return ComponentHealth(
            component_id="disk_space",
            name="Disk Space",
            status=status,
            message=msg,
            details={"free_gb": round(free_gb, 2), "total_gb": round(total_gb, 2), "used_percent": round(used_percent, 1)},
            latency_ms=(time.time() - start) * 1000,
        )

    def _check_memory(self) -> ComponentHealth:
        """Verifica uso de memoria."""
        start = time.time()
        mem = psutil.virtual_memory()
        used_percent = mem.percent
        available_gb = mem.available / (1024**3)
        total_gb = mem.total / (1024**3)

        if used_percent < 80:
            status = HealthStatus.HEALTHY
            msg = f"Memoria OK: {used_percent:.1f}% usada"
        elif used_percent < 90:
            status = HealthStatus.DEGRADED
            msg = f"Memoria alta: {used_percent:.1f}% usada"
        else:
            status = HealthStatus.UNHEALTHY
            msg = f"Memoria crítica: {used_percent:.1f}% usada"

        return ComponentHealth(
            component_id="memory",
            name="Memory",
            status=status,
            message=msg,
            details={
                "used_percent": round(used_percent, 1),
                "available_gb": round(available_gb, 2),
                "total_gb": round(total_gb, 2),
            },
            latency_ms=(time.time() - start) * 1000,
        )

    def _check_cpu(self) -> ComponentHealth:
        """Verifica uso de CPU."""
        start = time.time()
        cpu_percent = psutil.cpu_percent(interval=0.1)
        cpu_count = psutil.cpu_count()

        if cpu_percent < 80:
            status = HealthStatus.HEALTHY
            msg = f"CPU OK: {cpu_percent:.1f}%"
        elif cpu_percent < 90:
            status = HealthStatus.DEGRADED
            msg = f"CPU alta: {cpu_percent:.1f}%"
        else:
            status = HealthStatus.UNHEALTHY
            msg = f"CPU crítica: {cpu_percent:.1f}%"

        return ComponentHealth(
            component_id="cpu",
            name="CPU",
            status=status,
            message=msg,
            details={"cpu_percent": round(cpu_percent, 1), "cpu_count": cpu_count},
            latency_ms=(time.time() - start) * 1000,
        )

    def _check_network(self) -> ComponentHealth:
        """Verifica conectividad a Internet."""
        start = time.time()
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=3)
            return ComponentHealth(
                component_id="network",
                name="Network Connectivity",
                status=HealthStatus.HEALTHY,
                message="Conectividad a Internet OK",
                latency_ms=(time.time() - start) * 1000,
            )
        except Exception:
            return ComponentHealth(
                component_id="network",
                name="Network Connectivity",
                status=HealthStatus.UNHEALTHY,
                message="Sin conectividad a Internet",
                latency_ms=(time.time() - start) * 1000,
            )

    def _check_artifacts(self) -> ComponentHealth:
        """Verifica sistema de artefactos."""
        start = time.time()
        if self.artifact_manager is None:
            return ComponentHealth(
                component_id="artifacts",
                name="Artifacts",
                status=HealthStatus.UNKNOWN,
                message="Artifact Manager no configurado",
                latency_ms=(time.time() - start) * 1000,
            )
        
        try:
            artifacts = self.artifact_manager.list_artifacts()
            # Verificar integridad de algunos artefactos
            verified = 0
            failed = 0
            for artifact in artifacts[:5]:  # Verificar solo los primeros 5
                try:
                    if self.artifact_manager.verify_artifact_by_id(artifact.artifact_id):
                        verified += 1
                    else:
                        failed += 1
                except Exception:
                    failed += 1
            
            if failed == 0 and len(artifacts) > 0:
                status = HealthStatus.HEALTHY
                msg = f"Artefactos OK: {verified} verificados"
            elif failed > 0:
                status = HealthStatus.DEGRADED
                msg = f"Artefactos: {verified} OK, {failed} fallaron"
            else:
                status = HealthStatus.HEALTHY
                msg = "Sin artefactos registrados"
            
            return ComponentHealth(
                component_id="artifacts",
                name="Artifacts",
                status=status,
                message=msg,
                details={"total": len(artifacts), "verified": verified, "failed": failed},
                latency_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return ComponentHealth(
                component_id="artifacts",
                name="Artifacts",
                status=HealthStatus.UNHEALTHY,
                message=f"Error: {e}",
                latency_ms=(time.time() - start) * 1000,
            )

    def _check_enrollment(self) -> ComponentHealth:
        """Verifica sistema de enrolamiento."""
        start = time.time()
        if self.enrollment_manager is None:
            return ComponentHealth(
                component_id="enrollment",
                name="Enrollment",
                status=HealthStatus.UNKNOWN,
                message="Enrollment Manager no configurado",
                latency_ms=(time.time() - start) * 1000,
            )
        
        try:
            enrollments = self.enrollment_manager.list_enrollments()
            enrolled = sum(1 for e in enrollments if e.status.value == "enrolled")
            pending = sum(1 for e in enrollments if e.status.value == "pending")
            revoked = sum(1 for e in enrollments if e.status.value == "revoked")
            
            return ComponentHealth(
                component_id="enrollment",
                name="Enrollment",
                status=HealthStatus.HEALTHY,
                message=f"Enrolamientos: {enrolled} activos, {pending} pendientes, {revoked} revocados",
                details={"total": len(enrollments), "enrolled": enrolled, "pending": pending, "revoked": revoked},
                latency_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return ComponentHealth(
                component_id="enrollment",
                name="Enrollment",
                status=HealthStatus.UNHEALTHY,
                message=f"Error: {e}",
                latency_ms=(time.time() - start) * 1000,
            )


def create_health_checker(**kwargs) -> HealthChecker:
    """Factory para crear HealthChecker."""
    return HealthChecker(**kwargs)


if __name__ == "__main__":
    # Demo básico
    checker = HealthChecker()
    health = checker.check_all()
    
    print(f"Estado general: {health.overall_status.value}")
    print(f"Uptime: {health.uptime_seconds:.0f}s")
    print()
    
    for comp in health.components:
        status_icon = "✓" if comp.status == HealthStatus.HEALTHY else "⚠" if comp.status == HealthStatus.DEGRADED else "✗"
        print(f"  {status_icon} {comp.name}: {comp.message} ({comp.latency_ms:.1f}ms)")