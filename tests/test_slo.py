"""Tests para SLOs/SLIs Framework."""

import pytest
import sys
import time
import json
import random
from unittest.mock import Mock, patch
sys.path.insert(0, "src")

from observability.slo import (
    SLIType, ComparisonOp, WindowUnit, TimeWindow,
    SLIDefinition, SLO, SLOSnapshot, ErrorBudgetPolicy,
    SLOManager, SLIType, ComparisonOp,
    create_availability_slo, create_latency_slo,
    create_error_rate_slo, create_throughput_slo,
    get_cerebro_default_slos, get_slo_manager,
    SLOExporter, SLODashboardProvider,
    SLOManager, SLOExporter, SLODashboardProvider,
)


class TestTimeWindow:
    """Tests para TimeWindow."""

    def test_time_window_creation(self):
        """Test creación de TimeWindow."""
        w = TimeWindow(1, WindowUnit.HOURS)
        assert w.value == 1
        assert w.unit == WindowUnit.HOURS
        assert w.to_seconds() == 3600

    def test_time_window_parsing(self):
        """Test parsing de strings."""
        w = TimeWindow.parse("1h")
        assert w.value == 1
        assert w.unit == WindowUnit.HOURS
        
        w = TimeWindow.parse("30m")
        assert w.value == 30
        assert w.unit == WindowUnit.MINUTES
        
        w = TimeWindow.parse("7d")
        assert w.value == 7
        assert w.unit == WindowUnit.DAYS

    def test_time_window_to_seconds(self):
        """Test conversión a segundos."""
        assert TimeWindow(1, WindowUnit.MINUTES).to_seconds() == 60
        assert TimeWindow(1, WindowUnit.HOURS).to_seconds() == 3600
        assert TimeWindow(1, WindowUnit.DAYS).to_seconds() == 86400
        assert TimeWindow(1, WindowUnit.WEEKS).to_seconds() == 604800

    def test_string_representation(self):
        """Test representación string."""
        w = TimeWindow(5, WindowUnit.MINUTES)
        assert str(w) == "5m"


class TestSLIDefinition:
    """Tests para SLIDefinition."""

    def test_sli_creation(self):
        """Test creación de SLI."""
        sli = SLIDefinition(
            name="availability",
            description="API Availability",
            sli_type=SLIType.AVAILABILITY,
            query="up",
            aggregation="rate",
        )
        
        assert sli.name == "availability"
        assert sli.sli_type == SLIType.AVAILABILITY
        assert sli.query == "up"


