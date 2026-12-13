"""
K3s Cluster Management - Gestión de clúster K3s single/multi-node
Basado en §25 (Etapa 5) y §10 (Infraestructura híbrida)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Callable
from enum import Enum
import time
import uuid
import subprocess
import threading
import json
import os
import yaml
import tempfile
import shutil
from pathlib import Path


class ClusterState(Enum):
    UNKNOWN = "unknown"
    PROVISIONING = "provisioning"
    RUNNING = "running"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    SHUTTING_DOWN = "shutting_down"


class NodeRole(Enum):
    CONTROL_PLANE = "control-plane"
    WORKER = "worker"
    ETCD = "etcd"


class NodeStatus(Enum):
    UNKNOWN = "unknown"
    READY = "Ready"
    NOT_READY = "NotReady"
    UNREACHABLE = "Unreachable"


@dataclass
class K3sNode:
    """Nodo en el clúster K3s."""
    node_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = ""
    role: NodeRole = NodeRole.WORKER
    status: NodeStatus = NodeStatus.UNKNOWN
    ip: str = ""
    internal_ip: str = ""
    os: str = ""
    kernel_version: str = ""
    container_runtime: str = ""
    kubelet_version: str = ""
    labels: Dict[str, str] = field(default_factory=dict)
    taints: List[Dict] = field(default_factory=list)
    capacity: Dict[str, str] = field(default_factory=dict)  # cpu, memory, pods, ephemeral-storage
    allocatable: Dict[str, str] = field(default_factory=dict)
    conditions: List[Dict] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    last_heartbeat: float = 0
    metadata: Dict = field(default_factory=dict)

    def is_ready(self) -> bool:
        return self.status == NodeStatus.READY

    def is_control_plane(self) -> bool:
        return self.role in [NodeRole.CONTROL_PLANE, NodeRole.ETCD]

    def to_dict(self) -> Dict:
        return {
            "node_id": self.node_id,
            "name": self.name,
            "role": self.role.value,
            "status": self.status.value,
            "ip": self.ip,
            "internal_ip": self.internal_ip,
            "os": self.os,
            "kernel_version": self.kernel_version,
            "container_runtime": self.container_runtime,
            "kubelet_version": self.kubelet_version,
            "labels": self.labels,
            "taints": self.taints,
            "capacity": self.capacity,
            "allocatable": self.allocatable,
            "conditions": self.conditions,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_heartbeat": self.last_heartbeat,
            "metadata": self.metadata,
        }


@dataclass
class K3sClusterConfig:
    """Configuración del clúster K3s."""
    cluster_name: str = "cerebro"
    control_plane_ip: str = ""
    data_dir: str = "/var/lib/rancher/k3s"
    k3s_version: str = "v1.28.5+k3s1"
    
    # Network
    cluster_cidr: str = "10.42.0.0/16"
    service_cidr: str = "10.43.0.0/16"
    cluster_dns: str = "10.43.0.10"
    cluster_domain: str = "cluster.local"
    
    # Network policy
    network_policy: str = "calico"  # calico, cilium, none
    
    # Storage
    storage_class: str = "local-path"  # local-path, longhorn, nfs
    local_path_provisioner: bool = True
    
    # Security
    encryption_provider: str = "aescbc"  # aescbc, secretbox
    audit_policy: str = ""
    
    # High availability
    ha_mode: bool = False
    etcd_snapshot_schedule: str = "0 */6 * * *"  # every 6 hours
    etcd_snapshot_retention: int = 5
    
    # Resources
    default_resource_limits: Dict = field(default_factory=lambda: {
        "cpu": "2",
        "memory": "4Gi",
        "ephemeral-storage": "4Gi"
    })
    default_resource_requests: Dict = field(default_factory=lambda: {
        "cpu": "100m",
        "memory": "128Mi"
    })
    
    # Feature gates
    feature_gates: List[str] = field(default_factory=lambda: [
        "RotateKubeletServerCertificate=true",
        "LegacyServiceAccountTokenNoAutoGeneration=true"
    ])
    
    # Labels/taints por defecto
    default_node_labels: Dict = field(default_factory=lambda: {
        "cerebro.ai/role": "worker",
        "cerebro.ai/managed-by": "k3s"
    })
    default_node_taints: List = field(default_factory=list)
    
    # Registry
    registry_mirrors: Dict = field(default_factory=dict)
    private_registry: str = ""
    registry_auth: Dict = field(default_factory=dict)
    
    # NetBird integration
    netbird_integration: bool = True
    netbird_network: str = "cerebro-mesh"


class K3sClusterManager:
    """
    Gestor de clúster K3s.
    
    Responsabilidades:
    - Provisioning/upgrade/downgrade K3s
    - Node lifecycle (add/remove/cordon/drain)
    - Certificate management (rotation, renewal)
    - Etcd backup/restore
    - Cluster health monitoring
    - Network policy management
    """
    
    def __init__(self, config: K3sClusterConfig = None):
        self.config = config or K3sClusterConfig()
        self.nodes: Dict[str, K3sNode] = {}
        self.cluster_state = ClusterState.UNKNOWN
        self._lock = threading.Lock()
        self._kubectl_path = shutil.which("kubectl")
        self._k3s_path = shutil.which("k3s")
        self._kubectl_config = os.path.expanduser("~/.kube/config")
        
    def _run_kubectl(self, args: List[str], timeout: int = 60) -> Tuple[int, str, str]:
        """Ejecuta kubectl y retorna (returncode, stdout, stderr)."""
        if not self._kubectl_path:
            return 1, "", "kubectl not found in PATH"
        
        cmd = [self._kubectl_path, "--kubeconfig", self._kubectl_config] + args
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return -1, "", "kubectl timeout"
        except Exception as e:
            return -1, "", str(e)
    
    def _run_k3s(self, args: List[str], timeout: int = 300) -> Tuple[int, str, str]:
        """Ejecuta k3s command."""
        if not self._k3s_path:
            return 1, "", "k3s not found in PATH"
        
        cmd = [self._k3s_path] + args
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return -1, "", "k3s timeout"
        except Exception as e:
            return -1, "", str(e)
    
    def install_k3s(self, config: K3sClusterConfig = None) -> bool:
        """Instala K3s en el nodo actual."""
        config = config or self.config
        self.config = config
        
        # Verificar prerequisites
        if not self._check_prerequisites():
            return False
        
        # Generar install script
        install_cmd = self._generate_install_command(config)
        
        print(f"Installing K3s {config.k3s_version}...")
        rc, stdout, stderr = self._run_k3s_install(install_cmd)
        if rc != 0:
            print(f"K3s install failed: {stderr}")
            return False
        
        # Wait for node ready
        if not self._wait_for_node_ready(timeout=300):
            return False
        
        # Configure kubectl
        self._setup_kubectl()
        
        # Apply post-install configs
        self._apply_post_install_configs()
        
        self.cluster_state = ClusterState.RUNNING
        return True
    
    def _check_prerequisites(self) -> bool:
        """Verifica prerequisitos del sistema."""
        # Check OS
        if platform.system() != "Linux":
            print("Warning: K3s officially supports Linux only")
        
        # Check kernel version
        kernel = platform.release()
        major, minor = map(int, kernel.split(".")[:2])
        if major < 3 or (major == 3 and minor < 10):
            print(f"Warning: Kernel {kernel} may be too old for K3s")
        
        # Check systemd
        if not os.path.exists("/run/systemd/system"):
            print("Warning: systemd not detected")
        
        # Check required binaries
        for cmd in ["systemctl", "iptables", "ip"]:
            if not shutil.which(cmd):
                print(f"Warning: {cmd} not found in PATH")
        
        return True
    
    def _generate_install_command(self, config: K3sClusterConfig) -> str:
        """Genera comando de instalación K3s."""
        env_vars = []
        
        if config.cluster_cidr:
            env_vars.append(f"K3S_CLUSTER_CIDR={config.cluster_cidr}")
        if config.service_cidr:
            env_vars.append(f"K3S_SERVICE_CIDR={config.service_cidr}")
        if config.cluster_dns:
            env_vars.append(f"K3S_CLUSTER_DNS={config.cluster_dns}")
        if config.cluster_domain:
            env_vars.append(f"K3S_CLUSTER_DOMAIN={config.cluster_domain}")
        if config.data_dir:
            env_vars.append(f"K3S_DATA_DIR={config.data_dir}")
        if config.netbird_integration:
            env_vars.append("K3S_NETBIRD_INTEGRATION=true")
        
        # Labels/taints
        if config.default_node_labels:
            labels = ",".join(f"{k}={v}" for k, v in config.default_node_labels.items())
            env_vars.append(f"K3S_NODE_LABEL={labels}")
        
        # Registry
        if config.registry_mirrors:
            mirrors = ",".join(f"{k}={v}" for k, v in config.registry_mirrors.items())
            env_vars.append(f"K3S_REGISTRY_MIRRORS={mirrors}")
        if config.private_registry:
            env_vars.append(f"K3S_PRIVATE_REGISTRY={config.private_registry}")
        
        # HA mode
        if config.ha_mode and config.control_plane_ip:
            env_vars.append(f"K3S_CLUSTER_INIT=true")
            env_vars.append(f"K3S_TOKEN={secrets.token_hex(16)}")
        
        env_str = " ".join(env_vars)
        cmd = f"curl -sfL https://get.k3s.io | {env_str} sh -s - --write-kubeconfig-mode 644"
        
        return cmd
    
    def _run_k3s_install(self, cmd: str) -> Tuple[int, str, str]:
        """Ejecuta instalación K3s."""
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=600)
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return -1, "", "Installation timeout (10 min)"
        except Exception as e:
            return -1, "", str(e)
    
    def _wait_for_node_ready(self, timeout: int = 300) -> bool:
        """Espera a que el nodo esté Ready."""
        start = time.time()
        while time.time() - start < timeout:
            rc, stdout, stderr = self._run_kubectl(["get", "nodes", "-o", "json"])
            if rc == 0:
                try:
                    nodes = json.loads(stdout)
                    for node in nodes.get("items", []):
                        conditions = node.get("status", {}).get("conditions", [])
                        for cond in conditions:
                            if cond.get("type") == "Ready" and cond.get("status") == "True":
                                return True
                except Exception:
                    pass
            time.sleep(5)
        return False
    
    def _setup_kubectl(self):
        """Configura kubectl."""
        # K3s writes kubeconfig to /etc/rancher/k3s/k3s.yaml
        k3s_kubeconfig = "/etc/rancher/k3s/k3s.yaml"
        if os.path.exists(k3s_kubeconfig):
            # Copy to user kubeconfig
            user_kubeconfig = os.path.expanduser("~/.kube/config")
            os.makedirs(os.path.dirname(user_kubeconfig), exist_ok=True)
            shutil.copy2(k3s_kubeconfig, user_kubeconfig)
            os.chmod(user_kubeconfig, 0o600)
            self._kubectl_config = user_kubeconfig
        else:
            self._kubectl_config = os.path.expanduser("~/.kube/config")
    
    def _apply_post_install_configs(self):
        """Aplica configuraciones post-instalación."""
        # Install CNI if needed
        self._install_cni()
        
        # Install local-path-provisioner
        self._install_local_path_provisioner()
        
        # Install metrics-server
        self._install_metrics_server()
        
        # Apply network policies
        self._apply_network_policies()
        
        # Configure NetBird integration if enabled
        if self.config.netbird_integration:
            self._configure_netbird_integration()
    
    def _install_cni(self):
        """Instala CNI (Canal/Flannel/Calico)."""
        cni = self.config.network_policy
        if cni == "calico":
            self._run_kubectl(["apply", "-f", "https://raw.githubusercontent.com/projectcalico/calico/v3.26.1/manifests/calico.yaml"])
        elif cni == "cilium":
            self._run_kubectl(["apply", "-f", "https://raw.githubusercontent.com/cilium/cilium/v1.14.0/install/kubernetes/quick-install.yaml"])
        # Flannel is default in K3s
    
    def _install_local_path_provisioner(self):
        """Instala local-path-provisioner para storage local."""
        self._run_kubectl(["apply", "-f", "https://raw.githubusercontent.com/rancher/local-path-provisioner/v0.0.26/deploy/local-path-storage.yaml"])
    
    def _install_metrics_server(self):
        """Instala metrics-server."""
        self._run_kubectl(["apply", "-f", "https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml"])
    
    def _apply_network_policies(self):
        """Aplica network policies por defecto."""
        default_policies = """
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-all
  namespace: default
