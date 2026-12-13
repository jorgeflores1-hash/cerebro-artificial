"""
Examinador independiente: diagnóstico, ensayos, evaluación (§13).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid
import random
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "data"))
from conversion_tables import convert_raw_to_paes, get_percentile, get_performance_level, estimate_paes_with_uncertainty


class EvaluationMode(Enum):
    HUMAN = "human"       # Persona real supervisa y registra
    BOT = "bot"           # Bot presenta, registra, corrige sin pistas


class EvaluationState(Enum):
    IN_DEVELOPMENT = "in_development"
    NEAR_TARGET = "near_target"
    TARGET_ACHIEVED = "target_achieved"        # >800
    TARGET_CONSOLIDATED = "target_consolidated"  # Superación consistente


@dataclass
class ExamSession:
    """Sesión de evaluación (ensayo)."""
    session_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    test_type: str = ""
    mode: EvaluationMode = EvaluationMode.BOT
    questions: List[str] = field(default_factory=list)  # question_ids
    answers: Dict[str, str] = field(default_factory=dict)  # question_id -> answer
    started_at: float = field(default_factory=time.time)
    ended_at: Optional[float] = None
    time_limit_seconds: int = 0
    conditions: Dict = field(default_factory=dict)  # supervisión, ayudas, etc.
    version: str = ""


@dataclass
class ExamResult:
    """Resultado de evaluación."""
    eval_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    session_id: str = ""
    test_type: str = ""
    correct: int = 0
    incorrect: int = 0
    omitted: int = 0
    total_time_seconds: int = 0
    exposure_log: List[str] = field(default_factory=list)  # questions exposed
    conditions: Dict = field(default_factory=dict)
    estimated_score: Optional[float] = None
    score_uncertainty: float = 0.0
    conversion_scale: str = ""
    evaluated_at: float = field(default_factory=time.time)
    metadata: Dict = field(default_factory=dict)
    answers: Dict[str, str] = field(default_factory=dict)  # question_id -> answer


class Examinator:
    """
    Examinador independiente con dos modos: humano y bot.
    Protege banco reservado; administra evaluación independiente sin pistas.
    """

    def __init__(self, question_bank: "PAESQuestionBank"):
        self.question_bank = question_bank
        self.sessions: Dict[str, ExamSession] = {}
        self.results: Dict[str, ExamResult] = {}
        self.conversion_scales: Dict[str, Dict[int, float]] = {}  # test_type -> {raw: score}

    def set_conversion_scale(self, test_type: str, scale: Dict[int, float]):
        self.conversion_scales[test_type] = scale

    def create_exam(self, test_type: str, mode: EvaluationMode,
                    num_questions: int = 50, time_limit_min: int = 120,
                    bank_type: str = "reserved_examination",
                    conditions: Dict = None) -> ExamSession:
        """Crea ensayo con preguntas del banco reservado (sin exposición previa)."""
        from .questions import BankType
        bank = BankType(bank_type)

        questions = self.question_bank.get_questions(
            bank_type=bank,
            test_type=test_type,
            limit=num_questions,
            exclude_exposed=True,
        )

        if len(questions) < num_questions:
            raise ValueError(f"Insuficientes preguntas en banco {bank_type} para {test_type}")

        session = ExamSession(
            test_type=test_type,
            mode=mode,
            questions=[q.question_id for q in questions],
            time_limit_seconds=time_limit_min * 60,
            conditions=conditions or {},
            version=f"exam_{int(time.time())}",
        )

        # Marcar preguntas como expuestas
        self.question_bank.mark_exposed(session.questions)

        self.sessions[session.session_id] = session
        return session

    def submit_answer(self, session_id: str, question_id: str, answer: str) -> bool:
        session = self.sessions.get(session_id)
        if not session:
            return False
        session.answers[question_id] = answer
        return True

    def complete_exam(self, session_id: str) -> ExamResult:
        session = self.sessions.get(session_id)
        if not session:
            raise ValueError("Sesión no encontrada")

        session.ended_at = time.time()

        # Calcular resultado
        correct = 0
        incorrect = 0
        omitted = 0

        for qid in session.questions:
            q = self.question_bank.get_question(qid)
            if not q:
                continue
            given = session.answers.get(qid)
            if given is None:
                omitted += 1
            elif given == q.correct_answer:
                correct += 1
            else:
                incorrect += 1

        total_time = int(session.ended_at - session.started_at)

        # Estimar puntaje PAES usando tablas oficiales DEMRE
        raw_score = correct
        conversion = estimate_paes_with_uncertainty(raw_score, session.test_type)
        estimated = conversion["paes_score"]
        uncertainty = conversion["uncertainty_95"]
        percentile = conversion["percentile"]
        performance_level = conversion["performance_level"]

        result = ExamResult(
            session_id=session.session_id,
            test_type=session.test_type,
            correct=correct,
            incorrect=incorrect,
            omitted=omitted,
            total_time_seconds=total_time,
            exposure_log=session.questions.copy(),
            conditions=session.conditions.copy(),
            estimated_score=estimated,
            score_uncertainty=uncertainty,
            conversion_scale=f"DEMRE_oficial_{session.test_type}",
            answers=session.answers.copy(),
        )

        # Agregar metadatos adicionales al resultado
        result.metadata = {
            "percentile": percentile,
            "performance_level": performance_level,
            "raw_score": correct,
            "total_questions": len(session.questions)
        }

        self.results[result.eval_id] = result
        return result

    def get_state(self, test_type: str) -> EvaluationState:
        """Determina estado de evaluación para una materia."""
        recent = [r for r in self.results.values() if r.test_type == test_type][-5:]
        if not recent:
            return EvaluationState.IN_DEVELOPMENT

        scores = [r.estimated_score or 0 for r in recent]
        avg = sum(scores) / len(scores)

        if avg >= 800:
            # Verificar consistencia
            if all(s >= 780 for s in scores):
                return EvaluationState.TARGET_CONSOLIDATED
            return EvaluationState.TARGET_ACHIEVED
        elif avg >= 750:
            return EvaluationState.NEAR_TARGET
        return EvaluationState.IN_DEVELOPMENT

    def get_stats(self, test_type: str = None) -> Dict:
        results = self.results.values()
        if test_type:
            results = [r for r in results if r.test_type == test_type]
        results = list(results)

        if not results:
            return {"evaluations": 0}

        scores = [r.estimated_score for r in results if r.estimated_score]
        return {
            "evaluations": len(results),
            "avg_score": sum(scores) / len(scores) if scores else 0,
            "max_score": max(scores) if scores else 0,
            "min_score": min(scores) if scores else 0,
            "states": {},
        }