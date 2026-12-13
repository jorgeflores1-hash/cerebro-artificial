"""
Tests para infraestructura de administración (Etapa 5).
"""

import pytest
import sys
import tempfile
import os
sys.path.insert(0, "src")

from infrastructure import (
    K3sClusterManager, K3sClusterConfig, K3sNode, K3sHealthChecker,
    create_k3s_cluster, create_k3s_health_checker,
    NodeRole, NodeStatus,
    NetBirdMeshManager, NetBirdConfig, create_netbird_mesh, create_netbird_daemonset,
    NetBirdAuth,
    HelmAdminManager, HelmConfig, ReleaseStatus, create_helm_admin, create_helm_config,
    NodeAffinityManager, LocalPVSpec, VolumeMode, NodeAffinityHelper,
    create_local_pv_yaml, generate_pvc_yaml, generate_storageclass_yaml,
    LocalBootstrap, BootstrapConfig, create_local_bootstrap, create_bootstrap_config,
    BootstrapPhase, NodeRole as BootstrapNodeRole,
    AdminConsole, UserRole, Permission, create_admin_console,
    User, Session, AuditLog,
    PreflightChecker, PreflightResult, CheckStatus,
    ConsentManager, ConsentRecord, ConsentStatus,
    EnrollmentManager, EnrollmentResult, EnrollmentStatus,
    ArtifactManager, ArtifactVerifier, ArtifactType,
    HealthChecker, HealthStatus, create_health_checker,
    LifecycleManager, InstallationConfig, LifecycleAction,
    ROLE_PERMISSIONS,
)


class TestK3sCluster:
    """Tests para K3s Cluster Management."""
    
    def test_k3s_config_creation(self):
        """Test creación de configuración K3s."""
        config = K3sClusterConfig(
            cluster_name="test-cluster",
            k3s_version="v1.28.5+k3s1",
            cluster_cidr="10.42.0.0/16",
        )
        assert config.cluster_name == "test-cluster"
        assert config.k3s_version == "v1.28.5+k3s1"
    
    def test_k3s_cluster_creation(self):
        """Test creación de cluster manager."""
        config = K3sClusterConfig(cluster_name="test")
        cluster = K3sClusterManager(config)
        assert cluster is not None
        assert cluster.config.cluster_name == "test"
    
    def test_k3s_node_creation(self):
        """Test creación de nodo K3s."""
        node = K3sNode(
            node_id="test-node-1",
            name="worker-1",
            role=NodeRole.WORKER,
            status=NodeStatus.READY,
            ip="10.0.1.10",
            capacity={"cpu": "2", "memory": "4Gi"},
        )
        assert node.is_ready()
        assert not node.is_control_plane()
    
    def test_k3s_factory(self):
        """Test factory function."""
        cluster = create_k3s_cluster()
        assert cluster is not None
        assert cluster.config is not None


class TestNetBirdMesh:
    """Tests para NetBird Mesh Manager."""
    
    def test_netbird_config(self):
        """Test configuración NetBird."""
        config = NetBirdConfig(
            api_url="https://api.netbird.io",
            client_id="test-client",
            client_secret="test-secret",
        )
        assert config.api_url == "https://api.netbird.io"
    
    def test_mesh_manager_creation(self):
        """Test creación de mesh manager."""
        config = NetBirdConfig()
        manager = NetBirdMeshManager(config)
        assert manager is not None
    
    def test_daemonset_generation(self):
        """Test generación de DaemonSet YAML."""
        daemonset = create_netbird_daemonset("test-key")
        assert "DaemonSet" in daemonset
        assert "netbird" in daemonset
    
    def test_factory(self):
        """Test factory function."""
        mesh = create_netbird_mesh()
        assert mesh is not None