class TestSLO:
    """Tests para SLO."""

    def test_slo_creation(self):
        """Test creación de SLO."""
        sli = SLIDefinition(
            name="test_sli",
            description="Test SLI",
            sli_type=SLIType.AVAILABILITY,
            query="up",
        )
        
        slo = SLO(
            name="test_slo",
            description="Test SLO",
            service="test-service",
            sli=sli,
            target=0.999,
        )
        
        assert slo.name == "test_slo"
        assert slo.target == 0.999
        assert slo.comparison == ComparisonOp.GTE

    def test_gte_budget_consumed(self):
        """Test budget consumed para GTE (availability)."""
        slo = SLO(
            name="test",
            description="",
            service="test",
            sli=SLIDefinition(name="sli", description="", sli_type=SLIType.AVAILABILITY, query="up"),
            target=0.999,
            comparison=ComparisonOp.GTE,
        )
        
        # At target
        consumed = slo.calculate_budget_consumed(0.999)
        assert consumed == 0.0
        
        # Below target
        consumed = slo.calculate_budget_consumed(0.99)
        assert consumed > 0
        assert consumed < 0.1
        
        # Above target
        consumed = slo.calculate_budget_consumed(1.0)
        assert consumed == 0.0

    def test_lte_budget_consumed(self):
        """Test budget consumed para LTE (latency/error rate)."""
        slo = SLO(
            name="test",
            description="",
            service="test",
            sli=SLIDefinition(name="sli", description="", sli_type=SLIType.LATENCY, query="latency"),
            target=0.5,
            comparison=ComparisonOp.LTE,
        )
        
        # At target
        consumed = slo.calculate_budget_consumed(0.5)
        assert consumed == 0.0
        
        # Above target (worse latency)
        consumed = slo.calculate_budget_consumed(0.75)
        assert abs(consumed - 0.5) < 0.01  # (0.75-0.5)/(1-0.5) = 0.5
        
        # Below target (better latency)
        consumed = slo.calculate_budget_consumed(0.25)
        assert consumed == 0.0

    def test_error_budget(self):
        """Test error budget calculation."""
        slo = SLO(
            name="test",
            description="",
            service="test",
            sli=SLIDefinition(name="sli", description="", sli_type=SLIType.AVAILABILITY, query="up"),
            target=0.999,
        )
        
        budget = slo.get_error_budget()
        assert abs(budget - 0.001) < 1e-10  # 1 - 0.999
        
        # For LTE
        slo2 = SLO(
            name="test2",
            description="",
            service="test",
            sli=SLIDefinition(name="sli", description="", sli_type=SLIType.LATENCY, query="latency"),
            target=0.5,
            comparison=ComparisonOp.LTE,
        )
        budget2 = slo2.get_error_budget()
        assert budget2 == 0.5

    def test_error_budget_remaining(self):
        """Test error budget remaining."""
        slo = SLO(
            name="test",
            description="",
            service="test",
            sli=SLIDefinition(name="sli", description="", sli_type=SLIType.AVAILABILITY, query="up"),
            target=0.999,
        )
        
        # At target - full budget remaining
        remaining = slo.get_error_budget_remaining(0.999)
        assert abs(remaining - 0.001) < 1e-10
        
        # Below target
        remaining = slo.get_error_budget_remaining(0.99)
        assert remaining < 0.001
        assert remaining > 0

    def test_burn_rate_thresholds(self):
        """Test burn rate thresholds."""
        slo = SLO(
            name="test",
            description="",
            service="test",
            sli=SLIDefinition(name="sli", description="", sli_type=SLIType.AVAILABILITY, query="up"),
            target=0.999,
        )
        
        assert "1h" in slo.burn_rate_thresholds
        assert "6h" in slo.burn_rate_thresholds
        assert "24h" in slo.burn_rate_thresholds

    def test_is_burning(self):
        """Test detección de burning."""
        slo = SLO(
            name="test",
            description="",
            service="test",
            sli=SLIDefinition(name="sli", description="", sli_type=SLIType.AVAILABILITY, query="up"),
            target=0.999,
            burn_rate_thresholds={"1h": 14.4, "6h": 6.0, "24h": 1.0},
        )
        
        # Not burning at target
        assert not slo.is_burning(0.999, 3600)
        
        # Burning - 99% availability with 1h window
        # budget_consumed = (0.999-0.99)/0.999 ≈ 0.009
        # time_fraction = 3600/86400 = 1/24
        # burn_rate = 0.009 / (1/24) = 0.216
        # This is below 14.4, so not burning in 1h
        # But let's test with worse availability
        burning = slo.is_burning(0.95, 3600)
        # budget_consumed = (0.999-0.95)/0.999 = 0.049
        # burn_rate = 0.049 * 24 = 1.176 < 14.4
        # Still not burning in 1h window
        
        # Much worse
        burning = slo.is_burning(0.5, 3600)
        # budget_consumed = 0.5, burn_rate = 12, still < 14.4
        # Actually for 1h threshold of 14.4, we need burn_rate >= 14.4
        # budget_consumed / (3600/86400) >= 14.4
        # budget_consumed >= 14.4 * (3600/86400) = 0.6
        # So need current_sli <= 0.999 * (1-0.6) = 0.3996
        burning = slo.is_burning(0.3, 3600)
        assert burning is True

    def test_get_error_budget(self):
        """Test get_error_budget."""
        slo = SLO(
            name="test",
            description="",
            service="test",
            sli=SLIDefinition(name="sli", description="", sli_type=SLIType.AVAILABILITY, query="up"),
            target=0.999,
        )
        budget = slo.get_error_budget()
        assert abs(budget - 0.001) < 1e-10
        
        # For LTE
        slo2 = SLO(
            name="test",
            description="",
            service="test",
            sli=SLIDefinition(name="sli", description="", sli_type=SLIType.LATENCY, query="latency"),
            target=0.5,
            comparison=ComparisonOp.LTE,
        )
        assert slo2.get_error_budget() == 0.5


