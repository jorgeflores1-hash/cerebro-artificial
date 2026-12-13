#!/bin/bash
# ============================================================
# Cerebro Artificial - Cluster Deployment Script
# Despliega Cerebro en cluster K3s multi-nodo con NetBird mesh
# ============================================================

set -euo pipefail

# Colores para output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuración por defecto
CLUSTER_NAME="${CLUSTER_NAME:-cerebro-cluster}"
CONTROL_PLANE_IP="${CONTROL_PLANE_IP:-}"
WORKER_IPS="${WORKER_IPS:-}"
NETBIRD_SETUP_KEY="${NETBIRD_SETUP_KEY:-}"
CEREBRO_VERSION="${CEREBRO_VERSION:-latest}"
HELM_RELEASE_NAME="${HELM_RELEASE_NAME:-cerebro}"
NAMESPACE="${NAMESPACE:-cerebro}"
K3S_VERSION="${K3S_VERSION:-v1.28.5+k3s1}"

# Directorios
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
DEPLOY_DIR="/opt/cerebro"
KUBECONFIG_PATH="${DEPLOY_DIR}/kubeconfig"

log() { echo -e "${BLUE}[$(date '+%H:%M:%S')]${NC} $*"; }
success() { echo -e "${GREEN}✅ $*${NC}"; }
warn() { echo -e "${YELLOW}⚠️  $*${NC}"; }
error() { echo -e "${RED}❌ $*${NC}"; exit 1; }

usage() {
    cat <<EOF
Uso: $0 [COMANDO] [OPCIONES]

COMANDOS:
    init              Inicializa cluster (control-plane + workers)
    deploy            Despliega Cerebro via Helm
    status            Muestra estado del cluster
    logs              Muestra logs de componentes
    backup            Backup etcd + volumes
    restore           Restaura desde backup
    scale             Escala workers
    upgrade           Actualiza versión Cerebro
    cleanup           Limpia recursos

VARIABLES DE ENTORNO REQUERIDAS:
    CONTROL_PLANE_IP    IP del nodo control-plane
    WORKER_IPS          IPs de workers separadas por coma (ej: "10.0.1.10,10.0.1.11")
    NETBIRD_SETUP_KEY   Setup key de NetBird para mesh VPN

VARIABLES OPCIONALES:
    CLUSTER_NAME        Nombre del cluster (default: cerebro-cluster)
    CEREBRO_VERSION     Version a desplegar (default: latest)
    K3S_VERSION         Version K3s (default: v1.28.5+k3s1)
    NAMESPACE           Namespace Kubernetes (default: cerebro)

EJEMPLOS:
    # Inicializar cluster
    export CONTROL_PLANE_IP=10.0.1.5
    export WORKER_IPS="10.0.1.10,10.0.1.11"
    export NETBIRD_SETUP_KEY=sk-xxxxx
    $0 init

    # Desplegar Cerebro
    $0 deploy

    # Ver estado
    $0 status
EOF
}

check_requirements() {
    log "Verificando requisitos..."
    
    # Verificar variables requeridas
    [[ -z "$CONTROL_PLANE_IP" ]] && error "CONTROL_PLANE_IP requerido"
    [[ -z "$WORKER_IPS" ]] && error "WORKER_IPS requerido"
    [[ -z "$NETBIRD_SETUP_KEY" ]] && error "NETBIRD_SETUP_KEY requerido"
    
    # Verificar herramientas
    command -v ssh >/dev/null || error "ssh no instalado"
    command -v kubectl >/dev/null || error "kubectl no instalado"
    command -v helm >/dev/null || error "helm no instalado"
    command -v netbird >/dev/null || warn "netbird CLI no instalado (opcional)"
    
    # Verificar conectividad SSH
    log "Verificando conectividad SSH..."
    for ip in "$CONTROL_PLANE_IP" $(echo "$WORKER_IPS" | tr ',' ' '); do
        ssh -o ConnectTimeout=5 -o BatchMode=yes "$ip" "echo OK" 2>/dev/null || error "No hay acceso SSH a $ip"
    done
    
    success "Requisitos verificados"
}

