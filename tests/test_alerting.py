"""Tests para Alerting SLO-based."""

import pytest
import sys
import time
import json
import hashlib
from unittest.mock import Mock, patch, MagicMock
sys.path.insert(0, "src")

from observability.alerting import (
    AlertSeverity, AlertState, BurnRateWindow,
    SLO, BurnRateAlert, Alert,
    NotificationChannel, SlackNotifier, EmailNotifier, PagerDutyNotifier, WebhookNotifier,
    SilenceManager, AlertGrouping, AlertManager,
    get_default_slos, create_alert_manager_with_defaults,
)


class TestAlertSeverity:
    """Tests para AlertSeverity."""

    def test_severity_values(self):
        assert AlertSeverity.P1_CRITICAL.value == "p1_critical"
        assert AlertSeverity.P2_HIGH.value == "p2_high"
        assert AlertSeverity.P3_MEDIUM.value == "p3_medium"
        assert AlertSeverity.P4_LOW.value == "p4_low"


class TestAlertState:
    """Tests para AlertState."""

    def test_state_values(self):
        assert AlertState.FIRING.value == "firing"
        assert AlertState.RESOLVED.value == "resolved"
        assert AlertState.ACKNOWLEDGED.value == "acknowledged"
        assert AlertState.SILENCED.value == "silenced"


class TestSLO:
    """Tests para SLO."""

    def test_slo_creation(self):
        """Test creación de SLO."""
        slo = SLO(
            name="test-slo",
            description="Test SLO",
            service="test-service",
            sli_query="up",
            target=0.999,
            comparison="gte",
        )
        
        assert slo.name == "test-slo"
        assert slo.target == 0.999
        assert slo.comparison == "gte"

    def test_slo_gte_calculation(self):
        """Test cálculo budget consumed para gte (availability)."""
        slo = SLO(
            name="availability",
            description="Availability SLO",
            service="test",
            sli_query="up",
            target=0.999,  # 99.9%
            comparison="gte",
        )
        
        # Current SLI = 99.5% (below target)
        consumed = slo.calculate_budget_consumed(0.995, 86400)
        # (0.999 - 0.995) / 0.999 = 0.004 / 0.999 ≈ 0.004
        assert consumed > 0
        assert consumed < 0.01
        
        # Current SLI = 99.9% (at target)
        consumed = slo.calculate_budget_consumed(0.999, 86400)
        assert consumed == 0.0
        
        # Current SLI = 100% (above target)
        consumed = slo.calculate_budget_consumed(1.0, 86400)
        assert consumed == 0.0

    def test_slo_lte_calculation(self):
        """Test cálculo budget consumed para lte (latency/error rate)."""
        slo = SLO(
            name="latency_p99",
            description="Latency P99 SLO",
            service="test",
            sli_query="histogram_quantile(0.99, ...)",
            target=0.5,  # 500ms
            comparison="lte",
        )
        
        # Current SLI = 0.6 (above target)
        consumed = slo.calculate_budget_consumed(0.6, 86400)
        # (0.6 - 0.5) / (1 - 0.5) = 0.1 / 0.5 = 0.2
        assert abs(consumed - 0.2) < 0.01
        
        # Current SLI = 0.5 (at target)
        consumed = slo.calculate_budget_consumed(0.5, 86400)
        assert consumed == 0.0
        
        # Current SLI = 0.4 (below target)
        consumed = slo.calculate_budget_consumed(0.4, 86400)
        assert consumed == 0.0

    def test_slo_default_burn_rates(self):
        """Test burn rate thresholds por defecto."""
        slo = SLO(
            name="test",
            description="Test",
            service="test",
            sli_query="up",
            target=0.999,
        )
        
        assert "1h" in slo.burn_rate_thresholds
        assert "6h" in slo.burn_rate_thresholds
        assert "24h" in slo.burn_rate_thresholds


