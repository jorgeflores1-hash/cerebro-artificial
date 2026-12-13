#!/usr/bin/env python3
"""
Cerebro Artificial - Instalador "Casi en un Clic"
Etapa 4: Instalación y Despliegue

Este script orquesta la instalación completa:
1. Preflight checks
2. Consentimiento y permisos
3. Autenticación NetBird
11. Enrolamiento seguro
12. Artefactos (Gen V1)
12. Health checks
12. Despliegue Docker/Helm
"""

import argparse
import sys
import os
import json
import subprocess
import time
import tempfile
import shutil
from pathlib import Path
from typing import Optional, Dict, List

# Añadir src al path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from installation.preflight import run_preflight, PreflightResult, CheckStatus
from installation.consent import ConsentManager, ConsentStatus
from installation.netbird_auth import NetBirdAuth, NetBirdConfig, AuthMethod
from installation.enrollment import EnrollmentManager, EnrollmentStatus
from installation.artifacts import ArtifactManager, ArtifactType
from installation.lifecycle import LifecycleManager, InstallationConfig, LifecycleAction
from installation.health import HealthChecker, create_health_checker, HealthStatus
from installation.cli import InstallationCLI

# Colores para output
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    WHITE = '\033[97m'
    RESET = '\033[0m'
    BOLD = '\033[1m'

def print_banner():
    """Imprime banner de bienvenida."""
    print(f"""
{Colors.CYAN}{Colors.BOLD}
╔═══════════════════════════════════════════════════════════════╗
║                                                              ║
║     🧠 CEREBRO ARTIFICIAL - INSTALADOR "CASI EN UN CLIC"     ║
║                                                              ║
║     Etapa 4: Instalación y Despliegue                        ║
║     Versión: 0.1.0-dev                                       ║
║                                                              ║
╚═══════════════════════════════════════════════════════════════╝
{Colors.RESET}
""")

def print_step(step: int, total: int, title: str):
    """Imprime paso de instalación."""
    print(f"\n{Colors.BLUE}{Colors.BOLD}[Paso {step}/{total}] {title}{Colors.RESET}")
    print(f"{Colors.CYAN}{'─' * 60}{Colors.RESET}")

def print_success(msg: str):
    print(f"{Colors.GREEN}✓ {msg}{Colors.RESET}")

def print_warning(msg: str):
    print(f"{Colors.YELLOW}⚠ {msg}{Colors.RESET}")

def print_error(msg: str):
    print(f"{Colors.RED}✗ {msg}{Colors.RESET}")

def print_info(msg: str):
    print(f"{Colors.BLUE}ℹ {msg}{Colors.RESET}")

def run_preflight_checks(skip: bool = False) -> bool:
    """Ejecuta preflight checks."""
    print_step(1, 7, "Preflight Checks")
    
    if skip:
        print_warning("Saltando preflight checks (--skip-preflight)")
        return True
    
    print_info("Ejecutando verificaciones previas...")
    
    result: PreflightResult = run_preflight()
    
    # Mostrar resumen
    for check in result.checks:
        status_icon = "✓" if check.status == CheckStatus.PASS else "⚠" if check.status == CheckStatus.WARN else "✗" if check.status == CheckStatus.FAIL else "⊘"
        color = Colors.GREEN if check.status == CheckStatus.PASS else Colors.YELLOW if check.status == CheckStatus.WARN else Colors.RED if check.status == CheckStatus.FAIL else Colors.CYAN
        print(f"  {color}{status_icon} {check.name}: {check.message}{Colors.RESET}")
        if check.remediation:
            print(f"    {Colors.YELLOW}→ {check.remediation}{Colors.RESET}")
    
    print(f"\n{Colors.BOLD}Resumen:{Colors.RESET} {Colors.GREEN}{result.summary['pass']} OK{Colors.RESET} | {Colors.YELLOW}{result.summary['warn']} WARN{Colors.RESET} | {Colors.RED}{result.summary['fail']} FAIL{Colors.RESET} | {Colors.CYAN}{result.summary['skip']} SKIP{Colors.RESET}")
    
    if result.overall_status == CheckStatus.FAIL:
        print_error("Preflight checks fallidos. Use --skip-preflight para omitir.")
        return False
    elif result.overall_status == CheckStatus.WARN:
        print_warning("Preflight checks con advertencias. Continuando...")
    
    print_success("Preflight checks completados")
    return True