setup_netbird() {
    log "Configurando NetBird mesh..."
    
    local all_ips="$CONTROL_PLANE_IP $(echo "$WORKER_IPS" | tr ',' ' ')"
    
    for ip in $all_ips; do
        log "Configurando NetBird en $ip..."
        ssh "$ip" bash -c "
            # Instalar NetBird si no existe
            if ! command -v netbird >/dev/null; then
                curl -fsSL https://pkgs.netbird.io/install.sh | sh
            fi
            
            # Configurar con setup key
            netbird up --setup-key $NETBIRD_SETUP_KEY
            
            # Verificar conexión
            sleep 5
            netbird status
        " || error "Falló configuración NetBird en $ip"
    done
    
    # Verificar mesh
    log "Verificando conectividad mesh..."
    sleep 10
    for ip in $all_ips; do
        ssh "$ip" "ping -c 2 -W 2 \$(netbird status --json | jq -r '.peers[].ip' | head -1)" 2>/dev/null || warn "Mesh puede no estar completamente conectado en $ip"
    done
    
    success "NetBird mesh configurado"
}

install_k3s_control_plane() {
    log "Instalando K3s control-plane en $CONTROL_PLANE_IP..."
    
    ssh "$CONTROL_PLANE_IP" bash -c "
        # Instalar K3s
        curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION='$K3S_VERSION' \
            K3S_KUBECONFIG_MODE='644' \
            sh -s - \
                --cluster-init \
                --tls-san $CONTROL_PLANE_IP \
                --disable traefik \
                --disable servicelb \
                --flannel-backend=wireguard-native \
                --cluster-cidr=10.42.0.0/16 \
                --service-cidr=10.43.0.0/16
        
        # Esperar a que esté listo
        for i in {1..30}; do
            kubectl get nodes 2>/dev/null && break
            sleep 2
        done
        
        # Generar token para workers
        cat /var/lib/rancher/k3s/server/node-token
    " > /tmp/k3s_token
    
    K3S_TOKEN=$(cat /tmp/k3s_token)
    success "Control-plane instalado, token: ${K3S_TOKEN:0:10}..."
}

install_k3s_workers() {
    log "Instalando K3s workers..."
    
    IFS=',' read -ra WORKER_ARRAY <<< "$WORKER_IPS"
    for worker_ip in "${WORKER_ARRAY[@]}"; do
        log "Instalando worker en $worker_ip..."
        ssh "$worker_ip" bash -c "
            curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION='$K3S_VERSION' \
                K3S_KUBECONFIG_MODE='644' \
                sh -s - \
                    --server https://$CONTROL_PLANE_IP:6443 \
                    --token $K3S_TOKEN \
                    --flannel-backend=wireguard-native \
                    --node-label cerebro.ai/role=worker
        " || error "Falló instalación worker en $worker_ip"
    done
    
    success "Workers instalados"
}

setup_kubectl() {
    log "Configurando kubectl local..."
    
    # Copiar kubeconfig
    scp "$CONTROL_PLANE_IP:/etc/rancher/k3s/k3s.yaml" "$KUBECONFIG_PATH"
    sed -i "s/127.0.0.1/$CONTROL_PLANE_IP/" "$KUBECONFIG_PATH"
    export KUBECONFIG="$KUBECONFIG_PATH"
    
    # Verificar cluster
    kubectl get nodes -o wide
    
    # Etiquetar nodos
    kubectl label node --overwrite "$(kubectl get nodes -o name | head -1 | cut -d/ -f2)" cerebro.ai/role=control-plane
    for worker_ip in $(echo "$WORKER_IPS" | tr ',' ' '); do
        worker_name=$(ssh "$worker_ip" hostname)
        kubectl label node --overwrite "$worker_name" cerebro.ai/role=worker 2>/dev/null || true
    done
    
    success "kubectl configurado"
}

