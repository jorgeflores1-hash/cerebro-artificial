#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Cerebro Artificial - Instalador Universal Cross-Platform
Funciona en Windows, macOS, Linux con un solo archivo.
Uso: python install.py
"""

import os
import sys
import subprocess
import platform
import shutil
import urllib.request
import tempfile
import time
import json
import webbrowser
from pathlib import Path
from typing import Optional, Tuple, List

# ============================================================
# CONFIGURACIÓN
# ============================================================

REPO_URL = "https://github.com/jorgeflores1-hash/cerebro-artificial"
REPO_BRANCH = "main"
BASE_URL = f"{REPO_URL}/raw/{REPO_BRANCH}"

# URLs de archivos necesarios
FILE_URLS = {
    "docker-compose.prod.yml": f"{BASE_URL}/docker-compose.prod.yml",
    ".env.example": f"{BASE_URL}/.env.example",
    "Dockerfile": f"{BASE_URL}/Dockerfile",
    "Dockerfile.admin-console": f"{BASE_URL}/Dockerfile.admin-console",
    "Dockerfile.tempo": f"{BASE_URL}/Dockerfile.tempo",
    "pyproject.toml": f"{BASE_URL}/pyproject.toml",
    "nginx/nginx.conf": f"{BASE_URL}/nginx/nginx.conf",
    "monitoring/prometheus.yml": f"{BASE_URL}/monitoring/prometheus.yml",
    "monitoring/alertmanager.yml": f"{BASE_URL}/monitoring/alertmanager.yml",
    "monitoring/loki/local-config.yaml": f"{BASE_URL}/monitoring/loki/local-config.yaml",
    "monitoring/tempo.yaml": f"{BASE_URL}/monitoring/tempo.yaml",
    "monitoring/grafana/datasources/datasources.yml": f"{BASE_URL}/monitoring/grafana/datasources/datasources.yml",
    "sql/init.sql": f"{BASE_URL}/sql/init.sql",
}

# Servicios que se levantan
SERVICES = [
    ("cerebro", "http://localhost:8080/health", "Cerebro API"),
    ("admin-console", "https://localhost:8443/api/health", "Admin Console"),
    ("grafana", "http://localhost:3000/api/health", "Grafana"),
    ("prometheus", "http://localhost:9090/-/healthy", "Prometheus"),
    ("ollama", "http://localhost:11434/api/tags", "Ollama LLM"),
]

# ============================================================
# UTILIDADES
# ============================================================

class Colors:
    """Colores ANSI cross-platform"""
    if platform.system() == "Windows":
        # En Windows usar colorama si está disponible, sino sin colores
        try:
            import colorama
            colorama.init()
            GREEN = colorama.Fore.GREEN
            YELLOW = colorama.Fore.YELLOW
            BLUE = colorama.Fore.BLUE
            RED = colorama.Fore.RED
            CYAN = colorama.Fore.CYAN
            RESET = colorama.Style.RESET_ALL
            BOLD = colorama.Style.BRIGHT
        except ImportError:
            GREEN = YELLOW = BLUE = RED = CYAN = RESET = BOLD = ""
    else:
        GREEN = "\033[92m"
        YELLOW = "\033[93m"
        BLUE = "\033[94m"
        RED = "\033[91m"
        CYAN = "\033[96m"
        RESET = "\033[0m"
        BOLD = "\033[1m"

def log(msg: str, level: str = "info"):
    """Log con colores"""
    prefix = {
        "info": f"{Colors.BLUE}[INFO]{Colors.RESET}",
        "success": f"{Colors.GREEN}[OK]{Colors.RESET}",
        "warn": f"{Colors.YELLOW}[WARN]{Colors.RESET}",
        "error": f"{Colors.RED}[ERROR]{Colors.RESET}",
        "step": f"{Colors.CYAN}{Colors.BOLD}▶{Colors.RESET}",
    }.get(level, "")
    print(f"{prefix} {msg}")

def run_cmd(cmd: List[str], capture: bool = True, shell: bool = False) -> Tuple[int, str, str]:
    """Ejecuta comando y retorna (code, stdout, stderr)"""
    try:
        if capture:
            result = subprocess.run(cmd, capture_output=True, text=True, shell=shell, timeout=300)
            return result.returncode, result.stdout.strip(), result.stderr.strip()
        else:
            result = subprocess.run(cmd, shell=shell, timeout=300)
            return result.returncode, "", ""
    except subprocess.TimeoutExpired:
        return -1, "", "Timeout"
    except Exception as e:
        return -1, "", str(e)

def is_admin() -> bool:
    """Verifica si es admin/root"""
    try:
        return os.geteuid() == 0
    except AttributeError:
        import ctypes
        return ctypes.windll.shell32.IsUserAnAdmin() != 0

def get_os() -> str:
    """Retorna 'windows', 'macos', 'linux'"""
    system = platform.system().lower()
    if system == "darwin":
        return "macos"
    return system

def check_python_version() -> bool:
    """Verifica Python >= 3.8"""
    if sys.version_info < (3, 8):
        log(f"Python 3.8+ requerido. Tienes {sys.version}", "error")
        return False
    return True

# ============================================================
# DETECCIÓN E INSTALACIÓN DE DOCKER
# ============================================================

def check_docker() -> bool:
    """Verifica si Docker está instalado y corriendo"""
    code, out, err = run_cmd(["docker", "version"])
    if code != 0:
        return False
    code, out, err = run_cmd(["docker", "info"])
    return code == 0

def check_docker_compose() -> bool:
    """Verifica Docker Compose v2 (plugin) o v1 (standalone)"""
    # Probar v2 (docker compose)
    code, out, err = run_cmd(["docker", "compose", "version"])
    if code == 0:
        return True
    # Probar v1 (docker-compose)
    code, out, err = run_cmd(["docker-compose", "version"])
    return code == 0

def install_docker_windows() -> bool:
    """Instala Docker Desktop en Windows"""
    log("Instalando Docker Desktop en Windows...", "step")
    
    # Verificar si winget está disponible
    code, _, _ = run_cmd(["winget", "--version"])
    if code == 0:
        log("Usando winget para instalar Docker Desktop...")
        code, out, err = run_cmd(["winget", "install", "--id", "Docker.DockerDesktop", "--source", "winget", "--accept-source-agreements", "--accept-package-agreements"], capture=False)
        return code == 0
    
    # Verificar choco
    code, _, _ = run_cmd(["choco", "--version"])
    if code == 0:
        log("Usando Chocolatey para instalar Docker Desktop...")
        code, out, err = run_cmd(["choco", "install", "docker-desktop", "-y"], capture=False)
        return code == 0
    
    # Descargar instalador manualmente
    log("Descargando instalador de Docker Desktop...")
    url = "https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe"
    installer = Path(tempfile.gettempdir()) / "DockerDesktopInstaller.exe"
    try:
        urllib.request.urlretrieve(url, installer)
        log("Ejecutando instalador (requiere admin)...")
        code, _, _ = run_cmd(["powershell", "-Command", f"Start-Process '{installer}' -ArgumentList 'install', '--quiet' -Verb RunAs -Wait"], capture=False)
        return code == 0
    except Exception as e:
        log(f"Error descargando: {e}", "error")
        return False

def install_docker_macos() -> bool:
    """Instala Docker Desktop en macOS"""
    log("Instalando Docker Desktop en macOS...", "step")
    
    # Verificar Homebrew
    code, _, _ = run_cmd(["brew", "--version"])
    if code == 0:
        log("Usando Homebrew para instalar Docker Desktop...")
        code, _, _ = run_cmd(["brew", "install", "--cask", "docker"], capture=False)
        return code == 0
    
    # Descargar DMG manualmente
    log("Descargando Docker Desktop para macOS...")
    url = "https://desktop.docker.com/mac/main/arm64/Docker.dmg"  # Apple Silicon
    if platform.machine() == "x86_64":
        url = "https://desktop.docker.com/mac/main/amd64/Docker.dmg"
    
    dmg_path = Path(tempfile.gettempdir()) / "Docker.dmg"
    try:
        urllib.request.urlretrieve(url, dmg_path)
        log("Montando e instalando...")
        run_cmd(["hdiutil", "attach", str(dmg_path)], capture=False)
        run_cmd(["cp", "-R", "/Volumes/Docker/Docker.app", "/Applications/"], capture=False)
        run_cmd(["hdiutil", "detach", "/Volumes/Docker"], capture=False)
        log("Docker instalado. Inícialo desde Applications.", "warn")
        return True
    except Exception as e:
        log(f"Error: {e}", "error")
        return False

def install_docker_linux() -> bool:
    """Instala Docker Engine en Linux"""
    log("Instalando Docker Engine en Linux...", "step")
    
    # Detectar distro
    distro = ""
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if line.startswith("ID="):
                    distro = line.split("=")[1].strip().strip('"')
                    break
    except:
        pass
    
    log(f"Distro detectada: {distro}")
    
    # Ubuntu/Debian
    if distro in ["ubuntu", "debian", "linuxmint", "pop", "elementary"]:
        cmds = [
            ["apt-get", "update"],
            ["apt-get", "install", "-y", "ca-certificates", "curl", "gnupg", "lsb-release"],
            ["sh", "-c", "curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg"],
            ["sh", "-c", 'echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null'],
            ["apt-get", "update"],
            ["apt-get", "install", "-y", "docker-ce", "docker-ce-cli", "containerd.io", "docker-compose-plugin"],
        ]
    # Fedora/RHEL/CentOS
    elif distro in ["fedora", "rhel", "centos", "rocky", "almalinux"]:
        cmds = [
            ["dnf", "-y", "install", "dnf-plugins-core"],
            ["dnf", "config-manager", "--add-repo", "https://download.docker.com/linux/fedora/docker-ce.repo"],
            ["dnf", "install", "-y", "docker-ce", "docker-ce-cli", "containerd.io", "docker-compose-plugin"],
        ]
    # Arch
    elif distro in ["arch", "manjaro"]:
        cmds = [["pacman", "-S", "--noconfirm", "docker", "docker-compose"]]
    else:
        log("Distro no reconocida. Usando script oficial de Docker...", "warn")
        cmds = [["sh", "-c", "curl -fsSL https://get.docker.com | sh"]]
    
    for cmd in cmds:
        log(f"Ejecutando: {' '.join(cmd)}")
        code, _, _ = run_cmd(["sudo"] + cmd if not is_admin() else cmd, capture=False)
        if code != 0:
            log(f"Falló: {' '.join(cmd)}", "error")
            return False
    
    # Iniciar y habilitar servicio
    run_cmd(["sudo", "systemctl", "enable", "--now", "docker"], capture=False)
    
    # Agregar usuario al grupo docker
    user = os.getenv("USER") or os.getenv("USERNAME")
    run_cmd(["sudo", "usermod", "-aG", "docker", user], capture=False)
    
    log("Docker instalado. Necesitas reiniciar sesión o ejecutar 'newgrp docker'", "warn")
    return True

def ensure_docker() -> bool:
    """Asegura que Docker esté instalado y corriendo"""
    os_name = get_os()
    
    if check_docker() and check_docker_compose():
        log("Docker y Docker Compose ya están instalados", "success")
        return True
    
    log("Docker no está instalado o no funciona. Instalando...", "step")
    
    if os_name == "windows":
        success = install_docker_windows()
    elif os_name == "macos":
        success = install_docker_macos()
    else:
        success = install_docker_linux()
    
    if not success:
        log("No se pudo instalar Docker automáticamente", "error")
        log("Instala manualmente desde https://docker.com/get-started", "error")
        return False
    
    # Verificar de nuevo
    log("Verificando instalación...")
    time.sleep(5)
    for _ in range(12):  # Esperar hasta 60s
        if check_docker() and check_docker_compose():
            log("Docker listo!", "success")
            return True
        time.sleep(5)
    
    log("Docker instalado pero no responde. Reinicia y vuelve a intentar.", "error")
    return False

# ============================================================
# DESCARGA DE ARCHIVOS NECESARIOS
# ============================================================

def download_file(url: str, dest: Path) -> bool:
    """Descarga archivo con reintentos"""
    for attempt in range(3):
        try:
            log(f"Descargando {dest.name}...")
            urllib.request.urlretrieve(url, dest)
            return True
        except Exception as e:
            log(f"Intento {attempt+1} falló: {e}", "warn")
            time.sleep(2)
    return False

def setup_project_directory() -> Path:
    """Crea directorio del proyecto y descarga archivos"""
    # Usar directorio actual como directorio del proyecto
    base = Path.cwd() / "cerebro-artificial"
    
    base.mkdir(parents=True, exist_ok=True)
    log(f"Directorio del proyecto: {base}")
    
    # Archivos a descargar
    # Primero intentamos copiar desde el directorio actual (para desarrollo local)
    local_base = Path.cwd()
    for name, url in FILE_URLS.items():
        dest = base / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        
        # Intentar copiar desde directorio local primero
        local_src = local_base / name
        if local_src.exists():
            if local_src.is_dir():
                shutil.copytree(local_src, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(local_src, dest)
            log(f"Copiado {name} desde directorio local", "info")
            continue
        
        # Si no existe localmente, descargar de GitHub
        if dest.exists():
            log(f"Usando {name} local existente", "info")
            continue
        if not download_file(url, dest):
            log(f"No se pudo descargar {name}. Usando versión local si existe.", "warn")
    
    # Copiar directorios adicionales necesarios para el build (src, tests)
    for dir_name in ["src", "tests"]:
        src_dir = local_base / dir_name
        dest_dir = base / dir_name
        if src_dir.exists() and src_dir.is_dir():
            if dest_dir.exists():
                shutil.rmtree(dest_dir)
            shutil.copytree(src_dir, dest_dir)
            log(f"Copiado directorio {dir_name}/ desde directorio local", "info")
    
    # Crear .env si no existe
    env_file = base / ".env"
    if not env_file.exists():
        example = base / ".env.example"
        if example.exists():
            shutil.copy(example, env_file)
            log("Archivo .env creado desde .env.example", "success")
        else:
            # Crear .env básico
            env_content = f"""# Cerebro Artificial - Configuración Generada Automáticamente
