#!/bin/bash
# ============================================================
# Cerebro Artificial - Instalador Linux/macOS (Shell)
# Uso: curl -fsSL https://raw.githubusercontent.com/jorgeflores1-hash/cerebro-artificial/main/install.sh | bash
# ============================================================

set -euo pipefail

# Colores
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
RED='\033[0;31m'
NC='\033[0m'

log() { echo -e "${BLUE}[INFO]${NC} $*"; }
success() { echo -e "${GREEN}[OK]${NC} $*"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }

REPO="jorgeflores1-hash/cerebro-artificial"  # CAMBIAR A TU REPO
BRANCH="main"

echo "
${BLUE}╔═════════════════════════════════════════════════════════╗
║          CEREBRO ARTIFICIAL - INSTALADOR                 ║
║                    Linux / macOS                         ║
╚═════════════════════════════════════════════════════════╝${NC}
Sistema: $(uname -s) $(uname -r) ($(uname -m))
"

# Verificar Python
if ! command -v python3 &> /dev/null; then
    error "Python 3 no encontrado. Instala con: brew install python3 (macOS) o apt install python3 (Linux)"
fi

log "Python detectado: $(python3 --version)"

# Descargar instalador Python si no existe
if [ ! -f "install.py" ]; then
    log "Descargando instalador Python..."
    curl -fsSL "https://raw.githubusercontent.com/${REPO}/${BRANCH}/install.py" -o install.py || error "No se pudo descargar install.py"
    chmod +x install.py
    success "install.py descargado"
fi

# Descargar .env.example si no existe
if [ ! -f ".env.example" ]; then
    log "Descargando configuración de ejemplo..."
    curl -fsSL "https://raw.githubusercontent.com/${REPO}/${BRANCH}/.env.example" -o .env.example
fi

# Ejecutar instalador Python
log "Ejecutando instalador..."
python3 install.py

if [ $? -eq 0 ]; then
    echo
    echo -e "${GREEN}╔═════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║                    ¡INSTALACIÓN COMPLETA!                ║${NC}"
    echo -e "${GREEN}╚═════════════════════════════════════════════════════════╝${NC}"
    echo
    echo "Admin Console: https://localhost:8443/admin/"
    echo "Grafana:       http://localhost:3000"
    echo "Prometheus:    http://localhost:9090"
    echo
else
    error "La instalación falló. Revisa los logs arriba."
fi