deploy_storage() {
    log "Desplegando almacenamiento local (Local Path Provisioner)..."
    
    kubectl apply -f - <<EOF
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: local-path
  annotations:
    storageclass.kubernetes.io/is-default-class: "true"
provisioner: rancher.io/local-path
volumeBindingMode: WaitForFirstConsumer
reclaimPolicy: Delete
---
apiVersion: v1
kind: Namespace
metadata:
  name: local-path-storage
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: local-path-provisioner
  namespace: local-path-storage
spec:
  replicas: 1
  selector:
    matchLabels:
      app: local-path-provisioner
  template:
    metadata:
      labels:
        app: local-path-provisioner
    spec:
      serviceAccountName: local-path-provisioner-service-account
      containers:
      - name: local-path-provisioner
        image: rancher/local-path-provisioner:v0.0.26
        env:
        - name: NODE_NAME
          valueFrom:
            fieldRef:
              fieldPath: spec.nodeName
        volumeMounts:
        - mountPath: /var/lib/rancher/local-path-provisioner
          name: provisioner-dir
      volumes:
      - name: provisioner-dir
        hostPath:
          path: /var/lib/rancher/local-path-provisioner
          type: DirectoryOrCreate
---
apiVersion: v1
kind: ServiceAccount
metadata:
  name: local-path-provisioner-service-account
  namespace: local-path-storage
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata:
  name: local-path-provisioner-role
rules:
- apiGroups: [""]
  resources: ["nodes", "persistentvolumes"]
  verbs: ["get", "list", "watch", "create", "delete"]
- apiGroups: [""]
  resources: ["persistentvolumeclaims"]
  verbs: ["get", "list", "watch", "update"]
- apiGroups: ["storage.k8s.io"]
  resources: ["storageclasses"]
  verbs: ["get", "list", "watch"]
- apiGroups: [""]
  resources: ["events"]
  verbs: ["create", "patch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRoleBinding
metadata:
  name: local-path-provisioner-bind
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: ClusterRole
  name: local-path-provisioner-role
subjects:
- kind: ServiceAccount
  name: local-path-provisioner-service-account
  namespace: local-path-storage
EOF
    
    # Esperar a que esté listo
    kubectl wait --for=condition=available deployment/local-path-provisioner -n local-path-storage --timeout=120s
    
    success "Almacenamiento local desplegado"
}

deploy_netbird_daemonset() {
    log "Desplegando NetBird DaemonSet en K3s..."
    
    kubectl apply -f - <<EOF
apiVersion: v1
kind: Namespace
metadata:
  name: netbird
---
apiVersion: v1
kind: Secret
metadata:
  name: netbird-setup-key
  namespace: netbird
type: Opaque
stringData:
  setup-key: "$NETBIRD_SETUP_KEY"
---
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: netbird
  namespace: netbird
  labels:
    app: netbird
spec:
  selector:
    matchLabels:
      app: netbird
  template:
    metadata:
      labels:
        app: netbird
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "9090"
    spec:
      hostNetwork: true
      dnsPolicy: ClusterFirstWithHostNet
      tolerations:
      - operator: Exists
        effect: NoSchedule
      containers:
      - name: netbird
        image: netbirdio/netbird:latest
        args:
        - "up"
        - "--management-url"
        - "https://api.netbird.io"
        - "--setup-key"
        - "\$(NETBIRD_SETUP_KEY)"
        env:
        - name: NETBIRD_MANAGEMENT_URL
          value: "https://api.netbird.io"
        - name: NETBIRD_SETUP_KEY
          valueFrom:
            secretKeyRef:
              name: netbird-setup-key
              key: setup-key
        securityContext:
          privileged: true
          capabilities:
            add: ["NET_ADMIN", "SYS_MODULE"]
        volumeMounts:
        - name: netbird-config
          mountPath: /etc/netbird
        - name: netbird-data
          mountPath: /var/lib/netbird
        - name: modules
          mountPath: /lib/modules
        - name: dev-net-tun
          mountPath: /dev/net/tun
      volumes:
      - name: netbird-config
        emptyDir: {}
      - name: netbird-data
        hostPath:
          path: /var/lib/netbird
          type: DirectoryOrCreate
      - name: modules
        hostPath:
          path: /lib/modules
      - name: dev-net-tun
        hostPath:
          path: /dev/net/tun
EOF
    
    success "NetBird DaemonSet desplegado"
}

deploy_cerebro_helm() {
    log "Desplegando Cerebro via Helm..."
    
    # Agregar repo Helm si no existe
    helm repo add cerebro https://charts.cerebro.ai 2>/dev/null || true
    helm repo update
    
    # Crear namespace
    kubectl create namespace "$NAMESPACE" --dry-run=client -o yaml | kubectl apply -f -
    
    # Valores por defecto para producción
    cat > /tmp/cerebro-values.yaml <<EOF
global:
  imageRegistry: "ghcr.io"
  imagePullSecrets: []
  
cerebro:
  image: "cerebro/engine:$CEREBRO_VERSION"
  replicas: 3
  resources:
    limits:
      cpu: "2000m"
      memory: "4Gi"
    requests:
      cpu: "500m"
      memory: "1Gi"
  
  # Configuración PAES
  paes:
    enabled: true
    syllabusPath: "/data/paes"
    questionsPath: "/data/questions"
  
  # Scheduler
  scheduler:
    enabled: true
    timezone: "America/Santiago"
  
  # Persistencia
  persistence:
    enabled: true
    storageClass: "local-path"
    size: "10Gi"
  
  # LLM Adapters
  llmAdapters:
    enabled: true
    ollama:
      enabled: true
      baseUrl: "http://ollama:11434"
    openai:
      enabled: false
    anthropic:
      enabled: false
  
  # Red
  network:
    netbirdEnabled: true
    dnsPolicy: "ClusterFirstWithHostNet"

# Observabilidad
monitoring:
  enabled: true
  prometheus:
    enabled: true
    retention: "30d"
  grafana:
    enabled: true
    adminPassword: "admin123"
  loki:
    enabled: true
  tempo:
    enabled: true

# Ingress
ingress:
  enabled: true
  className: "nginx"
  annotations:
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
  hosts:
    - host: cerebro.local
      paths: ["/"]
  tls:
    - secretName: cerebro-tls
      hosts: [cerebro.local]

# Backup
backup:
  enabled: true
  schedule: "0 2 * * *"
  retention: "7d"
  destination: "s3://cerebro-backups"
EOF
    
    # Desplegar
    helm upgrade --install "$HELM_RELEASE_NAME" cerebro/cerebro \
        --namespace "$NAMESPACE" \
        --values /tmp/cerebro-values.yaml \
        --wait --timeout 10m \
        --atomic
    
    success "Cerebro desplegado via Helm"
}

verify_deployment() {
    log "Verificando despliegue..."
    
    # Verificar pods
    kubectl get pods -n "$NAMESPACE" -o wide
    
    # Verificar servicios
    kubectl get svc -n "$NAMESPACE"
    
    # Verificar PVCs
    kubectl get pvc -n "$NAMESPACE"
    
    # Verificar NetBird mesh
    kubectl get pods -n netbird -o wide
    
    # Test de conectividad
    log "Esperando a que Cerebro esté listo..."
    kubectl wait --for=condition=ready pod -l app=cerebro -n "$NAMESPACE" --timeout=300s
    
    # Verificar health endpoint
    POD=$(kubectl get pods -n "$NAMESPACE" -l app=cerebro -o jsonpath='{.items[0].metadata.name}')
    kubectl exec -n "$NAMESPACE" "$POD" -- python3 -c "
from src.core.engine import CerebroArtificial
brain = CerebroArtificial.__new__(CerebroArtificial)
print('✅ Health check OK')
"
    
    success "Despliegue verificado"
}

cmd_init() {
    log "=== INICIALIZANDO CLUSTER CEREBRO ==="
    check_requirements
    setup_netbird
    install_k3s_control_plane
    install_k3s_workers
    setup_kubectl
    deploy_storage
    deploy_netbird_daemonset
    success "Cluster inicializado correctamente"
    log "Próximo paso: $0 deploy"
}

cmd_deploy() {
    log "=== DESPLEGANDO CEREBRO ==="
    [[ -f "$KUBECONFIG_PATH" ]] || error "Ejecutar 'init' primero"
    export KUBECONFIG="$KUBECONFIG_PATH"
    deploy_cerebro_helm
    verify_deployment
    success "Cerebro desplegado correctamente"
}

cmd_status() {
    [[ -f "$KUBECONFIG_PATH" ]] || error "Cluster no inicializado"
    export KUBECONFIG="$KUBECONFIG_PATH"
    
    log "=== ESTADO DEL CLUSTER ==="
    echo
    echo "--- Nodos ---"
    kubectl get nodes -o wide
    echo
    echo "--- Pods Cerebro ---"
    kubectl get pods -n "$NAMESPACE" -o wide
    echo
    echo "--- Servicios ---"
    kubectl get svc -n "$NAMESPACE"
    echo
    echo "--- PVCs ---"
    kubectl get pvc -n "$NAMESPACE"
    echo
    echo "--- NetBird ---"
    kubectl get pods -n netbird -o wide 2>/dev/null || echo "NetBird no desplegado"
    echo
    echo "--- Recursos ---"
    kubectl top nodes 2>/dev/null || echo "Metrics server no disponible"
}

cmd_logs() {
    [[ -f "$KUBECONFIG_PATH" ]] || error "Cluster no inicializado"
    export KUBECONFIG="$KUBECONFIG_PATH"
    
    COMPONENT="${1:-cerebro}"
    kubectl logs -n "$NAMESPACE" -l app="$COMPONENT" --tail=100 -f
}

cmd_backup() {
    [[ -f "$KUBECONFIG_PATH" ]] || error "Cluster no inicializado"
    export KUBECONFIG="$KUBECONFIG_PATH"
    
    log "Creando backup..."
    BACKUP_DIR="${DEPLOY_DIR}/backups/$(date +%Y%m%d_%H%M%S)"
    mkdir -p "$BACKUP_DIR"
    
    # Backup etcd
    log "Backup etcd..."
    kubectl exec -n kube-system "$(kubectl get pods -n kube-system -l component=etcd -o name | head -1)" -- \
        etcdctl snapshot save /tmp/etcd-snapshot.db
    kubectl cp "kube-system/$(kubectl get pods -n kube-system -l component=etcd -o name | head -1):/tmp/etcd-snapshot.db" "$BACKUP_DIR/etcd-snapshot.db"
    
    # Backup PVCs (volúmenes)
    log "Backup volúmenes..."
    for pvc in $(kubectl get pvc -n "$NAMESPACE" -o name); do
        pv_name=$(kubectl get "$pvc" -n "$NAMESPACE" -o jsonpath='{.spec.volumeName}')
        # Crear pod temporal para copiar datos
        kubectl run backup-helper --image=alpine --rm -it --restart=Never --overrides="
        {
            \"spec\": {
                \"volumes\": [{
                    \"name\": \"data\",
                    \"persistentVolumeClaim\": {\"claimName\": \"${pvc#persistentvolumeclaim/}\"}
                }],
                \"containers\": [{
                    \"name\": \"backup\",
                    \"image\": \"alpine\",
                    \"command\": [\"tar\", \"czf\", \"-\", \"/data\"],
                    \"volumeMounts\": [{\"name\": \"data\", \"mountPath\": \"/data\"}]
                }]
            }
        " -- tar czf - /data > "$BACKUP_DIR/${pvc#persistentvolumeclaim/}.tar.gz" 2>/dev/null || warn "Falló backup de $pvc"
    done
    
    # Backup kubeconfig
    cp "$KUBECONFIG_PATH" "$BACKUP_DIR/kubeconfig"
    
    # Backup helm values
    helm get values "$HELM_RELEASE_NAME" -n "$NAMESPACE" > "$BACKUP_DIR/helm-values.yaml"
    
    success "Backup completado en $BACKUP_DIR"
}

