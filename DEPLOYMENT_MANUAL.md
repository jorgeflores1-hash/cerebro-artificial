# 📖 Manual de Despliegue y Operaciones - Cerebro Artificial

**Versión:** 1.0.0 | **Fecha:** 2026-12-13 | **Estado:** Producción-Ready

---

## 🎯 Resumen Ejecutivo

Este manual cubre el despliegue completo de **Cerebro Artificial** en arquitectura multi-nodo con:
- **K3s** (Kubernetes ligero) para orquestación
- **NetBird** (WireGuard mesh) para red privada segura
- **Helm** para gestión de releases
- **Observabilidad completa** (Prometheus, Grafana, Loki, Tempo, Alertmanager)
- **LLM Adapters** (Ollama local + fallbacks cloud)
- **Scheduler biweekly** con persistencia
- **Admin Console** web con RBAC

---

## 🏗️ Arquitectura de Referencia

```
┌─────────────────────────────────────────────────────────────┐
│                    NETBIRD MESH (VPN)                       │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ Control Plane│  │   Worker 1   │  │   Worker 2   │      │
│  │  (K3s Master)│  │  (K3s Agent) │  │  (K3s Agent) │      │
│  │              │  │              │  │              │      │
│  │ • etcd       │  │ • Cerebro x3 │  │ • Cerebro x3 │      │
│  │ • API Server │  │ • Ollama     │  │ • Ollama     │      │
│  │ • Scheduler  │  │ • NetBird    │  │ • NetBird    │      │
│  │ • Admin UI   │  │ • Local PV   │  │ • Local PV   │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

### Requisitos Mínimos por Nodo

| Componente | CPU | RAM | Disco | Red |
|------------|-----|-----|-------|-----|
| **Control Plane** | 4 vCPU | 8 GB | 50 GB SSD | 1 Gbps |
| **Worker** | 4 vCPU | 16 GB | 100 GB SSD | 1 Gbps |
| **Total Cluster (3 nodos)** | 12 vCPU | 40 GB | 250 GB | - |

---

## 📋 Prerrequisitos

### 1. Infraestructura Base

```bash
# En TODOS los nodos (como root)
apt-get update && apt-get install -y \
    curl wget git jq \
    net-tools iproute2 \
    wireguard-tools \
    ca-certificates gnupg lsb-release

# Configurar hostname único
hostnamectl set-hostname cerebro-cp-01  # control-plane
hostnamectl set-hostname cerebro-wk-01  # worker 1
hostnamectl set-hostname cerebro-wk-02  # worker 2

# Configurar /etc/hosts en todos los nodos
cat >> /etc/hosts <<EOF
10.0.1.5  cerebro-cp-01
10.0.1.10 cerebro-wk-01
10.0.1.11 cerebro-wk-02
EOF
```

### 2. Credenciales y Secrets

```bash
# Crear archivo de entorno
cat > /opt/cerebro/.env <<EOF
# NetBird (obtener de https://app.netbird.io)
NETBIRD_SETUP_KEY=sk-xxxxxxxxxxxxxxxx

# Base de datos
POSTGRES_PASSWORD=cerebro_secure_pass_change_me

# MinIO
MINIO_ROOT_USER=cerebro
MINIO_ROOT_PASSWORD=cerebro_minio_pass_change_me

# Grafana
GRAFANA_PASSWORD=admin123_change_me

# Admin Console
ADMIN_SECRET_KEY=$(openssl rand -hex 32)

# Alertas (opcional)
SMTP_USERNAME=alerts@tu-dominio.com
SMTP_PASSWORD=tu_password_smtp
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/xxx
PAGERDUTY_KEY=tu_pagerduty_key

# LLM Cloud (opcional)
OPENAI_API_KEY=sk-xxx
ANTHROPIC_API_KEY=sk-xxx
GEMINI_API_KEY=xxx
NVIDIA_API_KEY=xxx
EOF
chmod 600 /opt/cerebro/.env
```

### 3. Certificados TLS

```bash
# Generar certificados auto-firmados (para testing)
# En producción: usar Let's Encrypt o certificados corporativos
mkdir -p /opt/cerebro/certs
cd /opt/cerebro/certs

openssl req -x509 -newkey rsa:4096 -nodes \
    -keyout tls.key -out tls.crt \
    -days 365 -subj "/CN=cerebro.local" \
    -addext "subjectAltName=DNS:cerebro.local,DNS:admin.cerebro.local,DNS:grafana.cerebro.local,IP:10.0.1.5"