class TestAlert:
    """Tests para Alert."""

    def test_alert_creation(self):
        """Test creación de alerta."""
        alert = Alert(
            name="TestAlert",
            severity=AlertSeverity.P2_HIGH,
            message="Test message",
            source="test-source",
        )
        
        assert alert.name == "TestAlert"
        assert alert.severity == AlertSeverity.P2_HIGH
        assert alert.state == AlertState.FIRING
        assert alert.alert_id != ""

    def test_alert_to_dict(self):
        """Test serialización a dict."""
        alert = Alert(
            name="TestAlert",
            severity=AlertSeverity.P1_CRITICAL,
            message="Critical error",
            source="test",
            slo_name="api_availability",
            labels={"env": "prod"},
            annotations={"runbook": "https://runbook"},
        )
        
        data = alert.to_dict()
        
        assert data["name"] == "TestAlert"
        assert data["severity"] == "p1_critical"
        assert data["state"] == "firing"
        assert data["slo_name"] == "api_availability"
        assert data["labels"]["env"] == "prod"
        assert data["annotations"]["runbook"] == "https://runbook"

    def test_alert_fingerprint_generation(self):
        """Test generación de fingerprint."""
        alert1 = Alert(name="Test", source="src", slo_name="slo1", labels={"env": "prod"})
        alert2 = Alert(name="Test", source="src", slo_name="slo1", labels={"env": "prod"})
        alert3 = Alert(name="Test", source="src", slo_name="slo1", labels={"env": "staging"})
        
        # Mismos campos = mismo fingerprint
        assert alert1.fingerprint == alert2.fingerprint
        # Diferente label = diferente fingerprint
        assert alert1.fingerprint != alert3.fingerprint


class TestSLOBurnRate:
    """Tests para cálculo de burn rate."""

    def test_budget_consumed_zero_at_target(self):
        """Test budget consumed = 0 cuando SLI = target."""
        slo = SLO(name="test", description="", service="test", sli_query="up", target=0.999, comparison="gte")
        consumed = slo.calculate_budget_consumed(0.999, 86400)
        assert consumed == 0.0

    def test_budget_consumed_positive_below_target(self):
        """Test budget consumed > 0 cuando SLI < target (gte)."""
        slo = SLO(name="test", description="", service="test", sli_query="up", target=0.999, comparison="gte")
        consumed = slo.calculate_budget_consumed(0.99, 86400)  # 99% vs 99.9%
        assert consumed > 0
        assert consumed < 0.1

    def test_budget_consumed_lte(self):
        """Test budget consumed para lte (latency/error rate)."""
        slo = SLO(name="test", description="", service="test", sli_query="latency", target=0.5, comparison="lte")
        consumed = slo.calculate_budget_consumed(0.75, 86400)  # 750ms vs 500ms target
        # (0.75 - 0.5) / (1 - 0.5) = 0.25 / 0.5 = 0.5
        assert abs(consumed - 0.5) < 0.01


class TestNotificationChannels:
    """Tests para canales de notificación."""

    def test_slack_notifier_creation(self):
        """Test creación SlackNotifier."""
        notifier = SlackNotifier("https://hooks.slack.com/test", "#alerts", "TestBot")
        
        assert notifier.webhook_url == "https://hooks.slack.com/test"
        assert notifier.channel == "#alerts"
        assert notifier.username == "TestBot"
        assert notifier.get_name() == "slack"

    def test_email_notifier_creation(self):
        """Test creación EmailNotifier."""
        notifier = EmailNotifier(
            smtp_host="smtp.gmail.com",
            smtp_port=587,
            username="test@gmail.com",
            password="password",
            from_addr="alerts@test.com",
            to_addrs=["oncall@test.com"],
        )
        
        assert notifier.smtp_host == "smtp.gmail.com"
        assert notifier.to_addrs == ["oncall@test.com"]
        assert notifier.get_name() == "email"

    def test_pagerduty_notifier_creation(self):
        """Test creación PagerDutyNotifier."""
        notifier = PagerDutyNotifier("integration-key-123", "routing-key-456")
        
        assert notifier.integration_key == "integration-key-123"
        assert notifier.routing_key == "routing-key-456"
        assert notifier.get_name() == "pagerduty"

    def test_webhook_notifier_creation(self):
        """Test creación WebhookNotifier."""
        notifier = WebhookNotifier("https://webhook.test/alert", {"Authorization": "Bearer token"})
        
        assert notifier.url == "https://webhook.test/alert"
        assert notifier.headers["Authorization"] == "Bearer token"
        assert notifier.get_name() == "webhook"


