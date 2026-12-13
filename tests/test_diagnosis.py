"""Tests para el motor de diagnóstico PAES."""

import pytest
import sys
import tempfile
import os
sys.path.insert(0, "src")

from core.engine import CerebroArtificial, BrainConfig
from paes.diagnosis import DiagnosticsEngine, SkillAssessment, ErrorType
from paes.examinator import EvaluationMode


class TestDiagnosticsEngine:
    def test_skill_assessment_basic(self):
        """Test básico de SkillAssessment."""
        sa = SkillAssessment(skill="proporcionalidad", test_type="M1")
        assert sa.skill == "proporcionalidad"
        assert sa.total == 0
        assert sa.mastery == 0.0
        
        sa.update(True, time_ms=5000)
        sa.update(False, ErrorType.CONCEPTUAL, time_ms=8000)
        sa.update(True, time_ms=3000)
        
        assert sa.total == 3
        assert sa.correct == 2
        assert abs(sa.mastery - 2/3) < 0.01
        assert sa.uncertainty > 0

    def test_skill_assessment_error_tracking(self):
        """Test tracking de tipos de error."""
        sa = SkillAssessment(skill="ecuaciones", test_type="M1")
        sa.update(False, ErrorType.PROCEDURAL)
        sa.update(False, ErrorType.CARELESS)
        sa.update(True)
        sa.update(False, ErrorType.PROCEDURAL)
        
        assert sa.error_breakdown[ErrorType.PROCEDURAL] == 2
        assert sa.error_breakdown[ErrorType.CARELESS] == 1

    def test_diagnostic_engine_initialization(self):
        """Test inicialización del motor de diagnóstico."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="diag_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            # Poblar banco reservado
            from paes.questions import Question, BankType
            for i in range(20):
                q = Question(
                    test_type="M1", question_text=f"Diag Q{i}",
                    options=["a", "b", "c", "d"], correct_answer="a",
                    skill="proporcionalidad", source_tier="F0",
                    bank_type=BankType.RESERVED_EXAMINATION,
                )
                brain.add_paes_question(q)
            
            engine = DiagnosticsEngine(brain.paes_questions, brain.paes_examinator)
            assert engine is not None
            assert engine.question_bank is not None
            assert engine.examinator is not None
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_select_diagnostic_questions(self):
        """Test selección de preguntas diagnósticas priorizando F0-F2."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="diag_test2", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            # Poblar con diferentes tiers
            from paes.questions import Question, BankType
            for tier, count in [("F0", 5), ("F1", 5), ("F2", 5), ("F5", 10)]:
                for i in range(count):
                    q = Question(
                        test_type="M1", question_text=f"{tier} Q{i}",
                        options=["a", "b", "c", "d"], correct_answer="a",
                        skill="proporcionalidad", source_tier=tier,
                        bank_type=BankType.TRAINING,
                    )
                    brain.add_paes_question(q)
            
            engine = DiagnosticsEngine(brain.paes_questions, brain.paes_examinator)
            questions = engine._select_diagnostic_questions("M1", 15)
            
            # Debe priorizar F0, F1, F2
            f0_count = sum(1 for q in questions if q.source_tier == "F0")
            f1_count = sum(1 for q in questions if q.source_tier == "F1")
            f2_count = sum(1 for q in questions if q.source_tier == "F2")
            
            assert f0_count == 5
            assert f1_count == 5
            assert f2_count == 5
            assert len(questions) == 15
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_run_initial_diagnostic_structure(self):
        """Test que run_initial_diagnostic retorna estructura correcta."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="diag_test3", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            from paes.questions import Question, BankType
            for i in range(20):
                q = Question(
                    test_type="M1", question_text=f"Diag Q{i}",
                    options=["a", "b", "c", "d"], correct_answer="a",
                    skill="proporcionalidad", source_tier="F0",
                    bank_type=BankType.TRAINING,
                )
                brain.add_paes_question(q)
            
            engine = DiagnosticsEngine(brain.paes_questions, brain.paes_examinator)
            result, session = engine.run_initial_diagnostic("M1", num_questions=15)
            
            assert result.diagnostic_id is not None
            assert result.test_type == "M1"
            assert result.questions_used == 15
            assert "F0" in result.source_tier_distribution
            assert result.source_tier_distribution["F0"] == 15
            assert isinstance(result.recommendations, list)
            assert len(result.recommendations) > 0
            assert session is not None
            assert session.session_id == result.diagnostic_id
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_process_diagnostic_answers(self):
        """Test procesamiento completo de respuestas diagnósticas."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="diag_test4", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            from paes.questions import Question, BankType
            for i in range(20):
                q = Question(
                    test_type="M1", question_text=f"Diag Q{i}",
                    options=["a", "b", "c", "d"], correct_answer="a",
                    skill="proporcionalidad", source_tier="F0",
                    bank_type=BankType.TRAINING,
                )
                brain.add_paes_question(q)
            
            engine = DiagnosticsEngine(brain.paes_questions, brain.paes_examinator)
            
            # Crear sesión diagnóstica usando banco de entrenamiento
            session = brain.paes_examinator.create_exam("M1", EvaluationMode.BOT, num_questions=10, bank_type="training")
            from paes.questions import BankType
            session.questions = [q.question_id for q in brain.paes_questions.get_questions(
                BankType.TRAINING, "M1", limit=10
            )]
            
            # Simular respuestas: 7 correctas, 3 incorrectas
            student_answers = {}
            time_per_q = {}
            help_levels = {}
            
            for i, qid in enumerate(session.questions):
                if i < 7:
                    student_answers[qid] = "a"  # Correcta
                else:
                    student_answers[qid] = "b"  # Incorrecta
                time_per_q[qid] = 5000 + i * 1000
                help_levels[qid] = 0
            
            result = engine.process_diagnostic_answers(
                session, student_answers, time_per_q, help_levels
            )
            
            assert result.diagnostic_id is not None
            assert "proporcionalidad" in result.skill_assessments
            assert result.skill_assessments["proporcionalidad"].total == 10
            assert result.skill_assessments["proporcionalidad"].correct == 7
            assert abs(result.skill_assessments["proporcionalidad"].mastery - 0.7) < 0.01
            assert result.baseline["proporcionalidad"] == 0.7
            assert "proporcionalidad" in result.uncertainty
            assert result.diagnostic_confidence > 0
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_cross_subject_prereqs(self):
        """Test detección de prerrequisitos cruzados."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="diag_test5", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            engine = DiagnosticsEngine(brain.paes_questions, brain.paes_examinator)
            
            weak_skills = ["proporcionalidad_directa", "ecuaciones_lineales", "logaritmos"]
            links = engine.find_cross_subject_prereqs(weak_skills)
            
            assert len(links) > 0
            target_skills = [link["target_skill"] for link in links]
            assert "proporcionalidad_directa" in target_skills
            assert "ecuaciones_lineales" in target_skills
            
            # Verificar prerrequisitos específicos
            prop_links = [l for l in links if l["target_skill"] == "proporcionalidad_directa"]
            prereqs = [l["prerequisite"] for l in prop_links]
            assert "estequiometria" in prereqs
            assert "leyes_gases" in prereqs
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_error_classification(self):
        """Test clasificación de tipos de error."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="diag_test6", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            engine = DiagnosticsEngine(brain.paes_questions, brain.paes_examinator)
            
            from paes.questions import Question
            q = Question(
                test_type="M1", question_text="Test",
                options=["a", "b", "c", "d"], correct_answer="a",
                skill="proporcionalidad_directa", source_tier="F0",
            )
            
            # Respuesta vacía -> evidence gap
            error = engine._classify_error(q, "", "M1")
            assert error == ErrorType.EVIDENCE_GAP
            
            # Respuesta muy corta -> conceptual
            error = engine._classify_error(q, "x", "M1")
            assert error == ErrorType.CONCEPTUAL
            
            # Respuesta con números -> procedural
            error = engine._classify_error(q, "2x+3=7", "M1")
            assert error in [ErrorType.PROCEDURAL, ErrorType.CONCEPTUAL]
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_diagnostic_confidence_calculation(self):
        """Test cálculo de confianza diagnóstica."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="diag_test7", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            engine = DiagnosticsEngine(brain.paes_questions, brain.paes_examinator)
            
            from paes.diagnosis import SkillAssessment
            
            # Simular assessments con buena evidencia
            assessments = {
                "skill1": SkillAssessment(skill="skill1", test_type="M1"),
                "skill2": SkillAssessment(skill="skill2", test_type="M1"),
            }
            for sa in assessments.values():
                for _ in range(5):
                    sa.update(True)
                sa.update(False)
            
            confidence = engine._calculate_diagnostic_confidence(assessments)
            assert 0 <= confidence <= 1
            assert confidence > 0.5  # Con buena evidencia
            
            # Con poca evidencia
            assessments_low = {"skill3": SkillAssessment(skill="skill3", test_type="M1")}
            confidence_low = engine._calculate_diagnostic_confidence(assessments_low)
            assert confidence_low < confidence
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_estimate_uncertainty(self):
        """Test estimación de incertidumbre."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="diag_test8", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            engine = DiagnosticsEngine(brain.paes_questions, brain.paes_examinator)
            
            # Mucha evidencia, alta consistencia -> baja incertidumbre
            unc_low = engine.estimate_uncertainty("skill", 10, 0.9)
            assert unc_low < 0.2
            
            # Poca evidencia -> incertidumbre moderada
            unc_high = engine.estimate_uncertainty("skill", 1, 0.5)
            # Formula: 1/(1+1*0.5) * 0.5 = 0.33...
            assert 0.3 < unc_high < 0.4
            
            # Sin evidencia -> incertidumbre máxima
            unc_max = engine.estimate_uncertainty("skill", 0, 0.0)
            assert unc_max == 1.0
        finally:
            brain.sqlite.close()
            os.unlink(path)


