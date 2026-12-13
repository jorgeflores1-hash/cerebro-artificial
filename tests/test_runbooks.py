"""Tests para Runbooks y Incident Response."""

import pytest
import sys
import time
import json
import tempfile
import os
from unittest.mock import Mock, patch, MagicMock
sys.path.insert(0, "src")

from observability.runbooks import (
    IncidentSeverity, IncidentStatus, RunbookType,
    RunbookStep, Runbook, Incident, EscalationPolicy, Postmortem,
    RunbookManager, IncidentManager, EscalationPolicy, Postmortem,
    RunbookManager, IncidentManager, EscalationPolicy, Postmortem,
    RunbookStep, Runbook, Incident, EscalationPolicy, Postmortem,
    create_default_runbooks, create_runbook_manager,
    create_incident_manager, create_default_escalation_policies,
    IncidentSeverity, IncidentStatus, RunbookType,
    RunbookStep, Runbook, Incident, EscalationPolicy, Postmortem,
    create_runbook_manager, create_incident_manager,
    create_default_escalation_policies
)


class TestRunbookStep:
    """Tests para RunbookStep."""

    def test_step_creation(self):
        """Test creación de paso."""
        step = RunbookStep(
            step_id="step1",
            title="Test Step",
            description="Test description",
            command="echo hello",
            expected_output="hello",
            timeout_seconds=60,
            requires_confirmation=True,
            rollback_command="echo rollback",
            links=["https://example.com"],
        )
        
        assert step.step_id == "step1"
        assert step.title == "Test Step"
        assert step.command == "echo hello"
        assert step.expected_output == "hello"
        assert step.timeout_seconds == 60
        assert step.requires_confirmation is True
        assert step.rollback_command == "echo rollback"
        assert step.links == []


class TestRunbook:
    """Tests para Runbook."""

    def test_runbook_creation(self):
        """Test creación de runbook."""
        runbook = Runbook(
            runbook_id="rb-test",
            title="Test Runbook",
            description="Test description",
            runbook_type=RunbookType.INCIDENT,
            severity="p2_high",
            labels={"component": "api"},
            estimated_duration_minutes=30,
            owner="platform-team",
            tags=["api", "incident"],
        )
        
        assert runbook.runbook_id == "rb-test"
        assert runbook.title == "Test Runbook"
        assert runbook.runbook_type == RunbookType.INCIDENT
        assert runbook.severity == "p2_high"

    def test_runbook_serialization(self):
        """Test serialización de runbook."""
        runbook = Runbook(
            runbook_id="rb-test",
            title="Test",
            description="Desc",
            runbook_type=RunbookType.OPERATIONAL,
            severity="p3_medium",
        )
        
        # Test that it can be converted to dict (for JSON serialization)
        import json
        data = {
            "runbook_id": runbook.runbook_id,
            "title": runbook.title,
            "description": runbook.description,
            "runbook_type": runbook.runbook_type.value,
            "severity": runbook.severity,
            "labels": runbook.labels,
            "steps": [{"step_id": s.step_id, "title": s.title} for s in runbook.steps],
            "prerequisites": runbook.prerequisites,
            "estimated_duration_minutes": runbook.estimated_duration_minutes,
            "created_at": runbook.created_at,
            "updated_at": runbook.updated_at,
            "version": runbook.version,
            "owner": runbook.owner,
            "tags": runbook.tags,
        }
        
        json_str = json.dumps(data)
        assert "runbook_id" in json_str
        assert "Test" in json_str


class TestIncident:
    """Tests para Incident."""

    def test_incident_creation(self):
        """Test creación de incidente."""
        incident = Incident(
            incident_id="inc-123",
            title="Test Incident",
            description="Test description",
            severity=IncidentSeverity.P2_HIGH,
            status=IncidentStatus.OPEN,
            source="prometheus",
            slo_name="api_availability",
        )
        
        assert incident.incident_id == "inc-123"
        assert incident.title == "Test Incident"
        assert incident.severity == IncidentSeverity.P2_HIGH
        assert incident.status == IncidentStatus.OPEN

    def test_incident_timeline(self):
        """Test timeline de incidente."""
        incident = Incident(
            incident_id="inc-123",
            title="Test",
            severity=IncidentSeverity.P2_HIGH,
        )
        
        incident.timeline.append({
            "timestamp": time.time(),
            "action": "created",
            "user": "system",
            "details": "Created"
        })
        
        assert len(incident.timeline) == 1
        assert incident.timeline[0]["action"] == "created"


