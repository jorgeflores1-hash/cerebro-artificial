#!/bin/bash
# ============================================================
# Cerebro Artificial - Quick Start para Desarrollo Local
# ============================================================

set -euo pipefail

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log() { echo -e "${BLUE}[QUICKSTART]${NC} $*"; }
success() { echo -e "${GREEN}✅ $*${NC}"; }
warn() { echo -e "${YELLOW}⚠️  $*${NC}"; }

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cd "$PROJECT_ROOT"

log "Iniciando Cerebro Artificial en modo desarrollo..."

# 1. Verificar Docker
if ! command -v docker &> /dev/null; then
    warn "Docker no instalado. Instalando via script..."
    curl -fsSL https://get.docker.com | sh
    sudo usermod -aG docker $USER
    warn "Reinicia sesión y vuelve a ejecutar"
    exit 1
fi

# 2. Verificar Docker Compose
if ! docker compose version &> /dev/null; then
    warn "Docker Compose v2 no disponible"
    exit 1
fi

# 3. Crear directorios necesarios
log "Creando directorios..."
mkdir -p data/paes data/questions certs monitoring/grafana/dashboards monitoring/grafana/datasources nginx sql

# 4. Generar certificados auto-firmados
if [[ ! -f certs/tls.crt ]]; then
    log "Generando certificados TLS..."
    openssl req -x509 -newkey rsa:2048 -nodes \
        -keyout certs/tls.key -out certs/tls.crt \
        -days 365 -subj "/CN=localhost" \
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" 2>/dev/null
    success "Certificados generados"
fi

# 5. Generar .env si no existe
if [[ ! -f .env ]]; then
    log "Creando archivo .env..."
    cat > .env <<EOF
# Cerebro Artificial - Development Environment
CEREBRO_VERSION=latest
CEREBRO_BRAIN_ID=cerebro-dev

# Base de datos
POSTGRES_PASSWORD=cerebro_dev_pass

# MinIO
MINIO_ROOT_USER=cerebro
MINIO_ROOT_PASSWORD=cerebro_minio_pass

# Grafana
GRAFANA_PASSWORD=admin123

# Admin Console
ADMIN_SECRET_KEY=$(openssl rand -hex 32)

# NetBird (dejar vacío para modo standalone)
NETBIRD_SETUP_KEY=

# LLM Cloud (opcional)
# OPENAI_API_KEY=
# ANTHROPIC_API_KEY=
# GEMINI_API_KEY=
# NVIDIA_API_KEY=
EOF
    success "Archivo .env creado"
fi

# 6. Descargar modelo Ollama básico
log "Preparando modelo Ollama (esto puede tardar)..."
docker pull ollama/ollama:latest 2>/dev/null || true

# 7. Levantar stack
log "Levantando stack Docker Compose..."
docker compose -f docker-compose.prod.yml up -d --build

# 8. Esperar a que Cerebro esté listo
log "Esperando a que Cerebro esté listo (max 120s)..."
for i in {1..40}; do
    if curl -sf http://localhost:8080/health 2>/dev/null | grep -q "OK"; then
        success "Cerebro listo!"
        break
    fi
    if [[ $i -eq 40 ]]; then
        warn "Timeout esperando Cerebro. Ver logs con: docker logs cerebro-engine"
        break
    fi
    sleep 3
done

# 9. Mostrar estado
log "Estado de contenedores:"
docker compose -f docker-compose.prod.yml ps

# 10. URLs de acceso
echo
echo "=========================================="
echo "🎉 CEREBRO ARTIFICIAL - DESARROLLO LISTO"
echo "=========================================="
echo
echo "📊 Interfaces:"
echo "  • Admin Console:  https://localhost:8443/admin/  (admin / admin123)"
echo "  • Grafana:        http://localhost:3000          (admin / admin123)"
echo "  • Prometheus:     http://localhost:9090"
echo "  • Alertmanager:   http://localhost:9093"
echo "  • MinIO Console:  http://localhost:9001          (cerebro / cerebro_minio_pass)"
echo "  • Cerebro API:    http://localhost:8080"
echo
echo "🔧 Comandos útiles:"
echo "  • Ver logs:       docker logs -f cerebro-engine"
echo "  • Ver métricas:   curl http://localhost:8080/metrics"
echo "  • Escalar:        docker compose -f docker-compose.prod.yml up -d --scale cerebro=5"
echo "  • Parar:          docker compose -f docker-compose.prod.yml down"
echo "  • Backup:         docker exec cerebro-engine python -m scripts.backup"
echo
echo "📚 Documentación: DEPLOYMENT_MANUAL.md"
echo "=========================================="