class TestFullDiagnosticFlow:
    """Test de flujo diagnóstico completo integrado."""
    
    def test_full_diagnostic_workflow(self):
        """Test workflow completo: crear preguntas -> diagnóstico -> procesar -> resultado."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="full_diag", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            # Poblar con preguntas de múltiples skills
            from paes.questions import Question, BankType
            skills = ["proporcionalidad", "ecuaciones", "funciones", "trigonometria", "probabilidad"]
            for skill in skills:
                for i in range(4):
                    q = Question(
                        test_type="M1", question_text=f"{skill} Q{i}",
                        options=["a", "b", "c", "d"], correct_answer="a",
                        skill=skill, source_tier="F0",
                        bank_type=BankType.TRAINING,
                    )
                    brain.add_paes_question(q)
            
            # Ejecutar diagnóstico completo
            engine = DiagnosticsEngine(brain.paes_questions, brain.paes_examinator)
            
            # 1. Run initial diagnostic (now returns tuple)
            diag_result, session = engine.run_initial_diagnostic("M1", num_questions=15)
            assert diag_result.questions_used == 15
            assert diag_result.test_type == "M1"
            
            # 2. Simular sesión y procesar respuestas
            # Responder: primeras 10 correctas, últimas 5 incorrectas
            student_answers = {}
            time_per_q = {}
            help_levels = {}
            
            for i, qid in enumerate(session.questions):
                if i < 10:
                    student_answers[qid] = "a"
                else:
                    student_answers[qid] = "b"
                time_per_q[qid] = 5000
                help_levels[qid] = 0
            
            result = engine.process_diagnostic_answers(
                session, student_answers, time_per_question=time_per_q, help_levels={}
            )
            
            # Verificar resultado
            assert len(result.skill_assessments) >= 3  # Al menos 3 skills evaluadas
            assert result.diagnostic_confidence > 0
            assert len(result.weaknesses) >= 0
            assert len(result.recommendations) > 0
            assert result.diagnostic_confidence > 0
            
            print(f"✅ Diagnóstico completo: {len(result.skill_assessments)} skills, "
                  f"{len(result.weaknesses)} debilidades, "
                  f"confianza={result.diagnostic_confidence:.2f}")
            
        finally:
            brain.sqlite.close()
            os.unlink(path)