class TestRunbookManager:
    """Tests para RunbookManager."""

    @pytest.fixture
    def temp_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def manager(self, temp_dir):
        return RunbookManager(temp_dir)

    def test_manager_creation(self, manager):
        """Test creación de manager."""
        assert manager is not None
        assert manager.runbooks_dir.exists()

    def test_create_runbook(self, manager):
        """Test crear runbook."""
        runbook = Runbook(
            runbook_id="rb-test",
            title="Test Runbook",
            description="Test",
            runbook_type=RunbookType.INCIDENT,
            severity="p2_high",
        )
        
        created = manager.create_runbook(runbook)
        
        assert created.runbook_id == "rb-test"
        assert manager.get_runbook("rb-test") is not None

    def test_get_runbook(self, manager):
        """Test obtener runbook."""
        runbook = Runbook(runbook_id="rb-get", title="Get Test", runbook_type=RunbookType.INCIDENT)
        manager.create_runbook(runbook)
        
        retrieved = manager.get_runbook("rb-get")
        assert retrieved is not None
        assert retrieved.title == "Get Test"

    def test_list_runbooks(self, manager):
        """Test listar runbooks."""
        manager.create_runbook(Runbook(runbook_id="rb1", title="RB1", runbook_type=RunbookType.INCIDENT))
        manager.create_runbook(Runbook(runbook_id="rb2", title="RB2", runbook_type=RunbookType.OPERATIONAL))
        
        all_runbooks = manager.list_runbooks()
        assert len(all_runbooks) == 2
        
        incident_only = manager.list_runbooks(RunbookType.INCIDENT)
        assert len(incident_only) == 1

    def test_persistence(self, temp_dir):
        """Test persistencia de runbooks."""
        manager1 = RunbookManager(temp_dir)
        runbook = Runbook(runbook_id="rb-persist", title="Persist Test", runbook_type=RunbookType.INCIDENT)
        manager1.create_runbook(runbook)
        
        # Nuevo manager con mismo directorio
        manager2 = RunbookManager(temp_dir)
        retrieved = manager2.get_runbook("rb-persist")
        
        assert retrieved is not None
        assert retrieved.title == "Persist Test"


class TestIncidentManager:
    """Tests para IncidentManager."""

    @pytest.fixture
    def manager(self):
        rb_manager = create_runbook_manager()
        return IncidentManager(rb_manager)

    def test_create_incident(self, manager):
        """Test crear incidente."""
        incident = manager.create_incident(
            title="Test Incident",
            description="Test description",
            severity=IncidentSeverity.P2_HIGH,
            source="prometheus",
            slo_name="api_availability",
        )
        
        assert incident.incident_id is not None
        assert incident.title == "Test Incident"
        assert incident.severity == IncidentSeverity.P2_HIGH
        assert incident.status == IncidentStatus.OPEN

    def test_fire_duplicate_alert(self, manager):
        """Test disparar alerta duplicada actualiza existente."""
        alert1 = manager.create_incident(
            name="TestAlert",
            severity=IncidentSeverity.P2_HIGH,
            message="First",
            source="test",
        )
        
        alert2 = manager.create_incident(
            name="TestAlert",
            severity=IncidentSeverity.P2_HIGH,
            message="Second",
            source="test",
        )
        
        # Debe ser la misma alerta (mismo fingerprint)
        assert alert1.fingerprint == alert2.fingerprint
        assert alert2.message == "Second"  # Actualizado

    def test_acknowledge_alert(self, manager):
        """Test acknowledge alerta."""
        alert = manager.create_incident(
            title="TestAlert",
            severity=IncidentSeverity.P2_HIGH,
            message="Test",
            source="test",
        )
        
        manager.acknowledge_alert(alert.fingerprint, "oncall")
        
        acked = manager.get_incident(alert.fingerprint)
        assert acked.status == IncidentStatus.ACKNOWLEDGED
        assert acked.acknowledged_by == "oncall"

    def test_resolve_alert(self, manager):
        """Test resolver alerta."""
        alert = manager.create_incident(
            title="TestAlert",
            severity=IncidentSeverity.P2_HIGH,
            message="Test",
            source="test",
        )
        
        manager.resolve_alert(alert.fingerprint, "oncall")
        
        resolved = manager.get_incident(alert.fingerprint)
        assert resolved.status == IncidentStatus.RESOLVED
        assert resolved.resolved_by == "oncall"

    def test_silence_alert(self, manager):
        """Test silenciar alerta."""
        alert = manager.create_incident(
            title="TestAlert",
            severity=IncidentSeverity.P2_HIGH,
            message="Test",
            source="test",
        )
        
        manager.silence_alert(alert.fingerprint, 60, "admin", "Testing")
        
        silenced = manager.get_incident(alert.fingerprint)
        assert silenced.state == IncidentState.SILENCED
        assert silenced.silenced_until is not None

    def test_silence_prevents_firing(self, manager):
        """Test que silencio previene firing."""
        # Silencio para alertas con label env=test
        manager._silences.add_silence(
            matcher={"env": "test"},
            duration_seconds=3600,
            created_by="admin",
        )
        
        # Alert con label env=test
        alert = manager.create_incident(
            title="TestAlert",
            severity=IncidentSeverity.P2_HIGH,
            message="Test",
            source="test",
            labels={"env": "test"},
        )
        
        # Debe estar silenciada
        assert alert.state == IncidentState.SILENCED

    def test_get_active_alerts(self, manager):
        """Test obtener alertas activas."""
        alert1 = manager.create_incident("Alert1", IncidentSeverity.P1_CRITICAL, "msg", "src")
        alert2 = manager.create_incident("Alert2", IncidentSeverity.P2_HIGH, "msg", "src")
        alert3 = manager.create_incident("Alert3", IncidentSeverity.P3_MEDIUM, "msg", "src")
        
        manager.resolve_alert(alert1.fingerprint, "test")
        
        active = manager.get_active_alerts()
        assert len(active) == 2  # alert2 y alert3
        
        critical = manager.get_active_alerts(IncidentSeverity.P1_CRITICAL)
        assert len(critical) == 0  # resuelta
        
        high = manager.get_active_alerts(IncidentSeverity.P2_HIGH)
        assert len(high) == 1

    def test_silencing_alert(self, manager):
        """Test silenciar alerta."""
        alert = manager.create_incident("TestAlert", IncidentSeverity.P2_HIGH, "msg", "src")
        fired = manager.fire_alert(alert)
        
        manager.silence_alert(fired.fingerprint, 60, "admin", "Testing")
        
        silenced = manager.get_alert(fired.fingerprint)
        assert silenced.state == IncidentState.SILENCED
        assert silenced.silenced_until is not None