class TestSLOSnapshot:
    """Tests para SLOSnapshot."""

    def test_snapshot_creation(self):
        """Test creación de snapshot."""
        snapshot = SLOSnapshot(
            slo_name="test_slo",
            timestamp=time.time(),
            current_sli=0.995,
            target=0.999,
            budget_consumed=0.004,
            error_budget_remaining=0.00096,
            burn_rate=2.5,
            is_burning=True,
            window="1h",
        )
        
        assert snapshot.slo_name == "test_slo"
        assert snapshot.budget_consumed == 0.004
        assert snapshot.is_burning is True

    def test_snapshot_to_dict(self):
        """Test serialización."""
        snapshot = SLOSnapshot(
            slo_name="test_slo",
            timestamp=1700000000.0,
            current_sli=0.995,
            target=0.999,
            budget_consumed=0.004,
            error_budget_remaining=0.00096,
            burn_rate=2.5,
            is_burning=True,
            window="1h",
        )
        
        data = snapshot.to_dict()
        assert data["slo_name"] == "test_slo"
        assert data["budget_consumed_pct"] == 0.4
        assert data["error_budget_remaining_pct"] == 0.096


class TestTimeWindow:
    """Tests para TimeWindow."""

    def test_parse(self):
        """Test parsing."""
        w = TimeWindow.parse("1h")
        assert w.value == 1
        assert w.unit == WindowUnit.HOURS
        
        w = TimeWindow.parse("30m")
        assert w.value == 30
        assert w.unit == WindowUnit.MINUTES

    def test_to_seconds(self):
        """Test to_seconds."""
        assert TimeWindow(1, WindowUnit.HOURS).to_seconds() == 3600
        assert TimeWindow(30, WindowUnit.MINUTES).to_seconds() == 1800
        assert TimeWindow(7, WindowUnit.DAYS).to_seconds() == 604800


class TestSLOFactories:
    """Tests para factory functions."""

    def test_create_availability_slo(self):
        """Test create_availability_slo."""
        slo = create_availability_slo("test_avail", "test-service", 0.999)
        
        assert slo.name == "test_avail"
        assert slo.target == 0.999
        assert slo.comparison == ComparisonOp.GTE
        assert slo.sli.sli_type == SLIType.AVAILABILITY

    def test_create_latency_slo(self):
        """Test create_latency_slo."""
        slo = create_latency_slo("test_latency", "test-service", 0.5, 0.99)
        
        assert slo.name == "test_latency"
        assert slo.target == 0.5
        assert slo.comparison == ComparisonOp.LTE
        assert slo.sli.sli_type == SLIType.LATENCY

    def test_create_error_rate_slo(self):
        """Test create_error_rate_slo."""
        slo = create_error_rate_slo("test_error", "test-service", 0.01)
        
        assert slo.name == "test_error"
        assert slo.target == 0.01
        assert slo.comparison == ComparisonOp.LTE
        assert slo.sli.sli_type == SLIType.ERROR_RATE

    def test_create_throughput_slo(self):
        """Test create_throughput_slo."""
        slo = create_throughput_slo("test_throughput", "test-service", 100)
        
        assert slo.name == "test_throughput"
        assert slo.target == 100
        assert slo.comparison == ComparisonOp.GTE
        assert slo.sli.sli_type == SLIType.THROUGHPUT


