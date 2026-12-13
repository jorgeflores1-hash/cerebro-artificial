"""
Tests E2E para Observabilidad - Validación completa de métricas, logging, tracing,
alerting, SLOs, dashboards, log aggregation y runbooks.
"""

import pytest
import sys
import time
import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

sys.path.insert(0, "src")


class TestObservabilityE2E:
    """Tests end-to-end para el stack de observabilidad."""

    @pytest.fixture
    def temp_dir(self):
        """Directorio temporal para tests."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    @pytest.fixture
    def metrics_registry(self):
        """Registry de métricas para tests."""
        from observability.metrics import MetricsRegistry
        return MetricsRegistry()

    @pytest.fixture
    def system_collector(self, metrics_registry):
        """System metrics collector."""
        from observability.metrics import SystemMetricsCollector
        return SystemMetricsCollector(metrics_registry)

    @pytest.fixture
    def paes_metrics(self, metrics_registry):
        """PAES business metrics."""
        from observability.metrics import PAESBusinessMetrics
        return PAESBusinessMetrics(metrics_registry)

    @pytest.fixture
    def slo_manager(self):
        """SLO Manager con SLOs por defecto."""
        from observability.slo import get_slo_manager
        return get_slo_manager()

    @pytest.fixture
    def runbook_manager(self, temp_dir):
        """Runbook Manager con directorio temporal."""
        from observability.runbooks import RunbookManager
        return RunbookManager(str(temp_dir / "runbooks"))

    @pytest.fixture
    def incident_manager(self, runbook_manager):
        """Incident Manager."""
        from observability.runbooks import IncidentManager
        return IncidentManager(runbook_manager)

    @pytest.fixture
    def alert_manager(self):
        """Alert Manager con configuración por defecto."""
        from observability.alerting import create_alert_manager_with_defaults
        return create_alert_manager_with_defaults()

    # =========================================================================
    # METRICS TESTS
    # =========================================================================

    def test_metrics_registry_basic_operations(self, metrics_registry):
        """Test operaciones básicas del registry de métricas."""
        # Crear métricas
        counter = metrics_registry.counter("test_counter", "Test counter")
        gauge = metrics_registry.gauge("test_gauge", "Test gauge")
        histogram = metrics_registry.histogram("test_histogram", "Test histogram")

        # Registrar valores
        counter.inc(labels={"service": "api"})
        gauge.set(42.5, labels={"service": "api"})
        histogram.observe(0.123, labels={"service": "api"})

        # Exportar y verificar
        output = metrics_registry.export_prometheus()
        assert "test_counter" in output
        assert "test_gauge" in output
        assert "test_histogram" in output
        assert 'service="api"' in output

    def test_metrics_cardinality_limit(self, metrics_registry):
        """Test límite de cardinalidad."""
        from observability.metrics import CardinalityExceededError

        counter = metrics_registry.counter("high_cardinality", "Test")

        # Debe fallar al exceder el límite por defecto (10000 series)
        # Usamos un límite menor para el test
        metrics_registry.cardinality_limiter.max_series = 5

        for i in range(5):
            counter.inc(labels={"id": str(i)})

        with pytest.raises(CardinalityExceededError):
            counter.inc(labels={"id": "5"})

    def test_system_metrics_collection(self, system_collector):
        """Test recolección de métricas del sistema."""
        # Primera recolección
        system_collector.collect_once()

        # Verificar que se registraron métricas
        output = system_collector.registry.export_prometheus()
        assert "system_cpu_usage_percent" in output
        assert "system_memory_usage_percent" in output
        assert "system_disk_usage_percent" in output
        assert "system_network_bytes_sent_total" in output

    def test_paes_business_metrics(self, paes_metrics):
        """Test métricas de negocio PAES."""
        # Registrar eventos de negocio
        paes_metrics.exams_created.inc()
        paes_metrics.exams_completed.inc()
        paes_metrics.students_active.set(150)
        paes_metrics.questions_served.inc(10)
        paes_metrics.exam_duration.observe(1800.5)
        paes_metrics.diagnostic_accuracy.set(0.87)

        output = paes_metrics.registry.export_prometheus()
        assert "paes_exams_created_total" in output
        assert "paes_students_active" in output
        assert "paes_diagnostic_accuracy" in output

    def test_http_metrics_middleware(self, metrics_registry):
        """Test middleware de métricas HTTP (RED)."""
        from observability.metrics import HTTPMetricsMiddleware

        middleware = HTTPMetricsMiddleware(metrics_registry)

        # Simular request handler
        @middleware
        def handler(request):
            class Response:
                status_code = 200
                body = b"OK"
            return Response()

        class Request:
            path = "/api/test"
            method = "GET"

        # Ejecutar handler
        response = handler(Request())

        # Verificar métricas RED
        output = metrics_registry.export_prometheus()
        assert "http_requests_total" in output
        assert "http_request_duration_seconds" in output
        assert 'method="GET"' in output
        assert 'path="/api/test"' in output

    # =========================================================================
    # LOGGING TESTS
    # =========================================================================

    def test_structured_logging(self, temp_dir):
        """Test logging estructurado JSON."""
        from observability.logging import configure_logging, get_structured_logger

        log_file = temp_dir / "test.log"
        configure_logging(
            level="INFO",
            format_json=True,
            output_file=str(log_file)
        )

        logger = get_structured_logger("test.module")
        logger.info("Test message", extra={"user_id": "123", "action": "login"})

        # Verificar log escrito
        log_content = log_file.read_text()
        assert "Test message" in log_content
        assert "user_id" in log_content
        assert "123" in log_content

    def test_correlation_ids(self):
        """Test propagation de correlation IDs."""
        from observability.logging import correlate, get_trace_id, get_span_id

        with correlate(trace_id="trace-123", span_id="span-456"):
            assert get_trace_id() == "trace-123"
            assert get_span_id() == "span-456"

            # Nested correlation
            with correlate(span_id="span-789"):
                assert get_trace_id() == "trace-123"
                assert get_span_id() == "span-789"

            assert get_span_id() == "span-456"

    def test_log_sampling(self, temp_dir):
        """Test sampling de logs para alta volumetría."""
        from observability.logging import configure_logging, get_structured_logger

        log_file = temp_dir / "sample.log"
        configure_logging(
            level="INFO",
            format_json=True,
            output_file=str(log_file),
            sampling_rate=0.1  # 10%
        )

        logger = get_structured_logger("sample.test")

        # Generar muchos logs
        logged_count = 0
        for i in range(1000):
            logger.info(f"Message {i}")
            logged_count += 1

        # Verificar que se aplicó sampling (aprox 10%)
        log_lines = log_file.read_text().strip().split('\n')
        assert len(log_lines) < 200  # Menos del 20% por sampling

    # =========================================================================
    # TRACING TESTS
    # =========================================================================

    def test_manual_tracing(self):
        """Test tracing manual."""
        from observability.tracing import get_manual_tracer, get_spans, clear_spans

        clear_spans()
        tracer = get_manual_tracer()

        # Crear spans
        with tracer.start_span("operation1") as span1:
            span1.set_attribute("key1", "value1")
            with tracer.start_span("operation2", parent=span1) as span2:
                span2.set_attribute("key2", "value2")

        spans = get_spans()
        assert len(spans) == 2
        assert spans[0]["name"] == "operation1"
        assert spans[1]["name"] == "operation2"
        assert spans[1]["parent_span_id"] == spans[0]["span_id"]

    def test_traced_function_decorator(self):
        """Test decorador para tracing automático."""
        from observability.tracing import create_traced_function, get_spans, clear_spans

        clear_spans()

        @create_traced_function("my_function")
        def my_function(x, y):
            return x + y

        result = my_function(2, 3)
        assert result == 5

        spans = get_spans()
        assert len(spans) == 1
        assert spans[0]["name"] == "my_function"
        assert spans[0]["attributes"].get("args") == "(2, 3)"

    # =========================================================================
    # ALERTING TESTS
    # =========================================================================

    def test_alert_firing_and_resolution(self, alert_manager):
        """Test disparo y resolución de alertas."""
        from observability.alerting import Alert, AlertSeverity

        # Disparar alerta
        alert = Alert(
            name="HighErrorRate",
            severity=AlertSeverity.P2_HIGH,
            message="Error rate > 5%",
            labels={"service": "api"}
        )
        fired = alert_manager.fire_alert(alert)

        assert fired.alert_id is not None
        assert fired.state.value == "firing"

        # Verificar alerta activa
        active = alert_manager.get_active_alerts()
        assert len(active) == 1
        assert active[0].name == "HighErrorRate"

        # Reconocer alerta
        assert alert_manager.acknowledge_alert(fired.alert_id, "oncall-user")
        active = alert_manager.get_active_alerts()
        assert active[0].acknowledged_by == "oncall-user"

        # Resolver alerta
        assert alert_manager.resolve_alert(fired.alert_id, "oncall-user")
        active = alert_manager.get_active_alerts()
        assert len(active) == 0

    def test_alert_silencing(self, alert_manager):
        """Test silenciamiento de alertas."""
        from observability.alerting import Alert, AlertSeverity

        # Disparar alerta
        alert = Alert(
            name="TestAlert",
            severity=AlertSeverity.P3_MEDIUM,
            message="Test"
        )
        fired = alert_manager.fire_alert(alert)

        # Crear silenciamiento
        silence = alert_manager.create_silence(
            matcher="alertname=TestAlert",
            duration_seconds=3600,
            author="admin",
            comment="Maintenance window"
        )

        assert silence.silence_id is not None

        # Verificar que la alerta está silenciada
        silences = alert_manager.get_silences()
        assert len(silences) == 1
        assert silences[0].matcher == "alertname=TestAlert"

    def test_slo_based_alerting(self, alert_manager):
        """Test alerting basado en SLOs (burn rate)."""
        from observability.alerting import SLO, SLIType

        # Configurar SLO con alerting
        slo = SLO(
            name="api_latency_p99",
            sli_type=SLIType.LATENCY,
            target=0.99,
            window="5m",
            labels={"service": "api"}
        )
        alert_manager.add_slo(slo)

        # Simular medición SLI que quema error budget
        alert_manager.record_sli("api_latency_p99", 0.95)  # 95% < 99% target

        # Verificar que se evaluó burn rate
        status = alert_manager.get_slo_status("api_latency_p99")
        assert status is not None

    # =========================================================================
    # SLO TESTS
    # =========================================================================

    def test_slo_creation_and_evaluation(self, slo_manager):
        """Test creación y evaluación de SLOs."""
        from observability.slo import create_latency_slo, create_availability_slo

        # Crear SLOs
        latency_slo = create_latency_slo(
            name="api_p99",
            service="api",
            percentile=0.99,
            threshold_ms=500,
            target_percentage=99.0
        )
        slo_manager.add_slo(latency_slo)

        availability_slo = create_availability_slo(
            name="api_uptime",
            service="api",
            target_percentage=99.9
        )
        slo_manager.add_slo(availability_slo)

        # Listar SLOs
        slos = slo_manager.list_slos()
        assert len(slos) >= 2

        # Verificar SLO específico
        slo = next(s for s in slos if s.name == "api_p99")
        assert slo.sli_type.value == "latency"
        assert slo.target_percentage == 99.0

    def test_error_budget_tracking(self, slo_manager):
        """Test tracking de error budget."""
        # Obtener estado de todos los SLOs
        status = slo_manager.get_all_slo_status()

        for name, s in status.items():
            assert "error_budget_remaining_pct" in s
            assert "burn_rate" in s
            assert "is_burning" in s
            assert s["error_budget_remaining_pct"] >= 0
            assert s["error_budget_remaining_pct"] <= 100

    def test_error_budget_report(self, slo_manager):
        """Test generación de reporte de error budget."""
        report = slo_manager.generate_error_budget_report()

        assert "total_slos" in report
        assert "at_risk" in report
        assert "exhausted" in report
        assert "details" in report
        assert isinstance(report["details"], list)

    # =========================================================================
    # DASHBOARD TESTS
    # =========================================================================

    def test_dashboard_generation(self):
        """Test generación de dashboards Grafana."""
        from observability.dashboard import (
            export_all_dashboards,
            create_cerebro_overview_dashboard,
            create_system_dashboard,
            create_slo_dashboard,
            create_paes_dashboard
        )

        dashboards = export_all_dashboards()

        assert "cerebro-overview" in dashboards
        assert "system-overview" in dashboards
        assert "slo-dashboard" in dashboards
        assert "paes-dashboard" in dashboards

        # Verificar estructura del overview
        overview = dashboards["cerebro-overview"]
        assert overview["title"] == "Cerebro Overview"
        assert "panels" in overview
        assert len(overview["panels"]) > 0

    def test_individual_dashboard_creation(self):
        """Test creación individual de dashboards."""
        from observability.dashboard import (
            create_system_dashboard,
            create_red_panels,
            create_use_panels
        )

        system = create_system_dashboard()
        assert system["title"] == "System Overview"

        red_panels = create_red_panels()
        assert len(red_panels) > 0

        use_panels = create_use_panels()
        assert len(use_panels) > 0

    # =========================================================================
    # LOG AGGREGATION TESTS
    # =========================================================================

    def test_log_shipper_basic(self):
        """Test log shipper básico."""
        from observability.logagg import LogShipper, LogEntry, LogLevel, LogSource

        shipper = LogShipper(batch_size=10, flush_interval=1.0)

        # Agregar logs
        for i in range(15):
            entry = LogEntry(
                level=LogLevel.INFO,
                message=f"Test message {i}",
                source=LogSource.APPLICATION,
                labels={"service": "test"}
            )
            shipper.add_log(entry)

        # Verificar buffer
        assert len(shipper._buffer) == 15

        # Flush
        shipper.flush()
        assert len(shipper._buffer) == 0

    def test_loki_client_query(self):
        """Test cliente Loki query (mock)."""
        from observability.logagg import LokiClient

        client = LokiClient(url="http://localhost:3100")

        # Test labels
        labels = client.get_labels()
        assert isinstance(labels, list)

        # Test query
        result = client.query('{service="test"}')
        assert "data" in result

    def test_logql_builder(self):
        """Test LogQL query builder."""
        from observability.logagg import LogQLBuilder

        query = (LogQLBuilder()
                 .select('{service="api"}')
                 .filter_regex('message', 'error')
                 .rate('5m')
                 .build())

        assert 'rate(' in query
        assert '5m' in query
        assert 'error' in query

    # =========================================================================
    # RUNBOOK TESTS
    # =========================================================================

    def test_runbook_creation_and_execution(self, runbook_manager, incident_manager):
        """Test creación y ejecución de runbook."""
        from observability.runbooks import Runbook, RunbookStep, RunbookType, IncidentSeverity

        # Crear runbook personalizado
        runbook = Runbook(
            runbook_id="test-runbook",
            title="Test Runbook",
            description="Test description",
            runbook_type=RunbookType.INCIDENT,
            severity="p2_high",
            steps=[
                RunbookStep(
                    step_id="step1",
                    title="Verify",
                    description="Verify the issue",
                    command="echo 'verifying'",
                    expected_output="verifying"
                ),
                RunbookStep(
                    step_id="step2",
                    title="Fix",
                    description="Apply fix",
                    command="echo 'fixing'",
                    expected_output="fixed",
                    requires_confirmation=True
                )
            ]
        )
        runbook_manager.create_runbook(runbook)

        # Crear incidente con runbook
        incident = incident_manager.create_incident(
            title="Test Incident",
            description="Test",
            severity=IncidentSeverity.P2_HIGH,
            runbook_id="test-runbook"
        )

        # Verificar runbook auto-iniciado
        assert incident.status.value == "investigating"
        assert incident.current_step_index == 0

        # Ejecutar paso 1
        assert incident_manager.execute_step(incident.incident_id, 0, "user1")
        assert incident.current_step_index == 1

        # Ejecutar paso 2 (requiere confirmación)
        assert incident_manager.execute_step(incident.incident_id, 1, "user1", confirmed=True)
        assert incident.current_step_index == 2

    def test_incident_lifecycle(self, incident_manager):
        """Test ciclo de vida completo de incidente."""
        from observability.runbooks import IncidentSeverity, IncidentStatus

        # Crear
        incident = incident_manager.create_incident(
            title="Test",
            description="Test",
            severity=IncidentSeverity.P2_HIGH
        )
        assert incident.status == IncidentStatus.OPEN

        # Reconocer
        incident_manager.acknowledge(incident.incident_id, "user1")
        assert incident_manager.get_incident(incident.incident_id).status == IncidentStatus.ACKNOWLEDGED

        # Resolver
        incident_manager.resolve(incident.incident_id, "user1", "Fixed")
        assert incident_manager.get_incident(incident.incident_id).status == IncidentStatus.RESOLVED

        # Cerrar
        incident_manager.close(incident.incident_id, "user1")
        assert incident_manager.get_incident(incident.incident_id).status == IncidentStatus.CLOSED

    def test_postmortem_creation(self, incident_manager):
        """Test creación de postmortem."""
        from observability.runbooks import IncidentSeverity

        incident = incident_manager.create_incident(
            title="Test Incident",
            description="Test",
            severity=IncidentSeverity.P2_HIGH
        )

        # Resolver primero
        incident_manager.resolve(incident.incident_id, "user1")

        # Crear postmortem
        postmortem = incident_manager.create_postmortem(incident.incident_id, "author1")

        assert postmortem is not None
        assert postmortem.incident_id == incident.incident_id
        assert postmortem.title == "Postmortem: Test Incident"

    # =========================================================================
    # INTEGRATION TESTS
    # =========================================================================

    def test_full_observability_stack_integration(self, temp_dir):
        """Test integración completa del stack de observabilidad."""
        from observability.metrics import get_registry, get_system_collector, get_paes_metrics, export_metrics
        from observability.slo import get_slo_manager
        from observability.runbooks import create_runbook_manager, create_incident_manager
        from observability.alerting import create_alert_manager_with_defaults
        from observability.dashboard import export_all_dashboards
        from observability.logging import configure_logging, get_structured_logger
        from observability.tracing import get_manual_tracer, get_spans, clear_spans
        from observability.logagg import create_log_shipper, create_loki_client

        # 1. Métricas
        registry = get_registry()
        system = get_system_collector()
        paes = get_paes_metrics()
        system.collect_once()
        output = export_metrics()
        assert "system_cpu_usage_percent" in output

        # 2. SLOs
        slo_manager = get_slo_manager()
        status = slo_manager.get_all_slo_status()
        assert len(status) > 0

        # 3. Runbooks
        runbook_manager = create_runbook_manager(str(temp_dir / "runbooks"))
        incident_manager = create_incident_manager(runbook_manager)
        assert len(runbook_manager.list_runbooks()) > 0

        # 4. Alerting
        alert_manager = create_alert_manager_with_defaults()
        from observability.alerting import Alert, AlertSeverity
        alert = Alert(name="Test", severity=AlertSeverity.P3_MEDIUM, message="Test")
        fired = alert_manager.fire_alert(alert)
        assert fired.alert_id is not None

        # 5. Dashboards
        dashboards = export_all_dashboards()
        assert len(dashboards) >= 4

        # 6. Logging
        configure_logging(level="INFO", format_json=True)
        logger = get_structured_logger("integration.test")
        logger.info("Integration test")

        # 7. Tracing
        clear_spans()
        tracer = get_manual_tracer()
        with tracer.start_span("integration_test"):
            pass
        spans = get_spans()
        assert len(spans) > 0

        # 8. Log aggregation
        shipper = create_log_shipper()
        client = create_loki_client()
        assert shipper is not None
        assert client is not None

        print("✅ Full observability stack integration test passed!")


class TestObservabilityCLI:
    """Tests para comandos CLI de observabilidad."""

    @pytest.fixture
    def cli(self):
        """CLI instance."""
        from installation.cli import InstallationCLI
        with tempfile.TemporaryDirectory() as tmpdir:
            yield InstallationCLI(db_dir=tmpdir)

    def test_metrics_commands(self, cli):
        """Test comandos de métricas."""
        # List
        result = cli.run(["metrics", "list"])
        assert result == 0

        # Export
        result = cli.run(["metrics", "export"])
        assert result == 0

    def test_slo_commands(self, cli):
        """Test comandos SLO."""
        result = cli.run(["slo", "list"])
        assert result == 0

        result = cli.run(["slo", "status"])
        assert result == 0

    def test_dashboard_commands(self, cli):
        """Test comandos dashboard."""
        result = cli.run(["dashboard", "list"])
        assert result == 0

        result = cli.run(["dashboard", "export", "cerebro-overview"])
        assert result == 0

    def test_runbook_commands(self, cli):
        """Test comandos runbook."""
        result = cli.run(["runbook", "list"])
        assert result == 0

        result = cli.run(["runbook", "incidents"])
        assert result == 0

    def test_alerting_commands(self, cli):
        """Test comandos alerting."""
        result = cli.run(["alerting", "list"])
        assert result == 0

        result = cli.run(["alerting", "rules"])
        assert result == 0

    def test_logging_commands(self, cli):
        """Test comandos logging."""
        result = cli.run(["logging", "levels"])
        assert result == 0

    def test_tracing_commands(self, cli):
        """Test comandos tracing."""
        result = cli.run(["tracing", "status"])
        assert result == 0

    def test_logagg_commands(self, cli):
        """Test comandos logagg."""
        result = cli.run(["logagg", "status"])
        assert result == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])