class TestSilenceManager:
    """Tests para SilenceManager."""

    def setup_method(self):
        self.manager = SilenceManager()

    def test_add_silence(self):
        """Test añadir silencio."""
        silence_id = self.manager.add_silence(
            matcher={"alertname": "HighErrorRate"},
            duration_seconds=3600,
            created_by="admin",
            comment="Maintenance window"
        )
        
        assert silence_id is not None
        assert len(silence_id) == 12

    def test_remove_silence(self):
        """Test remover silencio."""
        silence_id = self.manager.add_silence(
            matcher={"alertname": "Test"},
            duration_seconds=3600,
        )
        
        result = self.manager.remove_silence(silence_id)
        assert result is True
        
        # Segundo remove debe fallar
        result = self.manager.remove_silence(silence_id)
        assert result is False

    def test_is_silenced_match(self):
        """Test is_silenced con match."""
        self.manager.add_silence(
            matcher={"alertname": "HighErrorRate"},
            duration_seconds=3600,
        )
        
        alert = Alert(name="HighErrorRate", severity=AlertSeverity.P2_HIGH)
        
        assert self.manager.is_silenced(alert) is True

    def test_is_silenced_no_match(self):
        """Test is_silenced sin match."""
        self.manager.add_silence(
            matcher={"alertname": "HighErrorRate"},
            duration_seconds=3600,
        )
        
        alert = Alert(name="LowDiskSpace", severity=AlertSeverity.P3_MEDIUM)
        
        assert self.manager.is_silenced(alert) is False

    def test_is_silenced_expired(self):
        """Test is_silenced expirado."""
        self.manager.add_silence(
            matcher={"alertname": "Test"},
            duration_seconds=0.001,  # Expira casi inmediatamente
        )
        
        time.sleep(0.01)
        
        alert = Alert(name="Test", severity=AlertSeverity.P2_HIGH)
        
        assert self.manager.is_silenced(alert) is False

    def test_get_active_silences(self):
        """Test obtener silencios activos."""
        self.manager.add_silence(
            matcher={"alertname": "Test1"},
            duration_seconds=3600,
            created_by="admin1",
        )
        self.manager.add_silence(
            matcher={"alertname": "Test2"},
            duration_seconds=0.001,  # Expirado
            created_by="admin2",
        )
        
        # Wait for second silence to expire
        time.sleep(0.01)
        
        active = self.manager.get_active_silences()
        
        assert len(active) == 1
        assert active[0]["matcher"]["alertname"] == "Test1"


class TestAlertGrouping:
    """Tests para AlertGrouping."""

    def test_group_key_generation(self):
        """Test generación de clave de grupo."""
        grouping = AlertGrouping(group_by=["alertname", "slo_name"])
        
        alert = Alert(
            name="HighErrorRate",
            severity=AlertSeverity.P2_HIGH,
            slo_name="api_availability",
            labels={"env": "prod"},
        )
        
        key = grouping._get_group_key(alert)
        assert "HighErrorRate" in key
        assert "api_availability" in key

    def test_grouping_wait(self):
        """Test espera de agrupación."""
        grouping = AlertGrouping(group_wait=0.1, group_interval=300)
        
        alert1 = Alert(name="TestAlert", severity=AlertSeverity.P2_HIGH, labels={"env": "prod"})
        alert2 = Alert(name="TestAlert", severity=AlertSeverity.P2_HIGH, labels={"env": "prod"})
        
        # Primera alerta no debe retornar agrupada (esperando group_wait)
        result1 = grouping.add(alert1)
        assert result1 is None
        
        time.sleep(0.15)  # Esperar group_wait
        
        # Segunda alerta debe disparar agrupación
        result2 = grouping.add(alert2)
        assert result2 is not None
        assert "grouped" in result2.name
        assert "2 alerts" in result2.message

    def test_grouping_flush(self):
        """Test flush forzado."""
        grouping = AlertGrouping(group_wait=10.0, group_by=["severity"])  # Group by severity
    
        alert1 = Alert(name="Alert1", severity=AlertSeverity.P2_HIGH)
        alert2 = Alert(name="Alert2", severity=AlertSeverity.P2_HIGH)
    
        grouping.add(alert1)
        grouping.add(alert2)
    
        flushed = grouping.flush()
    
        assert len(flushed) == 1
        assert "2 alerts" in flushed[0].message
        assert "2 alerts" in flushed[0].message


