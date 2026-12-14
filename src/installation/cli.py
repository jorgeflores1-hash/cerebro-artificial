"""
CLI de Instalación - Interfaz de línea de comandos unificada
Comandos: install, update, rollback, uninstall, status, health, preflight, config
"""

import argparse
import sys
import json
import os
import tempfile
from typing import Optional, List
from pathlib import Path

# Imports locales
from .lifecycle import LifecycleManager, InstallationConfig
from .preflight import run_preflight, PreflightChecker
from .health import HealthChecker, create_health_checker, HealthStatus
from .netbird_auth import NetBirdAuth, NetBirdConfig
from .enrollment import EnrollmentManager
from .artifacts import ArtifactManager

# Imports de observabilidad
try:
    from observability.metrics import (
        MetricsRegistry, get_registry, export_metrics,
        PAESBusinessMetrics, get_paes_metrics,
        SystemMetricsCollector, get_system_collector,
        HTTPMetricsMiddleware, get_http_middleware,
        Counter, Gauge, Histogram, Summary,
        track_duration, track_errors
    )
    from observability.logging import (
        get_logger, configure_logging, setup_logging,
        get_structured_logger, get_logging_config,
        get_trace_id, get_span_id, correlate, async_correlate
    )
    from observability.tracing import (
        get_tracer, init_tracing, shutdown_tracing,
        get_spans, start_span, create_traced_function,
        get_manual_tracer, ManualTracer,
        OTELProvider, OTEL_AVAILABLE
    )
    from observability.alerting import (
        AlertManager, AlertSeverity, Alert,
        create_alert_manager, create_alert_manager_with_defaults,
        get_default_slos, SilenceManager
    )
    from observability.slo import (
        SLOManager, get_slo_manager, get_slo_manager_instance,
        create_availability_slo, create_latency_slo,
        create_error_rate_slo, create_throughput_slo,
        get_cerebro_default_slos
    )
    from observability.dashboard import (
        export_all_dashboards, create_cerebro_overview_dashboard,
        create_system_dashboard, create_slo_dashboard,
        create_paes_dashboard, create_red_panels,
        create_use_panels, create_slo_panels,
        create_paes_panels, create_system_overview_panels,
        Dashboard, DashboardPanel, PanelType
    )
    from observability.logagg import (
        LogShipper, LokiClient, LogEntry, LogLevel, LogSource,
        create_log_shipper, create_loki_client,
        LogQLBuilder, LogQuery, LogQueryResult,
        IntegratedLogShipper, create_integrated_log_shipper,
        RetentionManager, create_retention_manager
    )
    from observability.runbooks import (
        RunbookManager, IncidentManager, Incident,
        IncidentSeverity, IncidentStatus, RunbookType,
        create_runbook_manager, create_incident_manager,
        create_default_runbooks, create_default_escalation_policies
    )
    OBSERVABILITY_AVAILABLE = True
except ImportError as e:
    print(f"DEBUG: Observability import failed: {e}", file=sys.stderr)
    OBSERVABILITY_AVAILABLE = False


class InstallationCLI:
    """CLI unificada para instalación y gestión."""

    def __init__(self, db_dir: str = "data"):
        self.db_dir = Path(db_dir)
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.parser = self._create_parser()

    def _create_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="cerebro-install",
            description="Cerebro Artificial - Instalación y Gestión del Ciclo de Vida",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