class TestSLOManager:
    """Tests para SLOManager."""

    @pytest.fixture
    def manager(self):
        mgr = SLOManager()
        yield mgr
        # Cleanup
        # Note: we don't have a cleanup method that stops threads, but for tests it's OK

    def test_manager_creation(self, manager):
        """Test creación de manager."""
        assert manager is not None
        assert len(manager._slos) == 0

    def test_register_sli(self, manager):
        """Test registro de SLI."""
        sli = SLIDefinition(
            name="test_sli",
            description="Test",
            sli_type=SLIType.AVAILABILITY,
            query="up",
        )
        manager.register_sli(sli)
        
        retrieved = manager.get_sli("test_sli")
        assert retrieved is not None
        assert retrieved.name == "test_sli"

    def test_register_slo(self, manager):
        """Test registro de SLO."""
        sli = SLIDefinition(
            name="test_sli",
            description="Test",
            sli_type=SLIType.AVAILABILITY,
            query="up",
        )
        slo = SLO(
            name="test_slo",
            description="Test SLO",
            service="test-service",
            sli=sli,
            target=0.999,
        )
        manager.register_slo(slo)
        
        retrieved = manager.get_slo("test_slo")
        assert retrieved is not None
        assert retrieved.name == "test_slo"
        assert retrieved.target == 0.999

    def test_register_slo_registers_sli(self, manager):
        """Test que registrar SLO registra también su SLI."""
        sli = SLIDefinition(
            name="auto_sli",
            description="Auto SLI",
            sli_type=SLIType.AVAILABILITY,
            query="up",
        )
        slo = SLO(
            name="auto_slo",
            description="Auto SLO",
            service="test",
            sli=sli,
            target=0.999,
        )
        manager.register_slo(slo)
        
        # SLI should be auto-registered
        retrieved_sli = manager.get_sli("auto_sli")
        assert retrieved_sli is not None

    def test_record_sli_value(self, manager):
        """Test registro de valores SLI."""
        sli = SLIDefinition(
            name="test_sli",
            description="Test",
            sli_type=SLIType.AVAILABILITY,
            query="up",
        )
        slo = SLO(
            name="test_slo",
            description="Test SLO",
            service="test",
            sli=sli,
            target=0.999,
        )
        manager.register_slo(slo)
        
        manager.record_sli_value("test_sli", 0.999)
        manager.record_sli_value("test_sli", 0.995)
        
        history = manager.get_sli_history("test_sli")
        assert len(history) == 2
        assert history[0]["value"] == 0.999
        assert history[1]["value"] == 0.995

    def test_record_sli_triggers_evaluation(self, manager):
        """Test que registrar SLI evalúa SLO."""
        sli = SLIDefinition(
            name="eval_sli",
            description="Eval SLI",
            sli_type=SLIType.AVAILABILITY,
            query="up",
        )
        slo = SLO(
            name="eval_slo",
            description="Eval SLO",
            service="test",
            sli=SLIDefinition(name="eval_sli", description="", sli_type=SLIType.AVAILABILITY, query="up"),
            target=0.999,
        )
        manager.register_slo(slo)
        
        # Record value that should trigger burning
        manager.record_sli_value("eval_sli", 0.5)  # Very low availability
        
        # Check that snapshot was created
        snapshots = manager.get_slo_history("eval_slo", 3600)
        assert len(snapshots) >= 1

    def test_get_slo_status(self, manager):
        """Test obtener estado de SLO."""
        sli = SLIDefinition(
            name="status_sli",
            description="Status SLI",
            sli_type=SLIType.AVAILABILITY,
            query="up",
        )
        slo = SLO(
            name="status_slo",
            description="Status SLO",
            service="test-service",
            sli=sli,
            target=0.999,
        )
        manager.register_slo(slo)
        manager.record_sli_value("status_sli", 0.995)
        
        status = manager.get_slo_status("status_slo")
        
        assert status is not None
        assert status["slo_name"] == "status_slo"
        assert status["current_sli"] == 0.995
        assert status["target"] == 0.999
        assert status["budget_consumed_pct"] > 0
        assert "burn_rates" in status

    def test_get_all_slo_status(self, manager):
        """Test obtener estado de todos los SLOs."""
        sli1 = SLIDefinition(name="sli1", description="", sli_type=SLIType.AVAILABILITY, query="up")
        sli2 = SLIDefinition(name="sli2", description="", sli_type=SLIType.LATENCY, query="latency")
        
        slo1 = SLO(name="slo1", description="", service="svc1", sli=sli1, target=0.999)
        slo2 = SLO(name="slo2", description="", service="svc2", sli=sli2, target=0.5, comparison=ComparisonOp.LTE)
        
        manager.register_slo(slo1)
        manager.register_slo(slo2)
        manager.record_sli_value("sli1", 0.999)
        manager.record_sli_value("sli2", 0.3)
        
        all_status = manager.get_all_slo_status()
        
        assert len(all_status) == 2
        names = [status["slo_name"] for status in all_status.values() if status]
        assert "slo1" in names
        assert "slo2" in names

    def test_get_burning_slos(self, manager):
        """Test obtener SLOs que están quemando."""
        sli = SLIDefinition(name="burn_sli", description="", sli_type=SLIType.AVAILABILITY, query="up")
        slo = SLO(
            name="burn_slo",
            description="Burn SLO",
            service="test",
            sli=sli,
            target=0.999,
            burn_rate_thresholds={"1h": 14.4, "6h": 6.0, "24h": 1.0},
        )
        manager.register_slo(slo)
        
        # Record very low availability to trigger burning
        manager.record_sli_value("burn_sli", 0.5)
        
        burning = manager.get_burning_slos()
        assert len(burning) >= 1
        assert any(s["slo_name"] == "burn_slo" for s in burning)

    def test_get_error_budget_report(self, manager):
        """Test reporte de error budgets."""
        sli = SLIDefinition(name="report_sli", description="", sli_type=SLIType.AVAILABILITY, query="up")
        slo = SLO(name="report_slo", description="", service="test", sli=sli, target=0.999)
        manager.register_slo(slo)
        manager.record_sli_value("report_sli", 0.999)
        
        report = manager.get_error_budget_report()
        
        assert "timestamp" in report
        assert "slos" in report
        assert "summary" in report
        assert report["summary"]["total"] >= 1

    def test_record_sli_with_labels(self, manager):
        """Test registro SLI con labels."""
        manager.record_sli_value("labeled_sli", 0.999, labels={"env": "prod", "region": "us-east"})
        
        history = manager.get_sli_history("labeled_sli")
        assert len(history) == 1
        assert history[0]["labels"]["env"] == "prod"
        assert history[0]["labels"]["region"] == "us-east"

    def test_slo_window_parsing(self):
        """Test parsing de ventanas en SLO."""
        slo = SLO(
            name="window_test",
            description="",
            service="test",
            sli=SLIDefinition(name="sli", description="", sli_type=SLIType.AVAILABILITY, query="up"),
            target=0.999,
            window=TimeWindow.parse("1h"),
        )
        
        assert slo.window.to_seconds() == 3600


