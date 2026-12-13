"""Tests de integración: núcleo + SQLite + batería autónoma."""

import pytest
import sys
import tempfile
import os
sys.path.insert(0, "src")

from core.engine import CerebroArtificial, BrainConfig, BrainState
from core.battery import StructuredBattery, create_paes_battery, ProblemCategory
from infrastructure.sqlite import SQLiteManager


class TestBrainInitialization:
    def test_initialize_creates_db(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="test_brain", db_path=path)
            brain = CerebroArtificial(config)
            assert brain.initialize() == True
            assert brain.sqlite is not None
            assert os.path.exists(path)
        finally:
            if brain.sqlite:
                brain.sqlite.close()
            if os.path.exists(path):
                os.unlink(path)

    def test_genesis_genes_created(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="test_brain", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            # Verificar gen maestro V1 existe
            assert brain.active_gene is not None
            assert brain.active_gene.gene_type.value == "master"
            assert brain.active_generation is not None
            assert brain.active_generation.status == "active"
            assert len(brain.gene_bank.genes) >= 1
            assert len(brain.gene_bank.families) >= 6  # familias base
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_state_persistence(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="persist_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            # Añadir algo a memoria episódica
            from memory.episodic import Episode, EpisodeType
            ep = Episode(episode_type=EpisodeType.EXERCISE, subject="M1",
                         topic="test", content={"q": "1+1"}, outcome="correct")
            brain.episodic.add(ep)
            brain.save_state()

            # Reinstanciar y verificar
            brain2 = CerebroArtificial(BrainConfig(brain_id="persist_test", db_path=path))
            brain2.initialize()
            assert len(brain2.episodic.episodes) >= 1
        finally:
            brain.sqlite.close()
            brain2.sqlite.close()
            os.unlink(path)


class TestAutonomousReasoning:
    def test_arithmetic_autonomous(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="arith_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            result = brain.solve_autonomous({
                "type": "arithmetic",
                "expression": "2 + 3 * 4"
            })
            assert result.success == True
            assert result.conclusion == 14
            assert result.method.value == "deduction"
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_logic_autonomous(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="logic_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            result = brain.solve_autonomous({
                "type": "logic",
                "premises": ["A"],
                "rules": [lambda facts: {"B"} if "A" in facts else set()]
            })
            assert result.success == True
            assert "B" in result.conclusion
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_search_autonomous(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="search_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            result = brain.solve_autonomous({
                "type": "search",
                "start": "A",
                "goal": "D",
                "neighbors_fn": lambda n: {
                    "A": [("B", 1), ("C", 4)],
                    "B": [("C", 2), ("D", 5)],
                    "C": [("D", 1)],
                    "D": [],
                }.get(n, []),
                "heuristic_fn": lambda n, g: 0,
            })
            assert result.success == True
            assert result.conclusion == ["A", "B", "C", "D"]
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_bayes_autonomous(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="bayes_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            result = brain.solve_autonomous({
                "type": "probabilistic",
                "prior": 0.3,
                "likelihood": 0.8,
                "evidence": 0.5,
            })
            assert result.success == True
            assert abs(result.conclusion - 0.48) < 0.01
        finally:
            brain.sqlite.close()
            os.unlink(path)


