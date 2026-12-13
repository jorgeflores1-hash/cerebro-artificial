"""Tests para Health Checks Avanzados."""

import pytest
import sys
import time
import tempfile
import os
import sqlite3
from unittest.mock import Mock, patch, MagicMock
import psutil
import urllib.error
sys.path.insert(0, "src")

from observability.health import (
    HealthStatus, ProbeType, HealthCheckResult, HealthReport,
    HealthCheck, LivenessCheck, ReadinessCheck, StartupCheck,
    DatabaseHealthCheck, DiskSpaceHealthCheck, MemoryHealthCheck,
    CPUHealthCheck, NetworkHealthCheck, ProcessHealthCheck,
    HTTPHealthCheck, RedisHealthCheck,
    HealthAggregator, create_standard_health_aggregator,
    create_readiness_aggregator,
)


class TestHealthCheckResult:
    """Tests para HealthCheckResult."""

    def test_result_creation(self):
        """Test creación de resultado."""
        result = HealthCheckResult(
            name="test_check",
            status=HealthStatus.HEALTHY,
            message="All good",
            details={"key": "value"},
            latency_ms=10.5,
        )
        
        assert result.name == "test_check"
        assert result.status == HealthStatus.HEALTHY
        assert result.message == "All good"
        assert result.details["key"] == "value"
        assert result.latency_ms == 10.5

    def test_result_to_dict(self):
        """Test serialización a dict."""
        result = HealthCheckResult(
            name="test",
            status=HealthStatus.HEALTHY,
            message="OK",
            latency_ms=5.0,
        )
        
        data = result.to_dict()
        
        assert data["name"] == "test"
        assert data["status"] == "healthy"
        assert data["message"] == "OK"
        assert data["latency_ms"] == 5.0


class TestHealthReport:
    """Tests para HealthReport."""

    def test_report_creation(self):
        """Test creación de reporte."""
        check1 = HealthCheckResult("check1", HealthStatus.HEALTHY)
        check2 = HealthCheckResult("check2", HealthStatus.DEGRADED)
        
        report = HealthReport(
            overall_status=HealthStatus.DEGRADED,
            checks=[check1, check2],
            uptime_seconds=3600,
        )
        
        assert report.overall_status == HealthStatus.DEGRADED
        assert len(report.checks) == 2
        assert report.uptime_seconds == 3600

    def test_report_to_dict(self):
        """Test serialización."""
        check = HealthCheckResult("test", HealthStatus.HEALTHY)
        report = HealthReport(
            overall_status=HealthStatus.HEALTHY,
            checks=[check],
            uptime_seconds=100,
            version="1.0.0",
            environment="test",
        )
        
        data = report.to_dict()
        
        assert data["status"] == "healthy"
        assert data["uptime_seconds"] == 100
        assert data["version"] == "1.0.0"
        assert len(data["checks"]) == 1

    def test_report_status_properties(self):
        """Test propiedades de estado."""
        healthy_report = HealthReport(HealthStatus.HEALTHY, [])
        assert healthy_report.is_healthy is True
        assert healthy_report.is_degraded is False
        assert healthy_report.is_unhealthy is False
        
        degraded_report = HealthReport(HealthStatus.DEGRADED, [])
        assert degraded_report.is_degraded is True
        
        unhealthy_report = HealthReport(HealthStatus.UNHEALTHY, [])
        assert unhealthy_report.is_unhealthy is True


class TestLivenessCheck:
    """Tests para LivenessCheck."""

    def test_liveness_check(self):
        """Test liveness check básico."""
        check = LivenessCheck()
        result = check.check()
        
        assert result.name == "liveness"
        assert result.status == HealthStatus.HEALTHY
        assert result.component == "system"

    def test_liveness_with_timeout(self):
        """Test liveness con timeout personalizado."""
        check = LivenessCheck(timeout=2.0)
        result = check.check()
        assert result.status == HealthStatus.HEALTHY


