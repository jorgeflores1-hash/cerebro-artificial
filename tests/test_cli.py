"""Tests para CLI de Instalación."""

import pytest
import sys
import tempfile
import os
import json
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
sys.path.insert(0, "src")

from installation.cli import InstallationCLI
from installation.health import HealthStatus


class TestInstallationCLI:
    """Tests para InstallationCLI."""

    @pytest.fixture
    def temp_db_dir(self):
        """Directorio temporal para BD."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def cli(self, temp_db_dir):
        """Instancia de CLI."""
        return InstallationCLI(db_dir=temp_db_dir)

    def test_cli_creation(self, cli):
        """Test creación de CLI."""
        assert cli is not None
        assert cli.parser is not None

    def test_help_output(self, cli):
        """Test salida de ayuda."""
        with patch('sys.stdout') as mock_stdout:
            try:
                cli.run(["--help"])
            except SystemExit:
                pass

    def test_no_command_shows_help(self, cli):
        """Test que sin comando muestra ayuda."""
        with patch('sys.stdout') as mock_stdout:
            try:
                cli.run([])
            except SystemExit:
                pass


class TestCLICommands:
    """Tests para comandos específicos."""

    @pytest.fixture
    def temp_db_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def cli(self, temp_db_dir):
        return InstallationCLI(db_dir=temp_db_dir)

    @patch('installation.cli.run_preflight')
    @patch('installation.cli.LifecycleManager')
    def test_cmd_install_success(self, mock_lifecycle_class, mock_preflight, cli):
        """Test comando install exitoso."""
        # Mock preflight
        mock_result = Mock()
        mock_result.overall_status.value = "pass"
        mock_preflight.return_value = mock_result
        
        # Mock lifecycle manager
        mock_manager = Mock()
        mock_op = Mock()
        mock_op.operation_id = "op-123"
        mock_manager.install.return_value = mock_op
        mock_manager.current_version = "1.0.0"
        mock_lifecycle_class.return_value = mock_manager
        
        with patch('sys.stdout') as mock_stdout:
            result = cli.run(["install", "--version", "1.0.0", "--path", "/tmp/test"])
        
        assert result == 0
        mock_lifecycle_class.assert_called_once()
        mock_manager.install.assert_called_once()

    @patch('installation.cli.run_preflight')
    def test_cmd_install_preflight_fail(self, mock_preflight, cli):
        """Test install falla si preflight falla."""
        mock_result = Mock()
        mock_result.overall_status.value = "fail"
        mock_preflight.return_value = mock_result
        
        with patch('sys.stdout'):
            result = cli.run(["install"])
        
        assert result == 1

    @patch('installation.cli.run_preflight')
    @patch('installation.cli.LifecycleManager')
    def test_cmd_install_skip_preflight(self, mock_lifecycle_class, mock_preflight, cli):
        """Test install con skip-preflight."""
        mock_manager = Mock()
        mock_op = Mock()
        mock_op.operation_id = "op-123"
        mock_manager.install.return_value = mock_op
        mock_manager.current_version = "1.0.0"
        mock_lifecycle_class.return_value = mock_manager
        
        result = cli.run(["install", "--skip-preflight"])
        
        assert result == 0
        mock_preflight.assert_not_called()

    @patch('installation.cli.LifecycleManager')
    def test_cmd_update(self, mock_lifecycle_class, cli):
        """Test comando update."""
        mock_manager = Mock()
        mock_op = Mock()
        mock_op.operation_id = "op-456"
        mock_op.current_version = "1.0.0"
        mock_op.target_version = "1.1.0"
        mock_op.snapshot_id = "snap-123"
        mock_manager.update.return_value = mock_op
        mock_manager.current_version = "1.1.0"
        mock_lifecycle_class.return_value = mock_manager
        
        result = cli.run(["update", "--version", "1.1.0"])
        
        assert result == 0
        mock_manager.update.assert_called_once()
        # Verificar que se llamó con target_version correcto
        call_args = mock_manager.update.call_args
        assert call_args[1]['target_version'] == "1.1.0"

    @patch('installation.cli.LifecycleManager')
    def test_cmd_rollback(self, mock_lifecycle_class, cli):
        """Test comando rollback."""
        mock_manager = Mock()
        mock_op = Mock()
        mock_op.operation_id = "op-789"
        mock_manager.rollback.return_value = mock_op
        mock_manager.current_version = "1.0.0"
        mock_lifecycle_class.return_value = mock_manager
        
        result = cli.run(["rollback", "--reason", "test"])
        
        assert result == 0
        mock_manager.rollback.assert_called_once_with(reason="test", snapshot_id=None)

    @patch('installation.cli.LifecycleManager')
    def test_cmd_rollback_with_snapshot(self, mock_lifecycle_class, cli):
        """Test rollback con snapshot específico."""
        mock_manager = Mock()
        mock_op = Mock()
        mock_op.operation_id = "op-789"
        mock_manager.rollback.return_value = mock_op
        mock_manager.current_version = "1.0.0"
        mock_lifecycle_class.return_value = mock_manager
        
        result = cli.run(["rollback", "--snapshot", "snap-123"])
        
        assert result == 0
        mock_manager.rollback.assert_called_once_with(reason="manual", snapshot_id="snap-123")

    @patch('installation.cli.LifecycleManager')
    def test_cmd_uninstall(self, mock_lifecycle_class, cli):
        """Test comando uninstall."""
        mock_manager = Mock()
        mock_op = Mock()
        mock_op.operation_id = "op-999"
        mock_manager.uninstall.return_value = mock_op
        mock_manager.data_path = "/var/lib/cerebro"
        mock_lifecycle_class.return_value = mock_manager
        
        with patch('builtins.input', return_value='s'):
            result = cli.run(["uninstall"])
        
        assert result == 0
        mock_manager.uninstall.assert_called_once_with(preserve_data=False)

    @patch('installation.cli.LifecycleManager')
    def test_cmd_uninstall_force(self, mock_lifecycle_class, cli):
        """Test uninstall con force."""
        mock_manager = Mock()
        mock_op = Mock()
        mock_op.operation_id = "op-999"
        mock_manager.uninstall.return_value = mock_op
        mock_manager.data_path = "/var/lib/cerebro"
        mock_lifecycle_class.return_value = mock_manager
        
        result = cli.run(["uninstall", "--force"])
        
        assert result == 0
        mock_manager.uninstall.assert_called_once_with(preserve_data=False)

    @patch('installation.cli.LifecycleManager')
    def test_cmd_uninstall_cancelled(self, mock_lifecycle_class, cli):
        """Test uninstall cancelado."""
        with patch('builtins.input', return_value='n'):
            result = cli.run(["uninstall"])
        
        assert result == 1

    @patch('installation.cli.LifecycleManager')
    def test_cmd_status(self, mock_lifecycle_class, cli):
        """Test comando status."""
        mock_manager = Mock()
        mock_manager.status.return_value = {
            "current_version": "1.0.0",
            "installation_path": "/opt/cerebro",
            "data_path": "/var/lib/cerebro",
            "snapshots_count": 0,
            "last_operation": None,
        }
        mock_lifecycle_class.return_value = mock_manager
        
        with patch('sys.stdout') as mock_stdout:
            result = cli.run(["status"])
        
        assert result == 0
        mock_manager.status.assert_called_once()

    @patch('installation.cli.LifecycleManager')
    def test_cmd_status_json(self, mock_lifecycle_class, cli):
        """Test status con JSON."""
        mock_manager = Mock()
        mock_manager.status.return_value = {"version": "1.0.0"}
        mock_lifecycle_class.return_value = mock_manager
        
        with patch('sys.stdout') as mock_stdout:
            result = cli.run(["status", "--json"])
        
        assert result == 0

    @patch('installation.cli.create_health_checker')
    def test_cmd_health(self, mock_health_checker, cli):
        """Test comando health."""
        mock_checker = Mock()
        mock_health = Mock()
        mock_health.overall_status = HealthStatus.HEALTHY
        mock_health.uptime_seconds = 1000
        mock_health.components = []
        mock_checker.check_all.return_value = mock_health
        mock_health_checker.return_value = mock_checker
        
        with patch('sys.stdout') as mock_stdout:
            result = cli.run(["health"])
        
        assert result == 0

    @patch('installation.cli.create_health_checker')
    def test_cmd_health_component(self, mock_health_checker, cli):
        """Test health con componente específico."""
        mock_checker = Mock()
        mock_comp = Mock()
        mock_comp.to_dict.return_value = {"status": "healthy"}
        mock_comp.status = HealthStatus.HEALTHY
        mock_comp.name = "SQLite"
        mock_comp.message = "OK"
        mock_comp.details = {}  # Empty dict to avoid iteration error
        mock_checker.check_component.return_value = mock_comp
        mock_checker.get_component_names.return_value = ["sqlite"]
        mock_health_checker.return_value = mock_checker
        
        result = cli.run(["health", "--component", "sqlite"])
        
        assert result == 0
        mock_checker.check_component.assert_called_once_with("sqlite")

    @patch('installation.cli.create_health_checker')
    def test_cmd_health_list(self, mock_health_checker, cli):
        """Test health --list."""
        mock_checker = Mock()
        mock_checker.get_component_names.return_value = ["sqlite", "memory", "cpu"]
        mock_health_checker.return_value = mock_checker
        
        with patch('sys.stdout') as mock_stdout:
            result = cli.run(["health", "--list"])
        
        assert result == 0

    @patch('installation.cli.PreflightChecker')
    def test_cmd_preflight(self, mock_runner_class, cli):
        """Test comando preflight."""
        mock_runner = Mock()
        mock_result = Mock()
        mock_result.overall_status.value = "pass"
        mock_result.summary = "All checks passed"
        mock_result.checks = []
        mock_runner.run_all.return_value = mock_result
        mock_runner.get_check_names.return_value = []
        mock_runner_class.return_value = mock_runner
        
        with patch('sys.stdout') as mock_stdout:
            result = cli.run(["preflight"])
        
        assert result == 0

    @patch('installation.cli.PreflightChecker')
    def test_cmd_preflight_fail(self, mock_runner_class, cli):
        """Test preflight fallido."""
        mock_runner = Mock()
        mock_result = Mock()
        mock_result.overall_status.value = "fail"
        mock_result.summary = "Some checks failed"
        mock_result.checks = []
        mock_runner.run_all.return_value = mock_result
        mock_runner.get_check_names.return_value = []
        mock_runner_class.return_value = mock_runner
        
        result = cli.run(["preflight"])
        
        assert result == 1

    @patch('installation.cli.LifecycleManager')
    def test_cmd_config_show(self, mock_lifecycle_class, cli):
        """Test config show."""
        mock_manager = Mock()
        mock_manager.status.return_value = {
            "config": {"version": "1.0.0", "auto_start": True}
        }
        mock_lifecycle_class.return_value = mock_manager
        
        with patch('sys.stdout') as mock_stdout:
            result = cli.run(["config", "show"])
        
        assert result == 0

    def test_cmd_config_invalid(self, cli):
        """Test config con subcomando inválido."""
        result = cli.run(["config"])
        assert result == 1


class TestNetBirdCommands:
    """Tests para comandos NetBird."""

    @pytest.fixture
    def temp_db_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def cli(self, temp_db_dir):
        return InstallationCLI(db_dir=temp_db_dir)

    @patch('installation.cli.NetBirdAuth')
    def test_cmd_netbird_auth(self, mock_auth_class, cli):
        """Test netbird auth."""
        mock_auth = Mock()
        mock_auth.authenticate_interactive.return_value = True
        mock_auth_class.return_value = mock_auth
        
        result = cli.run(["netbird", "auth"])
        
        assert result == 0
        mock_auth.authenticate_interactive.assert_called_once()

    @patch('installation.cli.NetBirdAuth')
    def test_cmd_netbird_setup_key(self, mock_auth_class, cli):
        """Test netbird setup-key."""
        mock_auth = Mock()
        mock_auth.authenticate_with_setup_key.return_value = True
        mock_auth_class.return_value = mock_auth
        
        result = cli.run(["netbird", "setup-key", "sk-test123"])
        
        assert result == 0
        mock_auth.authenticate_with_setup_key.assert_called_once_with("sk-test123")

    @patch('installation.cli.NetBirdAuth')
    def test_cmd_netbird_status(self, mock_auth_class, cli):
        """Test netbird status."""
        mock_auth = Mock()
        mock_auth.get_status.return_value = {
            "authenticated": True,
            "device_name": "test-device",
            "device_id": "dev-123",
            "groups": ["group1"],
        }
        mock_auth_class.return_value = mock_auth
        
        with patch('sys.stdout') as mock_stdout:
            result = cli.run(["netbird", "status"])
        
        assert result == 0


class TestEnrollCommands:
    """Tests para comandos de enrolamiento."""

    @pytest.fixture
    def temp_db_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def cli(self, temp_db_dir):
        return InstallationCLI(db_dir=temp_db_dir)

    @patch('installation.cli.EnrollmentManager')
    def test_cmd_enroll_create(self, mock_enroll_class, cli):
        """Test enrol create."""
        mock_enroll = Mock()
        mock_op = Mock()
        mock_op.enrollment_id = "enr-123"
        mock_op.brain_id = "brain-456"
        mock_op.identity = Mock()
        mock_op.identity.public_key = "abc123"
        mock_enroll.create_enrollment.return_value = mock_op
        mock_enroll_class.return_value = mock_enroll
        
        with patch('sys.stdout') as mock_stdout:
            result = cli.run(["enroll", "create"])
        
        assert result == 0

    @patch('installation.cli.EnrollmentManager')
    def test_cmd_enroll_list(self, mock_enroll_class, cli):
        """Test enrol list."""
        mock_enroll = Mock()
        mock_enroll.list_enrollments.return_value = []
        mock_enroll_class.return_value = mock_enroll
        
        result = cli.run(["enroll", "list"])
        
        assert result == 0

    @patch('installation.cli.EnrollmentManager')
    def test_cmd_enroll_verify(self, mock_enroll_class, cli):
        """Test enrol verify."""
        mock_enroll = Mock()
        mock_enroll.verify_enrollment.return_value = True
        mock_enroll_class.return_value = mock_enroll
        
        result = cli.run(["enroll", "verify", "enr-123"])
        
        assert result == 0
        mock_enroll.verify_enrollment.assert_called_once_with("enr-123")

    @patch('installation.cli.EnrollmentManager')
    def test_cmd_enroll_complete(self, mock_enroll_class, cli):
        """Test enrol complete."""
        mock_enroll = Mock()
        mock_enroll.complete_enrollment.return_value = True
        mock_enroll_class.return_value = mock_enroll
        
        result = cli.run(["enroll", "complete", "enr-123"])
        
        assert result == 0

    @patch('installation.cli.EnrollmentManager')
    def test_cmd_enroll_revoke(self, mock_enroll_class, cli):
        """Test enrol revoke."""
        mock_enroll = Mock()
        mock_enroll.revoke_enrollment.return_value = True
        mock_enroll_class.return_value = mock_enroll
        
        result = cli.run(["enroll", "revoke", "enr-123", "--reason", "test"])
        
        assert result == 0


class TestArtifactsCommands:
    """Tests para comandos de artefactos."""

    @pytest.fixture
    def temp_db_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def cli(self, temp_db_dir):
        return InstallationCLI(db_dir=temp_db_dir)

    @patch('installation.cli.ArtifactManager')
    def test_cmd_artifacts_list(self, mock_art_class, cli):
        """Test artifacts list."""
        mock_art = Mock()
        mock_art.list_artifacts.return_value = []
        mock_art_class.return_value = mock_art
        
        result = cli.run(["artifacts", "list"])
        
        assert result == 0

    @patch('installation.cli.ArtifactManager')
    def test_cmd_artifacts_verify(self, mock_art_class, cli):
        """Test artifacts verify."""
        mock_art = Mock()
        mock_art.verify_artifact_by_id.return_value = True
        mock_art_class.return_value = mock_art
        
        result = cli.run(["artifacts", "verify", "art-123"])
        
        assert result == 0

    @patch('installation.cli.ArtifactManager')
    def test_cmd_artifacts_extract(self, mock_art_class, cli):
        """Test artifacts extract."""
        mock_art = Mock()
        mock_art.extract_artifact.return_value = {"file.txt": b"content"}
        mock_art_class.return_value = mock_art
        
        result = cli.run(["artifacts", "extract", "art-123"])
        
        assert result == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])