CEREBRO_VERSION=latest
CEREBRO_BRAIN_ID=cerebro-{platform.node().lower()}

# Base de datos
POSTGRES_PASSWORD=cerebro_{os.urandom(8).hex()}

# MinIO
MINIO_ROOT_USER=cerebro
MINIO_ROOT_PASSWORD=minio_{os.urandom(8).hex()}

# Grafana
GRAFANA_PASSWORD=admin_{os.urandom(6).hex()}

# Admin Console
ADMIN_SECRET_KEY={os.urandom(32).hex()}

# NetBird (dejar vacío para modo standalone)
NETBIRD_SETUP_KEY=

# LLM Cloud (opcional - descomenta y agrega tus keys)
# OPENAI_API_KEY=
# ANTHROPIC_API_KEY=
# GEMINI_API_KEY=
# NVIDIA_API_KEY=
"""
            env_file.write_text(env_content)
            log("Archivo .env creado con configuración por defecto", "success")
    
    # Crear directorios de datos
    for d in ["data/paes", "data/questions", "certs", "monitoring/grafana/dashboards", 
              "monitoring/grafana/datasources", "nginx", "sql"]:
        (base / d).mkdir(parents=True, exist_ok=True)
    
    # Generar certificados auto-firmados si no existen
    cert_dir = base / "certs"
    if not (cert_dir / "tls.crt").exists():
        log("Generando certificados TLS auto-firmados...")
        try:
            import subprocess
            subprocess.run([
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                "-keyout", str(cert_dir / "tls.key"),
                "-out", str(cert_dir / "tls.crt"),
                "-days", "365",
                "-subj", f"/CN={platform.node()}",
                "-addext", f"subjectAltName=DNS:{platform.node()},DNS:localhost,IP:127.0.0.1"
            ], check=True, capture_output=True)
            log("Certificados generados", "success")
        except Exception as e:
            log(f"No se pudieron generar certificados: {e}", "warn")
    
    return base

# ============================================================
# LEVANTAR STACK
# ============================================================

def docker_compose_cmd() -> List[str]:
    """Retorna comando docker compose correcto"""
    if run_cmd(["docker", "compose", "version"])[0] == 0:
        return ["docker", "compose"]
    return ["docker-compose"]

def start_stack(project_dir: Path) -> bool:
    """Levanta el stack con Docker Compose"""
    log("Levantando stack Cerebro Artificial...", "step")
    
    cmd_build = docker_compose_cmd() + ["-f", "docker-compose.prod.yml", "build"]
    log(f"Construyendo imágenes: {' '.join(cmd_build)}")
    
    import subprocess
    try:
        result = subprocess.run(
            cmd_build,
            cwd=str(project_dir),
            capture_output=False,
            timeout=600
        )
        if result.returncode != 0:
            log("Error construyendo imágenes", "error")
            return False
        
        cmd_up = docker_compose_cmd() + ["-f", "docker-compose.prod.yml", "up", "-d"]
        log(f"Levantando stack: {' '.join(cmd_up)}")
        result = subprocess.run(
            cmd_up,
            cwd=str(project_dir),
            capture_output=False,
            timeout=300
        )
        code = result.returncode
        out = ""
        err = ""
    except subprocess.TimeoutExpired:
        code = -1
        out = ""
        err = "Timeout"
    except Exception as e:
        code = -1
        out = ""
        err = str(e)
    
    if code != 0:
        log("Error levantando stack", "error")
        return False
    
    log("Stack iniciado correctamente", "success")
    return True

def wait_for_services(project_dir: Path, timeout: int = 180) -> bool:
    """Espera a que los servicios estén listos"""
    log("Esperando a que los servicios estén listos...", "step")
    
    start = time.time()
    ready = {name: False for name, _, _ in SERVICES}
    
    while time.time() - start < timeout:
        all_ready = True
        for name, url, label in SERVICES:
            if not ready[name]:
                try:
                    import urllib.request
                    req = urllib.request.Request(url, headers={'User-Agent': 'Cerebro-Installer'})
                    if url.startswith("https"):
                        import ssl
                        ctx = ssl.create_default_context()
                        ctx.check_hostname = False
                        ctx.verify_mode = ssl.CERT_NONE
                        response = urllib.request.urlopen(req, timeout=5, context=ctx)
                    else:
                        response = urllib.request.urlopen(req, timeout=5)
                    if response.status == 200:
                        ready[name] = True
                        log(f"{label} listo!", "success")
                except:
                    all_ready = False
        
        if all(ready.values()):
            return True
        
        time.sleep(5)
    
    # Mostrar cuáles no están listos
    for name, is_ready in ready.items():
        if not is_ready:
            label = next(l for n, _, l in SERVICES if n == name)
            log(f"{label} no respondió a tiempo", "warn")
    
    return all(ready.values())

# ============================================================
# FUNCIÓN PRINCIPAL
# ============================================================

def main():
    import argparse

    parser = argparse.ArgumentParser(description="Instalador de Cerebro Artificial")
    parser.parse_args()

    print(f"""
{Colors.CYAN}{Colors.BOLD}
╔══════════════════════════════════════════════════════════╗
║          CEREBRO ARTIFICIAL - INSTALADOR UNIVERSAL       ║
║                    Cross-Platform v1.0                   ║
╚══════════════════════════════════════════════════════════╝
{Colors.RESET}
Sistema detectado: {Colors.BOLD}{platform.system()} {platform.release()}{Colors.RESET} ({platform.machine()})
Python: {sys.version.split()[0]}
Directorio de trabajo: {os.getcwd()}
"""
    )
    
    # Verificaciones iniciales
    if not check_python_version():
        sys.exit(1)
    
    # Paso 1: Docker
    log("Paso 1/5: Verificando Docker...", "step")
    if not ensure_docker():
        sys.exit(1)
    
    # Paso 2: Directorio y archivos
    log("Paso 2/5: Preparando proyecto...", "step")
    project_dir = setup_project_directory()
    
    # Paso 3: Levantar stack
    log("Paso 3/5: Levantando contenedores...", "step")
    
    # Asegurar que el directorio para tempo existe
    tempo_dir = Path.home() / "cerebro-tempo"
    tempo_dir.mkdir(parents=True, exist_ok=True)
    log(f"Directorio tempo creado: {tempo_dir}", "info")
    
    if not start_stack(project_dir):
        sys.exit(1)
    
    # Paso 4: Esperar servicios
    log("Paso 4/5: Esperando servicios...", "step")
    wait_for_services(project_dir)
    
    # Paso 5: Abrir navegador
    log("Paso 5/5: Abriendo Admin Console...", "step")
    admin_url = "https://localhost:8443/admin/"
    log(f"Abriendo {admin_url} en tu navegador...", "step")
    webbrowser.open(admin_url)
    
    # Resumen final
    print(f"""
{Colors.GREEN}{Colors.BOLD}
╔══════════════════════════════════════════════════════════╗
║                    ¡INSTALACIÓN COMPLETA!                ║
╚══════════════════════════════════════════════════════════╝
{Colors.RESET}