class TestHelmAdmin:
    """Tests para Helm Admin Manager."""
    
    def test_helm_config_presets(self):
        """Test presets de configuración Helm."""
        dev = create_helm_config("dev")
        assert dev.timeout == 120
        assert dev.atomic is False
        
        standard = create_helm_config("standard")
        assert standard.timeout == 300
        assert standard.atomic is True
        
        prod = create_helm_config("prod")
        assert prod.timeout == 600
        assert prod.wait_for_jobs is True
    
    def test_helm_manager_creation(self):
        """Test creación de HelmAdminManager."""
        config = create_helm_config("standard")
        manager = HelmAdminManager(config)
        assert manager is not None
        assert manager.config.timeout == 300
    
    def test_release_status_enum(self):
        """Test enum ReleaseStatus."""
        assert ReleaseStatus.DEPLOYED.value == "deployed"
        assert ReleaseStatus.FAILED.value == "failed"
        assert ReleaseStatus.PENDING_INSTALL.value == "pending-install"
    
    def test_release_status_enum_values(self):
        """Test enum ReleaseStatus values."""
        statuses = [s.value for s in ReleaseStatus]
        assert "deployed" in statuses
        assert "failed" in statuses


class TestNodeAffinity:
    """Tests para Node Affinity Manager."""
    
    def test_node_affinity_creation(self):
        """Test creación de node affinity."""
        mgr = NodeAffinityManager()
        affinity = mgr.create_node_affinity(
            required=[{"expressions": [{"key": "kubernetes.io/hostname", "operator": "In", "values": ["worker-1"]}]}],
            preferred=[(50, {"expressions": [{"key": "topology.kubernetes.io/zone", "operator": "In", "values": ["zone-a"]}]} )]
        )
        assert "requiredDuringSchedulingIgnoredDuringExecution" in affinity
    
    def test_pod_affinity(self):
        """Test pod affinity."""
        mgr = NodeAffinityManager()
        affinity = mgr.create_pod_affinity(
            required=[{"labelSelector": {"matchLabels": {"app": "cerebro"}}, "topologyKey": "kubernetes.io/hostname"}],
            preferred=[(50, {"labelSelector": {"matchLabels": {"tier": "frontend"}}, "topologyKey": "kubernetes.io/hostname"})]
        )
        assert "requiredDuringSchedulingIgnoredDuringExecution" in affinity
        assert "preferredDuringSchedulingIgnoredDuringExecution" in affinity
    
    def test_pod_anti_affinity(self):
        """Test pod anti-affinity."""
        mgr = NodeAffinityManager()
        affinity = mgr.create_pod_anti_affinity(
            required=[{"labelSelector": {"matchLabels": {"app": "cerebro"}}, "topologyKey": "kubernetes.io/hostname"}],
        )
        assert "requiredDuringSchedulingIgnoredDuringExecution" in affinity
    
    def test_topology_spread(self):
        """Test topology spread constraints."""
        mgr = NodeAffinityManager()
        constraints = mgr.create_topology_spread_constraint(
            max_skew=1,
            topology_key="topology.kubernetes.io/zone",
            when_unsatisfiable="DoNotSchedule",
            label_selector={"matchLabels": {"app": "cerebro"}},
        )
        assert "maxSkew" in constraints
        assert constraints["topologyKey"] == "topology.kubernetes.io/zone"
    
    def test_helpers(self):
        """Test helpers de NodeAffinityHelper."""
        affinity = NodeAffinityHelper.require_node("worker-1")
        assert "requiredDuringSchedulingIgnoredDuringExecution" in affinity
        
        affinity = NodeAffinityHelper.require_zone("us-east-1a")
        assert "topology.kubernetes.io/zone" in str(affinity)
        
        affinity = NodeAffinityHelper.prefer_zone("us-east-1a", 50)
        assert "preferredDuringSchedulingIgnoredDuringExecution" in affinity
        
        affinity = NodeAffinityHelper.anti_affinity_same_app("app", 100)
        assert "podAntiAffinity" in affinity
    
    def test_local_pv(self):
        """Test Local PV spec."""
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
        assert spec.name == "pv-test"
        assert spec.volume_mode == VolumeMode.FILESYSTEM
    
    def test_yaml_generation(self):
        """Test generación de YAML."""
        import yaml
        mgr = NodeAffinityManager()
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
        yaml_output = create_local_pv_yaml(spec)
        assert "PersistentVolume" in yaml_output
        assert "10Gi" in yaml_output


