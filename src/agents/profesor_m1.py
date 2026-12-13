"""
Agente Profesor M1: enseñanza, diagnóstico formativo, estrategias, evidencias M1.
"""

from .base import BaseAgent, AgentRole
from paes.questions import PAESQuestionBank
from memory.procedural import ProceduralMemory
from core.reasoning import ReasoningEngine
from typing import Any, Dict, List, Optional
import time


class ProfesorM1Agent(BaseAgent):
    """
    Profesor M1: enseña conforme a temario vigente, evalúa estrategias y prerrequisitos.
    Distingue errores conceptuales, de cálculo, interpretación y tiempo.
    Informa hallazgos transferibles.
    """

    def __init__(self, brain_id: str, storage: Any = None, event_bus: Any = None,
                 question_bank: PAESQuestionBank = None):
        super().__init__(brain_id, AgentRole.PROFESOR_M1, storage, event_bus)
        self.question_bank = question_bank
        self.procedural_memory = ProceduralMemory()
        self.reasoning = ReasoningEngine()
        self.strategies: Dict[str, Dict] = {}

    def teach_topic(self, topic: str, student_level: float = 0.5) -> Dict:
        """Genera sesión de enseñanza para un tema M1."""
        # Buscar preguntas relevantes
        questions = []
        if self.question_bank:
            from ..paes.questions import BankType
            questions = self.question_bank.get_questions(
                bank_type=BankType.TRAINING,
                test_type="M1",
                topic=topic,
                limit=5,
            )

        # Seleccionar estrategia pedagógica
        strategy = self._select_strategy(topic, student_level)

        return {
            "topic": topic,
            "strategy": strategy,
            "questions": [q.to_dict() for q in questions],
            "estimated_duration_min": 45,
            "prerequisites": self._get_prerequisites(topic),
        }

    def _select_strategy(self, topic: str, level: float) -> Dict:
        """Selecciona estrategia según tema y nivel."""
        strategies = {
            "proporcionalidad": {"method": "modelado_ejemplos", "scaffolding": "alto"},
            "funciones": {"method": "exploracion_guiada", "scaffolding": "medio"},
            "geometria": {"method": "visualizacion", "scaffolding": "medio"},
            "probabilidad": {"method": "simulacion", "scaffolding": "alto"},
        }
        return strategies.get(topic, {"method": "explicacion_directa", "scaffolding": "bajo"})

    def _get_prerequisites(self, topic: str) -> List[str]:
        prereqs = {
            "proporcionalidad": ["operaciones_basicas", "fracciones"],
            "funciones": ["algebra_basica", "graficas"],
            "geometria": ["medidas", "angulos"],
            "probabilidad": ["fracciones", "conteo"],
        }
        return prereqs.get(topic, [])

    def diagnose_error(self, question_id: str, student_answer: str,
                       correct_answer: str, time_ms: int) -> Dict:
        """Diagnostica tipo de error: conceptual, cálculo, interpretación, tiempo."""
        error_type = "unknown"
        if time_ms > 180000:  # >3 min
            error_type = "time_pressure"
        elif student_answer in ["", "no_se"]:
            error_type = "evidence_gap"
        else:
            # Análisis más sofisticado en implementación real
            error_type = "conceptual"

        return {
            "question_id": question_id,
            "error_type": error_type,
            "student_answer": student_answer,
            "correct_answer": correct_answer,
            "time_ms": time_ms,
            "remediation": self._get_remediation(error_type),
        }

    def _get_remediation(self, error_type: str) -> str:
        remediations = {
            "conceptual": "Revisar concepto base con ejemplos concretos",
            "procedural": "Practicar pasos del algoritmo con scaffolding",
            "interpretation": "Trabajar comprensión lectora del enunciado",
            "time_pressure": "Entrenar reconocimiento de patrones para velocidad",
            "evidence_gap": "Diagnosticar prerrequisitos faltantes",
        }
        return remediations.get(error_type, "Revisar tema base")

    def evaluate_strategy(self, strategy_name: str, outcomes: List[Dict]) -> Dict:
        """Evalúa efectividad de estrategia pedagógica."""
        if not outcomes:
            return {"strategy": strategy_name, "effectiveness": 0.0}

        correct = sum(1 for o in outcomes if o.get("correct", False))
        total = len(outcomes)
        effectiveness = correct / total

        self.strategies[strategy_name] = {
            "effectiveness": effectiveness,
            "sample_size": total,
            "last_evaluated": time.time(),
        }

        return self.strategies[strategy_name]

    def get_transferable_insights(self) -> List[Dict]:
        """Retorna hallazgos transferibles a otras materias."""
        insights = []
        for name, data in self.strategies.items():
            if data.get("effectiveness", 0) > 0.7:
                insights.append({
                    "strategy": name,
                    "domain": "M1",
                    "transferable_to": ["Ciencias", "Lenguaje"],
                    "reason": f"Estrategia {name} efectiva ({data['effectiveness']:.0%})",
                })
        return insights