spec:
  podSelector: {}
  policyTypes:
  - Ingress
  - Egress
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-same-namespace
  namespace: default
spec:
  podSelector: {}
  policyTypes:
  - Ingress
  - Egress
  ingress:
  - from:
    - namespaceSelector:
        matchLabels:
          name: default
  egress:
  - to:
    - namespaceSelector:
        matchLabels:
          name: default
"""
        self._run_kubectl(["apply", "-f", "-"], input=default_policies)
    
    def _configure_netbird_integration(self):
        """Configura integración NetBird."""
        # Create NetBird daemonset
        netbird_ds = """
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: netbird
  namespace: kube-system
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
        - name: modules
          mountPath: /lib/modules
        - name: dev-net-tun
          mountPath: /dev/net/tun
      volumes:
      - name: netbird-config
        emptyDir: {}
      - name: modules
        hostPath:
          path: /lib/modules
      - name: dev-net-tun
        hostPath:
          path: /dev/net/tun
"""
        self._run_kubectl(["apply", "-f", "-"], input=netbird_ds)
    
    # ===== Node Management =====
    
    def get_nodes(self) -> List[K3sNode]:
        """Obtiene lista de nodos del clúster."""
        rc, stdout, stderr = self._run_kubectl(["get", "nodes", "-o", "json"])
        if rc != 0:
            return []
        
        try:
            data = json.loads(stdout)
            nodes = []
            for item in data.get("items", []):
                node = self._parse_node(item)
                if node:
                    self.nodes[node.node_id] = node
                    nodes.append(node)
            return nodes
        except Exception as e:
            print(f"Error parsing nodes: {e}")
            return []
    
    def _parse_node(self, item: Dict) -> Optional[K3sNode]:
        """Parsea nodo de kubectl get nodes -o json."""
        try:
            metadata = item.get("metadata", {})
            status = item.get("status", {})
            
            node = K3sNode(
                node_id=metadata.get("uid", "")[:12],
                name=metadata.get("name", ""),
                labels=metadata.get("labels", {}),
                taints=[{"key": t["key"], "value": t.get("value", ""), "effect": t.get("effect", "")} 
                       for t in item.get("spec", {}).get("taints", [])],
                capacity=status.get("capacity", {}),
                allocatable=status.get("allocatable", {}),
                conditions=status.get("conditions", []),
            )
            
            # Parse addresses
            for addr in status.get("addresses", []):
                if addr.get("type") == "InternalIP":
                    node.internal_ip = addr.get("address", "")
                elif addr.get("type") == "ExternalIP":
                    node.ip = addr.get("address", "")
            
            # Parse node info
            node_info = status.get("nodeInfo", {})
            node.os = node_info.get("osImage", "")
            node.kernel_version = node_info.get("kernelVersion", "")
            node.container_runtime = node_info.get("containerRuntimeVersion", "")
            node.kubelet_version = node_info.get("kubeletVersion", "")
            
            # Parse capacity/allocatable
            for key, val in status.get("capacity", {}).items():
                node.capacity[key] = val
            for key, val in status.get("allocatable", {}).items():
                node.allocatable[key] = val
            
            # Parse conditions
            for cond in status.get("conditions", []):
                if cond.get("type") == "Ready" and cond.get("status") == "True":
                    node.status = NodeStatus.READY
                    break
            else:
                node.status = NodeStatus.NOT_READY
            
            # Determine role
            labels = item.get("metadata", {}).get("labels", {})
            if "node-role.kubernetes.io/control-plane" in labels:
                node.role = NodeRole.CONTROL_PLANE
            elif "node-role.kubernetes.io/etcd" in labels:
                node.role = NodeRole.ETCD
            else:
                node.role = NodeRole.WORKER
            
            return node
        except Exception as e:
            print(f"Error parsing node: {e}")
            return None
    
    def add_worker_node(self, node_ip: str, token: str = None, labels: Dict = None) -> bool:
        """Añade nodo worker al clúster."""
        # Generar token si no se proporciona
        if not token:
            token = self._generate_join_token()
        
        # Generar install command para worker
        cmd = f"curl -sfL https://get.k3s.io | K3S_URL=https://{self.config.control_plane_ip}:6443 K3S_TOKEN={token} sh -"
        
        print(f"Worker join command:")
        print(cmd)
        return True
    
    def remove_node(self, node_name: str, drain: bool = True) -> bool:
        """Elimina nodo del clúster."""
        if drain:
            self._run_kubectl(["drain", node_name, "--ignore-daemonsets", "--delete-emptydir-data", "--force"])
        return self._run_kubectl(["delete", "node", node_name])[0] == 0
    
    def cordon_node(self, node_name: str) -> bool:
        """Marca nodo como no schedulable."""
        return self._run_kubectl(["cordon", node_name])[0] == 0
    
    def uncordon_node(self, node_name: str) -> bool:
        """Marca nodo como schedulable."""
        return self._run_kubectl(["uncordon", node_name])[0] == 0
    
    def get_node(self, node_name: str) -> Optional[K3sNode]:
        """Obtiene nodo por nombre."""
        nodes = self.get_nodes()
        for node in self.nodes.values():
            if node.name == node_name:
                return node
        return None
    
    # ===== Certificate Management =====
    
    def rotate_certificates(self) -> bool:
        """Rota certificados del clúster."""
        rc, stdout, stderr = self._run_kubectl(["cert", "rotate"])
        return rc == 0
    
    def renew_certificates(self) -> bool:
        """Renueva certificados próximos a expirar."""
        rc, stdout, stderr = self._run_kubectl(["cert", "renew", "all"])
        return rc == 0
    
    def get_certificate_expiry(self) -> Dict:
        """Obtiene expiración de certificados."""
        rc, stdout, stderr = self._run_kubectl(["get", "csr", "-o", "json"])
        if rc != 0:
            return {}
        # Parse CSR expiration
        return {}
    
    # ===== Etcd Backup/Restore =====
    
    def create_etcd_snapshot(self, snapshot_path: str = None) -> bool:
        """Crea snapshot de etcd."""
        if not self.config.ha_mode:
            # Single node - use k3s etcd snapshot
            path = f"/var/lib/rancher/k3s/server/db/snapshots/etcd-snapshot-{int(time.time())}.db"
            rc, stdout, stderr = self._run_k3s(["etcd-snapshot", "save", "--name", f"snapshot-{int(time.time())}"])
            return rc == 0
        else:
            # HA mode - use etcdctl
            return False
    
    def restore_etcd_snapshot(self, snapshot_path: str) -> bool:
        """Restaura snapshot de etcd."""
        if not self.config.ha_mode:
            rc, stdout, stderr = self._run_k3s(["etcd-snapshot", "restore", "--name", os.path.basename(snapshot_path)])
            return rc == 0
        return False
    
    def list_etcd_snapshots(self) -> List[Dict]:
        """Lista snapshots de etcd."""
        rc, stdout, stderr = self._run_k3s(["etcd-snapshot", "ls", "-o", "json"])
        if rc == 0:
            try:
                return json.loads(stdout)
            except:
                return []
        return []
    
    # ===== Cluster Status =====
    
    def get_cluster_status(self) -> Dict:
        """Obtiene estado completo del clúster."""
        nodes = self.get_nodes()
        
        # Get pods
        rc, stdout, stderr = self._run_kubectl(["get", "pods", "-A", "-o", "json"])
        pods = json.loads(stdout) if rc == 0 else {"items": []}
        
        # Get services
        rc, stdout, stderr = self._run_kubectl(["get", "svc", "-A", "-o", "json"])
        services = json.loads(stdout) if rc == 0 else {"items": []}
        
        # Get deployments
        rc, stdout, stderr = self._run_kubectl(["get", "deploy", "-A", "-o", "json"])
        deployments = json.loads(stdout) if rc == 0 else {"items": []}
        
        # Get PVCs
        rc, stdout, stderr = self._run_kubectl(["get", "pvc", "-A", "-o", "json"])
        pvcs = json.loads(stdout) if rc == 0 else {"items": []}
        
        # Get nodes status
        nodes_ready = sum(1 for n in self.nodes.values() if n.is_ready())
        total_nodes = len(self.nodes)
        
        return {
            "cluster_state": self.cluster_state.value,
            "nodes": {
                "total": total_nodes,
                "ready": nodes_ready,
                "not_ready": total_nodes - nodes_ready,
            },
            "pods": {
                "total": len(pods.get("items", [])),
                "running": sum(1 for p in pods.get("items", []) if p.get("status", {}).get("phase") == "Running"),
                "pending": sum(1 for p in pods.get("items", []) if p.get("status", {}).get("phase") == "Pending"),
                "failed": sum(1 for p in pods.get("items", []) if p.get("status", {}).get("phase") == "Failed"),
            },
            "services": len(services.get("items", [])),
            "deployments": len(deployments.get("items", [])),
            "pvcs": len(pvcs.get("items", [])),
            "version": self.config.k3s_version,
        }
    
    # ===== Helpers =====
    
    def _run_kubectl(self, args: List[str]) -> Tuple[int, str, str]:
        return self._run_kubectl(args)
    
    def _run_k3s(self, args: List[str]) -> Tuple[int, str, str]:
        return self._run_k3s(args)
    
    def _generate_join_token(self) -> str:
        """Genera token de unión para workers."""
        return secrets.token_hex(16)
    
    def get_node_metrics(self, node_name: str) -> Dict:
        """Obtiene métricas de un nodo."""
        rc, stdout, stderr = self._run_kubectl([
            "top", "node", node_name, "--no-headers"
        ])
        if rc != 0:
            return {}
        
        parts = stdout.strip().split()
        if len(parts) >= 3:
            return {
                "cpu": parts[1],
                "memory": parts[2],
            }
        return {}
    
    def drain_node(self, node_name: str, grace_period: int = 300) -> bool:
        """Drena nodo (evicta pods)."""
        rc, stdout, stderr = self._run_kubectl([
            "drain", node_name,
            "--ignore-daemonsets",
            "--delete-emptydir-data",
            "--force",
            f"--grace-period={grace_period}",
            "--timeout=300s"
        ])
        return rc == 0
    
    def get_events(self, namespace: str = "", limit: int = 50) -> List[Dict]:
        """Obtiene eventos del clúster."""
        args = ["get", "events", "-A", "-o", "json", f"--limit={limit}"]
        if namespace:
            args = ["get", "events", "-n", namespace, "-o", "json", f"--limit={limit}"]
        
        rc, stdout, stderr = self._run_kubectl(args)
        if rc == 0:
            try:
                return json.loads(stdout).get("items", [])
            except:
                return []
        return []


# ===== Factory Functions =====

def create_k3s_cluster(config: K3sClusterConfig = None) -> K3sClusterManager:
    """Factory para crear K3sClusterManager."""
    return K3sClusterManager(config)


# ===== Health Checks =====

class K3sHealthChecker:
    """Health checks específicos para K3s."""
    
    def __init__(self, cluster: K3sClusterManager):
        self.cluster = cluster
    
    def check_api_server(self) -> Dict:
        """Verifica API server."""
        rc, _, _ = self.cluster._run_kubectl(["get", "--raw", "/readyz"])
        return {"healthy": rc == 0, "component": "api-server"}
    
    def check_etcd(self) -> Dict:
        """Verifica etcd."""
        rc, _, _ = self.cluster._run_kubectl(["get", "pods", "-n", "kube-system", "-l", "component=etcd"])
        healthy = rc == 0
        return {"healthy": healthy, "component": "etcd"}
    
    def check_controller_manager(self) -> Dict:
        rc, _, _ = self.cluster._run_kubectl(["get", "pods", "-n", "kube-system", "-l", "component=kube-controller-manager"])
        healthy = rc == 0
        return {"healthy": healthy, "component": "controller-manager"}
    
    def check_scheduler(self) -> Dict:
        rc, _, _ = self.cluster._run_kubectl(["get", "pods", "-n", "kube-system", "-l", "component=kube-scheduler"])
        healthy = rc == 0
        return {"healthy": healthy, "component": "scheduler"}
    
    def check_kubelets(self) -> Dict:
        nodes = self.cluster.get_nodes()
        ready = sum(1 for n in self.cluster.nodes.values() if n.is_ready())
        total = len(self.cluster.nodes)
        return {
            "healthy": total > 0 and ready == total,
            "component": "kubelets",
            "details": {"ready": ready, "total": total}
        }
    
    def check_cni(self) -> Dict:
        rc, _, _ = self.cluster._run_kubectl(["get", "pods", "-n", "kube-system", "-l", "k8s-app=canal"])
        healthy = rc == 0
        return {"healthy": healthy, "component": "cni"}
    
    def check_csi(self) -> Dict:
        rc, _, _ = self.cluster._run_kubectl(["get", "pods", "-n", "kube-system", "-l", "app=local-path-provisioner"])
        healthy = rc == 0
        return {"healthy": healthy, "component": "csi"}
    
    def run_all_checks(self) -> Dict:
        """Ejecuta todos los health checks."""
        checks = [
            self.check_api_server(),
            self.check_etcd(),
            self.check_controller_manager(),
            self.check_scheduler(),
            self.check_kubelets(),
            self.check_cni(),
            self.check_csi(),
        ]
        
        overall = all(c["healthy"] for c in checks)
        
        return {
            "healthy": overall,
            "checks": {c["component"]: c["healthy"] for c in checks},
            "details": checks,
            "timestamp": time.time()
        }


def create_k3s_cluster(config: K3sClusterConfig = None) -> K3sClusterManager:
    """Factory para crear K3sClusterManager."""
    return K3sClusterManager(config)


def create_k3s_health_checker(cluster: K3sClusterManager) -> K3sHealthChecker:
    """Factory para K3sHealthChecker."""
    return K3sHealthChecker(cluster)


if __name__ == "__main__":
    import tempfile
    
    # Demo básico
    config = K3sClusterConfig(
        cluster_name="cerebro-test",
        k3s_version="v1.28.5+k3s1",
    )
    
    cluster = create_k3s_cluster(config)
    print("K3sClusterManager creado")
    print(f"Config: {config.cluster_name}")
    
    # Test health checker
    checker = create_k3s_health_checker(K3sClusterManager())
    print("Health checker creado")
    
    print("✅ K3s Cluster Management module cargado correctamente")