class TestReadinessCheck:
    """Tests para ReadinessCheck."""

    def test_readiness_no_dependencies(self):
        """Test readiness sin dependencias."""
        check = ReadinessCheck()
        result = check.check()
        
        assert result.status == HealthStatus.HEALTHY
        assert "No dependencies" in result.message

    def test_readiness_with_healthy_deps(self):
        """Test readiness con dependencias sanas."""
        dep1 = Mock()
        dep1.name = "dep1"
        dep1.check.return_value = HealthCheckResult("dep1", HealthStatus.HEALTHY)
        
        dep2 = Mock()
        dep2.name = "dep2"
        dep2.check.return_value = HealthCheckResult("dep2", HealthStatus.HEALTHY)
        
        check = ReadinessCheck(dependencies=[dep1, dep2])
        result = check.check()
        
        assert result.status == HealthStatus.HEALTHY
        assert "All dependencies healthy" in result.message

    def test_readiness_with_unhealthy_dep(self):
        """Test readiness con dependencia fallando."""
        dep = Mock()
        dep.name = "bad_dep"
        dep.check.return_value = HealthCheckResult("bad_dep", HealthStatus.UNHEALTHY)
        
        check = ReadinessCheck(dependencies=[dep])
        result = check.check()
        
        assert result.status == HealthStatus.UNHEALTHY
        assert "unhealthy" in result.message.lower()

    def test_readiness_exception_in_dep(self):
        """Test readiness con excepción en dependencia."""
        dep = Mock()
        dep.name = "error_dep"
        dep.check.side_effect = Exception("Connection failed")
        
        check = ReadinessCheck(dependencies=[dep])
        result = check.check()
        
        assert result.status == HealthStatus.UNHEALTHY
        assert "unhealthy" in result.message.lower()


class TestStartupCheck:
    """Tests para StartupCheck."""

    def test_startup_all_pass(self):
        """Test startup con todos los checks pasando."""
        check1 = Mock(return_value=True)
        check2 = Mock(return_value=True)
        
        check = StartupCheck(init_checks=[check1, check2], max_wait=10.0)
        result = check.check()
        
        assert result.status == HealthStatus.HEALTHY
        assert "completed successfully" in result.message

    def test_startup_some_fail(self):
        """Test startup con algunos fallando."""
        check1 = Mock(return_value=True)
        check2 = Mock(return_value=False)
        
        check = StartupCheck(init_checks=[check1, check2], max_wait=10.0)
        result = check.check()
        
        assert result.status == HealthStatus.UNHEALTHY
        assert "failed" in result.message.lower()

    def test_startup_exception(self):
        """Test startup con excepción."""
        check = Mock(side_effect=Exception("Init failed"))
        
        startup = StartupCheck(init_checks=[check], max_wait=10.0)
        result = startup.check()
        
        assert result.status == HealthStatus.UNHEALTHY
        assert "exception" in result.message.lower()

    def test_startup_timeout(self):
        """Test timeout de startup."""
        def slow_check():
            time.sleep(2)
            return True
        
        startup = StartupCheck(init_checks=[slow_check], max_wait=0.1)
        time.sleep(0.2)  # Wait for timeout
        result = startup.check()
        
        assert result.status == HealthStatus.UNHEALTHY
        assert "timeout" in result.message.lower()


class TestDatabaseHealthCheck:
    """Tests para DatabaseHealthCheck."""

    @pytest.fixture
    def temp_db(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name
        yield db_path
        if os.path.exists(db_path):
            os.unlink(db_path)

    def test_database_healthy(self, temp_db):
        """Test BD saludable."""
        # Create DB with table
        conn = sqlite3.connect(temp_db)
        conn.execute("CREATE TABLE test (id INTEGER)")
        conn.commit()
        conn.close()
        
        check = DatabaseHealthCheck(temp_db)
        result = check.check()
        
        assert result.status == HealthStatus.HEALTHY
        assert "OK" in result.message
        assert result.details["tables"] >= 1

    def test_database_missing(self):
        """Test BD faltante."""
        check = DatabaseHealthCheck("/nonexistent/path.db")
        result = check.check()
        
        assert result.status == HealthStatus.UNHEALTHY
        assert "not found" in result.message.lower()

    def test_database_corrupt(self, temp_db):
        """Test BD corrupta."""
        # Write garbage to file
        with open(temp_db, "w") as f:
            f.write("not a database")
        
        check = DatabaseHealthCheck(temp_db)
        result = check.check()
        
        assert result.status == HealthStatus.UNHEALTHY


class TestDiskSpaceHealthCheck:
    """Tests para DiskSpaceHealthCheck."""

    def test_disk_ok(self):
        """Test disco OK."""
        check = DiskSpaceHealthCheck("/", warning_threshold=0.9, critical_threshold=0.99)
        result = check.check()
        
        # Should be healthy on most systems
        assert result.status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED]
        assert "free" in result.message.lower() or "ok" in result.message.lower()

    def test_disk_warning(self):
        """Test warning threshold."""
        check = DiskSpaceHealthCheck("/", warning_threshold=0.0, critical_threshold=0.99)
        # Mock psutil.disk_usage to return high usage
        with patch('psutil.disk_usage') as mock_disk:
            mock_disk.return_value = Mock(total=1000*1024**3, used=950*1024**3, free=50*1024**3)
            result = DiskSpaceHealthCheck("/").check()
            
            assert result.status == HealthStatus.UNHEALTHY

    def test_disk_warning_threshold(self):
        """Test warning threshold."""
        with patch('psutil.disk_usage') as mock_disk:
            mock_disk.return_value = Mock(total=1000*1024**3, used=850*1024**3, free=150*1024**3)
            result = DiskSpaceHealthCheck("/", warning_threshold=0.8, critical_threshold=0.95).check()
            
            assert result.status == HealthStatus.DEGRADED


