"""Tests para Health Checks."""

import pytest
import sys
import tempfile
import os
import time
import sqlite3
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, "src")

from installation.health import (
    HealthChecker, ComponentHealth, SystemHealth, 
    HealthStatus, create_health_checker
)


@pytest.fixture
def temp_dbs():
    """Bases de datos temporales."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db1 = os.path.join(tmpdir, "test1.db")
        db2 = os.path.join(tmpdir, "test2.db")
        
        # Crear BD con tabla
        for db in [db1, db2]:
            conn = sqlite3.connect(db)
            conn.execute("CREATE TABLE test (id INTEGER)")
            conn.commit()
            conn.close()
        
        yield [db1, db2]


class TestComponentHealth:
    """Tests para ComponentHealth."""

    def test_component_health_creation(self):
        """Test creación de ComponentHealth."""
        comp = ComponentHealth(
            component_id="test",
            name="Test Component",
            status=HealthStatus.HEALTHY,
            message="OK",
        )
        
        assert comp.component_id == "test"
        assert comp.name == "Test Component"
        assert comp.status == HealthStatus.HEALTHY
        assert comp.message == "OK"

    def test_component_health_to_dict(self):
        """Test serialización."""
        comp = ComponentHealth(
            component_id="test",
            name="Test Component",
            status=HealthStatus.HEALTHY,
            message="OK",
            details={"key": "value"},
            latency_ms=10.5,
        )
        
        data = comp.to_dict()
        
        assert data["component_id"] == "test"
        assert data["status"] == "healthy"
        assert data["details"]["key"] == "value"
        assert data["latency_ms"] == 10.5


class TestSystemHealth:
    """Tests para SystemHealth."""

    def test_system_health_creation(self):
        """Test creación de SystemHealth."""
        comp = ComponentHealth("test", "Test", HealthStatus.HEALTHY)
        health = SystemHealth(
            overall_status=HealthStatus.HEALTHY,
            components=[comp],
        )
        
        assert health.overall_status == HealthStatus.HEALTHY
        assert len(health.components) == 1

    def test_system_health_to_dict(self):
        """Test serialización."""
        comp = ComponentHealth("test", "Test", HealthStatus.HEALTHY)
        health = SystemHealth(
            overall_status=HealthStatus.HEALTHY,
            components=[comp],
            uptime_seconds=1000,
        )
        
        data = health.to_dict()
        
        assert data["overall_status"] == "healthy"
        assert data["uptime_seconds"] == 1000
        assert len(data["components"]) == 1

    def test_system_health_status_methods(self):
        """Test métodos de estado."""
        comp = ComponentHealth("test", "Test", HealthStatus.HEALTHY)
        health = SystemHealth(overall_status=HealthStatus.HEALTHY, components=[comp])
        
        assert health.is_healthy() is True
        assert health.is_degraded() is False
        assert health.is_unhealthy() is False
        
        health.overall_status = HealthStatus.DEGRADED
        assert health.is_healthy() is False
        assert health.is_degraded() is True
        
        health.overall_status = HealthStatus.UNHEALTHY
        assert health.is_unhealthy() is True


class TestHealthChecker:
    """Tests para HealthChecker."""

    @pytest.fixture
    def checker(self, temp_dbs):
        """Instancia de HealthChecker."""
        return HealthChecker(db_paths=temp_dbs)

    def test_check_all(self, checker):
        """Test check_all."""
        health = checker.check_all()
        
        assert isinstance(health, SystemHealth)
        assert health.overall_status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]
        assert len(health.components) > 0
        assert health.uptime_seconds > 0
        
        # Verificar que todos los componentes tienen latencia
        for comp in health.components:
            assert comp.latency_ms >= 0

    def test_check_all_components_present(self, checker):
        """Test que todos los componentes esperados están presentes."""
        health = checker.check_all()
        component_ids = [c.component_id for c in health.components]
        
        expected = ["sqlite", "gene_bank", "netbird", "disk_space", "memory", "cpu", "network", "artifacts", "enrollment"]
        for exp in expected:
            assert exp in component_ids

    def test_check_component(self, checker):
        """Test check_component."""
        comp = checker.check_component("disk_space")
        
        assert comp is not None
        assert comp.component_id == "disk_space"
        assert comp.status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]

    def test_check_component_not_found(self, checker):
        """Test check_component inexistente."""
        comp = checker.check_component("nonexistent")
        assert comp is None

    def test_get_component_names(self, checker):
        """Test get_component_names."""
        names = checker.get_component_names()
        
        assert "sqlite" in names
        assert "disk_space" in names
        assert "memory" in names

    def test_sqlite_check_healthy(self, checker):
        """Test check SQLite saludable."""
        comp = checker.check_component("sqlite")
        
        assert comp.status == HealthStatus.HEALTHY
        assert "databases" in comp.details
        assert len(comp.details["databases"]) == 2

    def test_sqlite_check_missing_db(self):
        """Test check SQLite con BD faltante."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db1 = os.path.join(tmpdir, "exists.db")
            db2 = os.path.join(tmpdir, "missing.db")
            
            conn = sqlite3.connect(db1)
            conn.execute("CREATE TABLE test (id INTEGER)")
            conn.commit()
            conn.close()
            
            checker = HealthChecker(db_paths=[db1, db2])
            comp = checker.check_component("sqlite")
            
            assert comp.status == HealthStatus.DEGRADED
            db_statuses = [d["status"] for d in comp.details["databases"]]
            assert "healthy" in db_statuses
            assert "degraded" in db_statuses

    def test_disk_space_check(self, checker):
        """Test check disco."""
        comp = checker.check_component("disk_space")
        
        assert comp.status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]
        assert "free_gb" in comp.details
        assert "total_gb" in comp.details

    def test_memory_check(self, checker):
        """Test check memoria."""
        comp = checker.check_component("memory")
        
        assert comp.status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]
        assert "used_percent" in comp.details
        assert "available_gb" in comp.details

    def test_cpu_check(self, checker):
        """Test check CPU."""
        comp = checker.check_component("cpu")
        
        assert comp.status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]
        assert "cpu_percent" in comp.details

    def test_network_check(self, checker):
        """Test check red."""
        comp = checker.check_component("network")
        
        assert comp.status in [HealthStatus.HEALTHY, HealthStatus.UNHEALTHY]

    def test_gene_bank_check_unknown(self, checker):
        """Test check Gene Bank sin configurar."""
        comp = checker.check_component("gene_bank")
        
        assert comp.status == HealthStatus.UNKNOWN
        assert "no configurado" in comp.message.lower()

    def test_artifacts_check_unknown(self, checker):
        """Test check Artefactos sin configurar."""
        comp = checker.check_component("artifacts")
        
        assert comp.status == HealthStatus.UNKNOWN
        assert "no configurado" in comp.message.lower()

    def test_enrollment_check_unknown(self, checker):
        """Test check Enrolamiento sin configurar."""
        comp = checker.check_component("enrollment")
        
        assert comp.status == HealthStatus.UNKNOWN
        assert "no configurado" in comp.message.lower()


