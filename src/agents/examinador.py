"""
Agente Examinador: protege banco reservado, evaluación independiente (§3, §13).
"""

from .base import BaseAgent, AgentRole
from paes.examinator import Examinator, EvaluationMode, EvaluationState
from typing import Any, Dict, List, Optional


class ExaminadorAgent(BaseAgent):
    """
    Examinador: protege banco reservado; administra evaluación independiente sin pistas.
    Modo humano o bot. Registra exposición, condiciones, resultados y conversión apropiada.
    """

    def __init__(self, brain_id: str, storage: Any = None, event_bus: Any = None,
                 question_bank: Any = None):
        super().__init__(brain_id, AgentRole.EXAMINADOR, storage, event_bus)
        self.examinator = Examinator(question_bank) if question_bank else None
        self.question_bank = question_bank

    def administer_exam(self, test_type: str, mode: EvaluationMode = EvaluationMode.BOT,
                        num_questions: int = 50, conditions: Dict = None) -> Dict:
        """Administra ensayo completo con banco reservado."""
        if not self.examinator:
            return {"error": "Examinator no inicializado"}

        session = self.examinator.create_exam(
            test_type=test_type,
            mode=mode,
            num_questions=num_questions,
            bank_type="reserved_examination",
            conditions=conditions,
        )

        return {
            "session_id": session.session_id,
            "test_type": test_type,
            "num_questions": len(session.questions),
            "time_limit_min": session.time_limit_seconds // 60,
            "mode": mode.value,
            "version": session.version,
        }

    def record_response(self, session_id: str, question_id: str, answer: str) -> bool:
        """Registra respuesta del estudiante."""
        if not self.examinator:
            return False
        return self.examinator.submit_answer(session_id, question_id, answer)

    def finalize_exam(self, session_id: str) -> Dict:
        """Finaliza y evalúa ensayo."""
        if not self.examinator:
            return {"error": "Examinator no inicializado"}

        result = self.examinator.complete_exam(session_id)

        return {
            "eval_id": result.eval_id,
            "correct": result.correct,
            "incorrect": result.incorrect,
            "omitted": result.omitted,
            "total_time_min": result.total_time_seconds // 60,
            "estimated_score": result.estimated_score,
            "uncertainty": result.score_uncertainty,
            "conversion_scale": result.conversion_scale,
            "conditions": result.conditions,
        }

    def get_evaluation_state(self, test_type: str) -> Dict:
        """Obtiene estado de evaluación: en desarrollo, cerca, objetivo, consolidado."""
        if not self.examinator:
            return {"state": "unknown"}

        state = self.examinator.get_state(test_type)
        return {
            "test_type": test_type,
            "state": state.value,
            "description": self._state_description(state),
        }

    def _state_description(self, state: EvaluationState) -> str:
        descriptions = {
            EvaluationState.IN_DEVELOPMENT: "En desarrollo - requiere más práctica",
            EvaluationState.NEAR_TARGET: "Cerca del objetivo (>750) - intensificar",
            EvaluationState.TARGET_ACHIEVED: "Objetivo logrado (>800) - consolidar",
            EvaluationState.TARGET_CONSOLIDATED: "Objetivo consolidado - mantener y redistribuir",
        }
        return descriptions.get(state, "Desconocido")

    def get_exam_history(self, test_type: str = None, limit: int = 10) -> List[Dict]:
        """Historial de evaluaciones."""
        if not self.examinator:
            return []

        results = list(self.examinator.results.values())
        if test_type:
            results = [r for r in results if r.test_type == test_type]

        results.sort(key=lambda x: x.evaluated_at, reverse=True)
        return [
            {
                "eval_id": r.eval_id,
                "test_type": r.test_type,
                "date": r.evaluated_at,
                "score": r.estimated_score,
                "uncertainty": r.score_uncertainty,
                "correct": r.correct,
                "time_min": r.total_time_seconds // 60,
            }
            for r in results[:limit]
        ]

    def calibrate_conversion(self, test_type: str, raw_scores: List[int], paes_scores: List[float]):
        """Calibra escala de conversión con datos reales."""
        if self.examinator:
            scale = dict(zip(raw_scores, paes_scores))
            self.examinator.set_conversion_scale(test_type, scale)