"""Tests para Preflight Checks."""

import pytest
import sys
import tempfile
import os
sys.path.insert(0, "src")

from installation.preflight import (
    PreflightChecker, PreflightResult, CheckStatus,
    run_preflight
)


class TestPreflightChecks:
    def test_preflight_runner_creation(self):
        """Test creación del checker."""
        checker = PreflightChecker()
        assert checker is not None
        assert len(checker.checks) > 0

    def test_run_all_checks(self):
        """Test ejecución de todos los checks."""
        checker = PreflightChecker()
        result = checker.run_all()

        assert isinstance(result, PreflightResult)
        assert result.overall_status in [CheckStatus.PASS, CheckStatus.WARN, CheckStatus.FAIL]
        assert len(result.checks) > 0
        assert result.duration_ms > 0

    def test_os_check(self):
        """Test check de OS."""
        checker = PreflightChecker()
        check = checker.checks[0]  # os_check
        result = checker.run_check(check)

        assert result.status in [CheckStatus.PASS, CheckStatus.FAIL]
        assert "system" in result.details

    def test_arch_check(self):
        """Test check de arquitectura."""
        checker = PreflightChecker()
        check = checker.checks[1]  # arch_check
        result = checker.run_check(check)

        assert result.status in [CheckStatus.PASS, CheckStatus.FAIL]
        assert "architecture" in result.details

    def test_cpu_check(self):
        """Test check de CPU."""
        checker = PreflightChecker()
        check = next(c for c in checker.checks if c.check_id == "cpu_check")
        result = checker.run_check(check)

        assert result.status in [CheckStatus.PASS, CheckStatus.WARN]
        assert "logical_cores" in result.details

    def test_memory_check(self):
        """Test check de memoria."""
        checker = PreflightChecker()
        check = next(c for c in checker.checks if c.check_id == "memory_check")
        result = checker.run_check(check)

        assert result.status in [CheckStatus.PASS, CheckStatus.WARN, CheckStatus.FAIL]
        assert "total_gb" in result.details

    def test_disk_check(self):
        """Test check de disco."""
        checker = PreflightChecker()
        check = next(c for c in checker.checks if c.check_id == "disk_check")
        result = checker.run_check(check)

        assert result.status in [CheckStatus.PASS, CheckStatus.WARN, CheckStatus.FAIL]
        assert "free_gb" in result.details

    def test_docker_check(self):
        """Test check de Docker."""
        checker = PreflightChecker()
        check = next(c for c in checker.checks if c.check_id == "docker_check")
        result = checker.run_check(check)

        # Docker puede no estar instalado en entorno de test
        assert result.status in [CheckStatus.PASS, CheckStatus.FAIL, CheckStatus.WARN]

    def test_port_checks(self):
        """Test checks de puertos."""
        checker = PreflightChecker()

        # Puerto 80
        check = next(c for c in checker.checks if c.check_id == "port_80")
        result = checker.run_check(check)
        assert result.status in [CheckStatus.PASS, CheckStatus.WARN]

        # Puerto 443
        check = next(c for c in checker.checks if c.check_id == "port_443")
        result = checker.run_check(check)
        assert result.status in [CheckStatus.PASS, CheckStatus.WARN]

    def test_internet_check(self):
        """Test check de conectividad."""
        checker = PreflightChecker()
        check = next(c for c in checker.checks if c.check_id == "internet_check")
        result = checker.run_check(check)

        # En entorno de test debería tener internet
        assert result.status in [CheckStatus.PASS, CheckStatus.FAIL]

    def test_root_check(self):
        """Test check de permisos root."""
        checker = PreflightChecker()
        check = next(c for c in checker.checks if c.check_id == "root_check")
        result = checker.run_check(check)

        assert result.status in [CheckStatus.PASS, CheckStatus.WARN]

    def test_run_preflight_function(self):
        """Test función de conveniencia run_preflight."""
        result = run_preflight()
        assert isinstance(result, PreflightResult)
        assert len(result.checks) > 0

    def test_preflight_result_summary(self):
        """Test resumen de resultados."""
        checker = PreflightChecker()
        result = checker.run_all()

        assert "pass" in result.summary
        assert "warn" in result.summary
        assert "fail" in result.summary
        assert "total" in result.summary
        assert result.summary["total"] == len(result.checks)

    def test_preflight_result_to_dict(self):
        """Test serialización a dict."""
        checker = PreflightChecker()
        result = checker.run_all()

        d = result.to_dict()
        assert "overall_status" in d
        assert "duration_ms" in d
        assert "summary" in d
        assert "checks" in d
        assert isinstance(d["checks"], list)


class TestPreflightCLI:
    """Tests para CLI de preflight (ejecutable)."""

    def test_preflight_cli_executable(self):
        """Test que el módulo se puede ejecutar como script."""
        import subprocess
        import sys

        result = subprocess.run(
            [sys.executable, "-m", "installation.preflight"],
            capture_output=True,
            text=True,
            timeout=30
        )

        # Debe ejecutar sin error (exit code 0 o 1)
        assert result.returncode in [0, 1]

        # Debe producir JSON válido
        import json
        try:
            data = json.loads(result.stdout)
            assert "overall_status" in data
            assert "checks" in data
        except json.JSONDecodeError:
            pytest.fail("Output no es JSON válido")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])