class TestLocalBootstrap:
    """Tests para Local Bootstrap."""
    
    def test_bootstrap_config(self):
        """Test configuración de bootstrap."""
        config = create_bootstrap_config(
            node_role="standalone",
            node_name="test-node",
            data_dir="/tmp/test",
            config_dir="/tmp/config"
        )
        assert config.node_role == "standalone"
        assert config.node_name == "test-node"
    
    def test_bootstrap_creation(self):
        """Test creación de bootstrap."""
        config = create_bootstrap_config(node_role="standalone")
        bootstrap = create_local_bootstrap(config)
        assert bootstrap is not None
    
    def test_phase_transitions(self):
        """Test transiciones de fase."""
        config = create_bootstrap_config(node_role="standalone")
        bootstrap = create_local_bootstrap(config)
        
        bootstrap._set_phase(BootstrapPhase.PRE_BOOT)
        assert bootstrap.state.phase == BootstrapPhase.PRE_BOOT
        assert bootstrap.state.phase.value == "pre_boot"
        
        bootstrap._set_phase(BootstrapPhase.KUBELET_START)
        assert bootstrap.state.phase == BootstrapPhase.KUBELET_START
        assert bootstrap.state.phase.value == "kubelet_start"
    
    def test_lock(self):
        """Test mecanismo de lock."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_dir = os.path.join(tmpdir, "lock")
            os.makedirs(lock_dir, exist_ok=True)
            config = create_bootstrap_config(
                node_role="standalone",
                data_dir=tempfile.mkdtemp()
            )
            # Override lock file to use temp directory
            config.lock_file = os.path.join(lock_dir, "cerebro-bootstrap.lock")
            bootstrap = create_local_bootstrap(config)
            
            # Test lock acquire
            assert bootstrap._acquire_lock() is True
            assert bootstrap.state.lock_acquired is True
            
            # Second acquire should fail
            assert bootstrap._acquire_lock() is False
            
            bootstrap._release_lock()
            assert bootstrap.state.lock_acquired is False
            assert bootstrap.state.lock_acquired is False


class TestAdminConsole:
    """Tests para Admin Console."""
    
    def test_admin_console_creation(self):
        """Test creación de AdminConsole."""
        console = AdminConsole(host="127.0.0.1", port=8443)
        assert console is not None
    
    def test_user_roles(self):
        """Test roles de usuario."""
        assert UserRole.ADMIN.value == "admin"
        assert UserRole.OPERATOR.value == "operator"
        assert UserRole.VIEWER.value == "viewer"
    
    def test_permissions(self):
        """Test permisos."""
        assert Permission.CLUSTER_VIEW.value == "cluster:view"
        assert Permission.CLUSTER_MANAGE.value == "cluster:manage"
    
    def test_role_permissions(self):
        """Test permisos por rol."""
        assert Permission.CLUSTER_VIEW in ROLE_PERMISSIONS[UserRole.ADMIN]
        assert Permission.USER_MANAGE in ROLE_PERMISSIONS[UserRole.ADMIN]
        assert Permission.USER_MANAGE not in ROLE_PERMISSIONS[UserRole.OPERATOR]
        assert Permission.USER_MANAGE not in ROLE_PERMISSIONS[UserRole.VIEWER]
    
    def test_console_creation(self):
        """Test creación de console."""
        console = AdminConsole(host="127.0.0.1", port=8443)
        assert console is not None
    
    def test_user_creation(self):
        """Test creación de usuario."""
        from infrastructure import User, UserRole, Permission
        
        user = User(
            username="testuser",
            email="test@test.com",
            role=UserRole.OPERATOR,
        )
        assert user.username == "testuser"
        assert user.role == UserRole.OPERATOR


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])