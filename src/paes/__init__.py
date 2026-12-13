"""
Módulo PAES: fuentes DEMRE, bancos, examinador, diagnóstico, métricas (§12, §13, §20).
"""

from .sources import PAESSourceManager, SourceTier
from .questions import PAESQuestionBank, Question, BankType
from .examinator import Examinator, EvaluationMode
from .diagnosis import DiagnosticsEngine, DiagnosticResult
from .metrics import PAESMetrics, MetricType

__all__ = [
    "PAESSourceManager", "SourceTier",
    "PAESQuestionBank", "Question", "BankType",
    "Examinator", "EvaluationMode",
    "DiagnosticsEngine", "DiagnosticResult",
    "PAESMetrics", "MetricType",
]