class TestHealthCheckerWithMocks:
    """Tests con mocks para componentes."""

    @pytest.fixture
    def mock_gene_bank(self):
        """Mock Gene Bank."""
        gb = Mock()
        gb.get_stats.return_value = {"genes": 100, "families": 10}
        return gb

    @pytest.fixture
    def mock_netbird_auth(self):
        """Mock NetBirdAuth."""
        nb = Mock()
        nb.get_status.return_value = {
            "authenticated": True,
            "device_id": "dev-123",
            "device_name": "test-device",
            "groups": ["group1"],
        }
        return nb

    @pytest.fixture
    def mock_artifact_manager(self):
        """Mock ArtifactManager."""
        am = Mock()
        am.list_artifacts.return_value = [
            Mock(artifact_id="art1"),
            Mock(artifact_id="art2"),
        ]
        am.verify_artifact_by_id.return_value = True
        return am

    @pytest.fixture
    def mock_enrollment_manager(self):
        """Mock EnrollmentManager."""
        em = Mock()
        em.list_enrollments.return_value = [
            Mock(status=Mock(value="enrolled")),
            Mock(status=Mock(value="pending")),
            Mock(status=Mock(value="revoked")),
        ]
        return em

    def test_gene_bank_check_healthy(self, temp_dbs, mock_gene_bank):
        """Test Gene Bank saludable."""
        checker = HealthChecker(db_paths=temp_dbs, gene_bank=mock_gene_bank)
        comp = checker.check_component("gene_bank")
        
        assert comp.status == HealthStatus.HEALTHY
        assert comp.details["genes"] == 100

    def test_gene_bank_check_unhealthy(self, temp_dbs, mock_gene_bank):
        """Test Gene Bank con error."""
        mock_gene_bank.get_stats.side_effect = Exception("Connection failed")
        
        checker = HealthChecker(db_paths=temp_dbs, gene_bank=mock_gene_bank)
        comp = checker.check_component("gene_bank")
        
        assert comp.status == HealthStatus.UNHEALTHY

    def test_netbird_check_authenticated(self, temp_dbs, mock_netbird_auth):
        """Test NetBird autenticado."""
        checker = HealthChecker(db_paths=temp_dbs, netbird_auth=mock_netbird_auth)
        comp = checker.check_component("netbird")
        
        assert comp.status == HealthStatus.HEALTHY
        assert "test-device" in comp.message

    def test_netbird_check_not_authenticated(self, temp_dbs):
        """Test NetBird no autenticado."""
        mock_nb = Mock()
        mock_nb.get_status.return_value = {"authenticated": False}
        
        checker = HealthChecker(db_paths=temp_dbs, netbird_auth=mock_nb)
        comp = checker.check_component("netbird")
        
        assert comp.status == HealthStatus.DEGRADED

    def test_netbird_check_error(self, temp_dbs):
        """Test NetBird con error."""
        mock_nb = Mock()
        mock_nb.get_status.side_effect = Exception("API error")
        
        checker = HealthChecker(db_paths=temp_dbs, netbird_auth=mock_nb)
        comp = checker.check_component("netbird")
        
        assert comp.status == HealthStatus.UNHEALTHY

    def test_artifacts_check_healthy(self, temp_dbs, mock_artifact_manager):
        """Test Artefactos saludable."""
        checker = HealthChecker(db_paths=temp_dbs, artifact_manager=mock_artifact_manager)
        comp = checker.check_component("artifacts")
        
        assert comp.status == HealthStatus.HEALTHY
        assert comp.details["verified"] == 2

    def test_artifacts_check_degraded(self, temp_dbs, mock_artifact_manager):
        """Test Artefactos con fallos."""
        mock_artifact_manager.verify_artifact_by_id.side_effect = [True, False]
        
        checker = HealthChecker(db_paths=temp_dbs, artifact_manager=mock_artifact_manager)
        comp = checker.check_component("artifacts")
        
        assert comp.status == HealthStatus.DEGRADED
        assert comp.details["failed"] == 1

    def test_enrollment_check(self, temp_dbs, mock_enrollment_manager):
        """Test Enrolamiento."""
        checker = HealthChecker(db_paths=temp_dbs, enrollment_manager=mock_enrollment_manager)
        comp = checker.check_component("enrollment")
        
        assert comp.status == HealthStatus.HEALTHY
        assert comp.details["enrolled"] == 1
        assert comp.details["pending"] == 1
        assert comp.details["revoked"] == 1


class TestCustomChecks:
    """Tests para checks personalizados."""

    def test_register_custom_check(self, temp_dbs):
        """Test registro de check personalizado."""
        checker = HealthChecker(db_paths=temp_dbs)
        
        def custom_check():
            return ComponentHealth(
                component_id="custom",
                name="Custom Check",
                status=HealthStatus.HEALTHY,
                message="Custom OK",
            )
        
        checker.register_check("custom", custom_check)
        comp = checker.check_component("custom")
        
        assert comp is not None
        assert comp.name == "Custom Check"
        assert comp.status == HealthStatus.HEALTHY


class TestFactory:
    """Tests para factory function."""

    def test_create_health_checker(self):
        """Test factory function."""
        checker = create_health_checker()
        assert isinstance(checker, HealthChecker)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])