class TestAlertManager:
    """Tests para AlertManager."""

    @pytest.fixture
    def manager(self):
        mgr = AlertManager()
        yield mgr
        mgr.stop_evaluation()

    def test_manager_creation(self, manager):
        """Test creación de manager."""
        assert manager is not None
        assert manager._grouping is not None
        assert manager._silences is not None

    def test_fire_alert(self, manager):
        """Test disparar alerta."""
        alert = Alert(
            name="TestAlert",
            severity=AlertSeverity.P2_HIGH,
            message="Test message",
            source="test",
        )
        
        fired = manager.fire_alert(alert)
        
        assert fired.alert_id is not None
        assert fired.fingerprint is not None
        assert fired.state == AlertState.FIRING

    def test_fire_duplicate_alert(self, manager):
        """Test disparar alerta duplicada actualiza existente."""
        alert1 = Alert(name="TestAlert", severity=AlertSeverity.P2_HIGH, message="First", source="test")
        alert2 = Alert(name="TestAlert", severity=AlertSeverity.P2_HIGH, message="Second", source="test")
        
        f1 = manager.fire_alert(alert1)
        f2 = manager.fire_alert(alert2)
        
        # Debe ser la misma alerta (mismo fingerprint)
        assert f1.fingerprint == f2.fingerprint
        assert f2.message == "Second"  # Actualizado

    def test_resolve_alert(self, manager):
        """Test resolver alerta."""
        alert = Alert(name="TestAlert", severity=AlertSeverity.P2_HIGH, message="Test", source="test")
        fired = manager.fire_alert(alert)
        
        result = manager.resolve_alert(fired.fingerprint, "test-user")
        
        assert result is True
        resolved = manager.get_alert(fired.fingerprint)
        assert resolved.state == AlertState.RESOLVED
        assert resolved.ends_at is not None
        assert resolved.acknowledged_by == "test-user"

    def test_resolve_nonexistent_alert(self, manager):
        """Test resolver alerta inexistente."""
        result = manager.resolve_alert("nonexistent", "test")
        assert result is False

    def test_acknowledge_alert(self, manager):
        """Test acknowledge alerta."""
        alert = Alert(name="TestAlert", severity=AlertSeverity.P2_HIGH, message="Test", source="test")
        fired = manager.fire_alert(alert)
        
        result = manager.acknowledge_alert(fired.fingerprint, "oncall-engineer")
        
        assert result is True
        acked = manager.get_alert(fired.fingerprint)
        assert acked.state == AlertState.ACKNOWLEDGED
        assert acked.acknowledged_by == "oncall-engineer"

    def test_silence_alert(self, manager):
        """Test silenciar alerta."""
        alert = Alert(name="TestAlert", severity=AlertSeverity.P2_HIGH, message="Test", source="test")
        fired = manager.fire_alert(alert)
        
        result = manager.silence_alert(fired.fingerprint, 3600, "admin", "Maintenance")
        
        assert result is True
        silenced = manager.get_alert(fired.fingerprint)
        assert silenced.state == AlertState.SILENCED
        assert silenced.silenced_until is not None

    def test_get_active_alerts(self, manager):
        """Test obtener alertas activas."""
        alert1 = Alert(name="Alert1", severity=AlertSeverity.P1_CRITICAL, source="test")
        alert2 = Alert(name="Alert2", severity=AlertSeverity.P2_HIGH, source="test")
        alert3 = Alert(name="Alert3", severity=AlertSeverity.P3_MEDIUM, source="test")
        
        manager.fire_alert(alert1)
        manager.fire_alert(alert2)
        manager.fire_alert(alert3)
        
        active = manager.get_active_alerts()
        assert len(active) == 3
        
        critical = manager.get_active_alerts(AlertSeverity.P1_CRITICAL)
        assert len(critical) == 1
        assert critical[0].name == "Alert1"

    def test_get_alert(self, manager):
        """Test obtener alerta por fingerprint."""
        alert = Alert(name="TestAlert", source="test")
        fired = manager.fire_alert(alert)
        
        retrieved = manager.get_alert(fired.fingerprint)
        
        assert retrieved is not None
        assert retrieved.name == "TestAlert"
        
        # Inexistente
        assert manager.get_alert("nonexistent") is None