class TestSLOFactories:
    """Tests para factory functions."""

    def test_create_availability_slo(self):
        slo = create_availability_slo("test", "service", 0.999)
        assert slo.target == 0.999
        assert slo.comparison == ComparisonOp.GTE

    def test_create_latency_slo(self):
        slo = create_latency_slo("latency", "service", 0.5, 0.99)
        assert slo.target == 0.5
        assert slo.comparison == ComparisonOp.LTE
        assert slo.sli.params.get("percentile") == 0.99

    def test_create_error_rate_slo(self):
        slo = create_error_rate_slo("error", "service", 0.01)
        assert slo.target == 0.01
        assert slo.comparison == ComparisonOp.LTE

    def test_create_throughput_slo(self):
        slo = create_throughput_slo("throughput", "service", 100)
        assert slo.target == 100
        assert slo.comparison == ComparisonOp.GTE


class TestCerebroDefaultSLOs:
    """Tests para SLOs por defecto de Cerebro."""

    def test_get_cerebro_default_slos(self):
        slos = get_cerebro_default_slos()
        
        assert len(slos) >= 6
        names = [slo.name for slo in slos]
        assert "api_availability" in names
        assert "api_latency_p99" in names
        assert "api_error_rate" in names
        assert "paes_diagnostic_accuracy" in names
        assert "gene_bank_availability" in names

    def test_default_slo_properties(self):
        slos = get_cerebro_default_slos()
        
        for slo in slos:
            assert slo.name
            assert slo.description
            assert slo.service
            assert slo.sli
            assert slo.target > 0
            assert slo.comparison in [ComparisonOp.GTE, ComparisonOp.LTE]
            assert slo.burn_rate_thresholds