{Colors.BOLD}🌐 INTERFACES DISPONIBLES:{Colors.RESET}
  • Admin Console:  {Colors.CYAN}https://localhost:8443/admin/{Colors.RESET}  (usuario: admin / contraseña: ver .env)
  • Grafana:        {Colors.CYAN}http://localhost:3000{Colors.RESET}              (admin / ver .env)
  • Prometheus:     {Colors.CYAN}http://localhost:9090{Colors.RESET}
  • Cerebro API:    {Colors.CYAN}http://localhost:8080{Colors.RESET}
  • MinIO Console:  {Colors.CYAN}http://localhost:9001{Colors.RESET}              (cerebro / ver .env)
  • Ollama LLM:     {Colors.CYAN}http://localhost:11434{Colors.RESET}

{Colors.BOLD}📁 ARCHIVOS IMPORTANTES:{Colors.RESET}
  • Proyecto:     {project_dir}
  • Configuración: {project_dir / '.env'}
  • Logs:         docker logs -f cerebro-engine

{Colors.BOLD}🔧 COMANDOS ÚTILES:{Colors.RESET}
  • Ver logs:      docker logs -f cerebro-engine
  • Ver estado:    docker ps
  • Parar:         docker compose -f {project_dir}/docker-compose.prod.yml down
  • Reiniciar:     docker compose -f {project_dir}/docker-compose.prod.yml restart
  • Actualizar:    docker compose -f {project_dir}/docker-compose.prod.yml pull && docker compose -f {project_dir}/docker-compose.prod.yml up -d

{Colors.YELLOW}⚠️  NOTA:{Colors.RESET} Los certificados son auto-firmados. Tu navegador mostrará
   advertencia de seguridad. Acepta el riesgo para continuar.

{Colors.GREEN}¡Cerebro Artificial está listo para usar! 🧠{Colors.RESET}
"""
    )

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{Colors.YELLOW}Instalación cancelada por el usuario{Colors.RESET}")
        sys.exit(1)
    except Exception as e:
        log(f"Error inesperado: {e}", "error")
        import traceback
        traceback.print_exc()
        sys.exit(1)