class TestEscalationPolicy:
    """Tests para EscalationPolicy."""

    def test_policy_creation(self):
        policy = EscalationPolicy(
            policy_id="ep-test",
            name="Test Policy",
            severity=IncidentSeverity.P2_HIGH,
            steps=[
                {"delay_minutes": 5, "targets": ["oncall"], "action": "page"},
            ],
            repeat_interval_minutes=60,
            max_escalations=3,
        )
        
        assert policy.policy_id == "ep-test"
        assert policy.severity == IncidentSeverity.P2_HIGH


class TestRunbookManager:
    """Tests para RunbookManager."""

    @pytest.fixture
    def temp_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def manager(self, temp_dir):
        return RunbookManager(temp_dir)

    def test_create_runbook(self, manager):
        runbook = Runbook(
            runbook_id="rb-test",
            title="Test Runbook",
            description="Test",
            runbook_type=RunbookType.INCIDENT,
            severity="p2_high",
        )
        
        created = manager.create_runbook(runbook)
        assert created.runbook_id == "rb-test"

    def test_get_runbook(self, manager):
        runbook = Runbook(runbook_id="rb-get", title="Get Test", runbook_type=RunbookType.INCIDENT)
        manager.create_runbook(runbook)
        
        retrieved = manager.get_runbook("rb-get")
        assert retrieved is not None
        assert retrieved.title == "Get Test"

    def test_list_runbooks(self, manager):
        manager.create_runbook(Runbook(runbook_id="rb1", title="RB1", runbook_type=RunbookType.INCIDENT))
        manager.create_runbook(Runbook(runbook_id="rb2", title="RB2", runbook_type=RunbookType.OPERATIONAL))
        
        all_runbooks = manager.list_runbooks()
        assert len(all_runbooks) == 2

    def test_persistence(self, temp_dir):
        manager1 = RunbookManager(temp_dir)
        manager1.create_runbook(Runbook(runbook_id="rb-persist", title="Persist", runbook_type=RunbookType.INCIDENT))
        
        manager2 = RunbookManager(temp_dir)
        retrieved = manager2.get_runbook("rb-persist")
        assert retrieved is not None
        assert retrieved.title == "Persist Test"