class TestSLOEvaluation:
    """Tests para evaluación de SLO y burn rate."""

    @pytest.fixture
    def manager(self):
        mgr = AlertManager()
        yield mgr
        mgr.stop_evaluation()

    def test_slo_registration(self, manager):
        """Test registro de SLO."""
        slo = SLO(
            name="test_slo",
            description="Test SLO",
            service="test",
            sli_query="up",
            target=0.999,
        )
        
        manager.add_slo(slo)
        
        retrieved = manager.get_slo("test_slo")
        assert retrieved is not None
        assert retrieved.name == "test_slo"
        assert retrieved.target == 0.999

    def test_slo_burn_rate_evaluation(self, manager):
        """Test evaluación burn rate."""
        slo = SLO(
            name="api_availability",
            description="API Availability",
            service="api",
            sli_query="up",
            target=0.999,
            comparison="gte",
            burn_rate_thresholds={"1h": 14.4, "6h": 6.0, "24h": 1.0},
        )
        manager.add_slo(slo)
        
        # SLI actual = 99.5% (por debajo del 99.9%)
        alert = manager.evaluate_slo_burn_rate("api_availability", 0.995)
        
        assert alert is not None
        assert alert.slo_name == "api_availability"
        assert alert.burn_rate > 0
        assert alert.budget_consumed > 0

    def test_burn_rate_severity(self, manager):
        """Test severidad basada en burn rate."""
        slo = SLO(
            name="test",
            description="Test",
            service="test",
            sli_query="up",
            target=0.999,
            burn_rate_thresholds={"1h": 14.4, "6h": 6.0, "24h": 1.0},
        )
        manager.add_slo(slo)
        
        # Burn rate crítico (>14.4)
        alert = BurnRateAlert(
            slo_name="test",
            window="1h",
            burn_rate=20.0,
            threshold=14.4,
            budget_consumed=0.5,
            current_sli=0.99,
            severity=AlertSeverity.P1_CRITICAL,
            message="Critical",
        )
        
        assert alert.severity == AlertSeverity.P1_CRITICAL
        
        # Burn rate alto (6-14.4)
        alert2 = BurnRateAlert(
            slo_name="test",
            window="6h",
            burn_rate=10.0,
            threshold=6.0,
            budget_consumed=0.3,
            current_sli=0.995,
            severity=AlertSeverity.P2_HIGH,
            message="High",
        )
        
        assert alert2.severity == AlertSeverity.P2_HIGH

    def test_record_sli(self, manager):
        """Test registro de valores SLI."""
        manager.record_sli("api_availability", 0.999)
        manager.record_sli("api_availability", 0.995)
        manager.record_sli("api_availability", 0.997)
        
        history = manager._burn_rate_history["api_availability"]
        assert len(history) == 3
        assert history[0]["value"] == 0.999
        assert history[1]["value"] == 0.995


class TestDefaultSLOs:
    """Tests para SLOs por defecto."""

    def test_get_default_slos(self):
        """Test SLOs por defecto."""
        slos = get_default_slos()
        
        assert len(slos) >= 4
        
        names = [slo.name for slo in slos]
        assert "api_availability" in names
        assert "api_latency_p99" in names
        assert "paes_diagnostic_accuracy" in names
        assert "gene_bank_availability" in names

    def test_default_slo_properties(self):
        """Test propiedades de SLOs por defecto."""
        slos = get_default_slos()
        
        for slo in slos:
            assert slo.name
            assert slo.description
            assert slo.service
            assert slo.sli_query
            assert slo.target > 0
            assert slo.comparison in ["gte", "lte"]
            assert slo.burn_rate_thresholds
            assert "1h" in slo.burn_rate_thresholds
            assert "24h" in slo.burn_rate_thresholds


class TestCreateAlertManager:
    """Tests para factory de AlertManager."""

    def test_create_with_defaults(self):
        """Test creación con defaults."""
        manager = create_alert_manager_with_defaults()
        
        assert manager is not None
        slos = manager.list_slos()
        assert len(slos) >= 4

    def test_create_with_custom_config(self):
        """Test creación con config personalizada."""
        config = {"custom": "value"}
        manager = create_alert_manager_with_defaults(config)
        
        assert manager.config == config