class TestMemoryHealthCheck:
    """Tests para MemoryHealthCheck."""

    def test_memory_ok(self):
        """Test memoria OK."""
        with patch('psutil.virtual_memory') as mock_mem:
            mock_mem.return_value = Mock(total=16*1024**3, available=8*1024**3, percent=50)
            result = MemoryHealthCheck().check()
            
            assert result.status == HealthStatus.HEALTHY

    def test_memory_warning(self):
        """Test warning."""
        with patch('psutil.virtual_memory') as mock_mem:
            mock_mem.return_value = Mock(total=16*1024**3, available=2*1024**3, percent=87.5)
            result = MemoryHealthCheck(warning_threshold=0.8, critical_threshold=0.95).check()
            
            assert result.status == HealthStatus.DEGRADED

    def test_memory_critical(self):
        """Test critical."""
        with patch('psutil.virtual_memory') as mock_mem:
            mock_mem.return_value = Mock(total=16*1024**3, available=0.5*1024**3, percent=97)
            result = MemoryHealthCheck(critical_threshold=0.95).check()
            
            assert result.status == HealthStatus.UNHEALTHY


class TestCPUHealthCheck:
    """Tests para CPUHealthCheck."""

    def test_cpu_ok(self):
        """Test CPU OK."""
        with patch('psutil.cpu_percent') as mock_cpu:
            mock_cpu.return_value = 25.0
            with patch('psutil.cpu_count') as mock_count:
                mock_count.return_value = 8
                result = CPUHealthCheck().check()
                
                assert result.status == HealthStatus.HEALTHY

    def test_cpu_high(self):
        """Test CPU alta (above warning but below critical = degraded)."""
        with patch('psutil.cpu_percent') as mock_cpu:
            mock_cpu.return_value = 90.0
            with patch('psutil.cpu_count') as mock_count:
                mock_count.return_value = 8
                result = CPUHealthCheck(warning_threshold=0.8, critical_threshold=0.95).check()
                
                assert result.status == HealthStatus.DEGRADED


class TestNetworkHealthCheck:
    """Tests para NetworkHealthCheck."""

    def test_network_ok(self):
        """Test red OK."""
        with patch('socket.create_connection') as mock_conn:
            mock_sock = Mock()
            mock_conn.return_value = mock_sock
            
            check = NetworkHealthCheck(["8.8.8.8:53"])
            result = check.check()
            
            assert result.status == HealthStatus.HEALTHY

    def test_network_partial_failure(self):
        """Test fallo parcial."""
        def mock_conn(address, timeout=None):
            host, port = address
            if host == "8.8.8.8":
                mock_sock = Mock()
                mock_sock.__enter__ = Mock(return_value=Mock())
                mock_sock.__exit__ = Mock(return_value=None)
                return mock_sock
            else:
                raise ConnectionRefusedError()
        
        with patch('socket.create_connection', side_effect=mock_conn):
            check = NetworkHealthCheck(["8.8.8.8:53", "1.1.1.1:53"])
            result = check.check()
            
            assert result.status == HealthStatus.DEGRADED
            assert "1/2" in result.message