class TestIncidentManager:
    """Tests para IncidentManager."""

    @pytest.fixture
    def manager(self):
        rb_manager = create_runbook_manager()
        return IncidentManager(rb_manager)

    def test_create_incident(self, manager):
        alert = manager.create_incident(
            title="Test Alert",
            severity=IncidentSeverity.P2_HIGH,
            message="Test message",
            source="prometheus",
        )
        
        assert alert.incident_id is not None
        assert alert.title == "Test Alert"
        assert alert.state == IncidentState.FIRING

    def test_fire_duplicate_alert(self, manager):
        alert1 = manager.create_incident("TestAlert", IncidentSeverity.P2_HIGH, "First", "test")
        alert2 = manager.create_incident("TestAlert", IncidentSeverity.P2_HIGH, "Second", "test")
        
        assert alert1.fingerprint == alert2.fingerprint
        assert alert2.message == "Second"

    def test_acknowledge_alert(self, manager):
        alert = manager.create_incident("TestAlert", IncidentSeverity.P2_HIGH, "Test", "test")
        manager.acknowledge_alert(alert.fingerprint)
        
        acked = manager.get_alert(alert.fingerprint)
        assert acked.state == IncidentState.ACKNOWLEDGED

    def test_resolve_alert(self, manager):
        alert = manager.create_incident("TestAlert", IncidentSeverity.P2_HIGH, "Test", "test")
        manager.resolve_alert(alert.fingerprint, "oncall")
        
        resolved = manager.get_alert(alert.fingerprint)
        assert resolved.state == IncidentState.RESOLVED

    def test_silence_alert(self, manager):
        alert = manager.create_incident("TestAlert", IncidentSeverity.P2_HIGH, "Test", "test")
        manager.silence_alert(alert.fingerprint, 60, "admin", "Testing")
        
        silenced = manager.get_alert(alert.fingerprint)
        assert silenced.state == IncidentState.SILENCED
        assert silenced.silenced_until is not None


class TestSilenceManager:
    """Tests para SilenceManager."""

    @pytest.fixture
    def manager(self):
        return SilenceManager()

    def test_add_silence(self, manager):
        silence_id = manager.add_silence(
            matcher={"alertname": "HighErrorRate"},
            duration_seconds=3600,
            created_by="admin",
            comment="Maintenance window"
        )
        
        assert silence_id is not None
        assert len(silence_id) == 12

    def test_remove_silence(self, manager):
        silence_id = manager.add_silence(
            matcher={"alertname": "Test"},
            duration_seconds=3600,
        )
        
        result = manager.remove_silence(silence_id)
        assert result is True
        
        # Segundo remove debe fallar
        result = manager.remove_silence(silence_id)
        assert result is False

    def test_is_silenced_match(self, manager):
        manager.add_silence(
            matcher={"alertname": "HighErrorRate"},
            duration_seconds=3600,
        )
        
        alert = Incident(name="HighErrorRate", severity=IncidentSeverity.P2_HIGH)
        
        assert manager.is_silenced(alert) is True

    def test_is_silenced_no_match(self, manager):
        manager.add_silence(
            matcher={"alertname": "HighErrorRate"},
            duration_seconds=3600,
        )
        
        alert = Incident(name="LowDiskSpace", severity=IncidentSeverity.P2_HIGH)
        
        assert manager.is_silenced(alert) is False

    def test_is_silenced_expired(self, manager):
        manager.add_silence(
            matcher={"alertname": "Test"},
            duration_seconds=0.001,  # Expira casi inmediato
        )
        
        time.sleep(0.01)
        
        alert = Incident(name="Test", severity=IncidentSeverity.P2_HIGH)
        
        assert manager.is_silenced(alert) is False

    def test_get_active_silences(self, manager):
        manager.add_silence(
            matcher={"alertname": "Test1"},
            duration_seconds=3600,
            created_by="admin1",
        )
        manager.add_silence(
            matcher={"alertname": "Test2"},
            duration_seconds=0.001,  # Expirado
            created_by="admin2",
        )
        
        time.sleep(0.01)
        
        active = manager.get_active_silences()
        
        assert len(active) == 1
        assert active[0]["matcher"]["alertname"] == "Test1"