```

---

## 🚀 Despliegue Automatizado

### Opción A: Script Unificado (Recomendado)

```bash
# En máquina de control (tu laptop/servidor de deploy)
cd /path/to/cerebro-artificial

# Configurar variables
export CONTROL_PLANE_IP=10.0.1.5
export WORKER_IPS="10.0.1.10,10.0.1.11"
export NETBIRD_SETUP_KEY=sk-xxxxxxxxxxxxxxxx
export CEREBRO_VERSION=latest

# 1. Inicializar cluster (K3s + NetBird + Storage)
./scripts/deploy_cluster.sh init

# 2. Desplegar Cerebro + Observabilidad
./scripts/deploy_cluster.sh deploy

# 3. Verificar estado
./scripts/deploy_cluster.sh status
```

### Opción B: Docker Compose (Single Node / Dev)

```bash
cd /path/to/cerebro-artificial
source /opt/cerebro/.env

# Desplegar stack completo
docker-compose -f docker-compose.prod.yml up -d

# Ver logs
docker-compose -f docker-compose.prod.yml logs -f cerebro

# Ver estado
docker-compose -f docker-compose.prod.yml ps
```

### Opción C: Despliegue Manual Paso a Paso

#### Paso 1: NetBird Mesh
```bash
# En todos los nodos
curl -fsSL https://pkgs.netbird.io/install.sh | sh
netbird up --setup-key $NETBIRD_SETUP_KEY
netbird status  # Verificar conectividad
```

#### Paso 2: K3s Control Plane
```bash
# Solo en control-plane
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=v1.28.5+k3s1 \
    K3S_KUBECONFIG_MODE=644 sh -s - \
    --cluster-init \
    --tls-san 10.0.1.5 \
    --disable traefik \
    --disable servicelb \
    --flannel-backend=wireguard-native \
    --cluster-cidr=10.42.0.0/16 \
    --service-cidr=10.43.0.0/16
```

#### Paso 3: K3s Workers
```bash
# En cada worker (usar token del control-plane)
K3S_TOKEN=$(cat /var/lib/rancher/k3s/server/node-token)
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=v1.28.5+k3s1 \
    K3S_KUBECONFIG_MODE=644 sh -s - \
    --server https://10.0.1.5:6443 \
    --token $K3S_TOKEN \
    --flannel-backend=wireguard-native \
    --node-label cerebro.ai/role=worker
```

#### Paso 4: Configurar kubectl Local
```bash
scp root@10.0.1.5:/etc/rancher/k3s/k3s.yaml ~/.kube/cerebro-config
sed -i 's/127.0.0.1/10.0.1.5/' ~/.kube/cerebro-config
export KUBECONFIG=~/.kube/cerebro-config
kubectl get nodes -o wide
```

#### Paso 5: Desplegar Componentes Base
```bash
# Storage local
kubectl apply -f https://raw.githubusercontent.com/rancher/local-path-provisioner/v0.0.26/deploy/local-path-storage.yaml

# NetBird DaemonSet
kubectl apply -f - <<'EOF'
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
spec:
  selector:
    matchLabels:
      app: netbird
  template:
    metadata:
      labels:
        app: netbird
    spec:
      hostNetwork: true
      containers:
      - name: netbird
        image: netbirdio/netbird:latest
        args: ["up", "--management-url", "https://api.netbird.io", "--setup-key", "$(NETBIRD_SETUP_KEY)"]
        env:
        - name: NETBIRD_SETUP_KEY
          valueFrom:
            secretKeyRef:
              name: netbird-setup-key
              key: setup-key
        securityContext:
          privileged: true
          capabilities:
            add: ["NET_ADMIN", "SYS_MODULE"]
EOF
```

#### Paso 6: Desplegar Cerebro via Helm
```bash
# Agregar repo
helm repo add cerebro https://charts.cerebro.ai
helm repo update

# Crear namespace
kubectl create namespace cerebro

# Desplegar
helm upgrade --install cerebro cerebro/cerebro \
    --namespace cerebro \
    --set cerebro.image.tag=latest \
    --set cerebro.replicas=3 \
    --set cerebro.persistence.enabled=true \
    --set cerebro.persistence.storageClass=local-path \
    --set monitoring.enabled=true \
    --wait --timeout 10m