class TestStructuredBattery:
    def test_battery_runs_autonomous(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="battery_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            battery = StructuredBattery(brain)
            result = battery.run_battery()

            # Verificar resultados
            assert result.total_problems > 0
            assert len(result.attempts) == result.total_problems
            assert result.autonomy_rate == 1.0  # 100% autónomo
            assert "autonomous" in result.accuracy_by_class

            # Verificar que todos los intentos son autónomos
            for attempt in result.attempts:
                assert attempt.resolution_class == "autonomous"
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_battery_accuracy(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="accuracy_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            battery = StructuredBattery(brain)
            result = battery.run_battery([ProblemCategory.ARITHMETIC, ProblemCategory.LOGIC])

            # Al menos 80% accuracy en aritmética/lógica básica
            assert result.accuracy_by_class.get("autonomous", 0) >= 0.8
        finally:
            brain.sqlite.close()
            os.unlink(path)


class TestPAESIntegration:
    def test_paes_syllabus_loading(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="paes_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            # Cargar temario M1
            topics = [
                {"id": "t1", "axis": "algebra", "subtopic": "proporcionalidad",
                 "description": "Proporcionalidad directa e inversa", "weight": 0.15},
                {"id": "t2", "axis": "algebra", "subtopic": "funciones",
                 "description": "Funciones lineales y cuadráticas", "weight": 0.20},
            ]
            brain.load_paes_syllabus("M1", topics)

            syllabus = brain.paes_sources.get_syllabus("M1")
            assert len(syllabus) == 2
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_paes_exam_flow(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="exam_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            # Poblar banco reservado (necesita al menos 50 para examen por defecto)
            from paes.questions import Question, BankType, DifficultyLevel
            for i in range(60):
                q = Question(
                    test_type="M1", question_text=f"Pregunta {i}",
                    options=["a", "b", "c", "d"], correct_answer="a",
                    bank_type=BankType.RESERVED_EXAMINATION,
                )
                brain.add_paes_question(q)

            # Crear ensayo con 10 preguntas
            session_id = brain.schedule_exam("M1", num_questions=10)
            assert session_id is not None

            # Responder
            session = brain.paes_examinator.sessions[session_id]
            for qid in session.questions:
                brain.submit_exam_answer(session_id, qid, "a")

            # Completar
            result = brain.complete_exam(session_id)
            assert result["correct"] == 10
            assert result["estimated_score"] is not None
        finally:
            brain.sqlite.close()
            os.unlink(path)


class TestLearningAndMemory:
    def test_episodic_to_semantic_consolidation(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="mem_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            # Crear episodio de ejercicio correcto
            from memory.episodic import Episode, EpisodeType
            ep = Episode(
                episode_type=EpisodeType.EXERCISE,
                subject="M1", topic="proporcionalidad",
                content={"concept": "proporcionalidad_directa", "attributes": {"type": "math"}},
                outcome="correct", duration_ms=5000
            )
            brain.learn_from_experience(ep)

            # Verificar consolidación a semántica
            concepts = brain.semantic.find_by_attribute("type", "math")
            assert len(concepts) >= 1
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_procedural_learning(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="proc_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            # Registrar procedimiento
            from memory.procedural import Procedure
            proc = Procedure(
                name="resolver_proporcion",
                subject="M1",
                skill_tags=["proporcionalidad"],
                steps=[{"step": 1, "action": "identificar_terminos"},
                       {"step": 2, "action": "calcular_ratio"},
                       {"step": 3, "action": "aplicar"}],
                applicability={"topic": 1.0, "level": 0.8},
            )
            brain.procedural.add_procedure(proc)

            # Buscar aplicable
            applicable = brain.procedural.find_applicable({"topic": 1.0, "level": 0.8})
            assert len(applicable) == 1
            assert applicable[0].name == "resolver_proporcion"
        finally:
            brain.sqlite.close()
            os.unlink(path)


class TestGeneticEvolution:
    def test_evolution_cycle(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="evo_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            # Crear dos candidatos
            from genetic.gene import Gene, GeneType
            c1 = Gene(gene_type=GeneType.SPECIALIZED, name="Cand1", family_ids=[], generation=2)
            c2 = Gene(gene_type=GeneType.SPECIALIZED, name="Cand2", family_ids=[], generation=2)
            brain.gene_bank.add_gene(c1)
            brain.gene_bank.add_gene(c2)

            # Ejecutar ciclo
            result = brain.run_evolution_cycle(c1, c2)
            assert "outcome" in result
            assert result["outcome"] in ["active_wins", "candidate_1_wins", "candidate_2_wins", "tie", "insufficient_evidence"]
        finally:
            brain.sqlite.close()
            os.unlink(path)


class TestResourceRegulation:
    def test_resource_request(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="res_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            from resources.regulator import ResourceRequest, TaskType, ResourceType
            request = ResourceRequest(
                task_type=TaskType.TEACHING,
                required_quality=0.8,
                preferred_resources=[ResourceType.DETERMINISTIC, ResourceType.LOCAL_MODEL],
            )
            allocation = brain.regulator.request_resource(request)
            assert allocation.resource in [ResourceType.DETERMINISTIC, ResourceType.LOCAL_MODEL]
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_quota_enforcement(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="quota_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            # Cuota de dinero = 0 (hard limit)
            from resources.quotas import QuotaType
            ok = brain.quotas.consume(QuotaType.MONEY, 100)
            assert ok == False  # Debe bloquear

            # Cuota CPU (soft limit)
            ok = brain.quotas.consume(QuotaType.CPU_SECONDS, 10)
            assert ok == True
        finally:
            brain.sqlite.close()
            os.unlink(path)


class TestAgents:
    def test_agent_initialization(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="agent_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            brain.initialize_agents()

            assert len(brain.agents) == 6
            from agents.base import AgentRole
            for role in [AgentRole.MAESTRO, AgentRole.PROFESOR_M1, AgentRole.PROFESOR_CIENCIAS,
                         AgentRole.PROFESOR_LENGUAJE, AgentRole.EXAMINADOR, AgentRole.SUPERVISOR]:
                assert role in brain.agents
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_maestro_overview(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="maestro_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            brain.initialize_agents()

            from agents.base import AgentRole
            overview = brain.agents[AgentRole.MAESTRO].get_overview()
            assert "study_hours" in overview
            assert "coverage" in overview
            assert "priorities" in overview
        finally:
            brain.sqlite.close()
            os.unlink(path)


class TestHealthAndStatus:
    def test_health_check(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="health_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            health = brain.health_check()
            assert health["healthy"] == True
            assert health["brain_id"] == "health_test"
            assert health["db_connected"] == True
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_get_status(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="status_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            status = brain.get_status()
            assert status["brain_id"] == "status_test"
            assert "autonomy_rate" in status
            assert "memories" in status
            assert "paes_states" in status
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_shutdown(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="shutdown_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            brain.shutdown()
            assert brain.state == BrainState.RESTING
            # BD cerrada
        finally:
            if os.path.exists(path):
                os.unlink(path)


class TestAutonomyMetrics:
    def test_autonomy_rate_calculation(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="autonomy_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()

            # Ejecutar batería
            battery = StructuredBattery(brain)
            battery.run_battery()

            # Verificar tasa de autonomía
            rate = brain.get_autonomy_rate()
            assert rate == 1.0  # 100% autónomo

            dist = brain.get_resolution_distribution()
            assert dist["autonomous"] > 0
            assert dist["delegated"] == 0
        finally:
            brain.sqlite.close()
            os.unlink(path)