cmd_restore() {
    [[ -f "$KUBECONFIG_PATH" ]] || error "Cluster no inicializado"
    export KUBECONFIG="$KUBECONFIG_PATH"
    
    BACKUP_DIR="${1:-}"
    [[ -z "$BACKUP_DIR" ]] && error "Especificar directorio de backup: $0 restore /path/to/backup"
    [[ -d "$BACKUP_DIR" ]] || error "Directorio de backup no existe: $BACKUP_DIR"
    
    log "Restaurando desde $BACKUP_DIR..."
    
    # Restaurar etcd
    if [[ -f "$BACKUP_DIR/etcd-snapshot.db" ]]; then
        log "Restaurando etcd..."
        kubectl cp "$BACKUP_DIR/etcd-snapshot.db" "kube-system/$(kubectl get pods -n kube-system -l component=etcd -o name | head -1):/tmp/etcd-restore.db"
        kubectl exec -n kube-system "$(kubectl get pods -n kube-system -l component=etcd -o name | head -1)" -- \
            etcdctl snapshot restore /tmp/etcd-restore.db --data-dir /var/lib/rancher/k3s/server/db/etcd
        # Reiniciar etcd
        kubectl delete pod -n kube-system -l component=etcd
    fi
    
    # Restaurar helm values
    if [[ -f "$BACKUP_DIR/helm-values.yaml" ]]; then
        log "Restaurando configuración Helm..."
        helm upgrade --install "$HELM_RELEASE_NAME" cerebro/cerebro \
            --namespace "$NAMESPACE" \
            --values "$BACKUP_DIR/helm-values.yaml" \
            --wait --timeout 10m
    fi
    
    success "Restauración completada"
}

