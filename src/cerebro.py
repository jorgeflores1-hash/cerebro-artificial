"""
Cerebro Artificial - Entry Point Público
Cerebro personal neurosimbólico, evolutivo y persistente para preparación PAES.
"""

from src.core.engine import CerebroArtificial, BrainConfig, BrainState
from src.core.battery import StructuredBattery, BatteryResult, BatteryProblem as Problem
from src.core.units import CognitiveUnit, UnitType, UnitTransition
from src.core.graph import CognitiveGraph, Node, Relation, RelationType
from src.core.reasoning import ReasoningEngine, ReasoningMethod, ReasoningResult
from src.core.learning import LearningEngine, OjaRule, QLearning, NEATInspired

# Memorias
from src.memory.working import WorkingMemory
from src.memory.episodic import EpisodicMemory, Episode, EpisodeType
from src.memory.semantic import SemanticMemory, Concept
from src.memory.procedural import ProceduralMemory, Procedure
from src.memory.genetic import GeneticMemory
from src.memory.metamemory import Metamemory, MemoryTrace, MemoryState

# Genético
from src.genetic.nodes import Node as GenNode, Class, Subclass, Family
from src.genetic.gene import Gene, Generation, GeneBank, GeneType
from src.genetic.selection import ChampionChallenger, Competitor, SelectionCriteria
from src.genetic.multiobjective import NSGAIISelector

# Inmunológico
from src.immune.detector import AnomalyDetector, AnomalyType
from src.immune.quarantine import QuarantineManager, QuarantineReason
from src.immune.recovery import RecoveryManager, RecoveryLevel

# Investigación
from src.research.hypothesis import HypothesisManager, Hypothesis
from src.research.experiment import ExperimentRunner, Experiment
from src.research.dreamcoder import DreamCoderInspired

# Recursos
from src.resources.regulator import ResourceRegulator, ResourceRequest, TaskType
from src.resources.quotas import QuotaManager, QuotaType
from src.resources.cleanup import CleanupManager

# Infraestructura
from src.infrastructure.sqlite import SQLiteManager
from src.infrastructure.events import EventBus, Event, EventPriority
from src.infrastructure.sync import SyncManager

# PAES
from src.paes.sources import PAESSourceManager, SourceTier, TestType
from src.paes.questions import PAESQuestionBank, Question, BankType
from src.paes.examinator import Examinator, EvaluationMode
from src.paes.diagnosis import DiagnosticsEngine
from src.paes.metrics import PAESMetrics, MetricType
from src.paes.scheduler import BiweeklyExamScheduler as PAESScheduler

# Agentes
from src.agents.base import BaseAgent, AgentRole
from src.agents.maestro import MaestroAgent
from src.agents.profesor_m1 import ProfesorM1Agent
from src.agents.profesor_ciencias import ProfesorCienciasAgent
from src.agents.profesor_lenguaje import ProfesorLenguajeAgent
from src.agents.examinador import ExaminadorAgent
from src.agents.supervisor import SupervisorAgent

# Interface
from src.interface.base import LLMAdapter, ResolutionClass
from src.interface.classifier import ResolutionClassifier
from src.interface.ollama import OllamaAdapter
from src.interface.nvidia import NVIDIAAdapter
from src.interface.gemini import GeminiAdapter

# Observabilidad
from src.observability.metrics import (
    get_registry, get_system_collector, get_paes_metrics,
    export_metrics, Counter, Gauge, Histogram, Summary,
    track_duration, track_errors
)
from src.observability.logging import (
    get_logger, configure_logging, setup_logging,
    get_structured_logger, get_logging_config,
    get_trace_id, get_span_id, correlate, async_correlate
)
from src.observability.tracing import (
    get_tracer, init_tracing, shutdown_tracing,
    get_spans, start_span, create_traced_function,
    get_manual_tracer, ManualTracer
)
from src.observability.alerting import (
    AlertManager, AlertSeverity, Alert,
    create_alert_manager, create_alert_manager_with_defaults,
    get_default_slos
)
from src.observability.slo import (
    SLOManager, get_slo_manager, get_slo_manager_instance,
    create_availability_slo, create_latency_slo,
    create_error_rate_slo, create_throughput_slo,
    get_cerebro_default_slos
)
from src.observability.dashboard import (
    export_all_dashboards, create_cerebro_overview_dashboard,
    create_system_dashboard, create_slo_dashboard,
    create_paes_dashboard, create_red_panels,
    create_use_panels, create_slo_panels,
    create_paes_panels, create_system_overview_panels,
    Dashboard, DashboardPanel, PanelType
)
from src.observability.logagg import (
    LogShipper, LokiClient, LogEntry, LogLevel, LogSource,
    create_log_shipper, create_loki_client,
    LogQLBuilder, LogQuery, LogQueryResult,
    IntegratedLogShipper, create_integrated_log_shipper,
    RetentionManager, create_retention_manager
)
from src.observability.runbooks import (
    RunbookManager, IncidentManager, Incident,
    IncidentSeverity, IncidentStatus, RunbookType,
    create_runbook_manager, create_incident_manager,
    create_default_runbooks, create_default_escalation_policies
)