```

---

## 🔧 Configuración Post-Despliegue

### 1. Verificar Salud del Cluster

```bash
# Nodos
kubectl get nodes -o wide

# Pods Cerebro
kubectl get pods -n cerebro -o wide

# Servicios
kubectl get svc -n cerebro

# PVCs
kubectl get pvc -n cerebro

# NetBird
kubectl get pods -n netbird -o wide
```

### 2. Acceder a Interfaces

| Servicio | URL | Credenciales |
|----------|-----|--------------|
| **Admin Console** | https://cerebro.local/admin/ | admin / admin123 |
| **Grafana** | https://cerebro.local/grafana/ | admin / admin123 |
| **Prometheus** | https://cerebro.local/prometheus/ | - |
| **Alertmanager** | https://cerebro.local/alertmanager/ | - |

### 3. Configurar LLM Adapters (Admin Console)

1. Entrar a **Admin Console** → **Settings** → **LLM Adapters**
2. Configurar prioridades:
   - **Ollama (local)** - Prioridad 10 - Modelo: `qwen2.5:1.5b`
   - **NVIDIA NIM** - Prioridad 20 - API Key requerida
   - **Gemini** - Prioridad 30 - API Key requerida
   - **OpenAI** - Prioridad 40 - API Key requerida
   - **Anthropic** - Prioridad 50 - API Key requerida
3. Configurar rate limits y circuit breakers por adapter

### 4. Configurar Scheduler Biweekly

```bash
# Via Admin Console o API
curl -X POST https://cerebro.local/api/scheduler/series \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "test_type": "M1",
    "frequency": "biweekly",
    "start_date": "2026-12-20T09:00:00-03:00",
    "preferred_time": "09:00",
    "duration_minutes": 120
  }'

# Configurar disponibilidad estudiante
curl -X POST https://cerebro.local/api/scheduler/availability \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "preferred_days": [0,1,2,3,4],
    "preferred_time_start": "09:00",
    "preferred_time_end": "18:00",
    "blocked_dates": ["2026-12-25", "2027-01-01"]
  }'
```

---

## 📊 Operaciones Diarias

### Monitoreo

```bash
# Ver métricas en tiempo real
kubectl top pods -n cerebro
kubectl top nodes

# Ver logs Cerebro
kubectl logs -n cerebro -l app=cerebro -f --tail=100

# Ver métricas Prometheus
curl -s http://prometheus:9090/api/v1/query?query=cerebro_requests_total

# Ver estado SLOs
curl -s http://prometheus:9090/api/v1/query?query=slo_status
```

### Backup Automático

```bash
# Backup manual
./scripts/deploy_cluster.sh backup

# Ver backups
ls -la /opt/cerebro/backups/

# Backup programado (cron en control-plane)
cat > /etc/cron.d/cerebro-backup <<EOF
0 2 * * * root /opt/cerebro/scripts/deploy_cluster.sh backup >> /var/log/cerebro-backup.log 2>&1
EOF
```

### Escalado

```bash
# Escalar a 5 réplicas
./scripts/deploy_cluster.sh scale 5

# Escalar a 2 réplicas (ahorro recursos)
./scripts/deploy_cluster.sh scale 2
```

### Actualizaciones

```bash
# Actualizar a versión específica
./scripts/deploy_cluster.sh upgrade v1.2.3

# Actualizar a latest
./scripts/deploy_cluster.sh upgrade latest

# Rollback si hay problemas
helm rollback cerebro -n cerebro
```

---

## 🚨 Troubleshooting

### Problemas Comunes

#### Cerebro no inicia (CrashLoopBackOff)
```bash
# Ver logs
kubectl logs -n cerebro -l app=cerebro --previous

# Verificar recursos
kubectl describe pod -n cerebro -l app=cerebro

# Verificar PVC
kubectl get pvc -n cerebro
kubectl describe pvc -n cerebro
```

#### NetBird no conecta
```bash
# Ver estado en cada nodo
netbird status

# Ver logs DaemonSet
kubectl logs -n netbird -l app=netbird

# Verificar firewall
ufw status
# Permitir puertos NetBird: 51820/udp, 33073/tcp
```

#### K3s Worker no une al cluster
```bash
# Ver logs en worker
journalctl -u k3s-agent -f

# Ver token
cat /var/lib/rancher/k3s/server/node-token  # en control-plane

# Reunir manualmente
systemctl restart k3s-agent
```

#### PVC Pendiente (Pending)
```bash
# Ver eventos
kubectl describe pvc -n cerebro

