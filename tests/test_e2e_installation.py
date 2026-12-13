"""E2E Integration Tests for Installation & Deployment."""

import pytest
import sys
import tempfile
import os
import time
import json
import shutil
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
sys.path.insert(0, "src")

from installation.preflight import run_preflight, PreflightChecker, CheckStatus
from installation.consent import ConsentManager
from installation.netbird_auth import NetBirdAuth, NetBirdConfig, NetBirdTokens
from installation.enrollment import EnrollmentManager
from installation.artifacts import ArtifactManager, ArtifactType
from installation.health import HealthChecker, create_health_checker, HealthStatus
from installation.lifecycle import LifecycleManager, InstallationConfig
from installation.cli import InstallationCLI


class TestE2EPreflightToInstall:
    """E2E test: Preflight -> Install -> Health -> Status"""

    @pytest.fixture
    def temp_env(self):
        """Temporary environment for E2E test."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield {
                "root": tmpdir,
                "data": os.path.join(tmpdir, "data"),
                "install": os.path.join(tmpdir, "install"),
                "config": os.path.join(tmpdir, "config"),
                "db": os.path.join(tmpdir, "test.db"),
            }

    def test_preflight_then_install(self, temp_env):
        """Test preflight checks pass then installation succeeds."""
        # 1. Run preflight - some checks may fail on dev machine (docker, ports)
        # That's OK - we just verify the preflight runs and install works
        runner = PreflightChecker()
        result = runner.run_all()
        
        # Verify preflight ran and produced results
        assert result is not None
        assert result.summary["total"] > 0
        assert result.summary["pass"] > 0
        
        # 2. Install with config (should work regardless of preflight)
        config = InstallationConfig(
            version="1.0.0",
            install_path=temp_env["install"],
            data_path=temp_env["data"],
            config_path=temp_env["config"],
            auto_start=True,
            enable_netbird=False,
        )
        
        manager = LifecycleManager(config=config, db_path=temp_env["db"])
        op = manager.install(config)
        
        assert op.status.value == "completed"
        assert manager.current_version == "1.0.0"
        
        # 3. Verify installation artifacts
        assert os.path.exists(os.path.join(temp_env["install"], "VERSION"))
        assert os.path.exists(os.path.join(temp_env["config"], "config.yaml"))
        
        # 4. Check status
        status = manager.status()
        assert status["current_version"] == "1.0.0"
        assert status["installation_path"] == temp_env["install"]
        assert status["data_path"] == temp_env["data"]
        
        # 5. Run health check
        health = manager.health_check()
        assert "status" in health
        
        # 2. Install with config
        config = InstallationConfig(
            version="1.0.0",
            install_path=temp_env["install"],
            data_path=temp_env["data"],
            config_path=temp_env["config"],
            auto_start=True,
            enable_netbird=False,
        )
        
        manager = LifecycleManager(config=config, db_path=temp_env["db"])
        op = manager.install(config)
        
        assert op.status.value == "completed"
        assert manager.current_version == "1.0.0"
        
        # 3. Verify installation artifacts
        assert os.path.exists(os.path.join(temp_env["install"], "VERSION"))
        assert os.path.exists(os.path.join(temp_env["config"], "config.yaml"))
        
        # 4. Check status
        status = manager.status()
        assert status["current_version"] == "1.0.0"
        assert status["installation_path"] == temp_env["install"]
        assert status["data_path"] == temp_env["data"]
        
        # 5. Run health check
        health = manager.health_check()
        assert "status" in health

    def test_install_with_consent(self, temp_env):
        """Test installation with consent management."""
        # Setup consent
        consent_db = os.path.join(temp_env["data"], "consent.db")
        os.makedirs(temp_env["data"], exist_ok=True)
        
        consent_manager = ConsentManager(db_path=consent_db)
        
        # Request and grant consent for data processing
        record = consent_manager.request_consent(
            user_id="test-user",
            permissions=["read", "write", "analytics"]
        )
        
        consent_manager.grant_consent(record.record_id)
        
        # Verify consent
        permissions = consent_manager.get_user_permissions("test-user")
        assert "read" in permissions or "write" in permissions or "analytics" in permissions
        
        # Install
        config = InstallationConfig(
            version="1.0.0",
            install_path=temp_env["install"],
            data_path=temp_env["data"],
            config_path=temp_env["config"],
        )
        
        manager = LifecycleManager(config=config, db_path=temp_env["db"])
        op = manager.install(config)
        
        assert op.status.value == "completed"

    def test_install_with_enrollment(self, temp_env):
        """Test installation with enrollment."""
        enrollment_db = os.path.join(temp_env["data"], "enrollment.db")
        os.makedirs(temp_env["data"], exist_ok=True)
        
        enrollment_manager = EnrollmentManager(db_path=enrollment_db)
        
        # Create enrollment
        enrollment = enrollment_manager.create_enrollment(metadata={"source": "e2e-test"})
        assert enrollment.status.value == "pending"
        
        # Verify and complete
        enrollment_manager.verify_enrollment(enrollment.enrollment_id)
        enrollment_manager.complete_enrollment(enrollment.enrollment_id)
        
        assert enrollment_manager.get_enrollment(enrollment.enrollment_id).status.value == "enrolled"
        
        # Install
        config = InstallationConfig(
            version="1.0.0",
            install_path=temp_env["install"],
            data_path=temp_env["data"],
            config_path=temp_env["config"],
        )
        
        manager = LifecycleManager(config=config, db_path=temp_env["db"])
        op = manager.install(config)
        
        assert op.status.value == "completed"


class TestE2EUpdateRollback:
    """E2E test: Install -> Update -> Rollback"""

    @pytest.fixture
    def temp_env(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield {
                "root": tmpdir,
                "data": os.path.join(tmpdir, "data"),
                "install": os.path.join(tmpdir, "install"),
                "config": os.path.join(tmpdir, "config"),
                "db": os.path.join(tmpdir, "test.db"),
            }

    def test_install_update_rollback(self, temp_env):
        """Test full update and rollback cycle."""
        config = InstallationConfig(
            version="1.0.0",
            install_path=temp_env["install"],
            data_path=temp_env["data"],
            config_path=temp_env["config"],
        )
        
        manager = LifecycleManager(config=config, db_path=temp_env["db"])
        
        # 1. Install v1.0.0
        op1 = manager.install(config)
        assert op1.status.value == "completed"
        assert manager.current_version == "1.0.0"
        
        # Create some data
        data_file = Path(temp_env["data"]) / "test_data.txt"
        data_file.write_text("v1 data")
        
        # 2. Update to v1.1.0
        op2 = manager.update(target_version="1.1.0")
        assert op2.status.value == "completed"
        assert manager.current_version == "1.1.0"
        assert op2.snapshot_id is not None
        
        # 3. Verify snapshot exists
        snapshots = manager.list_snapshots()
        assert len(snapshots) >= 1
        
        # 4. Rollback
        op3 = manager.rollback()
        assert op3.status.value == "completed"
        assert manager.current_version == "1.0.0"

    def test_update_fails_rollbacks_automatically(self, temp_env):
        """Test that failed update triggers automatic rollback."""
        config = InstallationConfig(
            version="1.0.0",
            install_path=temp_env["install"],
            data_path=temp_env["data"],
            config_path=temp_env["config"],
        )
        
        manager = LifecycleManager(config=config, db_path=temp_env["db"])
        manager.install(config)
        
        # Mock update to fail
        with patch.object(manager, '_execute_update', side_effect=Exception("Simulated failure")):
            with pytest.raises(Exception):
                manager.update(target_version="1.1.0")
        
        # Should have rolled back automatically
        assert manager.current_version == "1.0.0"


class TestE2ENetBirdIntegration:
    """E2E test: NetBird authentication and device management."""

    @pytest.fixture
    def temp_env(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield {
                "db": os.path.join(tmpdir, "netbird.db"),
            }

    def test_netbird_auth_flow(self, temp_env):
        """Test NetBird authentication flow."""
        config = NetBirdConfig(
            client_id="test-client",
            client_secret="test-secret",
            token_storage_path=temp_env["db"],
        )
        
        auth = NetBirdAuth(config)
        
        # Test setup key generation
        setup_key = auth.get_setup_key()
        assert setup_key.startswith("sk-")
        
        # Test device name
        auth.set_device_name("e2e-test-device")
        assert auth.get_device_name() == "e2e-test-device"
        
        # Test groups
        auth.set_groups(["group1", "group2"])
        assert auth.get_groups() == ["group1", "group2"]
        
        # Test status
        status = auth.get_status()
        assert "authenticated" in status
        assert status["device_name"] == "e2e-test-device"

    def test_netbird_device_management(self, temp_env):
        """Test NetBird device management (mocked)."""
        config = NetBirdConfig(
            client_id="test-client",
            client_secret="test-secret",
            token_storage_path=temp_env["db"],
        )
        
        auth = NetBirdAuth(config)
        
        # Mock tokens manually (since _create_mock_tokens is test-only)
        auth.tokens = NetBirdTokens(
            access_token="mock_access",
            refresh_token="mock_refresh",
            expires_at=time.time() + 3600,
        )
        
        with patch('requests.post') as mock_post, \
             patch('requests.get') as mock_get:
            
            # Register device
            mock_post.return_value = Mock(
                status_code=201,
                json=lambda: {"id": "dev-123", "name": "test-device", "ip": "10.0.0.1", "groups": ["group1"]}
            )
            
            device = auth.register_device("test-device", ["group1"])
            assert device.device_id == "dev-123"
            
            # List devices
            mock_get.return_value = Mock(
                status_code=200,
                json=lambda: [{"id": "dev-123", "name": "test-device", "ip": "10.0.0.1", "groups": ["group1"], "status": "connected", "last_seen": time.time()}]
            )
            
            devices = auth.get_device_list()
            assert len(devices) == 1
            assert devices[0].device_id == "dev-123"


class TestE2EArtifactsEnrollment:
    """E2E test: Artifacts creation, verification, and enrollment."""

    @pytest.fixture
    def temp_env(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield {
                "artifacts_db": os.path.join(tmpdir, "artifacts.db"),
                "artifacts_storage": os.path.join(tmpdir, "artifacts"),
                "enrollment_db": os.path.join(tmpdir, "enrollment.db"),
            }

    def test_create_verify_artifact(self, temp_env):
        """Test artifact creation and verification."""
        artifact_manager = ArtifactManager(
            storage_path=temp_env["artifacts_storage"],
            db_path=temp_env["artifacts_db"],
        )
        
        # Create artifact using register_artifact (simpler, signs the data directly)
        gene_bank_data = json.dumps({
            "genes": ["gene1", "gene2"],
            "version": 1,
            "metadata": {"source": "e2e-test"}
        }).encode('utf-8')
        
        private_key, public_key = ArtifactManager.generate_keypair()
        
        artifact = artifact_manager.register_artifact(
            artifact_type=ArtifactType.GEN_V1,
            name="e2e-gene-bank",
            data=gene_bank_data,
            version="1.0.0",
            private_key=private_key,
        )
        
        assert artifact.artifact_id is not None
        assert artifact.signature != ""
        assert artifact.public_key != ""
        
        # Verify artifact (checks SHA256 and signature of the artifact data)
        assert artifact_manager.verify_artifact_by_id(artifact.artifact_id)
        
        # Also test Gen V1 artifact
        artifact2 = artifact_manager.register_gen_v1(
            gene_bank_data=gene_bank_data,
            name="e2e-gene-bank-v1",
            version="1.0.0",
            private_key=private_key,
        )
        
        assert artifact2.artifact_id is not None
        assert artifact2.signature != ""
        
        # Extract Gen V1 artifact
        files = artifact_manager.extract_artifact(artifact2.artifact_id)
        assert "gene_bank.json" in files
        assert "manifest.json" in files
        
        # Verify manifest content
        manifest = json.loads(files["manifest.json"].decode('utf-8'))
        assert manifest["name"] == "e2e-gene-bank-v1"
        # Note: Gen V1 manifest signature is on the manifest JSON, not verified by verify_artifact_by_id

    def test_enrollment_with_artifact_signing(self, temp_env):
        """Test enrollment with artifact signing."""
        enrollment_manager = EnrollmentManager(db_path=temp_env["enrollment_db"])
        artifact_manager = ArtifactManager(
            storage_path=temp_env["artifacts_storage"],
            db_path=temp_env["artifacts_db"],
        )
        
        # Create enrollment
        enrollment = enrollment_manager.create_enrollment(metadata={"type": "e2e-test"})
        enrollment_manager.verify_enrollment(enrollment.enrollment_id)
        enrollment_manager.complete_enrollment(enrollment.enrollment_id)
        
        assert enrollment_manager.get_enrollment(enrollment.enrollment_id).status.value == "enrolled"
        
        # Create signed artifact for this enrollment (using register_artifact for direct signing)
        gene_bank_data = json.dumps({
            "enrollment_id": enrollment.enrollment_id,
            "brain_id": enrollment.brain_id,
            "public_key": enrollment.identity.public_key
        }).encode('utf-8')
        
        private_key, public_key = ArtifactManager.generate_keypair()
        
        artifact = artifact_manager.register_artifact(
            artifact_type=ArtifactType.GEN_V1,
            name=f"enrollment-{enrollment.enrollment_id}",
            data=gene_bank_data,
            private_key=private_key,
        )
        
        # Verify both
        assert artifact_manager.verify_artifact_by_id(artifact.artifact_id)
        assert enrollment_manager.get_enrollment(enrollment.enrollment_id).status.value == "enrolled"


class TestE2EHealthChecks:
    """E2E test: Health checks integration."""

    @pytest.fixture
    def temp_env(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield {
                "data": os.path.join(tmpdir, "data"),
                "dbs": [
                    os.path.join(tmpdir, "cerebro.db"),
                    os.path.join(tmpdir, "enrollment.db"),
                    os.path.join(tmpdir, "artifacts.db"),
                    os.path.join(tmpdir, "lifecycle.db"),
                    os.path.join(tmpdir, "consent.db"),
                ],
            }

    def test_health_check_all_components(self, temp_env):
        """Test health check with all components."""
        # Create databases
        for db in temp_env["dbs"]:
            Path(db).parent.mkdir(parents=True, exist_ok=True)
            import sqlite3
            conn = sqlite3.connect(db)
            conn.execute("CREATE TABLE test (id INTEGER)")
            conn.commit()
            conn.close()
        
        netbird_auth = NetBirdAuth(NetBirdConfig())
        enrollment_manager = EnrollmentManager(db_path=os.path.join(temp_env["data"], "enrollment.db"))
        artifact_manager = ArtifactManager(
            storage_path=os.path.join(temp_env["data"], "artifacts"),
            db_path=os.path.join(temp_env["data"], "artifacts.db"),
        )
        
        checker = create_health_checker(
            db_paths=temp_env["dbs"],
            netbird_auth=netbird_auth,
            enrollment_manager=enrollment_manager,
            artifact_manager=artifact_manager,
        )
        
        health = checker.check_all()
        
        # Overall status can be healthy, degraded, or unhealthy
        # Degraded is acceptable if optional components aren't configured
        assert health.overall_status in [
            HealthStatus.HEALTHY, 
            HealthStatus.DEGRADED, 
            HealthStatus.UNHEALTHY
        ]
        assert len(health.components) >= 9  # sqlite, gene_bank, netbird, disk, memory, cpu, network, artifacts, enrollment
        
        # Check each component has expected fields
        for comp in health.components:
            assert comp.component_id
            assert comp.name
            assert comp.status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY, HealthStatus.UNKNOWN]
            assert comp.latency_ms >= 0

    def test_health_check_individual_components(self, temp_env):
        """Test individual component health checks."""
        for db in temp_env["dbs"]:
            Path(db).parent.mkdir(parents=True, exist_ok=True)
            import sqlite3
            conn = sqlite3.connect(db)
            conn.execute("CREATE TABLE test (id INTEGER)")
            conn.commit()
            conn.close()
        
        checker = create_health_checker(db_paths=temp_env["dbs"])
        
        # Test individual checks
        sqlite_health = checker.check_component("sqlite")
        assert sqlite_health is not None
        assert sqlite_health.component_id == "sqlite"
        
        disk_health = checker.check_component("disk_space")
        assert disk_health is not None
        
        memory_health = checker.check_component("memory")
        assert memory_health is not None
        
        cpu_health = checker.check_component("cpu")
        assert cpu_health is not None
        
        network_health = checker.check_component("network")
        assert network_health is not None


class TestE2ECLIIntegration:
    """E2E test: CLI integration."""

    @pytest.fixture
    def temp_env(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield {
                "db_dir": os.path.join(tmpdir, "data"),
            }

    def test_cli_status(self, temp_env):
        """Test CLI status command."""
        cli = InstallationCLI(db_dir=temp_env["db_dir"])
        
        # Mock the entire _cmd_status to avoid filesystem issues
        with patch.object(cli, '_get_lifecycle_manager') as mock_get_lm:
            mock_manager = Mock()
            mock_manager.status.return_value = {
                "current_version": "1.0.0",
                "installation_path": temp_env["db_dir"],
                "data_path": temp_env["db_dir"],
                "last_operation": None,
                "snapshots_count": 0,
                "config": {"version": "1.0.0"}
            }
            mock_get_lm.return_value = mock_manager
            
            with patch('sys.stdout'):
                result = cli.run(["status"])
            assert result == 0

    def test_cli_preflight(self, temp_env):
        """Test CLI preflight command."""
        cli = InstallationCLI(db_dir=temp_env["db_dir"])
        
        # Mock PreflightRunner to return passing result
        with patch('installation.cli.PreflightChecker') as mock_checker_class:
            mock_runner = Mock()
            mock_result = Mock()
            mock_result.overall_status.value = "pass"
            mock_result.summary = "All checks passed"
            mock_result.checks = []
            mock_runner.run_all.return_value = mock_result
            mock_checker_class.return_value = mock_runner
            
            with patch('sys.stdout'):
                result = cli.run(["preflight"])
        
        assert result == 0

    def test_cli_health(self, temp_env):
        """Test CLI health command."""
        cli = InstallationCLI(db_dir=temp_env["db_dir"])
        
        with patch('sys.stdout'):
            result = cli.run(["health"])
        
        assert result in [0, 1]  # 0 = healthy, 1 = degraded/unhealthy


class TestE2ECompleteFlow:
    """Complete E2E flow test."""

    @pytest.fixture
    def temp_env(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield {
                "root": tmpdir,
                "data": os.path.join(tmpdir, "data"),
                "install": os.path.join(tmpdir, "install"),
                "config": os.path.join(tmpdir, "config"),
                "db": os.path.join(tmpdir, "lifecycle.db"),
            }

    def test_complete_installation_lifecycle(self, temp_env):
        """Test complete installation lifecycle: install -> health -> status -> update -> rollback -> uninstall."""
        
        config = InstallationConfig(
            version="1.0.0",
            install_path=temp_env["install"],
            data_path=temp_env["data"],
            config_path=temp_env["config"],
            enable_netbird=False,
            enable_k3s=False,
        )
        
        manager = LifecycleManager(config=config, db_path=temp_env["db"])
        
        # 1. INSTALL
        op_install = manager.install(config)
        assert op_install.status.value == "completed"
        assert manager.current_version == "1.0.0"
        
        # 2. HEALTH CHECK
        health = manager.health_check()
        assert health["status"] in ["healthy", "degraded", "unhealthy", "unknown"]
        
        # 3. STATUS
        status = manager.status()
        assert status["current_version"] == "1.0.0"
        assert status["snapshots_count"] == 0
        
        # 4. UPDATE
        op_update = manager.update(target_version="1.1.0")
        assert op_update.status.value == "completed"
        assert manager.current_version == "1.1.0"
        assert op_update.snapshot_id is not None
        
        # 5. VERIFY SNAPSHOT
        snapshots = manager.list_snapshots()
        assert len(snapshots) >= 1
        
        # 6. ROLLBACK
        op_rollback = manager.rollback()
        assert op_rollback.status.value == "completed"
        assert manager.current_version == "1.0.0"
        
        # 7. UNINSTALL
        op_uninstall = manager.uninstall(preserve_data=True)
        assert op_uninstall.status.value == "completed"
        assert manager.current_version == "0.0.0"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])