class TestIntegration:
    """Tests de integración completa."""

    @pytest.fixture
    def manager(self):
        mgr = AlertManager()
        yield mgr
        mgr.stop_evaluation()

    def test_full_alert_lifecycle(self, manager):
        """Test ciclo de vida completo de alerta."""
        # 1. Fire
        alert = Alert(
            name="HighErrorRate",
            severity=AlertSeverity.P2_HIGH,
            message="Error rate > 5%",
            source="prometheus",
            slo_name="api_availability",
            labels={"job": "api", "env": "prod"},
        )
        
        fired = manager.fire_alert(alert)
        assert fired.state == AlertState.FIRING
        
        # 2. Acknowledge
        manager.acknowledge_alert(fired.fingerprint, "oncall")
        acked = manager.get_alert(fired.fingerprint)
        assert acked.state == AlertState.ACKNOWLEDGED
        
        # 3. Resolve
        manager.resolve_alert(fired.fingerprint, "oncall")
        resolved = manager.get_alert(fired.fingerprint)
        assert resolved.state == AlertState.RESOLVED

    def test_silencing_alert(self, manager):
        """Test silenciar alerta."""
        alert = Alert(name="TestAlert", severity=AlertSeverity.P2_HIGH, source="test")
        fired = manager.fire_alert(alert)
        
        # Silence
        manager.silence_alert(fired.fingerprint, 60, "admin", "Testing")
        
        silenced = manager.get_alert(fired.fingerprint)
        assert silenced.state == AlertState.SILENCED
        assert silenced.silenced_until is not None
        assert silenced.silenced_until > time.time()

    def test_silence_prevents_firing(self, manager):
        """Test que silencio previene firing."""
        # Silencio para alertas con label env=test
        manager._silences.add_silence(
            matcher={"env": "test"},
            duration_seconds=3600,
            created_by="admin",
        )
        
        # Alert con label env=test
        alert = Alert(name="TestAlert", severity=AlertSeverity.P2_HIGH, source="test", labels={"env": "test"})
        fired = manager.fire_alert(alert)
        
        # Debe estar silenciada
        assert fired.state == AlertState.SILENCED

    def test_alert_grouping_integration(self, manager):
        """Test agrupación de alertas integrada."""
        # Reducir group_wait para test
        manager._grouping.group_wait = 0.05
        
        # Disparar múltiples alertas similares rápidamente (diferentes fingerprints)
        for i in range(3):
            alert = Alert(
                name="HighErrorRate",
                severity=AlertSeverity.P2_HIGH,
                message=f"Error batch {i}",
                source="prometheus",
                labels={"env": "prod", "job": "api", "batch": str(i)},
            )
            manager.fire_alert(alert)
            time.sleep(0.01)
        
        # Esperar group_wait
        time.sleep(0.15)
        
        # Forzar flush para disparar agrupación
        grouped_alerts = manager._grouping.flush()
        for ga in grouped_alerts:
            manager.fire_alert(ga)
        
        # Debería haber alerta agrupada
        active = manager.get_active_alerts()
        grouped = [a for a in active if "grouped" in a.name]
        assert len(grouped) >= 1

    def test_slo_evaluation_integration(self, manager):
        """Test integración evaluación SLO."""
        # Añadir SLO
        slo = SLO(
            name="api_latency_p99",
            description="API P99 Latency",
            service="api",
            sli_query="histogram_quantile(0.99, ...)",
            target=0.5,
            comparison="lte",
            burn_rate_thresholds={"1h": 14.4, "6h": 6.0, "24h": 1.0},
        )
        manager.add_slo(slo)
        
        # Registrar valores SLI
        manager.record_sli("api_latency_p99", 0.6)  # Above target
        manager.record_sli("api_latency_p99", 0.55)
        manager.record_sli("api_latency_p99", 0.7)
        
        # Evaluar burn rate
        alert = manager.evaluate_slo_burn_rate("api_latency_p99", 0.6)
        
        assert alert is not None
        assert alert.slo_name == "api_latency_p99"
        assert alert.current_sli == 0.6


class TestRunbookIntegration:
    """Tests para integración con runbooks."""

    def test_alert_with_runbook_url(self):
        """Test alerta con URL de runbook."""
        alert = Alert(
            name="HighErrorRate",
            severity=AlertSeverity.P2_HIGH,
            message="Error rate high",
            source="prometheus",
            slo_name="api_availability",
            runbook_url="https://runbooks.cerebro.ai/high-error-rate",
        )
        
        assert alert.runbook_url == "https://runbooks.cerebro.ai/high-error-rate"
        data = alert.to_dict()
        assert data["annotations"]["runbook"] == "https://runbooks.cerebro.ai/high-error-rate"

    def test_slo_with_runbook(self):
        """Test SLO con runbook URL."""
        slo = SLO(
            name="api_availability",
            description="API Availability",
            service="api",
            sli_query="up",
            target=0.999,
            runbook_url="https://runbooks.cerebro.ai/api-availability",
        )
        
        assert slo.runbook_url == "https://runbooks.cerebro.ai/api-availability"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])