# Verificar StorageClass
kubectl get storageclass

# Verificar provisioner
kubectl get pods -n local-path-storage
```

### Comandos de Diagnóstico Rápido

```bash
# Estado completo
./scripts/deploy_cluster.sh status

# Health check Cerebro
kubectl exec -n cerebro deploy/cerebro -- python3 -c "
from src.core.engine import CerebroArtificial
print('OK')
"

# Verificar conectividad mesh
for ip in 10.0.1.5 10.0.1.10 10.0.1.11; do
  ssh $ip "netbird status --json | jq '.peers | length'"
done

# Verificar backups
ls -la /opt/cerebro/backups/
```

---

## 🔄 Recuperación ante Desastres

### Escenario 1: Fallo Total Control Plane

```bash
# 1. Promover worker a control plane
# En worker elegido:
systemctl stop k3s-agent
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=v1.28.5+k3s1 sh -s - \
    --cluster-init --tls-san NEW_IP

# 2. Actualizar kubeconfig
scp root@NEW_IP:/etc/rancher/k3s/k3s.yaml ~/.kube/cerebro-config
sed -i 's/127.0.0.1/NEW_IP/' ~/.kube/cerebro-config

# 3. Re-unir workers restantes
# Obtener nuevo token y re-unir
```

### Escenario 2: Restaurar desde Backup

```bash
# 1. Detener Cerebro
helm uninstall cerebro -n cerebro

# 2. Restaurar etcd
kubectl cp backup/etcd-snapshot.db kube-system/etcd-pod:/tmp/
kubectl exec -n kube-system etcd-pod -- etcdctl snapshot restore /tmp/etcd-snapshot.db

# 3. Reiniciar etcd
kubectl delete pod -n kube-system -l component=etcd

# 4. Restaurar Helm
helm upgrade --install cerebro cerebro/cerebro -n cerebro -f backup/helm-values.yaml
```

### Escenario 3: Corrupción Base de Datos Cerebro

```bash
# 1. Detener Cerebro
kubectl scale deploy cerebro -n cerebro --replicas=0

# 2. Restaurar PVC desde backup
# Identificar PVC
kubectl get pvc -n cerebro

# Crear pod de restauración
kubectl run restore-db --image=alpine --rm -it --restart=Never \
  --overrides='{"spec":{"volumes":[{"name":"data","persistentVolumeClaim":{"claimName":"cerebro-data"}}],"containers":[{"name":"restore","image":"alpine","command":["tar","xzf","-","-C","/data"],"volumeMounts":[{"name":"data","mountPath":"/data"}]}]}}' -- tar xzf - -C /data < backup/cerebro-data.tar.gz

# 3. Reiniciar Cerebro
kubectl scale deploy cerebro -n cerebro --replicas=3
```

---

## 📈 Escalado y Optimización

### Horizontal Pod Autoscaler

```yaml
# hpa-cerebro.yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: cerebro-hpa
  namespace: cerebro
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: cerebro
  minReplicas: 3
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
    scaleUp:
      stabilizationWindowSeconds: 60
```

```bash
kubectl apply -f hpa-cerebro.yaml
```

### Resource Quotas

```yaml
# quota-cerebro.yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: cerebro-quota
  namespace: cerebro
spec:
  hard:
    requests.cpu: "8"
    requests.memory: 16Gi
    limits.cpu: "16"
    limits.memory: 32Gi
    persistentvolumeclaims: "10"
    services: "20"
---
apiVersion: v1
kind: LimitRange
metadata:
  name: cerebro-limits
  namespace: cerebro
spec:
  limits:
  - default:
      cpu: "500m"
      memory: "1Gi"
    defaultRequest:
      cpu: "100m"
      memory: "256Mi"
    type: Container
```

---

## 🔐 Seguridad

### Network Policies

```yaml
# network-policy-cerebro.yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: cerebro-ingress
  namespace: cerebro
spec:
  podSelector:
    matchLabels:
      app: cerebro
  policyTypes:
  - Ingress
  - Egress
  ingress:
  - from:
    - namespaceSelector:
        matchLabels:
          name: ingress-nginx
    - podSelector:
        matchLabels:
          app: netbird
    ports:
    - protocol: TCP
      port: 8080
  egress:
  - to:
    - podSelector:
        matchLabels:
          app: ollama
    ports:
    - protocol: TCP
      port: 11434
  - to:
    - namespaceSelector:
        matchLabels:
          name: kube-system
    ports:
    - protocol: TCP
      port: 53
    - protocol: UDP
      port: 53
