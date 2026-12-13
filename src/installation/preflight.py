"""
Preflight Checks - Verificaciones previas a la instalación
Basado en §25 (Etapa 4) y §10 (Infraestructura)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import platform
import subprocess
import shutil
import socket
import psutil
import sys
import os
import json
import time
from pathlib import Path


class CheckStatus(Enum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    SKIP = "skip"


@dataclass
class PreflightCheck:
    """Resultado de una verificación individual."""
    check_id: str
    name: str
    description: str
    status: CheckStatus
    message: str = ""
    details: Dict = field(default_factory=dict)
    remediation: str = ""
    duration_ms: float = 0.0


@dataclass
class PreflightResult:
    """Resultado completo de preflight checks."""
    overall_status: CheckStatus
    checks: List[PreflightCheck]
    started_at: float
    completed_at: float
    duration_ms: float
    summary: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "overall_status": self.overall_status.value,
            "duration_ms": self.duration_ms,
            "summary": self.summary,
            "checks": [
                {
                    "check_id": c.check_id,
                    "name": c.name,
                    "status": c.status.value,
                    "message": c.message,
                    "details": c.details,
                    "remediation": c.remediation,
                    "duration_ms": c.duration_ms,
                }
                for c in self.checks
            ],
        }


class PreflightChecker:
    """
    Verificador de preflight checks para instalación.
    Ejecuta todas las validaciones necesarias antes de instalar.
    """

    def __init__(self, config: Dict = None):
        self.config = config or {}
        self.checks: List[PreflightCheck] = []
        self._register_default_checks()

    def _register_default_checks(self):
        """Registra checks por defecto."""
        self.checks = [
            # Sistema
            PreflightCheck(
                check_id="os_check",
                name="Sistema Operativo",
                description="Verifica OS y arquitectura compatibles",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="arch_check",
                name="Arquitectura",
                description="Verifica arquitectura compatible (ARM64/AMD64)",
                status=CheckStatus.SKIP,
            ),
            # Hardware
            PreflightCheck(
                check_id="cpu_check",
                name="CPU",
                description="Verifica núcleos y arquitectura CPU",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="memory_check",
                name="Memoria RAM",
                description="Verifica RAM disponible (mínimo 4GB)",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="disk_check",
                name="Espacio en Disco",
                description="Verifica espacio libre (mínimo 10GB)",
                status=CheckStatus.SKIP,
            ),
            # Software
            PreflightCheck(
                check_id="docker_check",
                name="Docker/Containerd",
                description="Verifica Docker/containerd instalado y funcional",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="docker_version",
                name="Versión Docker",
                description="Verifica versión Docker >= 20.10",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="containerd_check",
                name="Containerd",
                description="Verifica containerd disponible",
                status=CheckStatus.SKIP,
            ),
            # Red
            PreflightCheck(
                check_id="port_80",
                name="Puerto 80",
                description="Verifica puerto 80 disponible (HTTP)",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="port_443",
                name="Puerto 443",
                description="Verifica puerto 443 disponible (HTTPS)",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="port_51820",
                name="Puerto 51820 (WireGuard)",
                description="Verifica puerto 51820 UDP disponible (NetBird)",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="port_6443",
                name="Puerto 6443 (K3s API)",
                description="Verifica puerto 6443 disponible (K3s API)",
                status=CheckStatus.SKIP,
            ),
            # Conectividad
            PreflightCheck(
                check_id="internet_check",
                name="Conectividad Internet",
                description="Verifica conectividad a Internet",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="docker_registry",
                name="Docker Registry",
                description="Verifica acceso a registry Docker (ghcr.io, docker.io)",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="netbird_api",
                name="NetBird API",
                description="Verifica conectividad a API NetBird",
                status=CheckStatus.SKIP,
            ),
            # Permisos
            PreflightCheck(
                check_id="root_check",
                name="Permisos Root/Sudo",
                description="Verifica permisos de administrador",
                status=CheckStatus.SKIP,
            ),
            PreflightCheck(
                check_id="docker_group",
                name="Grupo Docker",
                description="Verifica usuario en grupo docker",
                status=CheckStatus.SKIP,
            ),
        ]

    def run_check(self, check: PreflightCheck) -> PreflightCheck:
        """Ejecuta una verificación individual."""
        start = time.time()
        try:
            method_name = f"_check_{check.check_id}"
            if hasattr(self, method_name):
                getattr(self, method_name)(check)
            else:
                check.status = CheckStatus.SKIP
                check.message = "Check no implementado"
        except Exception as e:
            check.status = CheckStatus.FAIL
            check.message = f"Error en check: {str(e)}"
        finally:
            check.duration_ms = (time.time() - start) * 1000
        return check

    def run_all(self) -> PreflightResult:
        """Ejecuta todos los checks registrados."""
        started_at = time.time()
        results = []

        for check in self.checks:
            result = self.run_check(check)
            results.append(result)

        # Calcular estado general
        fail_count = sum(1 for c in results if c.status == CheckStatus.FAIL)
        warn_count = sum(1 for c in results if c.status == CheckStatus.WARN)
        pass_count = sum(1 for c in results if c.status == CheckStatus.PASS)

        if fail_count > 0:
            overall = CheckStatus.FAIL
        elif warn_count > 0:
            overall = CheckStatus.WARN
        else:
            overall = CheckStatus.PASS

        completed_at = time.time()

        summary = {
            "pass": pass_count,
            "warn": warn_count,
            "fail": fail_count,
            "skip": len(results) - pass_count - warn_count - fail_count,
            "total": len(results),
        }

        return PreflightResult(
            overall_status=overall,
            checks=results,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=(completed_at - started_at) * 1000,
            summary=summary,
        )

    # ===== Implementaciones de Checks =====

    # Sistema
    def _check_os_check(self, check: PreflightCheck):
        system = platform.system()
        release = platform.release()
        check.details = {"system": system, "release": release}

        supported = system in ["Linux", "Darwin"]
        if supported:
            check.status = CheckStatus.PASS
            check.message = f"OS compatible: {system} {release}"
        else:
            check.status = CheckStatus.FAIL
            check.message = f"OS no soportado: {system}"
            check.remediation = "Usar Linux (Ubuntu 22.04+, Debian 12+, Fedora 38+) o macOS 13+"

    def _check_arch_check(self, check: PreflightCheck):
        arch = platform.machine()
        check.details = {"architecture": arch}

        supported = arch in ["x86_64", "amd64", "aarch64", "arm64"]
        if supported:
            check.status = CheckStatus.PASS
            check.message = f"Arquitectura compatible: {arch}"
        else:
            check.status = CheckStatus.FAIL
            check.message = f"Arquitectura no soportada: {arch}"
            check.remediation = "Usar hardware x86_64 o ARM64"

    # Hardware
    def _check_cpu_check(self, check: PreflightCheck):
        cpu_count = psutil.cpu_count(logical=True)
        cpu_freq = psutil.cpu_freq()
        check.details = {
            "logical_cores": cpu_count,
            "physical_cores": psutil.cpu_count(logical=False),
            "max_freq_mhz": cpu_freq.max if cpu_freq else None,
        }

        if cpu_count >= 2:
            check.status = CheckStatus.PASS
            check.message = f"CPU OK: {cpu_count} núcleos lógicos"
        else:
            check.status = CheckStatus.WARN
            check.message = f"CPU limitada: {cpu_count} núcleos (recomendado 4+)"
            check.remediation = "Usar hardware con 4+ núcleos para mejor rendimiento"

    def _check_memory_check(self, check: PreflightCheck):
        mem = psutil.virtual_memory()
        total_gb = mem.total / (1024**3)
        available_gb = mem.available / (1024**3)
        check.details = {
            "total_gb": round(total_gb, 2),
            "available_gb": round(available_gb, 2),
            "used_percent": mem.percent,
        }

        if total_gb >= 4:
            check.status = CheckStatus.PASS
            check.message = f"RAM OK: {total_gb:.1f} GB total ({available_gb:.1f} GB disponible)"
        elif total_gb >= 2:
            check.status = CheckStatus.WARN
            check.message = f"RAM limitada: {total_gb:.1f} GB (mínimo 4GB recomendado)"
            check.remediation = "Aumentar RAM a 8GB+ para mejor rendimiento"
        else:
            check.status = CheckStatus.FAIL
            check.message = f"RAM insuficiente: {total_gb:.1f} GB (mínimo 4GB requerido)"
            check.remediation = "Aumentar RAM a mínimo 4GB"

    def _check_disk_check(self, check: PreflightCheck):
        # Verificar disco raíz y directorio de instalación
        root = psutil.disk_usage('/')
        free_gb = root.free / (1024**3)
        total_gb = root.total / (1024**3)
        check.details = {
            "total_gb": round(total_gb, 2),
            "free_gb": round(free_gb, 2),
            "used_percent": round((root.used / root.total) * 100, 1),
        }

        if free_gb >= 10:
            check.status = CheckStatus.PASS
            check.message = f"Disco OK: {free_gb:.1f} GB libres de {total_gb:.1f} GB"
        elif free_gb >= 5:
            check.status = CheckStatus.WARN
            check.message = f"Espacio limitado: {free_gb:.1f} GB libres (recomendado 10GB+)"
            check.remediation = "Liberar espacio o agregar almacenamiento"
        else:
            check.status = CheckStatus.FAIL
            check.message = f"Espacio insuficiente: {free_gb:.1f} GB libres (mínimo 10GB requerido)"
            check.remediation = "Liberar espacio o agregar disco adicional"

    # Software
    def _check_docker_check(self, check: PreflightCheck):
        docker_path = shutil.which("docker")
        if not docker_path:
            check.status = CheckStatus.FAIL
            check.message = "Docker no instalado"
            check.remediation = "Instalar Docker: https://docs.docker.com/engine/install/"
            return

        try:
            result = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                                  capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                version = result.stdout.strip()
                check.details = {"version": version, "path": docker_path}
                check.status = CheckStatus.PASS
                check.message = f"Docker OK: {version}"
            else:
                check.status = CheckStatus.FAIL
                check.message = "Docker instalado pero no responde"
        except Exception as e:
            check.status = CheckStatus.FAIL
            check.message = f"Error verificando Docker: {e}"

    def _check_docker_version(self, check: PreflightCheck):
        try:
            result = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                                  capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                version_str = result.stdout.strip()
                check.details = {"version": version_str}

                # Parsear versión (ej: "24.0.7" -> (24, 0, 7))
                parts = version_str.split('.')
                major = int(parts[0]) if parts else 0

                if major >= 20:
                    check.status = CheckStatus.PASS
                    check.message = f"Versión Docker OK: {version_str}"
                else:
                    check.status = CheckStatus.WARN
                    check.message = f"Versión Docker antigua: {version_str} (recomendado 20.10+)"
                    check.remediation = "Actualizar Docker a 20.10+"
            else:
                check.status = CheckStatus.FAIL
                check.message = "No se pudo obtener versión Docker"
        except Exception as e:
            check.status = CheckStatus.FAIL
            check.message = f"Error obteniendo versión: {e}"

    def _check_containerd_check(self, check: PreflightCheck):
        # Verificar containerd
        containerd_path = shutil.which("containerd")
        if containerd_path:
            try:
                result = subprocess.run(["containerd", "--version"],
                                      capture_output=True, text=True, timeout=5)
                if result.returncode == 0:
                    check.status = CheckStatus.PASS
                    check.message = f"containerd OK: {result.stdout.strip()}"
                    check.details = {"path": containerd_path, "version": result.stdout.strip()}
                else:
                    check.status = CheckStatus.WARN
                    check.message = "containerd instalado pero no responde"
            except Exception:
                check.status = CheckStatus.WARN
                check.message = "containerd instalado pero error al verificar"
        else:
            check.status = CheckStatus.WARN
            check.message = "containerd no encontrado (opcional, Docker lo incluye)"
            check.remediation = "Instalar containerd si no usa Docker: https://containerd.io/docs/getting-started/"

    # Red - Puertos
    def _check_port(self, port: int, protocol: str = "tcp") -> bool:
        """Verifica si un puerto está disponible."""
        try:
            if protocol == "tcp":
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.settimeout(1)
                    return s.bind(("0.0.0.0", port)) == 0
            else:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.settimeout(1)
                    return s.bind(("0.0.0.0", port)) == 0
        except OSError:
            return False

    def _check_port_80(self, check: PreflightCheck):
        available = self._check_port(80, "tcp")
        check.details = {"port": 80, "protocol": "tcp"}
        if available:
            check.status = CheckStatus.PASS
            check.message = "Puerto 80 disponible"
        else:
            check.status = CheckStatus.WARN
            check.message = "Puerto 80 ocupado (necesario para HTTP/ACME)"
            check.remediation = "Liberar puerto 80 o configurar proxy en otro puerto"

    def _check_port_443(self, check: PreflightCheck):
        available = self._check_port(443, "tcp")
        check.details = {"port": 443, "protocol": "tcp"}
        if available:
            check.status = CheckStatus.PASS
            check.message = "Puerto 443 disponible"
        else:
            check.status = CheckStatus.WARN
            check.message = "Puerto 443 ocupado (necesario para HTTPS/ACME)"
            check.remediation = "Liberar puerto 443 o configurar puerto alternativo"

    def _check_port_51820(self, check: PreflightCheck):
        available = self._check_port(51820, "udp")
        check.details = {"port": 51820, "protocol": "udp"}
        if available:
            check.status = CheckStatus.PASS
            check.message = "Puerto 51820 UDP disponible (WireGuard/NetBird)"
        else:
            check.status = CheckStatus.WARN
            check.message = "Puerto 51820 UDP ocupado (necesario para NetBird/WireGuard)"
            check.remediation = "Liberar puerto 51820 UDP"

    def _check_port_6443(self, check: PreflightCheck):
        available = self._check_port(6443, "tcp")
        check.details = {"port": 6443, "protocol": "tcp"}
        if available:
            check.status = CheckStatus.PASS
            check.message = "Puerto 6443 disponible (K3s API)"
        else:
            check.status = CheckStatus.WARN
            check.message = "Puerto 6443 ocupado (necesario para K3s API)"
            check.remediation = "Liberar puerto 6443 o usar puerto alternativo"

    # Conectividad
    def _check_internet_check(self, check: PreflightCheck):
        test_hosts = ["8.8.8.8", "1.1.1.1", "google.com"]
        connected = False
        for host in test_hosts:
            try:
                socket.create_connection((host, 53), timeout=3)
                connected = True
                break
            except OSError:
                continue

        check.details = {"tested_hosts": test_hosts}
        if connected:
            check.status = CheckStatus.PASS
            check.message = "Conectividad a Internet OK"
        else:
            check.status = CheckStatus.FAIL
            check.message = "Sin conectividad a Internet"
            check.remediation = "Verificar conexión de red, DNS, firewall"

    def _check_docker_registry(self, check: PreflightCheck):
        registries = ["registry-1.docker.io", "ghcr.io", "quay.io"]
        accessible = []
        for reg in registries:
            try:
                socket.create_connection((reg, 443), timeout=5)
                accessible.append(reg)
            except OSError:
                pass

        check.details = {"tested_registries": registries, "accessible": accessible}
        if accessible:
            check.status = CheckStatus.PASS
            check.message = f"Registries accesibles: {', '.join(accessible)}"
        else:
            check.status = CheckStatus.FAIL
            check.message = "Ningún registry Docker accesible"
            check.remediation = "Verificar conectividad, DNS, firewall, proxy"

    def _check_netbird_api(self, check: PreflightCheck):
        try:
            socket.create_connection(("api.netbird.io", 443), timeout=5)
            check.status = CheckStatus.PASS
            check.message = "NetBird API accesible"
        except OSError:
            check.status = CheckStatus.WARN
            check.message = "NetBird API no accesible (afecta funcionalidad de red)"
            check.remediation = "Verificar conectividad, firewall, DNS"

    # Permisos
    def _check_root_check(self, check: PreflightCheck):
        is_root = os.geteuid() == 0
        check.details = {"euid": os.geteuid(), "is_root": is_root}

        if is_root:
            check.status = CheckStatus.PASS
            check.message = "Ejecutando como root"
        else:
            # Verificar sudo
            try:
                subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=5)
                check.status = CheckStatus.PASS
                check.message = "Usuario con sudo sin contraseña"
            except subprocess.CalledProcessError:
                check.status = CheckStatus.WARN
                check.message = "Sin root ni sudo sin contraseña (se requerirá contraseña)"
                check.remediation = "Configurar sudo sin contraseña o ejecutar como root"

    def _check_docker_group(self, check: PreflightCheck):
        import grp
        try:
            docker_group = grp.getgrnam("docker")
            in_group = os.geteuid() == 0 or os.getuid() in docker_group.gr_mem
            check.details = {"in_docker_group": in_group}
            if in_group:
                check.status = CheckStatus.PASS
                check.message = "Usuario en grupo docker"
            else:
                check.status = CheckStatus.WARN
                check.message = "Usuario no en grupo docker (requerirá sudo para Docker)"
                check.remediation = "Ejecutar: sudo usermod -aG docker $USER && newgrp docker"
        except KeyError:
            check.status = CheckStatus.WARN
            check.message = "Grupo docker no existe"
            check.remediation = "Crear grupo docker: sudo groupadd docker"


def run_preflight(config: Dict = None) -> PreflightResult:
    """Función de conveniencia para ejecutar preflight checks."""
    checker = PreflightChecker(config)
    return checker.run_all()


if __name__ == "__main__":
    result = run_preflight()
    print(json.dumps(result.to_dict(), indent=2))
    sys.exit(0 if result.overall_status == CheckStatus.PASS else 1)