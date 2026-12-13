"""
Infraestructura: persistencia SQLite, eventos, sincronización, instalación, red, administración (§10, §11, §25).
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'installation'))

from .sqlite import SQLiteManager, BrainSchema
from .events import EventBus, Event, EventPriority
from .sync import SyncManager, SyncStatus

# Re-export installation modules
from installation.preflight import PreflightChecker, PreflightResult, CheckStatus
from installation.consent import ConsentManager, ConsentRecord, ConsentStatus
from installation.netbird_auth import NetBirdAuth, NetBirdConfig, AuthMethod
from installation.enrollment import EnrollmentManager, EnrollmentResult, EnrollmentStatus
from installation.artifacts import ArtifactManager, ArtifactVerifier, ArtifactType
from installation.health import HealthChecker, HealthStatus, create_health_checker
from installation.lifecycle import LifecycleManager, InstallationConfig, LifecycleAction

# Etapa 5 - Network & Administration
from .netbird_mesh import NetBirdMeshManager, NetBirdConfig, create_netbird_mesh, create_netbird_daemonset
from .helm_admin import HelmAdminManager, HelmConfig, ReleaseStatus, create_helm_admin, create_helm_config
from .node_affinity import NodeAffinityManager, LocalPVSpec, VolumeMode, NodeAffinityHelper, create_local_pv_yaml, generate_pvc_yaml, generate_storageclass_yaml
from .local_bootstrap import LocalBootstrap, BootstrapConfig, create_local_bootstrap, create_bootstrap_config, BootstrapPhase, NodeRole
from .k3s import K3sClusterManager, K3sClusterConfig, K3sNode, K3sHealthChecker, create_k3s_cluster, create_k3s_health_checker, NodeRole, NodeStatus
from .admin_console import AdminConsole, UserRole, Permission, create_admin_console, ROLE_PERMISSIONS, User, Session, AuditLog

__all__ = [
    "SQLiteManager", "BrainSchema",
    "EventBus", "Event", "EventPriority",
    "SyncManager", "SyncStatus",
    "PreflightChecker", "PreflightResult", "CheckStatus",
    "ConsentManager", "ConsentRecord", "ConsentStatus",
    "NetBirdAuth", "NetBirdConfig", "AuthMethod",
    "EnrollmentManager", "EnrollmentResult", "EnrollmentStatus",
    "ArtifactManager", "ArtifactVerifier", "ArtifactType",
    "HealthChecker", "HealthStatus", "create_health_checker",
    "LifecycleManager", "InstallationConfig", "LifecycleAction",
    "NetBirdMeshManager", "NetBirdConfig", "create_netbird_mesh", "create_netbird_daemonset",
    "HelmAdminManager", "HelmConfig", "ReleaseStatus", "create_helm_admin", "create_helm_config",
    "NodeAffinityManager", "LocalPVSpec", "VolumeMode", "NodeAffinityHelper",
    "create_local_pv_yaml", "generate_pvc_yaml", "generate_storageclass_yaml",
    "LocalBootstrap", "BootstrapConfig", "create_local_bootstrap", "create_bootstrap_config",
    "BootstrapPhase", "NodeRole",
    "K3sClusterManager", "K3sClusterConfig", "K3sNode", "K3sHealthChecker", "create_k3s_cluster", "create_k3s_health_checker",
    "NodeRole", "NodeStatus",
    "AdminConsole", "UserRole", "Permission", "create_admin_console", "ROLE_PERMISSIONS",
    "User", "Session", "AuditLog",
]