class TestProcessHealthCheck:
    """Tests para ProcessHealthCheck."""

    def test_process_ok(self):
        """Test proceso OK."""
        with patch('psutil.Process') as mock_proc_class:
            mock_proc = Mock()
            mock_proc.is_running.return_value = True
            mock_proc.memory_info.return_value = Mock(rss=100*1024*1024)
            mock_proc.cpu_percent.return_value = 10.0
            mock_proc.num_threads.return_value = 5
            mock_proc.create_time.return_value = time.time() - 3600
            mock_proc.num_threads.return_value = 5
            
            mock_proc_class.return_value = mock_proc
            
            check = ProcessHealthCheck(pid=os.getpid())
            result = check.check()
            
            assert result.status == HealthStatus.HEALTHY
            assert "running" in result.message.lower()

    def test_process_not_found(self):
        """Test proceso no encontrado."""
        with patch('psutil.Process') as mock_proc_class:
            mock_proc_class.side_effect = psutil.NoSuchProcess(999999)
            
            check = ProcessHealthCheck(pid=999999)
            result = check.check()
            
            assert result.status == HealthStatus.UNHEALTHY


class TestHTTPHealthCheck:
    """Tests para HTTPHealthCheck."""

    def test_http_ok(self):
        """Test HTTP OK."""
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = Mock()
            mock_response.status = 200
            mock_response.__enter__ = Mock(return_value=mock_response)
            mock_response.__exit__ = Mock(return_value=None)
            mock_urlopen.return_value = mock_response
            
            check = HTTPHealthCheck("http://example.com/health")
            result = check.check()
            
            assert result.status == HealthStatus.HEALTHY

    def test_http_wrong_status(self):
        """Test status incorrecto."""
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_response = Mock()
            mock_response.status = 500
            mock_urlopen.return_value.__enter__ = Mock(return_value=mock_response)
            mock_urlopen.return_value.__exit__ = Mock(return_value=None)
            
            check = HTTPHealthCheck("http://example.com/health", expected_status=200)
            result = check.check()
            
            assert result.status == HealthStatus.UNHEALTHY

    def test_http_error(self):
        """Test error HTTP."""
        import urllib.error
        with patch('urllib.request.urlopen') as mock_urlopen:
            mock_urlopen.side_effect = urllib.error.HTTPError("url", 404, "Not Found", {}, None)
            
            check = HTTPHealthCheck("http://example.com/health")
            result = check.check()
            
            assert result.status == HealthStatus.UNHEALTHY


class TestRedisHealthCheck:
    """Tests para RedisHealthCheck."""

    @pytest.mark.skipif(True, reason="redis module not installed")
    def test_redis_ok(self):
        """Test Redis OK."""
        pass

    @pytest.mark.skipif(True, reason="redis module not installed")
    def test_redis_fail(self):
        """Test Redis fallando."""
        pass


class TestHealthAggregator:
    """Tests para HealthAggregator."""

    @pytest.fixture
    def aggregator(self):
        agg = HealthAggregator()
        yield agg
        # Cleanup

    def test_add_check(self, aggregator):
        """Test añadir check."""
        check = LivenessCheck()
        aggregator.add_check(check)
        
        assert "liveness" in aggregator.list_checks()

    def test_remove_check(self, aggregator):
        """Test remover check."""
        check = LivenessCheck()
        aggregator.add_check(check)
        
        result = aggregator.remove_check("liveness")
        assert result is True
        assert "liveness" not in aggregator.list_checks()

    def test_get_check(self, aggregator):
        """Test obtener check."""
        check = LivenessCheck()
        aggregator.add_check(check)
        
        retrieved = aggregator.get_check("liveness")
        assert retrieved is not None
        assert retrieved.name == "liveness"

    def test_run_all(self, aggregator):
        """Test ejecutar todos."""
        aggregator.add_check(LivenessCheck())
        aggregator.add_check(DiskSpaceHealthCheck(warning_threshold=0.9, critical_threshold=0.99))
        
        report = aggregator.run_all()
        
        assert isinstance(report, HealthReport)
        assert len(report.checks) >= 2

    def test_get_liveness(self, aggregator):
        """Test get_liveness."""
        aggregator.add_check(LivenessCheck())
        
        report = aggregator.get_liveness()
        
        assert report.overall_status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]
        assert len(report.checks) >= 1

    def test_get_readiness(self, aggregator):
        """Test get_readiness."""
        aggregator.add_check(LivenessCheck())
        aggregator.add_check(DiskSpaceHealthCheck())
        
        report = aggregator.get_readiness()
        
        assert report.overall_status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]

    def test_get_startup(self, aggregator):
        """Test get_startup."""
        aggregator.add_check(StartupCheck(init_checks=[lambda: True], max_wait=1))
        
        report = aggregator.get_startup()
        
        assert report.overall_status == HealthStatus.HEALTHY

    def test_run_check(self, aggregator):
        """Test run_check."""
        aggregator.add_check(LivenessCheck())
        
        result = aggregator.run_check("liveness")
        
        assert result is not None
        assert result.name == "liveness"
        assert result.status == HealthStatus.HEALTHY

    def test_run_nonexistent_check(self, aggregator):
        """Test run_check inexistente."""
        result = aggregator.run_check("nonexistent")
        assert result is None