__version__ = "0.5.0-dev"
__author__ = "Cerebro Artificial Team"
__license__ = "Proprietary - $0 CLP budget"

__all__ = [
    # Core
    "CerebroArtificial", "BrainConfig", "BrainState",
    "StructuredBattery", "BatteryResult", "Problem",
    "CognitiveUnit", "UnitType", "UnitTransition",
    "CognitiveGraph", "Node", "Relation", "RelationType",
    "ReasoningEngine", "ReasoningMethod", "ReasoningResult",
    "LearningEngine", "OjaRule", "QLearning", "NEATInspired",
    # Memorias
    "WorkingMemory", "EpisodicMemory", "Episode", "EpisodeType",
    "SemanticMemory", "Concept",
    "ProceduralMemory", "Procedure",
    "GeneticMemory", "Metamemory", "MemoryTrace", "MemoryState",
    # Genético
    "GenNode", "Class", "Subclass", "Family",
    "Gene", "Generation", "GeneBank", "GeneType",
    "ChampionChallenger", "Competitor", "SelectionCriteria",
    "NSGAIISelector",
    # Inmunológico
    "AnomalyDetector", "AnomalyType",
    "QuarantineManager", "QuarantineReason",
    "RecoveryManager", "RecoveryLevel",
    # Investigación
    "HypothesisManager", "Hypothesis",
    "ExperimentRunner", "Experiment",
    "DreamCoderInspired",
    # Recursos
    "ResourceRegulator", "ResourceRequest", "TaskType",
    "QuotaManager", "QuotaType",
    "CleanupManager",
    # Infraestructura
    "SQLiteManager", "EventBus", "Event", "EventPriority",
    "SyncManager",
    # PAES
    "PAESSourceManager", "SourceTier", "TestType",
    "PAESQuestionBank", "Question", "BankType",
    "Examinator", "EvaluationMode",
    "DiagnosticsEngine", "PAESMetrics", "MetricType",
    "PAESScheduler",
    # Agentes
    "BaseAgent", "AgentRole",
    "MaestroAgent", "ProfesorM1Agent", "ProfesorCienciasAgent",
    "ProfesorLenguajeAgent", "ExaminadorAgent", "SupervisorAgent",
    # Interface
    "LLMAdapter", "ResolutionClass",
    "ResolutionClassifier",
    "OllamaAdapter", "NVIDIAAdapter", "GeminiAdapter",
    # Observabilidad
    "get_registry", "get_system_collector", "get_paes_metrics",
    "export_metrics", "Counter", "Gauge", "Histogram", "Summary",
    "track_duration", "track_errors",
    "get_logger", "configure_logging", "setup_logging",
    "get_structured_logger", "get_logging_config",
    "get_trace_id", "get_span_id", "correlate", "async_correlate",
    "get_tracer", "init_tracing", "shutdown_tracing",
    "get_spans", "start_span", "create_traced_function",
    "get_manual_tracer", "ManualTracer",
    "AlertManager", "AlertSeverity", "Alert",
    "create_alert_manager", "create_alert_manager_with_defaults",
    "get_default_slos",
    "SLOManager", "get_slo_manager", "get_slo_manager_instance",
    "create_availability_slo", "create_latency_slo",
    "create_error_rate_slo", "create_throughput_slo",
    "get_cerebro_default_slos",
    "export_all_dashboards", "create_cerebro_overview_dashboard",
    "create_system_dashboard", "create_slo_dashboard",
    "create_paes_dashboard", "create_red_panels",
    "create_use_panels", "create_slo_panels",
    "create_paes_panels", "create_system_overview_panels",
    "Dashboard", "DashboardPanel", "PanelType",
    "LogShipper", "LokiClient", "LogEntry", "LogLevel", "LogSource",
    "create_log_shipper", "create_loki_client",
    "LogQLBuilder", "LogQuery", "LogQueryResult",
    "IntegratedLogShipper", "create_integrated_log_shipper",
    "RetentionManager", "create_retention_manager",
    "RunbookManager", "IncidentManager", "Incident",
    "IncidentSeverity", "IncidentStatus", "RunbookType",
    "create_runbook_manager", "create_incident_manager",
    "create_default_runbooks", "create_default_escalation_policies",
]

# Configuración de logging por defecto al importar
from src.observability.logging import LoggingConfig, LogLevel
configure_logging(LoggingConfig(level=LogLevel.INFO, format_json=False))