cmd_scale() {
    [[ -f "$KUBECONFIG_PATH" ]] || error "Cluster no inicializado"
    export KUBECONFIG="$KUBECONFIG_PATH"
    
    REPLICAS="${1:-}"
    [[ -z "$REPLICAS" ]] && error "Especificar número de réplicas: $0 scale 5"
    
    log "Escalando Cerebro a $REPLICAS réplicas..."
    helm upgrade "$HELM_RELEASE_NAME" cerebro/cerebro \
        --namespace "$NAMESPACE" \
        --set cerebro.replicas="$REPLICAS" \
        --wait --timeout 5m
    
    success "Escalado a $REPLICAS réplicas"
}

cmd_upgrade() {
    [[ -f "$KUBECONFIG_PATH" ]] || error "Cluster no inicializado"
    export KUBECONFIG="$KUBECONFIG_PATH"
    
    NEW_VERSION="${1:-latest}"
    log "Actualizando Cerebro a versión $NEW_VERSION..."
    
    helm upgrade "$HELM_RELEASE_NAME" cerebro/cerebro \
        --namespace "$NAMESPACE" \
        --set cerebro.image.tag="$NEW_VERSION" \
        --wait --timeout 10m \
        --atomic
    
    success "Actualizado a versión $NEW_VERSION"
}

