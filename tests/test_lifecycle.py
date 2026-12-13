"""Tests para Lifecycle Manager."""

import pytest
import sys
import tempfile
import os
import time
import json
import sqlite3
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, "src")

from installation.lifecycle import (
    LifecycleManager, LifecycleOperation, LifecycleStatus, 
    LifecycleAction, InstallationConfig, Snapshot, create_lifecycle_manager
)
from installation.health import HealthChecker, HealthStatus


@pytest.fixture
def temp_dirs():
    """Directorios temporales."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield {
            "install": os.path.join(tmpdir, "install"),
            "data": os.path.join(tmpdir, "data"),
            "config": os.path.join(tmpdir, "config"),
            "db": os.path.join(tmpdir, "lifecycle.db"),
            "tmpdir": tmpdir,
        }


@pytest.fixture
def config(temp_dirs):
    """Configuración de instalación."""
    return InstallationConfig(
        version="1.0.0",
        install_path=temp_dirs["install"],
        data_path=temp_dirs["data"],
        config_path=temp_dirs["config"],
    )


@pytest.fixture
def manager(config, temp_dirs):
    """Instancia de LifecycleManager."""
    return LifecycleManager(config=config, db_path=temp_dirs["db"])


class TestLifecycleOperation:
    """Tests para LifecycleOperation."""

    def test_operation_creation(self):
        """Test creación de operación."""
        op = LifecycleOperation(
            operation_id="op-123",
            action=LifecycleAction.INSTALL,
            status=LifecycleStatus.PENDING,
            target_version="1.0.0",
        )
        
        assert op.operation_id == "op-123"
        assert op.action == LifecycleAction.INSTALL
        assert op.status == LifecycleStatus.PENDING

    def test_operation_serialization(self):
        """Test serialización."""
        op = LifecycleOperation(
            operation_id="op-123",
            action=LifecycleAction.UPDATE,
            status=LifecycleStatus.COMPLETED,
            target_version="1.1.0",
            current_version="1.0.0",
            metadata={"key": "value"},
        )
        
        data = op.to_dict()
        
        assert data["action"] == "update"
        assert data["status"] == "completed"
        assert data["metadata"]["key"] == "value"
        
        restored = LifecycleOperation.from_dict(data)
        assert restored.action == LifecycleAction.UPDATE
        assert restored.status == LifecycleStatus.COMPLETED


class TestInstallationConfig:
    """Tests para InstallationConfig."""

    def test_default_config(self):
        """Test configuración por defecto."""
        config = InstallationConfig()
        
        assert config.version == "1.0.0"
        assert config.install_path == "/opt/cerebro"
        assert config.auto_start is True

    def test_custom_config(self):
        """Test configuración personalizada."""
        config = InstallationConfig(
            version="2.0.0",
            install_path="/custom/install",
            auto_start=False,
        )
        
        assert config.version == "2.0.0"
        assert config.install_path == "/custom/install"
        assert config.auto_start is False


class TestLifecycleManager:
    """Tests para LifecycleManager."""

    def test_install(self, manager):
        """Test instalación."""
        op = manager.install()
        
        assert op.operation_id is not None
        assert op.action == LifecycleAction.INSTALL
        assert op.status == LifecycleStatus.COMPLETED
        assert op.completed_at is not None
        assert manager.current_version == "1.0.0"
        
        # Verificar directorios creados
        assert os.path.exists(manager.installation_path)
        assert os.path.exists(manager.data_path)
        assert os.path.exists(manager.config.config_path)
        
        # Verificar archivos
        assert os.path.exists(os.path.join(manager.installation_path, "VERSION"))
        assert os.path.exists(os.path.join(manager.config.config_path, "config.yaml"))

    def test_install_custom_config(self, manager, temp_dirs):
        """Test instalación con config personalizada."""
        custom_config = InstallationConfig(
            version="2.0.0",
            install_path=os.path.join(temp_dirs["tmpdir"], "custom_install"),
            data_path=os.path.join(temp_dirs["tmpdir"], "custom_data"),
            config_path=os.path.join(temp_dirs["tmpdir"], "custom_config"),
        )
        
        op = manager.install(custom_config)
        
        assert op.status == LifecycleStatus.COMPLETED
        assert manager.current_version == "2.0.0"

    def test_update(self, manager):
        """Test actualización."""
        # Primero instalar
        manager.install()
        assert manager.current_version == "1.0.0"
        
        # Actualizar
        op = manager.update(target_version="1.1.0")
        
        assert op.operation_id is not None
        assert op.action == LifecycleAction.UPDATE
        assert op.status == LifecycleStatus.COMPLETED
        assert op.current_version == "1.0.0"
        assert op.target_version == "1.1.0"
        assert op.snapshot_id is not None
        assert manager.current_version == "1.1.0"

    def test_update_creates_snapshot(self, manager):
        """Test que update crea snapshot."""
        manager.install()
        
        op = manager.update(target_version="1.1.0")
        
        assert op.snapshot_id is not None
        snapshots = manager.list_snapshots()
        assert len(snapshots) >= 1
        
        snap = snapshots[0]
        assert snap.version == "1.0.0"
        assert snap.snapshot_id == op.snapshot_id

    def test_rollback(self, manager):
        """Test rollback."""
        manager.install()
        manager.update(target_version="1.1.0")
        assert manager.current_version == "1.1.0"
        
        op = manager.rollback()
        
        assert op.operation_id is not None
        assert op.action == LifecycleAction.ROLLBACK
        assert op.status == LifecycleStatus.COMPLETED
        assert manager.current_version == "1.0.0"

    def test_rollback_to_specific_snapshot(self, manager):
        """Test rollback a snapshot específico."""
        manager.install()
        op1 = manager.update(target_version="1.1.0")
        op2 = manager.update(target_version="1.2.0")
        assert manager.current_version == "1.2.0"
        
        # Rollback al primer snapshot
        op = manager.rollback(snapshot_id=op1.snapshot_id)
        
        assert op.status == LifecycleStatus.COMPLETED
        assert manager.current_version == "1.0.0"

    def test_rollback_no_snapshots(self, manager):
        """Test rollback sin snapshots falla."""
        manager.install()
        # No hay snapshots porque no hubo update
        
        with pytest.raises(RuntimeError, match="No hay snapshots"):
            manager.rollback()

    def test_uninstall(self, manager):
        """Test desinstalación."""
        manager.install()
        assert os.path.exists(manager.installation_path)
        
        op = manager.uninstall()
        
        assert op.operation_id is not None
        assert op.action == LifecycleAction.UNINSTALL
        assert op.status == LifecycleStatus.COMPLETED
        assert manager.current_version == "0.0.0"
        assert not os.path.exists(manager.installation_path)

    def test_uninstall_preserve_data(self, manager):
        """Test desinstalación preservando datos."""
        manager.install()
        # Crear archivo de datos
        data_file = Path(manager.data_path) / "important.txt"
        data_file.write_text("important data")
        
        op = manager.uninstall(preserve_data=True)
        
        assert op.status == LifecycleStatus.COMPLETED
        assert data_file.exists()  # Datos preservados
        assert not os.path.exists(manager.installation_path)  # Instalación eliminada

    def test_status(self, manager):
        """Test estado."""
        manager.install()
        
        status = manager.status()
        
        assert status["current_version"] == "1.0.0"
        assert status["installation_path"] == manager.installation_path
        assert status["data_path"] == manager.data_path
        assert status["last_operation"] is not None
        assert status["last_operation"]["action"] == "install"
        assert status["snapshots_count"] == 0

    def test_status_after_update(self, manager):
        """Test estado después de update."""
        manager.install()
        manager.update(target_version="1.1.0")
        
        status = manager.status()
        
        assert status["current_version"] == "1.1.0"
        assert status["snapshots_count"] >= 1
        assert status["last_operation"]["action"] == "update"

    def test_health_check(self, manager):
        """Test health check."""
        manager.install()
        
        health = manager.health_check()
        
        assert "status" in health
        assert health["version"] == "1.0.0"

    def test_health_check_with_checker(self, temp_dirs, config):
        """Test health check con checker personalizado."""
        mock_checker = Mock(spec=HealthChecker)
        mock_health = Mock()
        mock_health.to_dict.return_value = {"status": "healthy", "components": []}
        mock_health.overall_status = HealthStatus.HEALTHY
        mock_checker.check_all.return_value = mock_health
        
        manager = LifecycleManager(config=config, db_path=temp_dirs["db"], health_checker=mock_checker)
        manager.install()
        
        health = manager.health_check()
        
        assert health["status"] == "healthy"
        mock_checker.check_all.assert_called_once()

    def test_get_operation(self, manager):
        """Test obtener operación."""
        op = manager.install()
        
        retrieved = manager.get_operation(op.operation_id)
        
        assert retrieved is not None
        assert retrieved.operation_id == op.operation_id

    def test_get_last_operation(self, manager):
        """Test obtener última operación."""
        manager.install()
        time.sleep(0.01)
        manager.update(target_version="1.1.0")
        
        last = manager.get_last_operation()
        
        assert last is not None
        assert last.action == LifecycleAction.UPDATE

    def test_list_operations(self, manager):
        """Test listar operaciones."""
        manager.install()
        manager.update(target_version="1.1.0")
        manager.update(target_version="1.2.0")
        
        all_ops = manager.list_operations()
        assert len(all_ops) == 3
        
        installs = manager.list_operations(action=LifecycleAction.INSTALL)
        assert len(installs) == 1
        
        updates = manager.list_operations(action=LifecycleAction.UPDATE)
        assert len(updates) == 2
        
        completed = manager.list_operations(status=LifecycleStatus.COMPLETED)
        assert len(completed) == 3

    def test_persistence(self, temp_dirs, config):
        """Test persistencia entre instancias."""
        # Primera instancia
        manager1 = LifecycleManager(config=config, db_path=temp_dirs["db"])
        manager1.install()
        manager1.update(target_version="1.1.0")
        
        # Segunda instancia
        manager2 = LifecycleManager(config=config, db_path=temp_dirs["db"])
        
        assert manager2.current_version == "1.1.0"
        
        ops = manager2.list_operations()
        assert len(ops) == 2
        
        snapshots = manager2.list_snapshots()
        assert len(snapshots) >= 1


class TestSnapshots:
    """Tests para snapshots."""

    def test_create_snapshot(self, manager):
        """Test crear snapshot."""
        manager.install()
        
        # Crear algunos archivos en instalación
        install_dir = Path(manager.installation_path)
        (install_dir / "test.txt").write_text("test content")
        
        snapshot_id = manager._create_snapshot()
        
        assert snapshot_id is not None
        snapshot = manager.get_snapshot(snapshot_id)
        
        assert snapshot is not None
        assert snapshot.version == "1.0.0"
        assert len(snapshot.files) >= 1
        assert snapshot.size_bytes > 0

    def test_list_snapshots(self, manager):
        """Test listar snapshots."""
        manager.install()
        manager.update(target_version="1.1.0")
        manager.update(target_version="1.2.0")
        
        snapshots = manager.list_snapshots()
        
        assert len(snapshots) >= 2
        # Ordenados por fecha descendente
        assert snapshots[0].version == "1.1.0"
        assert snapshots[1].version == "1.0.0"

    def test_snapshot_contains_db_backups(self, manager):
        """Test que snapshot incluye backups de BD."""
        manager.install()
        
        # Crear BD con nombre conocido que el snapshot respalda
        db_path = Path(manager.data_path) / "cerebro.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path)
        conn.execute("CREATE TABLE test (id INTEGER)")
        conn.commit()
        conn.close()
        
        snapshot_id = manager._create_snapshot()
        snapshot = manager.get_snapshot(snapshot_id)
        
        assert any("cerebro.db" in p for p in snapshot.db_paths)

    def test_rollback_restores_files(self, manager):
        """Test que rollback restaura archivos."""
        manager.install()
        
        # Crear archivo original
        install_dir = Path(manager.installation_path)
        original_file = install_dir / "original.txt"
        original_file.write_text("original content")
        
        # Snapshot
        snapshot_id = manager._create_snapshot()
        
        # Modificar archivo
        original_file.write_text("modified content")
        
        # Rollback
        manager._execute_rollback_to_snapshot(snapshot_id)
        
        # Verificar restaurado
        assert original_file.read_text() == "original content"


class TestPreflightIntegration:
    """Tests de integración con preflight."""

    def test_install_fails_on_preflight_failure(self, config, temp_dirs):
        """Test que instalación falla si preflight falla."""
        mock_preflight = Mock()
        mock_result = Mock()
        mock_result.overall_status.value = "fail"
        mock_result.summary = "Checks failed"
        mock_preflight.check_all.return_value = mock_result
        
        manager = LifecycleManager(config=config, db_path=temp_dirs["db"], preflight_checker=mock_preflight)
        
        with pytest.raises(RuntimeError, match="Preflight checks fallidos"):
            manager.install()


class TestFactory:
    """Tests para factory function."""

    def test_create_lifecycle_manager(self, config, temp_dirs):
        """Test factory function."""
        manager = create_lifecycle_manager(config=config, db_path=temp_dirs["db"])
        assert isinstance(manager, LifecycleManager)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])