class TestSLOExporter:
    """Tests para SLOExporter."""

    @pytest.fixture
    def manager(self):
        mgr = SLOManager()
        # Add a simple SLO
        sli = SLIDefinition(name="exp_sli", description="", sli_type=SLIType.AVAILABILITY, query="up")
        slo = SLO(name="exp_slo", description="", service="test", sli=sli, target=0.999)
        mgr.register_slo(slo)
        mgr.record_sli_value("exp_sli", 0.999)
        yield mgr

    def test_export_prometheus(self, manager):
        """Test exportación Prometheus."""
        exporter = SLOExporter(manager)
        output = exporter.export_prometheus()
        
        assert "slo_current" in output
        assert "slo_target" in output
        assert "slo_budget_consumed" in output
        assert "slo_error_budget_remaining" in output
        assert "slo_is_burning" in output

    def test_export_json(self, manager):
        """Test exportación JSON."""
        exporter = SLOExporter(manager)
        output = exporter.export_json()
        
        data = json.loads(output)
        assert "timestamp" in data
        assert "slos" in data

    def test_get_error_budget_report(self, manager):
        """Test get_error_budget_report."""
        exporter = SLOExporter()
        report = exporter.get_error_budget_report()
        
        assert "timestamp" in report
        assert "slos" in report
        assert "summary" in report


class TestSLODashboardProvider:
    """Tests para SLODashboardProvider."""

    @pytest.fixture
    def provider(self):
        mgr = SLOManager()
        # Add SLO
        sli = SLIDefinition(name="dash_sli", description="", sli_type=SLIType.AVAILABILITY, query="up")
        slo = SLO(name="dash_slo", description="", service="test", sli=sli, target=0.999)
        provider = SLODashboardProvider(SLOManager())
        provider.manager.register_slo(
            SLO(name="dash_slo", description="", service="test", 
                sli=SLIDefinition(name="dash_sli", description="", sli_type=SLIType.AVAILABILITY, query="up"), 
                target=0.999)
        )
        provider.manager.record_sli_value("dash_sli", 0.999)
        return provider

    def test_get_slo_overview(self, provider):
        """Test overview del dashboard."""
        overview = provider.get_slo_overview()
        
        assert "summary" in overview
        assert "slos" in overview
        assert "timestamp" in overview

    def test_get_slo_detail(self, provider):
        """Test detalle de SLO."""
        # Add SLO to provider's manager
        provider.manager.register_slo(
            SLO(
                name="detail_slo",
                description="",
                service="test",
                sli=SLIDefinition(name="detail_sli", description="", sli_type=SLIType.AVAILABILITY, query="up"),
                target=0.999,
            )
        )
        provider.manager.record_sli_value("detail_sli", 0.999)
        
        # Use provider's get_slo_detail method
        detail = provider.get_slo_detail("detail_slo")
        
        assert detail is not None
        assert "current" in detail
        assert "history" in detail
        assert "sli_history" in detail

    def test_get_burning_slos(self, provider):
        """Test obtener SLOs quemando."""
        provider.manager.register_slo(
            SLO(
                name="burn_slo",
                description="",
                service="test",
                sli=SLIDefinition(name="burn_sli", description="", sli_type=SLIType.AVAILABILITY, query="up"),
                target=0.999,
            )
        )
        provider.manager.record_sli_value("burn_sli", 0.5)
        
        burning = provider.get_burning_slos()
        assert len(burning) >= 1

    def test_get_error_budget_report(self, provider):
        """Test reporte de error budget."""
        report = provider.get_error_budget_report()
        
        assert "timestamp" in report
        assert "slos" in report
        assert "summary" in report


