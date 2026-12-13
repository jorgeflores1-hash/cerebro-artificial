"""Pruebas unitarias para módulo PAES."""

import pytest
import sys
sys.path.insert(0, "src")

from paes.sources import PAESSourceManager, SourceTier, TestType, SyllabusTopic
from paes.questions import PAESQuestionBank, Question, BankType, DifficultyLevel
from paes.examinator import Examinator, EvaluationMode, EvaluationState, ExamSession
from paes.metrics import PAESMetrics, MetricType


class TestSources:
    def test_source_manager(self):
        mgr = PAESSourceManager()

        from paes.sources import PAESSource
        src = PAESSource(
            tier=SourceTier.F0_OFFICIAL,
            test_type=TestType.M1,
            title="PAES 2023 M1",
            url="https://demre.cl/...",
            quality_score=1.0,
            coverage=["proporcionalidad", "funciones"],
            verified=True,
        )
        mgr.add_source(src)

        sources = mgr.get_sources(tier=SourceTier.F0_OFFICIAL, test_type=TestType.M1)
        assert len(sources) == 1
        assert sources[0].verified

    def test_syllabus(self):
        mgr = PAESSourceManager()
        topic = SyllabusTopic(
            topic_id="t1", test_type=TestType.M1, axis="algebra",
            subtopic="proporcionalidad", description="Proporcionalidad directa",
            prerequisites=["fracciones"], weight_estimate=0.15,
        )
        mgr.add_syllabus_topic(topic)

        syllabus = mgr.get_syllabus(TestType.M1)
        assert len(syllabus) == 1

    def test_frequency_recording(self):
        mgr = PAESSourceManager()
        mgr.record_frequency("proporcionalidad", 2023, 5)
        mgr.record_frequency("proporcionalidad", 2022, 3)

        freq = mgr.get_historical_frequency("proporcionalidad")
        assert freq[2023] == 5
        assert freq[2022] == 3


class TestQuestions:
    def test_question_creation(self):
        q = Question(
            test_type="M1",
            axis="algebra",
            subtopic="proporcionalidad",
            skill="resolucion",
            difficulty=DifficultyLevel.INTERMEDIATE,
            question_text="Si 2 kg cuestan $1000, ¿cuánto cuestan 5 kg?",
            options=["$2000", "$2500", "$3000", "$3500"],
            correct_answer="$2500",
            explanation="Proporcionalidad directa: 1000/2 * 5 = 2500",
            prerequisites=["multiplicacion", "division"],
            verified=True,
            bank_type=BankType.TRAINING,
        )
        assert q.question_id is not None
        assert q.correct_answer == "$2500"

    def test_question_exposure(self):
        q = Question(test_type="M1", question_text="test", options=["a", "b"],
                     correct_answer="a", bank_type=BankType.RESERVED_EXAMINATION)
        assert not q.is_exposed()
        q.expose()
        assert q.is_exposed()
        assert q.exposure_count == 1

    def test_question_bank(self):
        bank = PAESQuestionBank()

        # Añadir preguntas a diferentes bancos
        for i in range(10):
            q = Question(
                test_type="M1", axis="algebra", subtopic="prop",
                skill="resolucion", difficulty=DifficultyLevel.BASIC,
                question_text=f"Pregunta {i}", options=["a", "b", "c", "d"],
                correct_answer="a", bank_type=BankType.TRAINING,
            )
            bank.add_question(q)

        for i in range(5):
            q = Question(
                test_type="M1", axis="algebra", subtopic="prop",
                skill="resolucion", difficulty=DifficultyLevel.INTERMEDIATE,
                question_text=f"Val {i}", options=["a", "b", "c", "d"],
                correct_answer="a", bank_type=BankType.GENETIC_VALIDATION,
            )
            bank.add_question(q)

        # Obtener de banco entrenamiento
        training = bank.get_questions(BankType.TRAINING, "M1", limit=5)
        assert len(training) == 5

        # Obtener de validación genética
        val = bank.get_questions(BankType.GENETIC_VALIDATION, "M1", limit=10)
        assert len(val) == 5

    def test_bank_stats(self):
        bank = PAESQuestionBank()
        q = Question(test_type="M1", question_text="test", options=["a", "b"],
                     correct_answer="a", bank_type=BankType.TRAINING)
        bank.add_question(q)

        stats = bank.stats()
        assert stats["total"] == 1
        assert stats["by_bank"]["training"] == 1
        assert stats["verified"] == 0


class TestExaminator:
    def test_create_exam(self):
        bank = PAESQuestionBank()
        # Poblar banco reservado
        for i in range(20):
            q = Question(
                test_type="M1", question_text=f"Q{i}", options=["a", "b", "c", "d"],
                correct_answer="a", bank_type=BankType.RESERVED_EXAMINATION,
            )
            bank.add_question(q)

        exam = Examinator(bank)
        session = exam.create_exam("M1", EvaluationMode.BOT, num_questions=10)

        assert session.session_id is not None
        assert len(session.questions) == 10
        assert session.mode == EvaluationMode.BOT

    def test_submit_and_complete(self):
        bank = PAESQuestionBank()
        for i in range(10):
            q = Question(test_type="M1", question_text=f"Q{i}", options=["a", "b", "c", "d"],
                         correct_answer="a", bank_type=BankType.RESERVED_EXAMINATION)
            bank.add_question(q)

        exam = Examinator(bank)
        session = exam.create_exam("M1", EvaluationMode.BOT, num_questions=5)

        # Responder todas correctas
        for qid in session.questions:
            exam.submit_answer(session.session_id, qid, "a")

        result = exam.complete_exam(session.session_id)
        assert result.correct == 5
        assert result.incorrect == 0
        assert result.estimated_score is not None

    def test_evaluation_state(self):
        bank = PAESQuestionBank()
        exam = Examinator(bank)

        # Sin evaluaciones -> en desarrollo
        state = exam.get_state("M1")
        assert state == EvaluationState.IN_DEVELOPMENT


class TestMetrics:
    def test_autonomy_strict(self):
        m = PAESMetrics()
        mv = m.compute_autonomy_strict(
            total_attempts=100,
            autonomous_count=70,
            mediated_count=10,
            assisted_count=15,
            delegated_count=5,
            unclassifiable=0,
        )
        assert mv.metric_type == MetricType.AUTONOMY
        assert mv.value == 0.7
        assert mv.denominator == 100

    def test_pedagogical_gain(self):
        m = PAESMetrics()
        mv = m.compute_pedagogical_gain(baseline=500, current=750, hours=50)
        assert mv.value == 250
        assert mv.context["hours"] == 50

    def test_learning_efficiency(self):
        m = PAESMetrics()
        mv = m.compute_learning_efficiency(gain=250, compute_cost=100, storage_mb=500)
        assert mv.value > 0

    def test_dashboard(self):
        m = PAESMetrics()
        m.record(PAESMetrics().compute_autonomy_strict(100, 80, 5, 10, 5, 0))
        dashboard = m.get_dashboard()
        assert "autonomy" in dashboard