def handle_consent(data_dir: str, auto_yes: bool = False) -> bool:
    """Maneja consentimiento y permisos."""
    print_step(2, 7, "Consentimiento y Permisos")
    
    consent_db_path = os.path.join(data_dir, "consent.db")
    consent_manager = ConsentManager(db_path=os.path.join(data_dir, "consent.db"))
    
    # Verificar si ya hay consentimiento
    existing = consent_manager.request_installation_consent("local-user")
    if existing and existing.status == ConsentStatus.GRANTED:
        print_success("Consentimiento ya otorgado previamente")
        return True
    
    if auto_yes:
        print_info("Auto-confirmando consentimiento (--yes)")
        consent_manager.grant_consent("local-user")
        print_success("Consentimiento auto-confirmado")
        return True
    
    print_info("Se requiere consentimiento para:")
    print("  • Almacenamiento de datos locales (SQLite)")
    print("  • Métricas de uso anónimas")
    print("  • Conectividad NetBird (VPN mesh)")
    print("  • Enrolamiento con claves ed25519")
    
    response = input(f"\n{Colors.BOLD}¿Acepta los términos? [s/N]: {Colors.RESET}").strip().lower()
    if response not in ('s', 'si', 'sí', 'y', 'yes'):
        print_error("Consentimiento requerido para continuar")
        return False
    
    # Registrar consentimiento
    consent_manager.grant_consent("local-user")
    
    print_success("Consentimiento registrado")
    return True

def handle_netbird_auth(data_dir: str, setup_key: Optional[str] = None) -> Optional[object]:
    """Maneja autenticación NetBird."""
    print_step(3, 7, "Autenticación NetBird")
    
    print_info("Configurando NetBird (VPN mesh)...")
    
    config = NetBirdConfig(
        api_url="https://api.netbird.io",
        token_storage_path=os.path.join(data_dir, "netbird", "tokens.json")
    )
    
    auth = NetBirdAuth(config)
    
    # Si hay setup key, usarla
    if setup_key:
        print_info("Autenticando con Setup Key...")
        if auth.authenticate_with_setup_key(setup_key):
            print_success("Autenticación con Setup Key exitosa")
            return auth
    
    # Intentar autenticación interactiva
    print_info("Iniciando autenticación interactiva (Device Code Flow)...")
    print_info("Se abrirá un navegador o se mostrará un código de dispositivo")
    
    try:
        success = auth.authenticate_interactive()
        if success:
            print_success("Autenticación interactiva exitosa")
            return auth
        else:
            print_warning("Autenticación interactiva fallida o cancelada")
    except Exception as e:
        print_warning(f"Error en autenticación interactiva: {e}")
    
    # Continuar sin NetBird
    print_warning("Continuando sin NetBird (modo local)")
    return None

def handle_enrollment(data_dir: str, netbird_auth=None) -> bool:
    """Maneja enrolamiento seguro."""
    print_step(4, 7, "Enrolamiento Seguro")
    
    from installation.enrollment import EnrollmentManager
    
    enrollment_manager = EnrollmentManager(
        db_path=os.path.join(data_dir, "enrollment.db")
    )
    
    print_info("Generando identidad única (ed25519)...")
    
    enrollment = enrollment_manager.create_enrollment(metadata={
        "installation": True,
        "timestamp": time.time()
    })
    
    print_success(f"Identidad generada: {enrollment.brain_id}")
    print_info(f"  Clave pública: {enrollment.identity.public_key[:32]}...")
    
    # Verificar
    if enrollment_manager.verify_enrollment(enrollment.enrollment_id):
        print_success("Verificación de identidad exitosa")
    else:
        print_warning("Verificación fallida")
    
    # Completar enrolamiento
    if enrollment_manager.complete_enrollment(enrollment.enrollment_id):
        print_success("Enrolamiento completado y registrado en Gene Bank")
    else:
        print_warning("No se pudo completar enrolamiento en Gene Bank")
    
    return True