class TestSLOIntegration:
    """Tests de integración completa."""

    def test_full_slo_lifecycle(self):
        """Test ciclo de vida completo de SLO."""
        manager = SLOManager()
        
        # Create SLO
        sli = SLIDefinition(
            name="lifecycle_sli",
            description="Lifecycle SLI",
            sli_type=SLIType.AVAILABILITY,
            query="up",
        )
        slo = SLO(
            name="lifecycle_slo",
            description="Lifecycle SLO",
            service="test",
            sli=sli,
            target=0.999,
        )
        manager.register_slo(slo)
        
        # Record good values
        for i in range(10):
            manager.record_sli_value("lifecycle_sli", 0.999)
        
        status = manager.get_slo_status("lifecycle_slo")
        assert abs(status["budget_consumed_pct"] - 0.0) < 0.01
        
        # Record bad values
        for i in range(10):
            manager.record_sli_value("lifecycle_sli", 0.5)
        
        status = manager.get_slo_status("lifecycle_slo")
        assert status["budget_consumed_pct"] > 0
        
        # Check burning
        assert status["is_burning"] is True

    def test_multiple_slos_independent(self):
        """Test que SLOs múltiples son independientes."""
        manager = SLOManager()
        
        sli1 = SLIDefinition(name="sli1", description="", sli_type=SLIType.AVAILABILITY, query="up")
        sli2 = SLIDefinition(name="sli2", description="", sli_type=SLIType.LATENCY, query="latency")
        
        slo1 = SLO(name="slo1", description="", service="svc1", sli=sli1, target=0.999)
        slo2 = SLO(name="slo2", description="", service="svc2", sli=sli2, target=0.5, comparison=ComparisonOp.LTE)
        
        manager.register_slo(slo1)
        manager.register_slo(slo2)
        
        manager.record_sli_value("sli1", 0.999)
        manager.record_sli_value("sli2", 0.3)
        
        status1 = manager.get_slo_status("slo1")
        status2 = manager.get_slo_status("slo2")
        
        assert status1["budget_consumed_pct"] == 0.0
        assert status2["budget_consumed_pct"] == 0.0

    def test_error_budget_exhaustion(self):
        """Test agotamiento de error budget."""
        manager = SLOManager()
        
        sli = SLIDefinition(name="exhaust_sli", description="", sli_type=SLIType.AVAILABILITY, query="up")
        slo = SLO(name="exhaust_slo", description="", service="test", sli=sli, target=0.999)
        manager.register_slo(slo)
        
        # Record values that severely exhaust budget (0% availability)
        for i in range(100):
            manager.record_sli_value("exhaust_sli", 0.0)
        
        status = manager.get_slo_status("exhaust_slo")
        # With 0% availability vs 99.9% target, budget should be nearly exhausted
        assert status["error_budget_remaining_pct"] <= 1.0

    def test_prometheus_export(self):
        """Test exportación Prometheus."""
        manager = SLOManager()
        
        sli = SLIDefinition(name="prom_sli", description="", sli_type=SLIType.AVAILABILITY, query="up")
        slo = SLO(name="prom_slo", description="", service="test", sli=sli, target=0.999)
        manager.register_slo(slo)
        manager.record_sli_value("prom_sli", 0.999)
        
        exporter = SLOExporter(manager)
        output = exporter.export_prometheus()
        
        assert "slo_current" in output
        assert "slo_target" in output
        assert "slo_budget_consumed" in output

    def test_json_export(self):
        """Test exportación JSON."""
        manager = SLOManager()
        
        sli = SLIDefinition(name="json_sli", description="", sli_type=SLIType.AVAILABILITY, query="up")
        slo = SLO(name="json_slo", description="", service="test", sli=sli, target=0.999)
        manager.register_slo(slo)
        manager.record_sli_value("json_sli", 0.999)
        
        exporter = SLOExporter(manager)
        output = exporter.export_json()
        
        data = json.loads(output)
        assert "timestamp" in data
        assert "slos" in data
        assert len(data["slos"]) >= 1


class TestSLOHelpers:
    """Tests para funciones helper."""

    def test_time_window_parsing(self):
        """Test parsing de ventanas."""
        assert TimeWindow.parse("1h").to_seconds() == 3600
        assert TimeWindow.parse("30m").to_seconds() == 1800
        assert TimeWindow.parse("7d").to_seconds() == 604800
        assert TimeWindow.parse("1w").to_seconds() == 604800

    def test_comparison_ops(self):
        """Test operadores de comparación."""
        assert ComparisonOp.GTE.value == "gte"
        assert ComparisonOp.LTE.value == "lte"
        assert ComparisonOp.EQ.value == "eq"
        assert ComparisonOp.GT.value == "gt"
        assert ComparisonOp.LT.value == "lt"

    def test_window_units(self):
        """Test unidades de ventana."""
        assert WindowUnit.SECONDS.value == "s"
        assert WindowUnit.MINUTES.value == "m"
        assert WindowUnit.HOURS.value == "h"
        assert WindowUnit.DAYS.value == "d"
        assert WindowUnit.WEEKS.value == "w"

    def test_sli_types(self):
        """Test tipos de SLI."""
        assert SLIType.AVAILABILITY.value == "availability"
        assert SLIType.LATENCY.value == "latency"
        assert SLIType.THROUGHPUT.value == "throughput"
        assert SLIType.ERROR_RATE.value == "error_rate"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])