class TestAlertGrouping:
    """Tests para AlertGrouping."""

    def test_group_key_generation(self):
        grouping = AlertGrouping(group_by=["alertname", "slo_name"])
        
        alert = Alert(name="HighErrorRate", severity=IncidentSeverity.P2_HIGH, slo_name="api_availability")
        
        key = grouping._get_group_key(alert)
        assert "HighErrorRate" in key
        assert "api_availability" in key

    def test_grouping_wait(self):
        grouping = AlertGrouping(group_wait=0.1, group_interval=300)
        
        alert1 = Alert(name="TestAlert", severity=IncidentSeverity.P2_HIGH, labels={"env": "prod"})
        alert2 = Alert(name="TestAlert", severity=IncidentSeverity.P2_HIGH, labels={"env": "prod"})
        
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
        grouping = AlertGrouping(group_wait=10.0)
        
        alert1 = Alert(name="Alert1", severity=IncidentSeverity.P2_HIGH)
        alert2 = Alert(name="Alert2", severity=IncidentSeverity.P2_HIGH)
        
        grouping.add(alert1)
        grouping.add(alert2)
        
        flushed = grouping.flush()
        
        assert len(flushed) == 1
        assert "2 alerts" in flushed[0].message


class TestEscalationPolicy:
    """Tests para EscalationPolicy."""

    def test_escalation_policy_creation(self):
        policy = EscalationPolicy(
            policy_id="ep-test",
            name="Test Policy",
            severity=IncidentSeverity.P2_HIGH,
            steps=[
                {"delay_minutes": 5, "targets": ["oncall"], "action": "page"},
            ],
            repeat_interval_minutes=60,
            max_escalations=3,
        )
        
        assert policy.policy_id == "ep-test"
        assert policy.severity == IncidentSeverity.P2_HIGH

    def test_escalation_steps(self):
        policy = EscalationPolicy(
            policy_id="ep-test",
            name="Test",
            severity=IncidentSeverity.P1_CRITICAL,
            steps=[
                {"delay_minutes": 0, "targets": ["oncall"], "action": "page"},
                {"delay_minutes": 5, "targets": ["oncall-secondary"], "action": "page"},
                {"delay_minutes": 15, "targets": ["team-lead"], "action": "call"},
            ],
        )
        
        assert len(policy.steps) == 3
        assert policy.steps[0]["delay_minutes"] == 0
        assert policy.steps[2]["targets"] == ["team-lead"]


class TestNotificationChannels:
    """Tests para canales de notificación."""

    def test_slack_notifier_creation(self):
        notifier = SlackNotifier("https://hooks.slack.com/test", "#alerts", "TestBot")
        
        assert notifier.webhook_url == "https://hooks.slack.com/test"
        assert notifier.channel == "#alerts"
        assert notifier.username == "TestBot"

    def test_email_notifier_creation(self):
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

    def test_pagerduty_notifier_creation(self):
        notifier = PagerDutyNotifier("integration-key-123", "routing-key-456")
        
        assert notifier.integration_key == "integration-key-123"
        assert notifier.routing_key == "routing-key-456"

    def test_webhook_notifier_creation(self):
        notifier = WebhookNotifier("https://webhook.test/alert", {"Authorization": "Bearer token"})
        
        assert notifier.url == "https://webhook.test/alert"
        assert notifier.headers["Authorization"] == "Bearer token"


class TestRunbookManager:
    """Tests para RunbookManager."""

    @pytest.fixture
    def temp_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def manager(self, temp_dir):
        return RunbookManager(temp_dir)

    def test_create_runbook(self, manager):
        runbook = Runbook(
            runbook_id="rb-test",
            title="Test Runbook",
            description="Test runbook",
            runbook_type=RunbookType.INCIDENT,
            severity="p2_high",
        )
        
        manager.create_runbook(runbook)
        retrieved = manager.get_runbook("rb-test")
        assert retrieved is not None
        assert retrieved.title == "Test Runbook"

    def test_list_runbooks(self, manager):
        manager.create_runbook(Runbook(runbook_id="rb1", title="RB1", runbook_type=RunbookType.INCIDENT))
        manager.create_runbook(Runbook(runbook_id="rb2", title="RB2", runbook_type=RunbookType.OPERATIONAL))
        
        all_rb = manager.list_runbooks()
        assert len(all_rb) == 2