```

### Secrets Management

```bash
# Crear secrets para API keys
kubectl create secret generic llm-secrets -n cerebro \
  --from-literal=openai-api-key=$OPENAI_API_KEY \
  --from-literal=anthropic-api-key=$ANTHROPIC_API_KEY \
  --from-literal=gemini-api-key=$GEMINI_API_KEY \
  --from-literal=nvidia-api-key=$NVIDIA_API_KEY

# Referenciar en deployment
envFrom:
- secretRef:
    name: llm-secrets
```

### Rotación de Certificados

```bash
# Renovación automática (cron mensual)
cat > /etc/cron.monthly/renew-certs <<'EOF'
#!/bin/bash
cd /opt/cerebro/certs
openssl req -x509 -newkey rsa:4096 -nodes \
    -keyout tls.key.new -out tls.crt.new \
    -days 365 -subj "/CN=cerebro.local" \
    -addext "subjectAltName=DNS:cerebro.local,IP:10.0.1.5"
mv tls.key.new tls.key
mv tls.crt.new tls.crt
systemctl reload nginx
EOF
chmod +x /etc/cron.monthly/renew-certs
```

---

## 📋 Checklist de Verificación Pre-Producción

### Infraestructura
- [ ] 3+ nodos Linux con specs mínimos
- [ ] Conectividad SSH entre todos los nodos
- [ ] IPs estáticas configuradas
- [ ] DNS local configurado (cerebro.local → control-plane IP)
- [ ] Puertos abiertos: 6443, 80, 443, 51820/udp, 33073/tcp

### NetBird
- [ ] Cuenta NetBird creada
- [ ] Setup key generada (reutilizable, 365 días)
- [ ] Grupos creados: cerebro-workers, cerebro-admin, cerebro-services
- [ ] Mesh verificado (ping entre nodos)

### K3s
- [ ] Control plane instalado y healthy
- [ ] Workers unidos y Ready
- [ ] StorageClass local-path por defecto
- [ ] CoreDNS funcionando

### Cerebro
- [ ] Helm release deployed sin errores
- [ ] Pods Running (3+ réplicas)
- [ ] PVCs Bound
- [ ] Health endpoint responde 200

### Observabilidad
- [ ] Prometheus scrapeando métricas
- [ ] Grafana dashboards cargados
- [ ] Loki recibiendo logs
- [ ] Tempo recibiendo traces
- [ ] Alertmanager enviando notificaciones de prueba

### LLM Adapters
- [ ] Ollama descargado modelo qwen2.5:1.5b
- [ ] API keys configuradas (si usa cloud)
- [ ] Rate limits y circuit breakers configurados
- [ ] Fallback probado (deshabilitar Ollama → usa cloud)

### Scheduler
- [ ] Serie M1/Ciencias/Lenguaje creada
- [ ] Disponibilidad estudiante configurada
- [ ] Notificaciones de prueba enviadas

### Seguridad
- [ ] Certificados TLS válidos
- [ ] NetworkPolicies aplicadas
- [ ] Secrets rotados (no defaults)
- [ ] RBAC configurado en Admin Console

---

## 📞 Contacto y Escalamiento

| Nivel | Contacto | SLA |
|-------|----------|-----|
| **L1 - Operaciones** | ops@cerebro.local | 4h |
| **L2 - Ingeniería** | eng@cerebro.local | 2h |
| **L3 - Arquitectura** | arch@cerebro.local | 1h |
| **Crítico (P0)** | oncall@cerebro.local | 30min |

---

## 📚 Referencias

- **Código fuente:** https://github.com/cerebro-ai/cerebro-artificial
- **Documentación API:** https://docs.cerebro.ai
- **Helm Charts:** https://charts.cerebro.ai
- **NetBird Docs:** https://netbird.io/docs
- **K3s Docs:** https://docs.k3s.io

---

## 📝 Historial de Cambios

| Versión | Fecha | Autor | Cambios |
|---------|-------|-------|---------|
| 1.0.0 | 2026-12-13 | Equipo Cerebro | Versión inicial producción-ready |

---

**🎉 ¡Despliegue Completado!** 

Tu cluster Cerebro Artificial está listo para producir. Monitorea las métricas, revisa los logs periódicamente y escala según demanda. ¡Éxitos!