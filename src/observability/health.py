"""
Advanced Health Checks - Health checks avanzados para producción
Liveness, Readiness, Startup probes, dependency checks, degraded mode detection
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable, Awaitable
from enum import Enum
import time
import asyncio
import threading
import psutil
import socket
import sqlite3
import subprocess
import sys
import os
from pathlib import Path
from abc import ABC, abstractmethod
from datetime import datetime


class HealthStatus(Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class ProbeType(Enum):
    LIVENESS = "liveness"      # Process is alive
    READINESS = "readiness"    # Ready to serve traffic
    STARTUP = "startup"        # Startup completed


@dataclass
class HealthCheckResult:
    """Resultado de un health check individual."""
    name: str
    status: HealthStatus
    message: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0
    timestamp: float = field(default_factory=time.time)
    component: str = ""
    
    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "status": self.status.value,
            "message": self.message,
            "details": self.details,
            "latency_ms": self.latency_ms,
            "timestamp": datetime.fromtimestamp(self.timestamp).isoformat(),
            "component": self.component,
        }


@dataclass
class HealthReport:
    """Reporte completo de salud del sistema."""
    overall_status: HealthStatus
    checks: List[HealthCheckResult]
    timestamp: float = field(default_factory=time.time)
    uptime_seconds: float = 0.0
    version: str = ""
    environment: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "status": self.overall_status.value,
            "timestamp": datetime.fromtimestamp(self.timestamp).isoformat(),
            "uptime_seconds": self.uptime_seconds,
            "version": self.version,
            "environment": self.environment,
            "checks": [c.to_dict() for c in self.checks],
            "metadata": self.metadata,
        }
    
    @property
    def is_healthy(self) -> bool:
        return self.overall_status == HealthStatus.HEALTHY
    
    @property
    def is_degraded(self) -> bool:
        return self.overall_status == HealthStatus.DEGRADED
    
    @property
    def is_unhealthy(self) -> bool:
        return self.overall_status == HealthStatus.UNHEALTHY


class HealthCheck(ABC):
    """Base class para health checks."""
    
    def __init__(self, name: str, component: str = "", timeout: float = 5.0):
        self.name = name
        self.component = component
        self.timeout = timeout
    
    @abstractmethod
    def check(self) -> HealthCheckResult:
        """Ejecuta el health check."""
        pass
    
    def _create_result(self, status: HealthStatus, message: str = "", 
                       details: Dict = None, latency_ms: float = 0.0) -> HealthCheckResult:
        return HealthCheckResult(
            name=self.name,
            status=status,
            message=message,
            details=details or {},
            latency_ms=latency_ms,
            component=self.component,
        )


class LivenessCheck(HealthCheck):
    """Liveness probe - verifica que el proceso está vivo."""
    
    def __init__(self, name: str = "liveness", timeout: float = 1.0):
        super().__init__("liveness", "system", timeout)
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        # Simple check - if we can execute this, we're alive
        latency = (time.time() - start) * 1000
        return self._create_result(
            HealthStatus.HEALTHY,
            "Process is alive",
            latency_ms=latency,
        )


class ReadinessCheck(HealthCheck):
    """Readiness probe - verifica que el servicio está listo para tráfico."""
    
    def __init__(self, dependencies: List[HealthCheck] = None, timeout: float = 10.0):
        super().__init__("readiness", "application", timeout)
        self.dependencies = dependencies or []
    
    def add_dependency(self, check: HealthCheck):
        self.dependencies.append(check)
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        
        if not self.dependencies:
            return self._create_result(
                HealthStatus.HEALTHY,
                "No dependencies configured",
                latency_ms=(time.time() - start) * 1000,
            )
        
        # Check all dependencies
        results = []
        all_healthy = True
        
        for dep in self.dependencies:
            try:
                result = dep.check()
                results.append(result)
                if result.status != HealthStatus.HEALTHY:
                    all_healthy = False
            except Exception as e:
                all_healthy = False
                results.append(HealthCheckResult(
                    name=dep.name,
                    status=HealthStatus.UNHEALTHY,
                    message=f"Check failed: {e}",
                    component=dep.component,
                ))
        
        overall_status = HealthStatus.HEALTHY if all_healthy else HealthStatus.UNHEALTHY
        return self._create_result(
            overall_status,
            f"All dependencies healthy" if all_healthy else f"Some dependencies unhealthy",
            details={"dependencies": [r.to_dict() for r in results]},
            latency_ms=(time.time() - start) * 1000,
        )


class StartupCheck(HealthCheck):
    """Startup probe - verifica que la aplicación ha completado inicialización."""
    
    def __init__(self, init_checks: List[Callable[[], bool]] = None, 
                 timeout: float = 30.0, max_wait: float = 300.0):
        super().__init__("startup", "application", timeout)
        self.init_checks = init_checks or []
        self.max_wait = max_wait
        self._start_time = time.time()
    
    def add_check(self, check: Callable[[], bool]):
        self.init_checks.append(check)
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        
        # Check if we've exceeded max wait
        elapsed = time.time() - self._start_time
        if elapsed > self.max_wait:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"Startup timeout exceeded ({self.max_wait}s)",
                latency_ms=(time.time() - start) * 1000,
            )
        
        # Run all initialization checks
        all_passed = True
        failed_checks = []
        
        for check in self.init_checks:
            try:
                if not check():
                    all_passed = False
                    failed_checks.append("check_failed")
            except Exception as e:
                all_passed = False
                failed_checks.append(f"exception: {e}")
        
        if all_passed:
            return self._create_result(
                HealthStatus.HEALTHY,
                "Startup completed successfully",
                latency_ms=(time.time() - start) * 1000,
            )
        else:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"Startup checks failed: {', '.join(failed_checks)}",
                latency_ms=(time.time() - start) * 1000,
            )


# =========================================================================
# INFRASTRUCTURE HEALTH CHECKS
# =========================================================================

class DatabaseHealthCheck(HealthCheck):
    """Health check para bases de datos SQLite."""
    
    def __init__(self, db_path: str, name: str = "database", timeout: float = 5.0):
        super().__init__(name, "database", timeout)
        self.db_path = db_path
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        
        try:
            if not os.path.exists(self.db_path):
                return self._create_result(
                    HealthStatus.UNHEALTHY,
                    f"Database file not found: {self.db_path}",
                    latency_ms=(time.time() - start) * 1000,
                )
            
            conn = sqlite3.connect(self.db_path, timeout=self.timeout)
            cursor = conn.cursor()
            
            # Test basic query
            cursor.execute("SELECT 1")
            result = cursor.fetchone()
            
            # Get table count
            cursor.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'")
            table_count = cursor.fetchone()[0]
            
            # Get DB size
            db_size = os.path.getsize(self.db_path)
            
            conn.close()
            
            latency = (time.time() - start) * 1000
            
            if result[0] == 1:
                return self._create_result(
                    HealthStatus.HEALTHY,
                    f"Database OK ({table_count} tables, {db_size/1024:.1f} KB)",
                    details={"tables": table_count, "size_kb": db_size / 1024},
                    latency_ms=latency,
                )
            else:
                return self._create_result(
                    HealthStatus.UNHEALTHY,
                    "Database query failed",
                    latency_ms=latency,
                )
                
        except sqlite3.Error as e:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"Database error: {e}",
                latency_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"Unexpected error: {e}",
                latency_ms=(time.time() - start) * 1000,
            )


class DiskSpaceHealthCheck(HealthCheck):
    """Health check para espacio en disco."""
    
    def __init__(self, path: str = "/", name: str = "disk_space", 
                 warning_threshold: float = 0.8, critical_threshold: float = 0.95,
                 timeout: float = 5.0):
        super().__init__(name, "disk", timeout)
        self.path = path
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        
        try:
            usage = psutil.disk_usage(self.path)
            total_gb = usage.total / (1024**3)
            free_gb = usage.free / (1024**3)
            used_pct = usage.used / usage.total
            
            latency = (time.time() - start) * 1000
            
            if used_pct >= self.critical_threshold:
                status = HealthStatus.UNHEALTHY
                msg = f"Disk critical: {used_pct:.1%} used ({free_gb:.1f} GB free of {total_gb:.1f} GB)"
            elif used_pct >= self.warning_threshold:
                status = HealthStatus.DEGRADED
                msg = f"Disk warning: {used_pct:.1%} used ({free_gb:.1f} GB free of {total_gb:.1f} GB)"
            else:
                status = HealthStatus.HEALTHY
                msg = f"Disk OK: {used_pct:.1%} used ({free_gb:.1f} GB free of {total_gb:.1f} GB)"
            
            return self._create_result(
                status,
                msg,
                details={
                    "path": self.path,
                    "total_gb": round(total_gb, 2),
                    "free_gb": round(free_gb, 2),
                    "used_pct": round(used_pct * 100, 1),
                },
                latency_ms=(time.time() - start) * 1000,
            )
            
        except Exception as e:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"Disk check failed: {e}",
                latency_ms=(time.time() - start) * 1000,
            )


class MemoryHealthCheck(HealthCheck):
    """Health check para memoria."""
    
    def __init__(self, name: str = "memory", warning_threshold: float = 0.8, 
                 critical_threshold: float = 0.95, timeout: float = 2.0):
        super().__init__(name, "memory", timeout)
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        
        try:
            mem = psutil.virtual_memory()
            total_gb = mem.total / (1024**3)
            available_gb = mem.available / (1024**3)
            used_pct = mem.percent / 100
            
            latency = (time.time() - start) * 1000
            
            if used_pct >= self.critical_threshold:
                status = HealthStatus.UNHEALTHY
                msg = f"Memory critical: {used_pct:.1%} used ({available_gb:.1f} GB available of {total_gb:.1f} GB)"
            elif used_pct >= self.warning_threshold:
                status = HealthStatus.DEGRADED
                msg = f"Memory warning: {used_pct:.1%} used ({available_gb:.1f} GB available of {total_gb:.1f} GB)"
            else:
                status = HealthStatus.HEALTHY
                msg = f"Memory OK: {used_pct:.1%} used ({available_gb:.1f} GB available of {total_gb:.1f} GB)"
            
            return self._create_result(
                status,
                msg,
                details={
                    "total_gb": round(total_gb, 2),
                    "available_gb": round(available_gb, 2),
                    "used_pct": round(used_pct * 100, 1),
                },
                latency_ms=latency,
            )
            
        except Exception as e:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"Memory check failed: {e}",
                latency_ms=(time.time() - start) * 1000,
            )


class CPUHealthCheck(HealthCheck):
    """Health check para CPU."""
    
    def __init__(self, name: str = "cpu", warning_threshold: float = 0.8, 
                 critical_threshold: float = 0.95, timeout: float = 2.0):
        super().__init__(name, "cpu", timeout)
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        
        try:
            cpu_pct = psutil.cpu_percent(interval=0.1) / 100
            cpu_count = psutil.cpu_count()
            
            latency = (time.time() - start) * 1000
            
            if cpu_pct >= self.critical_threshold:
                status = HealthStatus.UNHEALTHY
                msg = f"CPU critical: {cpu_pct:.1%} used ({cpu_count} cores)"
            elif cpu_pct >= self.warning_threshold:
                status = HealthStatus.DEGRADED
                msg = f"CPU high: {cpu_pct:.1%} used ({cpu_count} cores)"
            else:
                status = HealthStatus.HEALTHY
                msg = f"CPU OK: {cpu_pct:.1%} used ({cpu_count} cores)"
            
            return self._create_result(
                status,
                msg,
                details={"cpu_count": cpu_count, "usage_pct": round(cpu_pct * 100, 1)},
                latency_ms=latency,
            )
            
        except Exception as e:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"CPU check failed: {e}",
                latency_ms=(time.time() - start) * 1000,
            )


class NetworkHealthCheck(HealthCheck):
    """Health check para conectividad de red."""
    
    def __init__(self, hosts: List[str] = None, name: str = "network", 
                 timeout: float = 5.0):
        super().__init__(name, "network", timeout)
        self.hosts = hosts or ["8.8.8.8:53", "1.1.1.1:53", "google.com:443"]
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        
        results = []
        all_ok = True
        
        for host_port in self.hosts:
            try:
                host, port = host_port.split(":")
                port = int(port)
                
                sock = socket.create_connection((host, port), timeout=2)
                sock.close()
                
                results.append({"host": host_port, "status": "ok"})
            except Exception as e:
                results.append({"host": host_port, "status": "failed", "error": str(e)})
                all_ok = False
        
        latency = (time.time() - start) * 1000
        
        if all_ok:
            return self._create_result(
                HealthStatus.HEALTHY,
                f"Network OK: {len(self.hosts)} hosts reachable",
                details={"checks": results},
                latency_ms=(time.time() - start) * 1000,
            )
        else:
            failed = [r for r in results if r["status"] == "failed"]
            return self._create_result(
                HealthStatus.DEGRADED if any(r["status"] == "ok" for r in results) else HealthStatus.UNHEALTHY,
                f"Network degraded: {len(failed)}/{len(results)} hosts failed",
                details={"checks": results},
                latency_ms=(time.time() - start) * 1000,
            )


class ProcessHealthCheck(HealthCheck):
    """Health check para procesos."""
    
    def __init__(self, name: str = "process", pid: int = None, 
                 timeout: float = 2.0):
        super().__init__(name, "process", timeout)
        self.pid = pid or os.getpid()
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        
        try:
            proc = psutil.Process(self.pid)
            
            # Check if process is running
            if not proc.is_running():
                return self._create_result(
                    HealthStatus.UNHEALTHY,
                    f"Process {self.pid} not running",
                    latency_ms=(time.time() - start) * 1000,
                )
            
            # Get memory and CPU
            mem_info = proc.memory_info()
            cpu_pct = proc.cpu_percent(interval=0.1)
            
            latency = (time.time() - start) * 1000
            
            return self._create_result(
                HealthStatus.HEALTHY,
                f"Process {self.pid} running",
                details={
                    "pid": self.pid,
                    "memory_mb": round(proc.memory_info().rss / (1024**2), 1),
                    "cpu_pct": cpu_pct,
                    "threads": proc.num_threads(),
                    "create_time": datetime.fromtimestamp(proc.create_time()).isoformat(),
                },
                latency_ms=latency,
            )
            
        except psutil.NoSuchProcess:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"Process {self.pid} not found",
                latency_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"Process check failed: {e}",
                latency_ms=(time.time() - start) * 1000,
            )


# =========================================================================
# EXTERNAL SERVICE HEALTH CHECKS
# =========================================================================

class HTTPHealthCheck(HealthCheck):
    """Health check para endpoints HTTP."""
    
    def __init__(self, url: str, name: str = "http", expected_status: int = 200,
                 timeout: float = 10.0, headers: Dict = None):
        super().__init__(name, "http", timeout)
        self.url = url
        self.expected_status = expected_status
        self.headers = headers or {}
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        
        try:
            import urllib.request
            
            req = urllib.request.Request(self.url, headers=self.headers)
            response = urllib.request.urlopen(req, timeout=self.timeout)
            
            latency = (time.time() - start) * 1000
            
            if response.status == self.expected_status:
                return self._create_result(
                    HealthStatus.HEALTHY,
                    f"HTTP {response.status} OK",
                    details={"url": self.url, "status": response.status},
                    latency_ms=latency,
                )
            else:
                return self._create_result(
                    HealthStatus.UNHEALTHY,
                    f"HTTP {response.status} (expected {self.expected_status})",
                    details={"url": self.url, "status": response.status, "expected": self.expected_status},
                    latency_ms=(time.time() - start) * 1000,
                )
                
        except urllib.error.HTTPError as e:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"HTTP {e.code}: {e.reason}",
                details={"url": self.url, "status": e.code},
                latency_ms=(time.time() - start) * 1000,
            )
        except Exception as e:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"Request failed: {e}",
                latency_ms=(time.time() - start) * 1000,
            )


class RedisHealthCheck(HealthCheck):
    """Health check para Redis."""
    
    def __init__(self, host: str = "localhost", port: int = 6379, 
                 password: str = None, name: str = "redis", timeout: float = 5.0):
        super().__init__(name, "redis", timeout)
        self.host = host
        self.port = port
        self.password = password
    
    def check(self) -> HealthCheckResult:
        start = time.time()
        
        try:
            import redis
            
            client = redis.Redis(
                host=self.host,
                port=self.port,
                password=self.password,
                socket_timeout=self.timeout,
                socket_connect_timeout=self.timeout,
            )
            
            # Ping
            result = client.ping()
            
            # Get info
            info = client.info("memory")
            used_memory = info.get("used_memory_human", "unknown")
            
            latency = (time.time() - start) * 1000
            
            if result:
                return self._create_result(
                    HealthStatus.HEALTHY,
                    f"Redis OK ({used_memory})",
                    details={"memory": info.get("used_memory_human", "unknown")},
                    latency_ms=(time.time() - start) * 1000,
                )
            else:
                return self._create_result(
                    HealthStatus.UNHEALTHY,
                    "Redis ping failed",
                    latency_ms=(time.time() - start) * 1000,
                )
                
        except Exception as e:
            return self._create_result(
                HealthStatus.UNHEALTHY,
                f"Redis check failed: {e}",
                latency_ms=(time.time() - start) * 1000,
            )


# =========================================================================
# HEALTH AGGREGATOR
# =========================================================================

class HealthAggregator:
    """Agregador de health checks para generar reportes consolidados."""
    
    def __init__(self, name: str = "system", version: str = "1.0.0", 
                 environment: str = "development"):
        self.name = name
        self.version = version
        self.environment = environment
        self._checks: Dict[str, HealthCheck] = {}
        self._startup_time = time.time()
        self._lock = threading.RLock()
    
    def add_check(self, check: HealthCheck):
        """Añade un health check."""
        with self._lock:
            self._checks[check.name] = check
    
    def remove_check(self, name: str) -> bool:
        with self._lock:
            if name in self._checks:
                del self._checks[name]
                return True
            return False
    
    def get_check(self, name: str) -> Optional[HealthCheck]:
        with self._lock:
            return self._checks.get(name)
    
    def list_checks(self) -> List[str]:
        with self._lock:
            return list(self._checks.keys())
    
    def run_check(self, name: str) -> Optional[HealthCheckResult]:
        """Ejecuta un check específico."""
        check = self.get_check(name)
        if not check:
            return None
        try:
            return check.check()
        except Exception as e:
            return HealthCheckResult(
                name=name,
                status=HealthStatus.UNHEALTHY,
                message=f"Check failed: {e}",
                latency_ms=0,
            )
    
    def run_all(self) -> HealthReport:
        """Ejecuta todos los checks y genera reporte."""
        start_time = time.time()
        
        with self._lock:
            checks = list(self._checks.values())
        
        results = []
        for check in checks:
            try:
                result = check.check()
                results.append(result)
            except Exception as e:
                results.append(HealthCheckResult(
                    name=check.name,
                    status=HealthStatus.UNHEALTHY,
                    message=f"Check failed: {e}",
                    component=check.component,
                ))
        
        # Determine overall status
        statuses = [r.status for r in results]
        
        if any(s == HealthStatus.UNHEALTHY for s in statuses):
            overall = HealthStatus.UNHEALTHY
        elif any(s == HealthStatus.DEGRADED for s in statuses):
            overall = HealthStatus.DEGRADED
        else:
            overall = HealthStatus.HEALTHY
        
        return HealthReport(
            overall_status=overall,
            checks=results,
            uptime_seconds=time.time() - self._startup_time,
            version="1.0.0",  # Would come from config
            environment="development",
            metadata={
                "total_checks": len(results),
                "healthy": sum(1 for r in results if r.status == HealthStatus.HEALTHY),
                "degraded": sum(1 for r in results if r.status == HealthStatus.DEGRADED),
                "unhealthy": sum(1 for r in results if r.status == HealthStatus.UNHEALTHY),
                "duration_ms": (time.time() - start_time) * 1000,
            },
        )
    
    def run_probe(self, probe_type: str) -> HealthReport:
        """Ejecuta checks específicos para un tipo de probe."""
        probe_checks = {
            "liveness": ["liveness"],
            "readiness": ["readiness", "database", "disk_space", "memory", "network"],
            "startup": ["startup"],
        }
        
        check_names = probe_checks.get(probe_type, [])
        
        with self._lock:
            checks = [self._checks[name] for name in check_names if name in self._checks]
        
        results = []
        for check in checks:
            try:
                result = check.check()
                results.append(result)
            except Exception as e:
                results.append(HealthCheckResult(
                    name=check.name,
                    status=HealthStatus.UNHEALTHY,
                    message=f"Check failed: {e}",
                    component=check.component,
                ))
        
        statuses = [r.status for r in results]
        
        if any(s == HealthStatus.UNHEALTHY for s in statuses):
            overall = HealthStatus.UNHEALTHY
        elif any(s == HealthStatus.DEGRADED for s in statuses):
            overall = HealthStatus.DEGRADED
        else:
            overall = HealthStatus.HEALTHY
        
        return HealthReport(
            overall_status=overall,
            checks=results,
            uptime_seconds=time.time() - self._startup_time,
            metadata={"probe_type": probe_type},
        )
    
    def get_liveness(self) -> HealthReport:
        return self.run_probe("liveness")
    
    def get_readiness(self) -> HealthReport:
        return self.run_probe("readiness")
    
    def get_startup(self) -> HealthReport:
        return self.run_probe("startup")


# =========================================================================
# FACTORY FUNCTIONS
# =========================================================================

def create_standard_health_aggregator(
    db_paths: List[str] = None,
    include_system: bool = True,
    include_network: bool = True,
    include_process: bool = True,
) -> HealthAggregator:
    """Crea un HealthAggregator con checks estándar."""
    
    aggregator = HealthAggregator()
    
    # Liveness
    aggregator.add_check(LivenessCheck())
    
    # System checks
    if include_system:
        aggregator.add_check(DiskSpaceHealthCheck())
        aggregator.add_check(MemoryHealthCheck())
        aggregator.add_check(CPUHealthCheck())
        aggregator.add_check(ProcessHealthCheck())
    
    # Database checks
    if db_paths:
        for i, db_path in enumerate(db_paths):
            aggregator.add_check(DatabaseHealthCheck(db_path, f"database_{i}"))
    
    # Network
    if include_network:
        aggregator.add_check(NetworkHealthCheck())
    
    # Process
    if include_process:
        aggregator.add_check(ProcessHealthCheck())
    
    return aggregator


def create_readiness_aggregator(
    db_paths: List[str] = None,
    external_services: List[Dict] = None,
) -> HealthAggregator:
    """Crea aggregator para readiness probe."""
    
    aggregator = HealthAggregator()
    
    # Liveness (basic)
    aggregator.add_check(LivenessCheck())
    
    # Databases
    if db_paths:
        for i, db_path in enumerate(db_paths):
            aggregator.add_check(DatabaseHealthCheck(db_path, f"database_{i}"))
    
    # External services
    if external_services:
        for svc in external_services:
            if svc["type"] == "http":
                aggregator.add_check(HTTPHealthCheck(
                    svc["url"], 
                    f"http_{svc.get('name', 'service')}",
                    svc.get("expected_status", 200)
                ))
            elif svc["type"] == "redis":
                aggregator.add_check(RedisHealthCheck(
                    svc.get("host", "localhost"),
                    svc.get("port", 6379),
                    svc.get("password"),
                    f"redis_{svc.get('name', 'redis')}"
                ))
    
    return aggregator


# =========================================================================
# DEMO
# =========================================================================

if __name__ == "__main__":
    # Demo
    aggregator = create_standard_health_aggregator(
        db_paths=["/tmp/test.db"],
        include_system=True,
        include_network=True,
        include_process=True,
    )
    
    # Add some custom checks
    aggregator.add_check(HTTPHealthCheck("http://localhost:8080/health", "api_health"))
    
    print("=== Full Health Check ===")
    report = aggregator.run_all()
    print(f"Overall: {report.overall_status.value}")
    print(f"Uptime: {report.uptime_seconds:.1f}s")
    for check in report.checks:
        print(f"  {check.name}: {check.status.value} - {check.message} ({check.latency_ms:.1f}ms)")
    
    print("\n=== Readiness Probe ===")
    readiness = aggregator.get_readiness()
    print(f"Ready: {readiness.is_healthy}")
    for check in readiness.checks:
        print(f"  {check.name}: {check.status.value}")
    
    print("\n=== Liveness Probe ===")
    liveness = aggregator.get_liveness()
    print(f"Alive: {liveness.is_healthy}")