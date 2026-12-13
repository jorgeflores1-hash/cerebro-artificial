"""
Node Affinity & Local Persistence - Gestión de afinidad de nodos y volúmenes locales
Basado en §25 (Etapa 5) y §10 (Infraestructura híbrida)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Set
from enum import Enum
import time
import uuid
import json
import threading
from pathlib import Path


class VolumeMode(Enum):
    FILESYSTEM = "Filesystem"
    BLOCK = "Block"


class AccessMode(Enum):
    READ_WRITE_ONCE = "ReadWriteOnce"
    READ_WRITE_MANY = "ReadWriteMany"
    READ_ONLY_MANY = "ReadOnlyMany"


class VolumeBindingMode(Enum):
    IMMEDIATE = "Immediate"
    WAIT_FOR_FIRST_CONSUMER = "WaitForFirstConsumer"


@dataclass
class NodeAffinityRule:
    """Regla de afinidad/anti-afinidad de nodo."""
    key: str
    operator: str  # In, NotIn, Exists, DoesNotExist, Gt, Lt
    values: List[str] = field(default_factory=list)
    topology_key: str = "kubernetes.io/hostname"


@dataclass
class NodeSelectorRequirement:
    """Requisito de selector de nodo."""
    key: str
    operator: str  # In, NotIn, Exists, DoesNotExist, Gt, Lt
    values: List[str] = field(default_factory=list)


@dataclass
class NodeAffinity:
    """Configuración de afinidad de nodo."""
    required_during_scheduling: List[NodeSelectorRequirement] = field(default_factory=list)
    preferred_during_scheduling: List[Tuple[int, List[NodeSelectorRequirement]]] = field(default_factory=list)
    # (weight, requirements)


@dataclass
class PodAffinity:
    """Configuración de afinidad entre pods."""
    required_during_scheduling: List[Dict] = field(default_factory=list)
    preferred_during_scheduling: List[Tuple[int, Dict]] = field(default_factory=list)


@dataclass
class PodAntiAffinity:
    """Configuración de anti-afinidad entre pods."""
    required_during_scheduling: List[Dict] = field(default_factory=list)
    preferred_during_scheduling: List[Tuple[int, Dict]] = field(default_factory=list)


@dataclass
class LocalVolume:
    """Volumen local en nodo."""
    pv_name: str
    node_name: str
    path: str
    capacity: str
    access_modes: List[str] = field(default_factory=lambda: ["ReadWriteOnce"])
    volume_mode: VolumeMode = VolumeMode.FILESYSTEM
    storage_class: str = "local-path"
    node_affinity: Optional[Dict] = None
    persistent: bool = True
    phase: str = "Available"  # Available, Bound, Released, Failed
    claimed_by: str = ""  # PVC name
    created_at: float = field(default_factory=time.time)


@dataclass
class LocalPVSpec:
    """Especificación para Local PersistentVolume."""
    name: str
    node_name: str
    path: str
    capacity: str
    access_modes: List[str] = field(default_factory=lambda: ["ReadWriteOnce"])
    volume_mode: VolumeMode = VolumeMode.FILESYSTEM
    storage_class: str = "local-path"
    fs_type: str = "ext4"
    mount_options: List[str] = field(default_factory=list)


class NodeAffinityManager:
    """
    Gestor de afinidad de nodos y volúmenes locales.
    
    Responsabilidades:
    - NodeAffinity/PodAffinity/PodAntiAffinity para scheduling
    - Local PersistentVolumes con node affinity
    - LocalPathProvisioner management
    - VolumeBindingMode WaitForFirstConsumer
    - Topology spread constraints
    """
    
    def __init__(self):
        self.volumes: Dict[str, LocalVolume] = {}
        self.pv_specs: Dict[str, LocalPVSpec] = {}
        self._lock = threading.Lock()
    
    def create_node_affinity(self, 
                            required: List[Dict] = None,
                            preferred: List[Tuple[int, Dict]] = None) -> Dict:
        """Crea configuración de nodeAffinity."""
        affinity = {}
        
        if required:
            terms = []
            for req in required:
                term = {
                    "matchExpressions": [{
                        "key": expr["key"],
                        "operator": expr["operator"],
                        "values": expr.get("values", [])
                    } for expr in req.get("expressions", [])]
                }
                terms.append(term)
            affinity["requiredDuringSchedulingIgnoredDuringExecution"] = terms
        
        if preferred:
            prefs = []
            for weight, pref in preferred:
                pref_term = {
                    "weight": weight,
                    "preference": {
                        "matchExpressions": [{
                            "key": expr["key"],
                            "operator": expr["operator"],
                            "values": expr.get("values", [])
                        } for expr in pref.get("expressions", [])]
                    }
                }
                prefs.append(pref_term)
            affinity["preferredDuringSchedulingIgnoredDuringExecution"] = prefs
        
        return affinity if affinity else {}
    
    def create_pod_affinity(self,
                           required: List[Dict] = None,
                           preferred: List[Tuple[int, Dict]] = None) -> Dict:
        """Crea podAffinity."""
        affinity = {}
        
        if required:
            terms = []
            for req in required:
                term = {
                    "labelSelector": req.get("labelSelector", {}),
                    "namespaceSelector": req.get("namespaceSelector"),
                    "topologyKey": req.get("topologyKey", "kubernetes.io/hostname"),
                }
                if "namespaces" in req:
                    term["namespaces"] = req["namespaces"]
                terms.append(term)
            affinity["requiredDuringSchedulingIgnoredDuringExecution"] = terms
        
        if preferred:
            prefs = []
            for weight, pref in preferred:
                pref_term = {
                    "weight": weight,
                    "podAffinityTerm": {
                        "labelSelector": pref.get("labelSelector", {}),
                        "namespaceSelector": pref.get("namespaceSelector"),
                        "topologyKey": pref.get("topologyKey", "kubernetes.io/hostname"),
                    }
                }
                if "namespaces" in pref:
                    pref_term["podAffinityTerm"]["namespaces"] = pref["namespaces"]
                prefs.append(pref_term)
            affinity["preferredDuringSchedulingIgnoredDuringExecution"] = prefs
        
        return affinity if affinity else {}
    
    def create_pod_anti_affinity(self,
                                required: List[Dict] = None,
                                preferred: List[Tuple[int, Dict]] = None) -> Dict:
        """Crea podAntiAffinity."""
        affinity = {}
        
        if required:
            terms = []
            for req in required:
                term = {
                    "labelSelector": req.get("labelSelector", {}),
                    "namespaceSelector": req.get("namespaceSelector"),
                    "topologyKey": req.get("topologyKey", "kubernetes.io/hostname"),
                }
                if "namespaces" in req:
                    term["namespaces"] = req["namespaces"]
                terms.append(term)
            affinity["requiredDuringSchedulingIgnoredDuringExecution"] = terms
        
        if preferred:
            prefs = []
            for weight, pref in preferred:
                pref_term = {
                    "weight": weight,
                    "podAffinityTerm": {
                        "labelSelector": pref.get("labelSelector", {}),
                        "namespaceSelector": pref.get("namespaceSelector"),
                        "topologyKey": pref.get("topologyKey", "kubernetes.io/hostname"),
                    }
                }
                if "namespaces" in pref:
                    pref_term["podAffinityTerm"]["namespaces"] = pref["namespaces"]
                prefs.append(pref_term)
            affinity["preferredDuringSchedulingIgnoredDuringExecution"] = prefs
        
        return affinity if affinity else {}
    
    def create_topology_spread_constraint(self,
                                          max_skew: int,
                                          topology_key: str,
                                          when_unsatisfiable: str = "DoNotSchedule",
                                          label_selector: Dict = None,
                                          min_domains: int = 0,
                                          node_affinity_policy: str = "Honor") -> Dict:
        """
        Crea topologySpreadConstraint.
        
        Args:
            max_skew: Máxima diferencia de pods entre dominios
            topology_key: Clave de topología (ej: topology.kubernetes.io/zone)
            when_unsatisfiable: DoNotSchedule | ScheduleAnyway
            label_selector: Selector de pods a los que aplicar
            min_domains: Mínimo dominios esperados
            node_affinity_policy: Honor | Ignore
        """
        return {
            "maxSkew": max_skew,
            "topologyKey": topology_key,
            "whenUnsatisfiable": when_unsatisfiable,
            "labelSelector": label_selector or {},
            "minDomains": min_domains,
            "nodeAffinityPolicy": node_affinity_policy,
        }
    
    # ===== Local Persistent Volumes =====
    
    def create_local_pv(self, spec: LocalPVSpec) -> Dict:
        """Genera YAML de Local PersistentVolume."""
        pv = {
            "apiVersion": "v1",
            "kind": "PersistentVolume",
            "metadata": {
                "name": spec.name,
                "labels": {
                    "cerebro.ai/volume-type": "local",
                    "cerebro.ai/node": spec.node_name,
                },
                "annotations": {
                    "pv.kubernetes.io/provisioned-by": "local-path-provisioner"
                }
            },
            "spec": {
                "capacity": {
                    "storage": spec.capacity
                },
                "volumeMode": spec.volume_mode.value,
                "accessModes": spec.access_modes,
                "persistentVolumeReclaimPolicy": "Retain",
                "storageClassName": spec.storage_class,
                "local": {
                    "path": spec.path,
                    "fsType": spec.fs_type,
                },
                "nodeAffinity": {
                    "required": {
                        "nodeSelectorTerms": [{
                            "matchExpressions": [{
                                "key": "kubernetes.io/hostname",
                                "operator": "In",
                                "values": [spec.node_name]
                            }]
                        }]
                    }
                },
                "mountOptions": spec.mount_options,
            }
        }
        return pv
    
    def create_local_pvc(self,
                         name: str,
                         namespace: str,
                         storage: str,
                         storage_class: str = "local-path",
                         access_modes: List[str] = None,
                         volume_mode: VolumeMode = VolumeMode.FILESYSTEM,
                         selector: Dict = None) -> Dict:
        """Genera YAML de PVC para volumen local."""
        pvc = {
            "apiVersion": "v1",
            "kind": "PersistentVolumeClaim",
            "metadata": {
                "name": name,
                "namespace": namespace,
                "labels": {
                    "cerebro.ai/volume-type": "local",
                }
            },
            "spec": {
                "accessModes": access_modes or ["ReadWriteOnce"],
                "resources": {
                    "requests": {
                        "storage": storage
                    }
                },
                "storageClassName": storage_class,
                "volumeMode": volume_mode.value,
            }
        }
        if selector:
            pvc["spec"]["selector"] = selector
        return pvc
    
    def create_local_path_storageclass(self, name: str = "local-path",
                                        provisioner: str = "rancher.io/local-path",
                                        reclaim_policy: str = "Delete",
                                        volume_binding_mode: VolumeBindingMode = VolumeBindingMode.WAIT_FOR_FIRST_CONSUMER,
                                        fs_type: str = "ext4") -> Dict:
        """Genera StorageClass para local-path-provisioner."""
        return {
            "apiVersion": "storage.k8s.io/v1",
            "kind": "StorageClass",
            "metadata": {
                "name": name,
                "annotations": {
                    "storageclass.kubernetes.io/is-default-class": "true"
                }
            },
            "provisioner": provisioner,
            "reclaimPolicy": reclaim_policy,
            "volumeBindingMode": volume_binding_mode.value,
            "parameters": {
                "fsType": fs_type,
            },
        }
    
    def create_local_pv_yaml(self, spec: LocalPVSpec) -> str:
        """Genera YAML completo para Local PV + PVC + StorageClass."""
        import yaml
        
        pv = self.create_local_pv(spec)
        pvc = self.create_local_pvc(
            name=f"{spec.name}-pvc",
            namespace="default",
            storage=spec.capacity,
            storage_class="local-path",
            access_modes=spec.access_modes,
            volume_mode=spec.volume_mode,
        )
        sc = self.create_local_path_storageclass()
        
        docs = [pv, spec.create_local_pvc(), sc]  # type: ignore
        return yaml.dump_all(docs)
    
    def register_volume(self, volume: LocalVolume):
        """Registra volumen local."""
        with self._lock:
            self.volumes[volume.pv_name] = volume
    
    def create_volume(self, spec: LocalPVSpec) -> LocalVolume:
        """Crea volumen local."""
        pv = self.create_local_pv(spec)
        volume = LocalVolume(
            pv_name=spec.name,
            node_name=spec.node_name,
            path=spec.path,
            capacity=spec.capacity,
            access_modes=spec.access_modes,
            volume_mode=spec.volume_mode,
            storage_class=spec.storage_class,
        )
        with self._lock:
            self.volumes[volume.pv_name] = volume
            self.pv_specs[spec.name] = spec
        return volume
    
    def bind_volume(self, pv_name: str, pvc_name: str) -> bool:
        """Vincula PV a PVC."""
        with self._lock:
            if pv_name in self.volumes:
                self.volumes[pv_name].phase = "Bound"
                self.volumes[pv_name].claimed_by = pvc_name
                return True
        return False
    
    def release_volume(self, pv_name: str) -> bool:
        """Libera volumen (para reuse)."""
        with self._lock:
            if pv_name in self.volumes:
                self.volumes[pv_name].phase = "Released"
                self.volumes[pv_name].claimed_by = ""
                return True
        return False
    
    def delete_volume(self, pv_name: str) -> bool:
        """Elimina volumen."""
        with self._lock:
            if pv_name in self.volumes:
                del self.volumes[pv_name]
                return True
        return False
    
    def get_volume(self, pv_name: str) -> Optional[LocalVolume]:
        with self._lock:
            return self.volumes.get(pv_name)
    
    def list_volumes(self, node_name: str = None, phase: str = None) -> List[LocalVolume]:
        with self._lock:
            volumes = list(self.volumes.values())
            if node_name:
                volumes = [v for v in volumes if v.node_name == node_name]
            if phase:
                volumes = [v for v in volumes if v.phase == phase]
            return volumes
    
    def get_node_affinity_for_volume(self, volume: LocalVolume) -> Dict:
        """Genera nodeAffinity para volumen."""
        return {
            "required": {
                "nodeSelectorTerms": [{
                    "matchExpressions": [{
                        "key": "kubernetes.io/hostname",
                        "operator": "In",
                        "values": [volume.node_name]
                    }]
                }]
            }
        }
    
    def generate_pv_yaml(self, volume: LocalVolume) -> str:
        """Genera YAML de PV para volumen."""
        import yaml
        spec = LocalPVSpec(
            name=volume.pv_name,
            node_name=volume.node_name,
            path=volume.path,
            capacity=volume.capacity,
            access_modes=volume.access_modes,
            volume_mode=volume.volume_mode,
            storage_class=volume.storage_class,
        )
        return yaml.dump(self.create_local_pv(
            LocalPVSpec(
                name=volume.pv_name,
                node_name=volume.node_name,
                path=volume.path,
                capacity=volume.capacity,
                access_modes=volume.access_modes,
                volume_mode=volume.volume_mode,
                storage_class=volume.storage_class,
            )
        ))


class NodeAffinityHelper:
    """Helper para construir reglas de afinidad comunes."""
    
    @staticmethod
    def require_node(hostname: str) -> Dict:
        """Requiere nodo específico."""
        return {
            "requiredDuringSchedulingIgnoredDuringExecution": [{
                "matchExpressions": [{
                    "key": "kubernetes.io/hostname",
                    "operator": "In",
                    "values": [hostname]
                }]
            }]
        }
    
    @staticmethod
    def require_zone(zone: str) -> Dict:
        return {
            "requiredDuringSchedulingIgnoredDuringExecution": [{
                "matchExpressions": [{
                    "key": "topology.kubernetes.io/zone",
                    "operator": "In",
                    "values": [zone]
                }]
            }]
        }
    
    @staticmethod
    def require_region(region: str) -> Dict:
        return {
            "requiredDuringSchedulingIgnoredDuringExecution": [{
                "matchExpressions": [{
                    "key": "topology.kubernetes.io/region",
                    "operator": "In",
                    "values": [region]
                }]
            }]
        }
    
    @staticmethod
    def prefer_zone(zone: str, weight: int = 50) -> Dict:
        return {
            "preferredDuringSchedulingIgnoredDuringExecution": [{
                "weight": weight,
                "preference": {
                    "matchExpressions": [{
                        "key": "topology.kubernetes.io/zone",
                        "operator": "In",
                        "values": [zone]
                    }]
                }
            }]
        }
    
    @staticmethod
    def prefer_zone_spread(topology_key: str = "topology.kubernetes.io/zone", 
                           weight: int = 50) -> Dict:
        return {
            "preferredDuringSchedulingIgnoredDuringExecution": [{
                "weight": weight,
                "preference": {
                    "matchExpressions": [{
                        "key": topology_key,
                        "operator": "Exists",
                    }]
                }
            }]
        }
    
    @staticmethod
    def anti_affinity_same_app(app_label: str = "app", weight: int = 100) -> Dict:
        """Anti-afinidad para pods con mismo label app."""
        return {
            "podAntiAffinity": {
                "preferredDuringSchedulingIgnoredDuringExecution": [{
                    "weight": weight,
                    "podAffinityTerm": {
                        "labelSelector": {
                            "matchExpressions": [{
                                "key": app_label,
                                "operator": "In",
                                "values": [""]  # Se llenará en runtime
                            }]
                        },
                        "topologyKey": "kubernetes.io/hostname"
                    }
                }]
            }
        }
    
    @staticmethod
    def require_gpu() -> Dict:
        return {
            "requiredDuringSchedulingIgnoredDuringExecution": [{
                "matchExpressions": [{
                    "key": "nvidia.com/gpu",
                    "operator": "Exists",
                }]
            }]
        }
    
    @staticmethod
    def require_amd_gpu() -> Dict:
        return {
            "requiredDuringSchedulingIgnoredDuringExecution": [{
                "matchExpressions": [{
                    "key": "amd.com/gpu",
                    "operator": "Exists",
                }]
            }]
        }


# ===== KUBERNETES MANIFEST GENERATORS =====

def generate_pod_affinity_spec(affinity_rules: List[Dict]) -> Dict:
    """Genera spec de podAffinity a partir de reglas."""
    affinity = {"podAffinity": {}, "podAntiAffinity": {}}
    
    for rule in affinity_rules:
        if rule["type"] == "podAffinity":
            if "required" in rule:
                affinity["podAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"] = rule["required"]
            if "preferred" in rule:
                affinity["podAffinity"]["preferredDuringSchedulingIgnoredDuringExecution"] = rule["preferred"]
        elif rule["type"] == "podAntiAffinity":
            if "required" in rule:
                affinity["podAntiAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"] = rule["required"]
            if "preferred" in rule:
                affinity["podAntiAffinity"]["preferredDuringSchedulingIgnoredDuringExecution"] = rule["preferred"]
    
    return affinity


def generate_node_affinity_spec(rules: List[Dict]) -> Dict:
    """Genera spec de nodeAffinity."""
    affinity = {"nodeAffinity": {}}
    
    required = []
    preferred = []
    
    for rule in rules:
        if rule.get("required"):
            required.append(rule["required"])
        if rule.get("preferred"):
            for pref in rule["preferred"]:
                preferred.append((pref.get("weight", 50), pref["preference"]))
    
    if required:
        affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"] = required
    if preferred:
        affinity["nodeAffinity"]["preferredDuringSchedulingIgnoredDuringExecution"] = [
            {"weight": w, "preference": p} for w, p in preferred
        ]
    
    return affinity


def generate_topology_spread_constraints(rules: List[Dict]) -> List[Dict]:
    """Genera topologySpreadConstraints."""
    constraints = []
    for rule in rules:
        constraints.append({
            "maxSkew": rule.get("maxSkew", 1),
            "topologyKey": rule.get("topologyKey", "topology.kubernetes.io/zone"),
            "whenUnsatisfiable": rule.get("whenUnsatisfiable", "DoNotSchedule"),
            "labelSelector": rule.get("labelSelector", {}),
            "minDomains": rule.get("minDomains", 0),
            "nodeAffinityPolicy": rule.get("nodeAffinityPolicy", "Honor"),
        })
    return constraints


# ===== KUBERNETES MANIFEST GENERATORS =====

def generate_pv_yaml(spec: 'LocalPVSpec') -> str:
    """Genera YAML de PersistentVolume local."""
    import yaml
    affinity_mgr = NodeAffinityManager()
    pv_dict = affinity_mgr.create_local_pv(spec)
    import yaml
    return yaml.dump(pv_dict, default_flow_style=False)


def generate_pvc_yaml(name: str, namespace: str, storage: str,
                      storage_class: str = "local-path",
                      access_modes: List[str] = None,
                      volume_mode: str = "Filesystem",
                      selector: Dict = None) -> str:
    """Genera YAML de PVC."""
    import yaml
    affinity_mgr = NodeAffinityManager()
    pvc_dict = affinity_mgr.create_local_pvc(
        name=name,
        namespace=namespace,
        storage=storage,
        storage_class=storage_class,
        access_modes=access_modes,
        volume_mode=VolumeMode(volume_mode),
        selector=selector,
    )
    return yaml.dump(pvc_dict, default_flow_style=False)


def generate_storageclass_yaml(name: str = "local-path",
                                provisioner: str = "rancher.io/local-path",
                                reclaim_policy: str = "Delete",
                                volume_binding_mode: str = "WaitForFirstConsumer",
                                fs_type: str = "ext4") -> str:
    """Genera YAML de StorageClass para local-path."""
    import yaml
    affinity_mgr = NodeAffinityManager()
    sc_dict = affinity_mgr.create_local_path_storageclass(
        name=name,
        provisioner=provisioner,
        reclaim_policy=reclaim_policy,
        volume_binding_mode=VolumeBindingMode(volume_binding_mode),
        fs_type=fs_type,
    )
    return yaml.dump(sc_dict, default_flow_style=False)


def generate_pv_pvc_pair(spec: 'LocalPVSpec') -> str:
    """Genera PV + PVC + StorageClass YAML completo."""
    import yaml
    
    affinity_mgr = NodeAffinityManager()
    
    # PV
    pv = affinity_mgr.create_local_pv(spec)
    
    # PVC
    pvc = {
        "apiVersion": "v1",
        "kind": "PersistentVolumeClaim",
        "metadata": {
            "name": f"{spec.name}-pvc",
            "namespace": "default",
            "labels": {
                "cerebro.ai/volume-type": "local",
            }
        },
        "spec": {
            "accessModes": spec.access_modes,
            "resources": {
                "requests": {
                    "storage": spec.capacity
                }
            },
            "storageClassName": "local-path",
            "volumeMode": spec.volume_mode.value,
            "selector": {
                "matchLabels": {
                    "cerebro.ai/volume-type": "local",
                    "cerebro.ai/node": spec.node_name,
                }
            }
        }
    }
    
    # StorageClass
    sc = {
        "apiVersion": "storage.k8s.io/v1",
        "kind": "StorageClass",
        "metadata": {
            "name": "local-path",
            "annotations": {
                "storageclass.kubernetes.io/is-default-class": "true"
            }
        },
        "provisioner": "rancher.io/local-path",
        "reclaimPolicy": "Delete",
        "volumeBindingMode": "WaitForFirstConsumer",
        "parameters": {
            "fsType": "ext4",
        },
    }
    
    return yaml.dump_all([pv, pvc, sc])


def create_local_pv_yaml(spec: 'LocalPVSpec') -> str:
    """Genera YAML completo PV+PVC+SC para volumen local."""
    import yaml
    
    pv = generate_pv_yaml(spec)
    pvc = generate_pvc_yaml(
        name=f"{spec.name}-pvc",
        namespace="default",
        storage=spec.capacity,
        storage_class="local-path",
        access_modes=spec.access_modes,
        volume_mode=spec.volume_mode.value,
    )
    sc = generate_storageclass_yaml()
    
    return pv + "\n---\n" + pvc + "\n---\n" + sc


if __name__ == "__main__":
    import tempfile
    import os
    
    # Demo básico
    print("=== Test NodeAffinityManager ===")
    
    # Test node affinity
    affinity_mgr = NodeAffinityManager()
    
    # Test node affinity
    affinity = affinity_mgr.create_node_affinity(
        required=[{"expressions": [{"key": "kubernetes.io/hostname", "operator": "In", "values": ["worker-1"]}]}],
        preferred=[(50, {"expressions": [{"key": "topology.kubernetes.io/zone", "operator": "In", "values": ["zone-a"]}]} )]
    )
    print("Node Affinity:", affinity)
    
    # Test pod affinity
    pod_affinity = affinity_mgr.create_pod_affinity(
        required=[{"labelSelector": {"matchLabels": {"app": "cerebro"}}, "topologyKey": "kubernetes.io/hostname"}],
        preferred=[(50, {"labelSelector": {"matchLabels": {"tier": "frontend"}}, "topologyKey": "kubernetes.io/hostname"})]
    )
    print("Pod Affinity:", pod_affinity)
    
    # Test pod anti-affinity
    anti_affinity = NodeAffinityHelper.anti_affinity_same_app("app", 100)
    print("Pod Anti-Affinity:", anti_affinity)
    
    # Test node affinity helpers
    node_affinity = NodeAffinityHelper.require_node("worker-1")
    print("Require Node:", node_affinity)
    
    zone_affinity = NodeAffinityHelper.require_zone("us-east-1a")
    print("Require Zone:", zone_affinity)
    
    prefer_zone = NodeAffinityHelper.prefer_zone("us-east-1a", 50)
    print("Prefer Zone:", prefer_zone)
    
    # Test local PV
    spec = LocalPVSpec(
        name="pv-test",
        node_name="worker-1",
        path="/mnt/data/test",
        capacity="10Gi",
        access_modes=["ReadWriteOnce"],
        volume_mode=VolumeMode.FILESYSTEM,
        storage_class="local-path",
        fs_type="ext4",
    )
    
    yaml_output = create_local_pv_yaml(LocalPVSpec(
        name="pv-test",
        node_name="worker-1",
        path="/mnt/data/test",
        capacity="10Gi",
        access_modes=["ReadWriteOnce"],
        volume_mode=VolumeMode.FILESYSTEM,
        storage_class="local-path",
        fs_type="ext4",
    ))
    print(f"\nLocal PV YAML:\n{yaml_output[:500]}...")
    
    print("\n✅ NodeAffinityManager module cargado correctamente")