def handle_artifacts(data_dir: str) -> bool:
    """Maneja artefactos (Gen V1)."""
    print_step(5, 7, "Artefactos (Gen V1)")
    
    from installation.artifacts import ArtifactManager, ArtifactType
    
    artifact_manager = ArtifactManager(
        storage_path=os.path.join(data_dir, "artifacts"),
        db_path=os.path.join(data_dir, "artifacts.db")
    )
    
    print_info("Generando par de claves ed25519...")
    private_key, public_key = ArtifactManager.generate_keypair()
    print_success(f"Claves generadas (ed25519)")
    
    print_info("Creando artefacto Gen V1 (Gene Bank)...")
    
    # Datos de Gene Bank de ejemplo
    gene_bank_data = {
        "version": 1,
        "genes": [],
        "families": [],
        "classes": [],
        "nodes": []
    }
    import json
    gene_bank_data = json.dumps(gene_bank_data, indent=2).encode('utf-8')
    
    artifact = ArtifactManager(os.path.join(data_dir, "artifacts"), 
                               os.path.join(data_dir, "artifacts.db")).register_gen_v1(
        gene_bank_data=gene_bank_data,
        name="gene_bank_initial",
        version="1.0",
        description="Gene Bank inicial",
        private_key=None  # Sin firmar por ahora
    )
    
    print_success(f"Artefacto Gen V1 creado: {artifact.artifact_id}")
    print_info(f"  SHA256: {artifact.sha256[:32]}...")
    print_info(f"  Firmado: {'Sí' if artifact.signature else 'No'}")
    
    # Verificar
    if ArtifactManager(os.path.join(data_dir, "artifacts"), 
                       os.path.join(data_dir, "artifacts.db")).verify_artifact_by_id(artifact.artifact_id):
        print_success("Verificación de integridad exitosa")
    
    return True

def deploy_docker(compose_file: str = "docker-compose.yml", 
                  prod: bool = False,
                  profiles: List[str] = None) -> bool:
    """Despliega con Docker Compose."""
    print_step(6, 7, "Despliegue Docker")
    
    # Verificar docker-compose
    if not shutil.which("docker-compose"):
        print_error("docker-compose no encontrado. Instale Docker Compose.")
        return False
    
    cmd = ["docker-compose", "-f", compose_file]
    if prod:
        cmd.extend(["-f", "docker-compose.prod.yml"])
    if profiles:
        for p in profiles:
            cmd.extend(["--profile", p])
    cmd.extend(["up", "-d"])
    
    print_info(f"Ejecutando: {' '.join(cmd)}")
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode == 0:
            print_success("Despliegue Docker Compose exitoso")
            return True
        else:
            print_error(f"Error en docker-compose: {result.stderr}")
            return False
    except subprocess.TimeoutExpired:
        print_error("Timeout en despliegue (>5 min)")
        return False
    except Exception as e:
        print_error(f"Error ejecutando docker-compose: {e}")
        return False

def run_health_checks(data_dir: str) -> bool:
    """Ejecuta health checks post-instalación."""
    print_step(7, 7, "Health Checks Post-Instalación")
    
    from installation.health import create_health_checker
    
    checker = create_health_checker(
        db_paths=[
            os.path.join(data_dir, "cerebro.db"),
            os.path.join(data_dir, "enrollment.db"),
            os.path.join(data_dir, "artifacts.db"),
            os.path.join(data_dir, "lifecycle.db"),
        ]
    )
    
    print_info("Ejecutando health checks...")
    health = checker.check_all()
    
    status_icon = {
        "healthy": "✓",
        "degraded": "⚠",
        "unhealthy": "✗",
        "unknown": "?"
    }
    
    for comp in health.components:
        icon = "✓" if comp.status.value == "healthy" else "⚠" if comp.status.value == "degraded" else "✗"
        color = Colors.GREEN if comp.status.value == "healthy" else Colors.YELLOW if comp.status.value == "degraded" else Colors.RED
        print(f"  {color}{icon} {comp.name}: {comp.message} ({comp.latency_ms:.1f}ms){Colors.RESET}")
    
    status_color = Colors.GREEN if health.overall_status == "healthy" else Colors.YELLOW if health.overall_status == "degraded" else Colors.RED
    print(f"\n{Colors.BOLD}Estado general:{Colors.RESET} {status_color}{health.overall_status.value.upper()}{Colors.RESET}")
    
    if health.overall_status != "healthy":
        print_warning("Sistema degradado. Revise componentes anteriores.")
        return False
    
    print_success("Health checks pasados")
    return True