class TestAlertManager:
    """Tests para AlertManager."""

    @pytest.fixture
    def manager(self):
        return AlertManager()

    def test_fire_alert(self, manager):
        alert = Alert(
            name="TestAlert",
            severity=IncidentSeverity.P2_HIGH,
            message="Test message",
            source="test",
        )
        
        fired = manager.fire_alert(alert)
        
        assert fired.fingerprint is not None
        assert fired.state == IncidentState.FIRING

    def test_fire_duplicate_alert(self, manager):
        alert1 = Alert(name="TestAlert", severity=IncidentSeverity.P2_HIGH, message="First", source="test")
        alert2 = Alert(name="TestAlert", severity=IncidentSeverity.P2_HIGH, message="Second", source="test")
        
        f1 = manager.fire_alert(alert1)
        f2 = manager.fire_alert(alert2)
        
        assert f1.fingerprint == f2.fingerprint
        assert f2.message == "Second"

    def test_acknowledge_alert(self, manager):
        alert = Alert(name="TestAlert", severity=IncidentSeverity.P2_HIGH, message="Test", source="test")
        fired = manager.fire_alert(alert)
        
        manager.acknowledge_alert(fired.fingerprint)
        
        acked = manager.get_alert(fired.fingerprint)
        assert acked.state == IncidentState.ACKNOWLEDGED

    def test_resolve_alert(self, manager):
        alert = Alert(name="TestAlert", severity=IncidentSeverity.P2_HIGH, message="Test", source="test")
        fired = manager.fire_alert(alert)
        
        manager.resolve_alert(fired.fingerprint, "oncall")
        
        resolved = manager.get_alert(fired.fingerprint)
        assert resolved.state == IncidentState.RESOLVED

    def test_silence_alert(self, manager):
        alert = Alert(name="TestAlert", severity=IncidentSeverity.P2_HIGH, source="test")
        fired = manager.fire_alert(alert)
        
        manager.silence_alert(fired.fingerprint, 3600, "admin", "Testing")
        
        silenced = manager.get_alert(fired.fingerprint)
        assert silenced.state == IncidentState.SILENCED

    def test_silence_prevents_firing(self, manager):
        manager._silences.add_silence(
            matcher={"env": "test"},
            duration_seconds=3600,
            created_by="admin",
        )
        
        alert = Alert(name="TestAlert", severity=IncidentSeverity.P2_HIGH, source="test", labels={"env": "test"})
        fired = manager.fire_alert(alert)
        
        assert fired.state == IncidentState.SILENCED

    def test_alert_grouping_integration(self, manager):
        for i in range(3):
            alert = Alert(
                name="HighErrorRate",
                severity=IncidentSeverity.P2_HIGH,
                message=f"Error batch {i}",
                source="prometheus",
                labels={"env": "prod", "job": "api"},
            )
            manager.fire_alert(alert)
            time.sleep(0.01)
        
        time.sleep(0.15)
        
        active = manager.get_active_alerts()
        grouped = [a for a in active if "grouped" in a.name]
        assert len(grouped) >= 1


class TestEscalationPolicies:
    """Tests para EscalationPolicy."""

    def test_escalation_policy_creation(self):
        policy = EscalationPolicy(
            policy_id="ep-test",
            name="Test Policy",
            severity=IncidentSeverity.P2_HIGH,
            steps=[
                {"delay_minutes": 5, "targets": ["oncall"], "action": "page"},
            ],
            repeat_interval_minutes=60,
            max_escalations=3,
        )
        
        assert policy.policy_id == "ep-test"
        assert len(policy.steps) == 1


class TestRunbookManager:
    """Tests para RunbookManager."""

    @pytest.fixture
    def temp_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    @pytest.fixture
    def manager(self, temp_dir):
        return RunbookManager(temp_dir)

    def test_create_runbook(self, manager):
        runbook = Runbook(
            runbook_id="rb-test",
            title="Test Runbook",
            description="Test runbook",
            runbook_type=RunbookType.INCIDENT,
            severity="p2_high",
        )
        
        manager.create_runbook(runbook)
        retrieved = manager.get_runbook("rb-test")
        assert retrieved is not None
        assert retrieved.title == "Test Runbook"

    def test_list_runbooks(self, manager):
        manager.create_runbook(Runbook(runbook_id="rb1", title="RB1", runbook_type=RunbookType.INCIDENT))
        manager.create_runbook(Runbook(runbook_id="rb2", title="RB2", runbook_type=RunbookType.OPERATIONAL))
        
        all_rb = manager.list_runbooks()
        assert len(all_rb) == 2
        
        installs = manager.list_runbooks(runbook_type=RunbookType.INCIDENT)
        assert len(installs) == 1

    def test_persistence(self, temp_dir):
        manager1 = RunbookManager(temp_dir)
        manager1.create_runbook(Runbook(runbook_id="rb1", title="RB1", runbook_type=RunbookType.INCIDENT))
        
        manager2 = RunbookManager(temp_dir)
        rb = manager2.get_runbook("rb1")
        assert rb is not None
        assert rb.title == "RB1"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])