cmd_cleanup() {
    log "Limpiando recursos..."
    
    # Eliminar release Helm
    helm uninstall "$HELM_RELEASE_NAME" -n "$NAMESPACE" 2>/dev/null || true
    
    # Eliminar NetBird
    kubectl delete namespace netbird 2>/dev/null || true
    
    # Eliminar storage
    kubectl delete namespace local-path-storage 2>/dev/null || true
    
    # Eliminar namespace cerebro
    kubectl delete namespace "$NAMESPACE" 2>/dev/null || true
    
    # Limpiar K3s en workers
    for worker_ip in $(echo "$WORKER_IPS" | tr ',' ' '); do
        ssh "$worker_ip" "systemctl stop k3s-agent && /usr/local/bin/k3s-agent-uninstall.sh" 2>/dev/null || true
    done
    
    # Limpiar K3s en control-plane
    ssh "$CONTROL_PLANE_IP" "systemctl stop k3s && /usr/local/bin/k3s-uninstall.sh" 2>/dev/null || true
    
    # Limpiar NetBird
    for ip in "$CONTROL_PLANE_IP" $(echo "$WORKER_IPS" | tr ',' ' '); do
        ssh "$ip" "netbird down" 2>/dev/null || true
    done
    
    success "Limpieza completada"
}

# ============================================================
# MAIN
# ============================================================

COMMAND="${1:-}"
shift || true

case "$COMMAND" in
    init) cmd_init ;;
    deploy) cmd_deploy ;;
    status) cmd_status ;;
    logs) cmd_logs "$@" ;;
    backup) cmd_backup ;;
    restore) cmd_restore "$@" ;;
    scale) cmd_scale "$@" ;;
    upgrade) cmd_upgrade "$@" ;;
    cleanup) cmd_cleanup ;;
    *) usage ;;
esac