class TestFactoryFunctions:
    """Tests para factory functions."""

    def test_create_standard_health_aggregator(self):
        """Test create_standard_health_aggregator."""
        agg = create_standard_health_aggregator()
        
        assert isinstance(agg, HealthAggregator)
        names = agg.list_checks()
        assert "liveness" in names
        assert "disk_space" in names
        assert "memory" in names
        assert "cpu" in names
        assert "process" in names
        assert "network" in names

    def test_create_readiness_aggregator(self):
        """Test create_readiness_aggregator."""
        agg = create_readiness_aggregator(
            db_paths=["/tmp/test.db"],
            external_services=[
                {"type": "http", "name": "api", "url": "http://localhost:8080/health"},
                {"type": "redis", "name": "cache", "host": "localhost", "port": 6379},
            ]
        )
        
        names = agg.list_checks()
        assert "liveness" in agg.list_checks()
        # Database check added
        assert any("database" in name for name in agg.list_checks())
        assert any("http" in name for name in agg.list_checks())
        assert any("redis" in name for name in agg.list_checks())


class TestIntegration:
    """Tests de integración."""

    def test_full_health_flow(self):
        """Test flujo completo de health checks."""
        aggregator = HealthAggregator()
        
        # Add various checks
        aggregator.add_check(LivenessCheck())
        aggregator.add_check(DiskSpaceHealthCheck(warning_threshold=0.9, critical_threshold=0.99))
        aggregator.add_check(MemoryHealthCheck(warning_threshold=0.8, critical_threshold=0.95))
        aggregator.add_check(CPUHealthCheck(warning_threshold=0.8, critical_threshold=0.95))
        aggregator.add_check(NetworkHealthCheck())
        
        # Run all
        report = aggregator.run_all()
        
        assert report.overall_status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]
        assert len(report.checks) >= 4
        assert report.uptime_seconds >= 0

    def test_probe_endpoints(self):
        """Test endpoints de probes."""
        aggregator = HealthAggregator()
        aggregator.add_check(LivenessCheck())
        aggregator.add_check(DiskSpaceHealthCheck())
        aggregator.add_check(MemoryHealthCheck())
        
        liveness = aggregator.get_liveness()
        readiness = aggregator.get_readiness()
        startup = aggregator.get_startup()
        
        # All should return valid reports
        assert liveness.overall_status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]
        assert readiness.overall_status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]
        assert startup.overall_status in [HealthStatus.HEALTHY, HealthStatus.DEGRADED, HealthStatus.UNHEALTHY]

    def test_aggregator_with_database(self):
        """Test aggregator con base de datos."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name
        
        try:
            # Create DB
            conn = sqlite3.connect(db_path)
            conn.execute("CREATE TABLE test (id INTEGER)")
            conn.commit()
            conn.close()
            
            aggregator = create_standard_health_aggregator(db_paths=[db_path])
            
            report = aggregator.run_all()
            
            db_checks = [c for c in report.checks if c.component == "database"]
            assert len(db_checks) >= 1
            assert db_checks[0].status == HealthStatus.HEALTHY
        finally:
            if os.path.exists(db_path):
                os.unlink(db_path)

    def test_custom_checks(self):
        """Test checks personalizados."""
        aggregator = HealthAggregator()
        
        # Custom check
        class CustomCheck(HealthCheck):
            def check(self):
                return self._create_result(
                    HealthStatus.HEALTHY,
                    "Custom check OK",
                    details={"custom": "data"},
                )
        
        custom = CustomCheck("custom_check")
        aggregator.add_check(custom)
        
        report = aggregator.run_all()
        
        custom_results = [c for c in aggregator.run_all().checks if c.name == "custom_check"]
        assert len(custom_results) == 1
        assert custom_results[0].status == HealthStatus.HEALTHY
        assert custom_results[0].details["custom"] == "data"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])