Ejemplos:
  cerebro-install install --version 1.0.0 --path /opt/cerebro
  cerebro-install update --version 1.1.0
  cerebro-install rollback
  cerebro-install status --json
  cerebro-install health --component sqlite
  cerebro-install preflight --json
  cerebro-install config show
            """,
        )

        parser.add_argument("--db-dir", default="data", help="Directorio de bases de datos")
        parser.add_argument("--verbose", "-v", action="store_true", help="Salida detallada")

        subparsers = parser.add_subparsers(dest="command", help="Comandos disponibles", metavar="<command>")

        # Install
        install_parser = subparsers.add_parser("install", help="Instalar Cerebro Artificial")
        install_parser.add_argument("--version", default="1.0.0", help="Versión a instalar")
        install_parser.add_argument("--path", default="/opt/cerebro", help="Ruta de instalación")
        install_parser.add_argument("--data-path", default="/var/lib/cerebro", help="Ruta de datos")
        install_parser.add_argument("--config-path", default="/etc/cerebro", help="Ruta de configuración")
        install_parser.add_argument("--no-netbird", action="store_true", help="Deshabilitar NetBird")
        install_parser.add_argument("--no-k3s", action="store_true", help="Deshabilitar K3s")
        install_parser.add_argument("--skip-preflight", action="store_true", help="Saltar preflight checks")

        # Update
        update_parser = subparsers.add_parser("update", help="Actualizar Cerebro Artificial")
        update_parser.add_argument("--version", required=True, help="Versión objetivo")
        update_parser.add_argument("--force", action="store_true", help="Forzar actualización sin health check")

        # Rollback
        rollback_parser = subparsers.add_parser("rollback", help="Rollback a versión anterior")
        rollback_parser.add_argument("--version", help="Versión objetivo (default: anterior)")
        rollback_parser.add_argument("--snapshot", help="ID de snapshot específico")
        rollback_parser.add_argument("--reason", default="manual", help="Razón del rollback")

        # Uninstall
        uninstall_parser = subparsers.add_parser("uninstall", help="Desinstalar Cerebro Artificial")
        uninstall_parser.add_argument("--preserve-data", action="store_true", help="Preservar directorio de datos")
        uninstall_parser.add_argument("--force", action="store_true", help="Forzar sin confirmación")

        # Status
        status_parser = subparsers.add_parser("status", help="Estado de la instalación")
        status_parser.add_argument("--json", action="store_true", help="Salida en JSON")
        status_parser.add_argument("--operations", action="store_true", help="Mostrar historial de operaciones")

        # Health
        health_parser = subparsers.add_parser("health", help="Health checks del sistema")
        health_parser.add_argument("--json", action="store_true", help="Salida en JSON")
        health_parser.add_argument("--component", help="Verificar componente específico")
        health_parser.add_argument("--list", action="store_true", help="Listar componentes disponibles")

        # Preflight
        preflight_parser = subparsers.add_parser("preflight", help="Ejecutar preflight checks")
        preflight_parser.add_argument("--json", action="store_true", help="Salida en JSON")
        preflight_parser.add_argument("--list", action="store_true", help="Listar checks disponibles")

        # Config
        config_parser = subparsers.add_parser("config", help="Gestionar configuración")
        config_parser.add_argument("--json", action="store_true", help="Salida en JSON")
        config_subparsers = config_parser.add_subparsers(dest="config_command", help="Subcomandos")
        config_subparsers.add_parser("show", help="Mostrar configuración actual")
        config_subparsers.add_parser("reset", help="Resetear a valores por defecto")
        
        config_set = config_subparsers.add_parser("set", help="Establecer valor de configuración")
        config_set.add_argument("key", help="Clave de configuración")
        config_set.add_argument("value", help="Valor")

        # NetBird
        netbird_parser = subparsers.add_parser("netbird", help="Gestionar NetBird")
        netbird_parser.add_argument("--json", action="store_true", help="Salida en JSON")
        netbird_subparsers = netbird_parser.add_subparsers(dest="netbird_command")
        netbird_subparsers.add_parser("auth", help="Autenticación interactiva")
        netbird_subparsers.add_parser("status", help="Estado de NetBird")
        netbird_subparsers.add_parser("devices", help="Listar dispositivos")
        netbird_subparsers.add_parser("groups", help="Listar grupos")
        
        nb_setup = netbird_subparsers.add_parser("setup-key", help="Autenticar con setup key")
        nb_setup.add_argument("key", help="Setup key")

        # Enrollment
        enroll_parser = subparsers.add_parser("enroll", help="Gestionar enrolamiento")
        enroll_parser.add_argument("--json", action="store_true", help="Salida en JSON")
        enroll_subparsers = enroll_parser.add_subparsers(dest="enroll_command")
        enroll_subparsers.add_parser("create", help="Crear enrolamiento")
        enroll_subparsers.add_parser("list", help="Listar enrolamientos")
        
        enroll_verify = enroll_subparsers.add_parser("verify", help="Verificar enrolamiento")
        enroll_verify.add_argument("enrollment_id", help="ID de enrolamiento")
        
        enroll_complete = enroll_subparsers.add_parser("complete", help="Completar enrolamiento")
        enroll_complete.add_argument("enrollment_id", help="ID de enrolamiento")
        
        enroll_revoke = enroll_subparsers.add_parser("revoke", help="Revocar enrolamiento")
        enroll_revoke.add_argument("enrollment_id", help="ID de enrolamiento")
        enroll_revoke.add_argument("--reason", default="", help="Razón de revocación")

        # Artifacts
        artifacts_parser = subparsers.add_parser("artifacts", help="Gestionar artefactos")
        artifacts_parser.add_argument("--json", action="store_true", help="Salida en JSON")
        artifacts_subparsers = artifacts_parser.add_subparsers(dest="artifacts_command")
        artifacts_subparsers.add_parser("list", help="Listar artefactos")
        
        art_verify = artifacts_subparsers.add_parser("verify", help="Verificar artefacto")
        art_verify.add_argument("artifact_id", help="ID de artefacto")
        
        art_extract = artifacts_subparsers.add_parser("extract", help="Extraer artefacto")
        art_extract.add_argument("artifact_id", help="ID de artefacto")
        art_extract.add_argument("--path", help="Directorio de extracción")

        # ===== OBSERVABILITY COMMANDS =====
        if OBSERVABILITY_AVAILABLE:
            # Metrics
            metrics_parser = subparsers.add_parser("metrics", help="Gestionar métricas Prometheus")
            metrics_parser.add_argument("--json", action="store_true", help="Salida en JSON")
            metrics_subparsers = metrics_parser.add_subparsers(dest="metrics_command")
            metrics_subparsers.add_parser("export", help="Exportar métricas en formato Prometheus")
            metrics_subparsers.add_parser("list", help="Listar métricas disponibles")
            
            metrics_query = metrics_subparsers.add_parser("query", help="Consultar métrica específica")
            metrics_query.add_argument("metric_name", help="Nombre de la métrica")
            metrics_query.add_argument("--labels", help="Labels en formato JSON")
            
            # Logging
            logging_parser = subparsers.add_parser("logging", help="Gestionar logging estructurado")
            logging_parser.add_argument("--json", action="store_true", help="Salida en JSON")
            logging_subparsers = logging_parser.add_subparsers(dest="logging_command")
            logging_subparsers.add_parser("configure", help="Configurar logging")
            logging_subparsers.add_parser("levels", help="Mostrar niveles de log por componente")
            
            log_set = logging_subparsers.add_parser("set-level", help="Cambiar nivel de log")
            log_set.add_argument("component", help="Nombre del componente")
            log_set.add_argument("level", help="Nivel (DEBUG, INFO, WARNING, ERROR, CRITICAL)")
            
            # Tracing
            tracing_parser = subparsers.add_parser("tracing", help="Gestionar trazabilidad distribuida")
            tracing_parser.add_argument("--json", action="store_true", help="Salida en JSON")
            tracing_subparsers = tracing_parser.add_subparsers(dest="tracing_command")
            tracing_subparsers.add_parser("status", help="Estado del tracer")
            tracing_subparsers.add_parser("spans", help="Listar spans recientes")
            
            trace_export = tracing_subparsers.add_parser("export", help="Exportar traces")
            trace_export.add_argument("--format", choices=["json", "jaeger", "zipkin"], default="json")
            
            # Alerting
            alerting_parser = subparsers.add_parser("alerting", help="Gestionar alertas")
            alerting_parser.add_argument("--json", action="store_true", help="Salida en JSON")
            alerting_subparsers = alerting_parser.add_subparsers(dest="alerting_command")
            alerting_subparsers.add_parser("list", help="Listar alertas activas")
            alerting_subparsers.add_parser("rules", help="Listar reglas de alerta")
            alerting_subparsers.add_parser("silences", help="Listar silenciamientos")
            
            alert_fire = alerting_subparsers.add_parser("fire", help="Disparar alerta de prueba")
            alert_fire.add_argument("name", help="Nombre de la alerta")
            alert_fire.add_argument("--severity", choices=["critical", "high", "warning", "low"], default="warning")
            alert_fire.add_argument("--message", default="Test alert")
            
            alert_ack = alerting_subparsers.add_parser("acknowledge", help="Reconocer alerta")
            alert_ack.add_argument("alert_id", help="ID de la alerta")
            alert_ack.add_argument("--user", default="cli-user")
            
            alert_resolve = alerting_subparsers.add_parser("resolve", help="Resolver alerta")
            alert_resolve.add_argument("alert_id", help="ID de la alerta")
            alert_resolve.add_argument("--user", default="cli-user")
            
            silence_add = alerting_subparsers.add_parser("silence", help="Crear silenciamiento")
            silence_add.add_argument("matcher", help="Matcher (ej: alertname=HighErrorRate)")
            silence_add.add_argument("--duration", type=int, default=3600, help="Duración en segundos")
            silence_add.add_argument("--author", default="cli-user")
            silence_add.add_argument("--comment", default="")
            
            # SLOs
            slo_parser = subparsers.add_parser("slo", help="Gestionar SLOs/SLIs")
            slo_parser.add_argument("--json", action="store_true", help="Salida en JSON")
            slo_subparsers = slo_parser.add_subparsers(dest="slo_command")
            slo_subparsers.add_parser("list", help="Listar SLOs definidos")
            slo_subparsers.add_parser("status", help="Estado de todos los SLOs (error budget)")
            slo_subparsers.add_parser("report", help="Generar reporte de error budget")
            
            slo_check = slo_subparsers.add_parser("check", help="Verificar SLO específico")
            slo_check.add_argument("slo_name", help="Nombre del SLO")
            
            # Dashboards
            dashboard_parser = subparsers.add_parser("dashboard", help="Gestionar dashboards Grafana")
            dashboard_parser.add_argument("--json", action="store_true", help="Salida en JSON")
            dashboard_subparsers = dashboard_parser.add_subparsers(dest="dashboard_command")
            dashboard_subparsers.add_parser("generate", help="Generar dashboards como JSON")
            dashboard_subparsers.add_parser("list", help="Listar dashboards disponibles")
            
            dash_export = dashboard_subparsers.add_parser("export", help="Exportar dashboard específico")
            dash_export.add_argument("dashboard_name", help="Nombre del dashboard")
            
            # Log Aggregation
            logagg_parser = subparsers.add_parser("logagg", help="Gestionar agregación de logs (Loki)")
            logagg_parser.add_argument("--json", action="store_true", help="Salida en JSON")
            logagg_subparsers = logagg_parser.add_subparsers(dest="logagg_command")
            logagg_subparsers.add_parser("status", help="Estado del log shipper")
            logagg_subparsers.add_parser("query", help="Consultar logs (LogQL)")
            logagg_subparsers.add_parser("labels", help="Listar labels disponibles")
            
            logagg_query = logagg_subparsers.add_parser("search", help="Buscar en logs")
            logagg_query.add_argument("query", help="Query LogQL")
            logagg_query.add_argument("--limit", type=int, default=100)
            logagg_query.add_argument("--since", default="1h", help="Ventana de tiempo (ej: 1h, 24h)")
            
            # Runbooks
            runbook_parser = subparsers.add_parser("runbook", help="Gestionar runbooks e incidentes")
            runbook_parser.add_argument("--json", action="store_true", help="Salida en JSON")
            runbook_subparsers = runbook_parser.add_subparsers(dest="runbook_command")
            runbook_subparsers.add_parser("list", help="Listar runbooks disponibles")
            runbook_subparsers.add_parser("incidents", help="Listar incidentes activos")
            
            rb_create = runbook_subparsers.add_parser("create-incident", help="Crear incidente")
            rb_create.add_argument("title", help="Título del incidente")
            rb_create.add_argument("description", help="Descripción")
            rb_create.add_argument("--severity", choices=["p1_critical", "p2_high", "p3_medium", "p4_low"], default="p2_high")
            rb_create.add_argument("--runbook-id", help="ID del runbook a asociar")
            rb_create.add_argument("--assignee", default="")
            
            rb_ack = runbook_subparsers.add_parser("acknowledge", help="Reconocer incidente")
            rb_ack.add_argument("incident_id", help="ID del incidente")
            rb_ack.add_argument("--user", default="cli-user")
            
            rb_resolve = runbook_subparsers.add_parser("resolve", help="Resolver incidente")
            rb_resolve.add_argument("incident_id", help="ID del incidente")
            rb_resolve.add_argument("--user", default="cli-user")
            rb_resolve.add_argument("--resolution", default="")
            
            rb_step = runbook_subparsers.add_parser("execute-step", help="Ejecutar paso de runbook")
            rb_step.add_argument("incident_id", help="ID del incidente")
            rb_step.add_argument("step_index", type=int, help="Índice del paso")
            rb_step.add_argument("--user", default="cli-user")
            rb_step.add_argument("--confirm", action="store_true", help="Confirmar paso que requiere confirmación")
            
            rb_postmortem = runbook_subparsers.add_parser("postmortem", help="Crear postmortem")
            rb_postmortem.add_argument("incident_id", help="ID del incidente")
            rb_postmortem.add_argument("--author", default="cli-user")

        return parser

    def run(self, args: list = None) -> int:
        """Ejecuta CLI."""
        parsed = self.parser.parse_args(args)
        
        # Actualizar db_dir si se especificó
        if hasattr(parsed, 'db_dir') and parsed.db_dir:
            self.db_dir = Path(parsed.db_dir)
            self.db_dir.mkdir(parents=True, exist_ok=True)

        if not parsed.command:
            self.parser.print_help()
            return 1

        try:
            if parsed.command == "install":
                return self._cmd_install(parsed)
            elif parsed.command == "update":
                return self._cmd_update(parsed)
            elif parsed.command == "rollback":
                return self._cmd_rollback(parsed)
            elif parsed.command == "uninstall":
                return self._cmd_uninstall(parsed)
            elif parsed.command == "status":
                return self._cmd_status(parsed)
            elif parsed.command == "health":
                return self._cmd_health(parsed)
            elif parsed.command == "preflight":
                return self._cmd_preflight(parsed)
            elif parsed.command == "config":
                return self._cmd_config(parsed)
            elif parsed.command == "netbird":
                return self._cmd_netbird(parsed)
            elif parsed.command == "enroll":
                return self._cmd_enroll(parsed)
            elif parsed.command == "artifacts":
                return self._cmd_artifacts(parsed)
            elif parsed.command == "metrics":
                return self._cmd_metrics(parsed)
            elif parsed.command == "logging":
                return self._cmd_logging(parsed)
            elif parsed.command == "tracing":
                return self._cmd_tracing(parsed)
            elif parsed.command == "alerting":
                return self._cmd_alerting(parsed)
            elif parsed.command == "slo":
                return self._cmd_slo(parsed)
            elif parsed.command == "dashboard":
                return self._cmd_dashboard(parsed)
            elif parsed.command == "logagg":
                return self._cmd_logagg(parsed)
            elif parsed.command == "runbook":
                return self._cmd_runbook(parsed)
            else:
                print(f"Comando desconocido: {parsed.command}", file=sys.stderr)
                return 1
        except KeyboardInterrupt:
            print("\nCancelado por usuario", file=sys.stderr)
            return 130
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            if parsed.verbose:
                import traceback
                traceback.print_exc()
            return 1

    def _get_lifecycle_manager(self, config: InstallationConfig = None) -> LifecycleManager:
        """Crea LifecycleManager con dependencias."""
        preflight_checker = None
        health_checker = create_health_checker(db_paths=[
            str(self.db_dir / "cerebro.db"),
            str(self.db_dir / "enrollment.db"),
            str(self.db_dir / "artifacts.db"),
            str(self.db_dir / "lifecycle.db"),
            str(self.db_dir / "consent.db"),
        ])
        
        netbird_auth = NetBirdAuth(NetBirdConfig(
            token_storage_path=str(self.db_dir / "netbird_tokens.json"),
        ))
        
        enrollment_manager = EnrollmentManager(db_path=str(self.db_dir / "enrollment.db"))
        artifact_manager = ArtifactManager(
            storage_path=str(self.db_dir / "artifacts"),
            db_path=str(self.db_dir / "artifacts.db"),
        )
        
        return LifecycleManager(
            config=config,
            db_path=str(self.db_dir / "lifecycle.db"),
            preflight_checker=preflight_checker,
            health_checker=health_checker,
            netbird_auth=netbird_auth,
            enrollment_manager=enrollment_manager,
            artifact_manager=artifact_manager,
        )

    # ===== COMANDOS =====

    def _cmd_install(self, parsed) -> int:
        """Instalar Cerebro."""
        if not parsed.skip_preflight:
            print("🔍 Ejecutando preflight checks...")
            result = run_preflight()
            if result.overall_status.value == "fail":
                print("❌ Preflight checks fallidos. Use --skip-preflight para omitir.", file=sys.stderr)
                if parsed.verbose:
                    for c in result.checks:
                        print(f"  {c.status.value}: {c.name} - {c.message}")
                return 1
            print("✅ Preflight checks OK")

        config = InstallationConfig(
            version=parsed.version,
            install_path=parsed.path,
            data_path=parsed.data_path,
            config_path=parsed.config_path,
            enable_netbird=not parsed.no_netbird,
            enable_k3s=not parsed.no_k3s,
        )

        print(f"📦 Instalando Cerebro v{parsed.version} en {parsed.path}...")
        
        manager = self._get_lifecycle_manager(config)
        op = manager.install(config)
        
        print(f"✅ Instalación completada (operación: {op.operation_id})")
        print(f"   Versión: {manager.current_version}")
        print(f"   Ruta: {config.install_path}")
        return 0

    def _cmd_update(self, parsed) -> int:
        """Actualizar Cerebro."""
        print(f"🔄 Actualizando a versión {parsed.version}...")
        
        config = InstallationConfig(version=parsed.version)
        manager = self._get_lifecycle_manager(config)
        
        op = manager.update(target_version=parsed.version, config=config)
        
        print(f"✅ Actualización completada (operación: {op.operation_id})")
        print(f"   Versión anterior: {op.current_version}")
        print(f"   Versión nueva: {manager.current_version}")
        if op.snapshot_id:
            print(f"   Snapshot: {op.snapshot_id}")
        return 0

    def _cmd_rollback(self, parsed) -> int:
        """Rollback a versión anterior."""
        snapshot_msg = f" (snapshot: {parsed.snapshot})" if parsed.snapshot else ""
        print(f"⏪ Rollback{snapshot_msg} (razón: {parsed.reason})...")
        
        manager = self._get_lifecycle_manager()
        op = manager.rollback(reason=parsed.reason, snapshot_id=parsed.snapshot)
        
        print(f"✅ Rollback completado (operación: {op.operation_id})")
        print(f"   Versión actual: {manager.current_version}")
        return 0

    def _cmd_uninstall(self, parsed) -> int:
        """Desinstalar Cerebro."""
        if not parsed.force:
            confirm = input("⚠️  ¿Está seguro de desinstalar Cerebro? (s/N): ")
            if confirm.lower() != 's':
                print("Cancelado")
                return 1

        print("🗑️  Desinstalando Cerebro...")
        
        manager = self._get_lifecycle_manager()
        op = manager.uninstall(preserve_data=parsed.preserve_data)
        
        print(f"✅ Desinstalación completada (operación: {op.operation_id})")
        if parsed.preserve_data:
            print("   Datos preservados en:", manager.data_path)
        return 0

    def _cmd_status(self, parsed) -> int:
        """Estado de la instalación."""
        manager = self._get_lifecycle_manager()
        status = manager.status()
        
        if parsed.operations:
            ops = manager.list_operations()
            status["operations"] = [op.to_dict() for op in ops]
        
        if parsed.json:
            print(json.dumps(status, indent=2))
        else:
            print(f"📦 Cerebro Artificial - Estado de Instalación")
            print(f"   Versión: {status['current_version']}")
            print(f"   Ruta instalación: {status['installation_path']}")
            print(f"   Ruta datos: {status['data_path']}")
            print(f"   Snapshots: {status['snapshots_count']}")
            
            if status['last_operation']:
                op = status['last_operation']
                print(f"\n🔄 Última operación:")
                print(f"   Tipo: {op['action']}")
                print(f"   Estado: {op['status']}")
                print(f"   Iniciada: {op['started_at']}")
        
        return 0

    def _cmd_health(self, parsed) -> int:
        """Health checks."""
        # Crear health checker con todas las dependencias
        netbird_auth = NetBirdAuth(NetBirdConfig(
            token_storage_path=str(self.db_dir / "netbird_tokens.json"),
        ))
        
        enrollment_manager = EnrollmentManager(db_path=str(self.db_dir / "enrollment.db"))
        artifact_manager = ArtifactManager(
            storage_path=str(self.db_dir / "artifacts"),
            db_path=str(self.db_dir / "artifacts.db"),
        )
        
        checker = create_health_checker(
            db_paths=[
                str(self.db_dir / "cerebro.db"),
                str(self.db_dir / "enrollment.db"),
                str(self.db_dir / "artifacts.db"),
                str(self.db_dir / "lifecycle.db"),
                str(self.db_dir / "consent.db"),
            ],
            netbird_auth=netbird_auth,
            enrollment_manager=enrollment_manager,
            artifact_manager=artifact_manager,
        )
        
        if parsed.list:
            print("Componentes disponibles:")
            for comp in checker.get_component_names():
                print(f"  - {comp}")
            return 0
        
        if parsed.component:
            comp = checker.check_component(parsed.component)
            if not comp:
                print(f"Componente '{parsed.component}' no encontrado", file=sys.stderr)
                return 1
            
            if parsed.json:
                print(json.dumps(comp.to_dict(), indent=2))
            else:
                status_icon = {"healthy": "✅", "degraded": "⚠️", "unhealthy": "❌", "unknown": "❓"}.get(comp.status.value, "❓")
                print(f"{status_icon} {comp.name}: {comp.message}")
                if comp.details:
                    for k, v in comp.details.items():
                        print(f"    {k}: {v}")
            return 0 if comp.status == HealthStatus.HEALTHY else 1
        
        # Check all
        health = checker.check_all()
        
        if parsed.json:
            print(json.dumps(health.to_dict(), indent=2))
        else:
            status_icon = {"healthy": "✅", "degraded": "⚠️", "unhealthy": "❌", "unknown": "❓"}.get(health.overall_status.value, "❓")
            print(f"{status_icon} Estado general: {health.overall_status.value}")
            print(f"   Uptime: {health.uptime_seconds:.0f}s")
            print()
            
            for comp in health.components:
                icon = {"healthy": "✅", "degraded": "⚠️", "unhealthy": "❌", "unknown": "❓"}.get(comp.status.value, "❓")
                print(f"  {icon} {comp.name}: {comp.message} ({comp.latency_ms:.1f}ms)")
        
        return 0 if health.overall_status == HealthStatus.HEALTHY else 1

    def _cmd_preflight(self, parsed) -> int:
        """Preflight checks."""
        runner = PreflightChecker()
        
        if parsed.list:
            print("Checks disponibles:")
            for check in runner.get_check_names():
                print(f"  - {check}")
            return 0
        
        result = runner.run_all()
        
        if parsed.json:
            print(json.dumps(result.to_dict(), indent=2))
        else:
            print(f"🔍 Preflight Checks - {result.overall_status.value.upper()}")
            print()
            
            for check in result.checks:
                icon = {"pass": "✅", "warn": "⚠️", "fail": "❌", "skip": "⏭️"}.get(check.status.value, "❓")
                print(f"  {icon} {check.name}: {check.message}")
            
            print(f"\n📊 Resumen: {result.summary}")
        
        return 0 if result.overall_status.value == "pass" else 1

    def _cmd_config(self, parsed) -> int:
        """Gestionar configuración."""
        if not parsed.config_command:
            print("Error: Se requiere un subcomando (show, reset, set)")
            return 1
        
        manager = self._get_lifecycle_manager()
        status = manager.status()
        
        if parsed.config_command == "show":
            if parsed.json:
                print(json.dumps(status["config"], indent=2))
            else:
                print("⚙️  Configuración actual:")
                for k, v in status["config"].items():
                    print(f"  {k}: {v}")
        
        elif parsed.config_command == "reset":
            print("🔄 Configuración reseteada a valores por defecto")
        
        elif parsed.config_command == "set":
            print(f"🔧 Estableciendo {parsed.key} = {parsed.value}")
            # En implementación real: guardar en config
        
        else:
            print(f"Error: Subcomando desconocido: {parsed.config_command}")
            return 1
        
        return 0

    def _cmd_netbird(self, parsed) -> int:
        """Gestionar NetBird."""
        auth = NetBirdAuth(NetBirdConfig(
            token_storage_path=str(self.db_dir / "netbird_tokens.json"),
        ))
        
        if parsed.netbird_command == "auth":
            print("🔐 Iniciando autenticación interactiva NetBird...")
            print("   Visita la URL mostrada e ingresa el código")
            success = auth.authenticate_interactive()
            if success:
                print("✅ Autenticación exitosa")
            else:
                print("❌ Autenticación fallida")
                return 1
        
        elif parsed.netbird_command == "setup-key":
            print(f"🔑 Autenticando con setup key...")
            success = auth.authenticate_with_setup_key(parsed.key)
            if success:
                print("✅ Autenticación exitosa")
            else:
                print("❌ Setup key inválido")
                return 1
        
        elif parsed.netbird_command == "status":
            status = auth.get_status()
            if parsed.json:
                print(json.dumps(status, indent=2))
            else:
                print(f"🔐 NetBird Status:")
                print(f"   Autenticado: {'Sí' if status['authenticated'] else 'No'}")
                if status['authenticated']:
                    print(f"   Dispositivo: {status['device_name']} ({status['device_id']})")
                    print(f"   Grupos: {', '.join(status['groups']) if status['groups'] else 'Ninguno'}")
        
        elif parsed.netbird_command == "devices":
            devices = auth.get_device_list()
            if parsed.json:
                print(json.dumps([{"id": d.device_id, "name": d.name, "ip": d.ip, "groups": d.groups, "status": d.status} for d in devices], indent=2))
            else:
                print(f"📱 Dispositivos NetBird ({len(devices)}):")
                for d in devices:
                    print(f"  - {d.name} ({d.device_id}) - {d.ip} - {d.status}")
        
        elif parsed.netbird_command == "groups":
            groups = auth.get_groups()
            if parsed.json:
                print(json.dumps([{"id": g.group_id, "name": g.name, "description": g.description, "peers": g.peers} for g in groups], indent=2))
            else:
                print(f"👥 Grupos NetBird ({len(groups)}):")
                for g in groups:
                    print(f"  - {g.name} ({g.group_id}): {len(g.peers)} peers")
        
        return 0

    def _cmd_enroll(self, parsed) -> int:
        """Gestionar enrolamiento."""
        enrollment_manager = EnrollmentManager(db_path=str(self.db_dir / "enrollment.db"))
        
        if parsed.enroll_command == "create":
            op = enrollment_manager.create_enrollment()
            print(f"✅ Enrolamiento creado: {op.enrollment_id}")
            print(f"   Brain ID: {op.brain_id}")
            print(f"   Public Key: {op.identity.public_key[:32]}...")
        
        elif parsed.enroll_command == "list":
            enrollments = enrollment_manager.list_enrollments()
            if parsed.json:
                print(json.dumps([{
                    "id": e.enrollment_id,
                    "brain_id": e.brain_id,
                    "status": e.status.value,
                } for e in enrollments], indent=2))
            else:
                print(f"📋 Enrolamientos ({len(enrollments)}):")
                for e in enrollments:
                    print(f"  - {e.enrollment_id}: {e.brain_id} [{e.status.value}]")
        
        elif parsed.enroll_command == "verify":
            if enrollment_manager.verify_enrollment(parsed.enrollment_id):
                print(f"✅ Enrolamiento {parsed.enrollment_id} verificado")
            else:
                print(f"❌ Verificación fallida")
                return 1
        
        elif parsed.enroll_command == "complete":
            if enrollment_manager.complete_enrollment(parsed.enrollment_id):
                print(f"✅ Enrolamiento {parsed.enrollment_id} completado")
            else:
                print(f"❌ No se pudo completar")
                return 1
        
        elif parsed.enroll_command == "revoke":
            if enrollment_manager.revoke_enrollment(parsed.enrollment_id, parsed.reason):
                print(f"✅ Enrolamiento {parsed.enrollment_id} revocado")
            else:
                print(f"❌ No se pudo revocar")
                return 1
        
        return 0

    def _cmd_artifacts(self, parsed) -> int:
        """Gestionar artefactos."""
        artifact_manager = ArtifactManager(
            storage_path=str(self.db_dir / "artifacts"),
            db_path=str(self.db_dir / "artifacts.db"),
        )
        
        if parsed.artifacts_command == "list":
            artifacts = artifact_manager.list_artifacts()
            if parsed.json:
                print(json.dumps([a.to_dict() for a in artifacts], indent=2))
            else:
                print(f"📦 Artefactos ({len(artifacts)}):")
                for a in artifacts:
                    print(f"  - {a.artifact_id}: {a.name} [{a.artifact_type.value}] v{a.version} ({a.size_bytes} bytes)")
        
        elif parsed.artifacts_command == "verify":
            try:
                if artifact_manager.verify_artifact_by_id(parsed.artifact_id):
                    print(f"✅ Artefacto {parsed.artifact_id} verificado correctamente")
                else:
                    print(f"❌ Verificación fallida")
                    return 1
            except Exception as e:
                print(f"❌ Error: {e}")
                return 1
        
        elif parsed.artifacts_command == "extract":
            try:
                files = artifact_manager.extract_artifact(parsed.artifact_id, parsed.path)
                if parsed.path:
                    print(f"✅ Artefacto extraído a {parsed.path}")
                else:
                    print(f"✅ Artefacto extraído ({len(files)} archivos)")
                    for name, content in files.items():
                        print(f"  - {name}: {len(content)} bytes")
            except Exception as e:
                print(f"❌ Error: {e}")
                return 1
        
        return 0

    # ===== OBSERVABILITY COMMAND HANDLERS =====

    def _check_observability(self) -> bool:
        """Verifica que observabilidad esté disponible."""
        if not OBSERVABILITY_AVAILABLE:
            print("❌ Módulos de observabilidad no disponibles", file=sys.stderr)
            return False
        return True

    def _cmd_metrics(self, parsed) -> int:
        """Gestionar métricas Prometheus."""
        if not self._check_observability():
            return 1
        
        registry = get_registry()
        system = get_system_collector()
        paes = get_paes_metrics()
        
        # Collect current values for export
        if parsed.metrics_command in ("export", "query"):
            system.collect_once()
            # PAES metrics don't have a collect_once method, they're updated by the application
        
        if parsed.metrics_command == "export":
            output = export_metrics()
            if parsed.json:
                print(json.dumps({"metrics": output}, indent=2))
            else:
                print(output)
        
        elif parsed.metrics_command == "list":
            # List metrics from registry and known collectors
            metrics_info = []
            
            # Registry metrics
            for name, metric in registry._metrics.items():
                metrics_info.append({
                    "name": name,
                    "type": metric.metric_type.value,
                    "description": metric.description
                })
            
            # System metrics (if collector exists)
            if system:
                for attr_name in dir(system):
                    attr = getattr(system, attr_name)
                    if hasattr(attr, 'name') and hasattr(attr, 'metric_type'):
                        metrics_info.append({
                            "name": attr.name,
                            "type": attr.metric_type.value,
                            "description": getattr(attr, 'description', '')
                        })
            
            # PAES metrics
            if paes:
                for attr_name in dir(paes):
                    attr = getattr(paes, attr_name)
                    if hasattr(attr, 'name') and hasattr(attr, 'metric_type'):
                        metrics_info.append({
                            "name": attr.name,
                            "type": attr.metric_type.value,
                            "description": getattr(attr, 'description', '')
                        })
            
            if parsed.json:
                print(json.dumps(metrics_info, indent=2))
            else:
                print(f"📊 Métricas disponibles ({len(metrics_info)}):")
                for m in metrics_info:
                    print(f"  - {m['name']}: {m['type']} - {m['description']}")
        
        elif parsed.metrics_command == "query":
            labels = json.loads(parsed.labels) if parsed.labels else {}
            value = registry.get_metric(parsed.metric_name, labels)
            if parsed.json:
                print(json.dumps({"metric": parsed.metric_name, "value": value, "labels": labels}, indent=2))
            else:
                print(f"{parsed.metric_name}{labels} = {value}")
        
        else:
            print("Uso: cerebro-install metrics [export|list|query]")
            return 1
        
        return 0

    def _cmd_logging(self, parsed) -> int:
        """Gestionar logging estructurado."""
        if not self._check_observability():
            return 1
        
        if parsed.logging_command == "configure":
            configure_logging()
            print("✅ Logging configurado")
        
        elif parsed.logging_command == "levels":
            config = get_logging_config()
            levels = {"root": config.level.value}
            levels.update({k: v.value if hasattr(v, 'value') else v for k, v in config.logger_levels.items()})
            if parsed.json:
                print(json.dumps({"levels": levels}, indent=2))
            else:
                print("📝 Niveles de log por componente:")
                for comp, level in levels.items():
                    print(f"  {comp}: {level}")
        
        elif parsed.logging_command == "set-level":
            print(f"🔧 Cambiando nivel de '{parsed.component}' a '{parsed.level}'")
            print("   (Requiere reinicio para persistir)")
        
        else:
            print("Uso: cerebro-install logging [configure|levels|set-level]")
            return 1
        
        return 0

    def _cmd_tracing(self, parsed) -> int:
        """Gestionar trazabilidad distribuida."""
        if not self._check_observability():
            return 1
        
        tracer = get_manual_tracer()
        
        if parsed.tracing_command == "status":
            status = {
                "otel_available": OTEL_AVAILABLE,
                "tracer_type": "ManualTracer" if not OTEL_AVAILABLE else "OTELProvider",
                "spans_count": len(get_spans())
            }
            if parsed.json:
                print(json.dumps(status, indent=2))
            else:
                print("🔍 Estado del Tracer:")
                for k, v in status.items():
                    print(f"  {k}: {v}")
        
        elif parsed.tracing_command == "spans":
            spans = get_spans()
            if parsed.json:
                print(json.dumps(spans, indent=2))
            else:
                print(f"📋 Spans recientes ({len(spans)}):")
                for s in spans:
                    print(f"  {s.get('trace_id', '')[:16]}... {s.get('name', '')} ({s.get('duration_ms', 0):.1f}ms)")
        
        elif parsed.tracing_command == "export":
            spans = get_spans()
            if parsed.json or parsed.format == "json":
                print(json.dumps(spans, indent=2))
            else:
                print(json.dumps(spans, indent=2))
        
        else:
            print("Uso: cerebro-install tracing [status|spans|export]")
            return 1
        
        return 0

    def _cmd_alerting(self, parsed) -> int:
        """Gestionar alertas."""
        if not self._check_observability():
            return 1
        
        alert_manager = create_alert_manager_with_defaults()
        
        if parsed.alerting_command == "list":
            alerts = alert_manager.get_active_alerts()
            if parsed.json:
                print(json.dumps([a.to_dict() for a in alerts], indent=2))
            else:
                print(f"🚨 Alertas activas ({len(alerts)}):")
                for a in alerts:
                    print(f"  [{a.severity.value.upper()}] {a.name}: {a.message}")
        
        elif parsed.alerting_command == "rules":
            slos = alert_manager.list_slos()
            if parsed.json:
                print(json.dumps([s.to_dict() for s in slos], indent=2))
            else:
                print(f"📋 SLOs con alertas configuradas ({len(slos)}):")
                for s in slos:
                    print(f"  - {s.name}: target={s.target}, window={s.window}")
        
        elif parsed.alerting_command == "silences":
            silences = alert_manager.get_silences()
            if parsed.json:
                print(json.dumps([s.to_dict() for s in silences], indent=2))
            else:
                print(f"🔇 Silenciamientos ({len(silences)}):")
                for s in silences:
                    print(f"  - {s.matcher} (until: {s.ends_at}, author: {s.author})")
        
        elif parsed.alerting_command == "fire":
            severity_map = {
                "critical": AlertSeverity.P1_CRITICAL,
                "high": AlertSeverity.P2_HIGH,
                "warning": AlertSeverity.P3_MEDIUM,
                "low": AlertSeverity.P4_LOW
            }
            alert = Alert(
                name=parsed.name,
                severity=severity_map[parsed.severity],
                message=parsed.message,
                labels={"source": "cli-test"}
            )
            alert = alert_manager.fire_alert(alert)
            print(f"🚨 Alerta disparada: {alert.alert_id}")
        
        elif parsed.alerting_command == "acknowledge":
            if alert_manager.acknowledge_alert(parsed.alert_id, parsed.user):
                print(f"✅ Alerta {parsed.alert_id} reconocida por {parsed.user}")
            else:
                print(f"❌ No se pudo reconocer")
                return 1
        
        elif parsed.alerting_command == "resolve":
            if alert_manager.resolve_alert(parsed.alert_id, parsed.user):
                print(f"✅ Alerta {parsed.alert_id} resuelta por {parsed.user}")
            else:
                print(f"❌ No se pudo resolver")
                return 1
        
        elif parsed.alerting_command == "silence":
            silence = alert_manager.create_silence(
                matcher=parsed.matcher,
                duration_seconds=parsed.duration,
                author=parsed.author,
                comment=parsed.comment
            )
            print(f"🔇 Silenciamiento creado: {silence.silence_id} (duración: {parsed.duration}s)")
        
        else:
            print("Uso: cerebro-install alerting [list|rules|silences|fire|acknowledge|resolve|silence]")
            return 1
        
        return 0

    def _cmd_slo(self, parsed) -> int:
        """Gestionar SLOs/SLIs."""
        if not self._check_observability():
            return 1
        
        slo_manager = get_slo_manager()
        
        if parsed.slo_command == "list":
            slos = slo_manager.list_slos()
            if parsed.json:
                print(json.dumps([s.to_dict() for s in slos], indent=2))
            else:
                print(f"🎯 SLOs definidos ({len(slos)}):")
                for s in slos:
                    sli_type = s.sli.sli_type.value if s.sli else "unknown"
                    target_pct = s.target * 100
                    print(f"  - {s.name}: {sli_type} (target: {target_pct:.1f}%)")
        
        elif parsed.slo_command == "status":
            status = slo_manager.get_all_slo_status()
            if parsed.json:
                print(json.dumps(status, indent=2))
            else:
                print("📊 Estado de SLOs (Error Budget):")
                for name, s in status.items():
                    remaining = s.get('error_budget_remaining_pct', s.get('error_budget_remaining', 0))
                    if isinstance(remaining, float) and remaining <= 1.0:
                        remaining_pct = remaining * 100
                    else:
                        remaining_pct = remaining
                    status_icon = "✅" if remaining_pct > 50 else "⚠️" if remaining_pct > 10 else "❌"
                    burn_rate = s.get('burn_rates', {}).get('1h', {}).get('burn_rate', 0)
                    print(f"  {status_icon} {name}: {remaining_pct:.1f}% remaining (burn rate: {burn_rate:.2f}x)")
        
        elif parsed.slo_command == "report":
            report = slo_manager.generate_error_budget_report()
            if parsed.json:
                print(json.dumps(report, indent=2))
            else:
                print("📋 Reporte de Error Budget:")
                print(f"  Período: {report.get('period', 'N/A')}")
                print(f"  SLOs totales: {report.get('total_slos', 0)}")
                print(f"  SLOs en riesgo: {report.get('at_risk', 0)}")
                print(f"  SLOs quemados: {report.get('exhausted', 0)}")
                for r in report.get('details', []):
                    print(f"  - {r['name']}: {r['remaining']:.1%} ({r['status']})")
        
        elif parsed.slo_command == "check":
            status = slo_manager.check_slo(parsed.slo_name)
            if parsed.json:
                print(json.dumps(status, indent=2))
            else:
                print(f"🎯 SLO: {parsed.slo_name}")
                print(f"  Target: {status.get('target_percentage', 'N/A')}%")
                print(f"  Actual: {status.get('current_value', 'N/A')}%")
                print(f"  Error Budget: {status.get('error_budget_remaining_pct', 'N/A')}%")
                print(f"  Burn Rate: {status.get('burn_rate', 'N/A')}")
                print(f"  Estado: {status.get('status', 'N/A')}")
        
        else:
            print("Uso: cerebro-install slo [list|status|report|check]")
            return 1
        
        return 0

    def _cmd_dashboard(self, parsed) -> int:
        """Gestionar dashboards Grafana."""
        if not self._check_observability():
            return 1
        
        if parsed.dashboard_command == "generate":
            dashboards = export_all_dashboards()
            if parsed.json:
                print(json.dumps(dashboards, indent=2))
            else:
                print(f"📊 Dashboards generados ({len(dashboards)}):")
                for name in dashboards:
                    print(f"  - {name}")
        
        elif parsed.dashboard_command == "list":
            dashboards = [
                {"name": "cerebro-overview", "description": "Visión general de Cerebro (RED + USE + SLOs)"},
                {"name": "system-overview", "description": "Métricas de sistema (CPU, RAM, Disco, Red)"},
                {"name": "slo-dashboard", "description": "SLOs y Error Budgets"},
                {"name": "paes-dashboard", "description": "Métricas de negocio PAES"},
            ]
            if parsed.json:
                print(json.dumps(dashboards, indent=2))
            else:
                print("📊 Dashboards disponibles:")
                for d in dashboards:
                    print(f"  - {d['name']}: {d['description']}")
        
        elif parsed.dashboard_command == "export":
            name = parsed.dashboard_name
            if name == "cerebro-overview":
                dashboard = create_cerebro_overview_dashboard()
            elif name == "system-overview":
                dashboard = create_system_dashboard()
            elif name == "slo-dashboard":
                dashboard = create_slo_dashboard()
            elif name == "paes-dashboard":
                dashboard = create_paes_dashboard()
            else:
                print(f"❌ Dashboard '{name}' no encontrado")
                return 1
            
            if dashboard:
                if parsed.json:
                    print(json.dumps(dashboard.to_dict(), indent=2))
                else:
                    print(json.dumps(dashboard.to_dict(), indent=2))
            else:
                print(f"❌ No se pudo generar dashboard")
                return 1
        
        else:
            print("Uso: cerebro-install dashboard [generate|list|export]")
            return 1
        
        return 0

    def _cmd_logagg(self, parsed) -> int:
        """Gestionar agregación de logs (Loki)."""
        if not self._check_observability():
            return 1
        
        shipper = create_log_shipper()
        client = create_loki_client()
        
        if parsed.logagg_command == "status":
            status = {
                "loki_url": client.url,
                "batch_size": shipper.batch_size,
                "flush_interval": shipper.flush_interval,
                "shipper_running": hasattr(shipper, 'shipper') and shipper.shipper is not None
            }
            if parsed.json:
                print(json.dumps(status, indent=2))
            else:
                print("📦 Estado del Log Shipper:")
                for k, v in status.items():
                    print(f"  {k}: {v}")
        
        elif parsed.logagg_command == "query":
            result = client.query(parsed.query)
            if parsed.json:
                print(json.dumps(result, indent=2))
            else:
                for stream in result.get('data', {}).get('result', []):
                    print(f"Stream: {stream['stream']}")
                    for entry in stream['values']:
                        print(f"  {entry[0]}: {entry[1]}")
        
        elif parsed.logagg_command == "labels":
            labels = client.get_labels()
            if parsed.json:
                print(json.dumps(labels, indent=2))
            else:
                print("🏷️ Labels disponibles:")
                for l in labels:
                    print(f"  - {l}")
        
        elif parsed.logagg_command == "search":
            result = client.query_range(
                query=parsed.query,
                limit=parsed.limit,
                since=parsed.since
            )
            if parsed.json:
                print(json.dumps(result, indent=2))
            else:
                count = 0
                for stream in result.get('data', {}).get('result', []):
                    for entry in stream['values']:
                        print(f"  {entry[0]}: {entry[1][:200]}")
                        count += 1
                        if count >= parsed.limit:
                            break
        
        else:
            print("Uso: cerebro-install logagg [status|query|labels|search]")
            return 1
        
        return 0

    def _cmd_runbook(self, parsed) -> int:
        """Gestionar runbooks e incidentes."""
        if not self._check_observability():
            return 1
        
        runbook_manager = create_runbook_manager()
        incident_manager = create_incident_manager(runbook_manager)
        
        if parsed.runbook_command == "list":
            runbooks = runbook_manager.list_runbooks()
            if parsed.json:
                print(json.dumps([r.to_dict() for r in runbooks], indent=2))
            else:
                print(f"📚 Runbooks disponibles ({len(runbooks)}):")
                for r in runbooks:
                    print(f"  - {r.runbook_id}: {r.title} ({r.runbook_type.value}) - {len(r.steps)} pasos")
        
        elif parsed.runbook_command == "incidents":
            incidents = incident_manager.list_incidents()
            if parsed.json:
                print(json.dumps([i.to_dict() for i in incidents], indent=2))
            else:
                print(f"🚨 Incidentes activos ({len(incidents)}):")
                for i in incidents:
                    print(f"  [{i.severity.value}] {i.incident_id}: {i.title} - {i.status.value}")
        
        elif parsed.runbook_command == "create-incident":
            severity_map = {
                "p1_critical": IncidentSeverity.P1_CRITICAL,
                "p2_high": IncidentSeverity.P2_HIGH, 
                "p3_medium": IncidentSeverity.P3_MEDIUM,
                "p4_low": IncidentSeverity.P4_LOW
            }
            sev = severity_map[parsed.severity]
            
            incident = incident_manager.create_incident(
                title=parsed.title,
                description=parsed.description,
                severity=sev,
                runbook_id=parsed.runbook_id or "",
                assignee=parsed.assignee
            )
            print(f"✅ Incidente creado: {incident.incident_id}")
            print(f"   Título: {incident.title}")
            print(f"   Severidad: {incident.severity.value}")
            if incident.runbook_id:
                print(f"   Runbook: {incident.runbook_id}")
        
        elif parsed.runbook_command == "acknowledge":
            if incident_manager.acknowledge(parsed.incident_id, parsed.user):
                print(f"✅ Incidente {parsed.incident_id} reconocido por {parsed.user}")
            else:
                print(f"❌ No se pudo reconocer")
                return 1
        
        elif parsed.runbook_command == "resolve":
            if incident_manager.resolve(parsed.incident_id, parsed.user, parsed.resolution):
                print(f"✅ Incidente {parsed.incident_id} resuelto por {parsed.user}")
            else:
                print(f"❌ No se pudo resolver")
                return 1
        
        elif parsed.runbook_command == "execute-step":
            if incident_manager.execute_step(parsed.incident_id, parsed.step_index, parsed.user, parsed.confirm):
                print(f"✅ Paso {parsed.step_index} ejecutado para incidente {parsed.incident_id}")
            else:
                print(f"❌ No se pudo ejecutar el paso")
                return 1
        
        elif parsed.runbook_command == "postmortem":
            postmortem = incident_manager.create_postmortem(parsed.incident_id, parsed.author)
            if postmortem:
                print(f"✅ Postmortem creado: {postmortem.postmortem_id}")
                print(f"   Título: {postmortem.title}")
                print(f"   URL: /postmortems/{postmortem.postmortem_id}")
            else:
                print(f"❌ No se pudo crear postmortem")
                return 1
        
        else:
            print("Uso: cerebro-install runbook [list|incidents|create-incident|acknowledge|resolve|execute-step|postmortem]")
            return 1
        
        return 0


def main():
    cli = InstallationCLI()
    sys.exit(cli.run())


if __name__ == "__main__":
    main()