def main():
    parser = argparse.ArgumentParser(
        description="Cerebro Artificial - Instalador 'Casi en un Clic'",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  python scripts/install.py                           # Instalación interactiva completa
  python scripts/install.py --skip-preflight          # Saltar preflight checks
  python scripts/install.py --setup-key SK-XXX        # Usar NetBird Setup Key
  python scripts/install.py --prod --profile monitoring  # Despliegue producción con monitoring
  python scripts/install.py --deploy-only             # Solo desplegar (asume instalado)
        """
    )
    
    parser.add_argument("--skip-preflight", action="store_true", help="Saltar preflight checks")
    parser.add_argument("--setup-key", type=str, help="NetBird Setup Key para autenticación de servicio")
    parser.add_argument("--install-data-dir", type=str, default="data", help="Directorio de datos")
    parser.add_argument("--prod", action="store_true", help="Despliegue producción (usa docker-compose.prod.yml)")
    parser.add_argument("--profile", action="append", help="Perfiles docker-compose (monitoring, cache, postgres, netbird)")
    parser.add_argument("--deploy-only", action="store_true", help="Solo desplegar (asume instalado)")
    parser.add_argument("--skip-netbird", action="store_true", help="Saltar configuración NetBird")
    parser.add_argument("--skip-enrollment", action="store_true", help="Saltar enrolamiento")
    parser.add_argument("--skip-artifacts", action="store_true", help="Saltar creación artefactos")
    parser.add_argument("--skip-health", action="store_true", help="Saltar health checks")
    parser.add_argument("--compose-file", type=str, default="docker-compose.yml", help="Archivo docker-compose base")
    parser.add_argument("--yes", "-y", action="store_true", help="Auto-confirmar todo")
    
    args = parser.parse_args()
    
    print_banner()
    
    # Verificar Python
    if sys.version_info < (3, 11):
        print_error("Se requiere Python 3.11+")
        return 1
    
    # Directorio de datos
    data_dir = os.path.abspath(args.install_data_dir)
    os.makedirs(data_dir, exist_ok=True)
    print_info(f"Directorio de datos: {data_dir}")
    
    # Paso 1: Preflight
    if not args.skip_preflight:
        if not run_preflight_checks(args.skip_preflight):
            return 1
    
    # Paso 2: Consentimiento
    if not handle_consent(args.install_data_dir, auto_yes=args.yes):
        return 1
    
    # Paso 3: NetBird
    netbird_auth = None
    if not args.skip_netbird:
        netbird_auth = handle_netbird_auth(args.install_data_dir, args.setup_key)
    else:
        print_warning("Saltando NetBird (--skip-netbird)")
    
    # Paso 4: Enrolamiento
    if not args.skip_enrollment:
        if not handle_enrollment(args.install_data_dir):
            return 1
    else:
        print_warning("Saltando enrolamiento (--skip-enrollment)")
    
    # Paso 5: Artefactos
    if not args.skip_artifacts:
        if not handle_artifacts(args.install_data_dir):
            return 1
    else:
        print_warning("Saltando artefactos (--skip-artifacts)")
    
    # Paso 6: Despliegue Docker
    if not args.deploy_only:
        profiles = args.profile or []
        if not deploy_docker(args.compose_file, args.prod, profiles):
            return 1
    else:
        print_warning("Saltando despliegue (--deploy-only)")
    
    # Paso 7: Health Checks
    if not args.skip_health:
        if not run_health_checks(args.install_data_dir):
            print_warning("Health checks fallidos, pero continuando...")
    
    print(f"""
{Colors.GREEN}{Colors.BOLD}
╔═══════════════════════════════════════════════════════════════╗
║                                                              ║
║     🎉 INSTALACIÓN COMPLETADA EXITOSAMENTE                    ║
║                                                              ║
║     Próximos pasos:                                           ║
║     • Acceder a API: http://localhost:8080                    ║
║     • Métricas Prometheus: http://localhost:9090              ║
║     • Grafana: http://localhost:3000 (admin/admin)            ║
║     • Health check: cerebro-install health                    ║
║     • Logs: docker-compose logs -f cerebro                    ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
{Colors.RESET}
""")
    
    return 0

if __name__ == "__main__":
    import argparse
    import time
    import subprocess
    
    sys.exit(main())