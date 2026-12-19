"""
Motor principal del Cerebro Artificial: orquesta unidades, grafo, razonamiento, aprendizaje,
memorias, genética, inmunidad, investigación, recursos, infraestructura, PAES y agentes.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid
import json

from .units import CognitiveUnit, UnitType, UnitTransition
from .graph import CognitiveGraph, Node, Relation, RelationType
from .reasoning import ReasoningEngine, ReasoningMethod, ReasoningResult
from .learning import LearningEngine, OjaRule, QLearning, NEATInspired

from memory.working import WorkingMemory
from memory.episodic import EpisodicMemory, Episode, EpisodeType
from memory.semantic import SemanticMemory, Concept
from memory.procedural import ProceduralMemory, Procedure
from memory.genetic import GeneticMemory
from memory.metamemory import Metamemory, MemoryTrace, MemoryState

from genetic.nodes import Node as GenNode, Class, Subclass, Family
from genetic.gene import Gene, Generation, GeneBank, GeneType
from genetic.selection import ChampionChallenger, Competitor, SelectionCriteria
from genetic.multiobjective import NSGAIISelector

from immune.detector import AnomalyDetector, AnomalyType
from immune.quarantine import QuarantineManager, QuarantineReason
from immune.recovery import RecoveryManager, RecoveryLevel

from research.hypothesis import HypothesisManager, Hypothesis
from research.experiment import ExperimentRunner, Experiment
from research.dreamcoder import DreamCoderInspired

from resources.regulator import ResourceRegulator, ResourceRequest, TaskType
from resources.quotas import QuotaManager, QuotaType
from resources.cleanup import CleanupManager

from infrastructure.sqlite import SQLiteManager
from infrastructure.events import EventBus, Event, EventPriority
from infrastructure.sync import SyncManager

from paes.sources import PAESSourceManager, SourceTier, TestType
from paes.questions import PAESQuestionBank, Question, BankType
from paes.examinator import Examinator, EvaluationMode
from paes.diagnosis import DiagnosticsEngine
from paes.metrics import PAESMetrics, MetricType

from agents.base import BaseAgent, AgentRole
from agents.maestro import MaestroAgent
from agents.profesor_m1 import ProfesorM1Agent
from agents.profesor_ciencias import ProfesorCienciasAgent
from agents.profesor_lenguaje import ProfesorLenguajeAgent
from agents.examinador import ExaminadorAgent
from agents.supervisor import SupervisorAgent

from interface.base import LLMAdapter, ResolutionClass
from infrastructure.adapters.external_exercise_provider import ExerciseProviderFactory
from interface.classifier import ResolutionClassifier
from interface.ollama import OllamaAdapter
from interface.nvidia import NVIDIAAdapter
from interface.gemini import GeminiAdapter


class BrainState(Enum):
    RESTING = "resting"
    LEARNING = "learning"
    RESEARCHING = "researching"
    EVOLVING = "evolving"
    CONSOLIDATING = "consolidating"
    RECOVERING = "recovering"


@dataclass
class BrainConfig:
    """Configuración del cerebro individual."""
    brain_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    db_path: str = ""
    max_working_memory: int = 100
    max_episodes: int = 10000
    enable_llm_adapters: bool = False
    ollama_model: str = "qwen2.5:1.5b"
    resource_limits: Dict = field(default_factory=dict)


class CerebroArtificial:
    """
    Núcleo racional principal: combina procedimientos simbólicos, probabilísticos
    y neuronales acotados. Funciona SIN LLM externo en modo autónomo.
    """

    def __init__(self, config: BrainConfig = None):
        self.config = config or BrainConfig()
        self.brain_id = self.config.brain_id
        self.state = BrainState.RESTING
        self.created_at = time.time()
        self.version = "0.1.0-dev"

        # --- Núcleo Cognitivo ---
        self.graph = CognitiveGraph()
        self.reasoning = ReasoningEngine()
        self.learning = LearningEngine()
        self.units: Dict[str, CognitiveUnit] = {}

        # --- 6 Memorias + Metamemoria ---
        self.working = WorkingMemory(capacity=self.config.max_working_memory)
        self.episodic = EpisodicMemory(max_episodes=self.config.max_episodes)
        self.semantic = SemanticMemory()
        self.procedural = ProceduralMemory()
        self.genetic_memory = GeneticMemory()
        self.metamemory = Metamemory()

        # --- Motor Genético ---
        self.gene_bank = GeneBank()
        self.selector = ChampionChallenger()
        self.nsga_selector = NSGAIISelector(
            maximize=["correctness", "autonomy", "transfer", "stability"],
            minimize=["compute_cost", "storage_cost"],
        )
        self.active_gene: Optional[Gene] = None
        self.active_generation: Optional[Generation] = None

        # --- Sistema Inmunológico ---
        self.detector = AnomalyDetector()
        self.quarantine = QuarantineManager()
        self.recovery = RecoveryManager()

        # --- Investigación Autónoma ---
        self.hypotheses = HypothesisManager()
        self.experiments = ExperimentRunner()
        self.dreamcoder = DreamCoderInspired()

        # --- Regulación de Recursos ---
        self.regulator = ResourceRegulator()
        self.quotas = QuotaManager.create_zero_budget()
        self.cleanup = CleanupManager()

        # --- Infraestructura ---
        self.sqlite: Optional[SQLiteManager] = None
        self.events = EventBus()
        self.sync = SyncManager(self.brain_id)

        # --- Módulo PAES ---
        self.paes_sources = PAESSourceManager()
        self.paes_questions = PAESQuestionBank()

        # Configurar proveedor externo de ejercicios
        self._setup_exercise_provider()

        self.paes_examinator = Examinator(self.paes_questions, external_provider=self.exercise_provider)
        self.paes_diagnostics = DiagnosticsEngine(self.paes_questions, self.paes_examinator)
        self.paes_metrics = PAESMetrics()

        # --- 6 Agentes Especializados ---
        self.agents: Dict[AgentRole, BaseAgent] = {}

        # --- Adaptadores LLM (opcionales, desactivados por defecto) ---
        self.llm_adapters: Dict[str, LLMAdapter] = {}
        self.classifier = ResolutionClassifier()
        self.llm_interactions: List = []

        # --- Métricas de Sesión ---
        self.session_metrics: Dict = {
            "autonomous_count": 0,
            "mediated_count": 0,
            "assisted_count": 0,
            "delegated_count": 0,
            "unclassifiable_count": 0,
            "total_attempts": 0,
        }

        # Registrar handlers de eventos por defecto
        self._register_default_handlers()

    def _register_default_handlers(self):
        """Registra handlers por defecto para eventos del sistema nervioso."""
        self.events.subscribe_role("supervisor", self._handle_anomaly)
        self.events.subscribe_role("maestro", self._handle_academic_event)

    def _handle_anomaly(self, event: Event):
        """Handler por defecto para anomalías."""
        pass  # El supervisor lo procesará

    def _handle_academic_event(self, event: Event):
        """Handler por defecto para eventos académicos."""
        pass

    # ============================================================
    # INICIALIZACIÓN Y PERSISTENCIA
    # ============================================================

    async def initialize(self, db_path: str = None) -> bool:
        """Inicializa el cerebro: BD, esquema, datos base."""
        try:
            path = db_path or self.config.db_path or f"data/{self.brain_id}.db"
            self.sqlite = SQLiteManager(path, self.brain_id)
            self.config.db_path = path

            # Cargar gen V1 si existe, sino crear semillas
            self._load_or_create_genesis()

            # Cargar estado previo si existe
            self._load_state()

            # Cargar preguntas PAES desde SQLite
            self._load_paes_questions()

            # Configurar proveedor externo de ejercicios
            self._setup_exercise_provider()

            self.state = BrainState.RESTING
            self._audit("system", "initialize", "brain", self.brain_id, details={"version": self.version})
            return True
        except Exception as e:
            self._audit("system", "initialize", "brain", self.brain_id,
                        details={"error": str(e)})
            return False

    def _load_or_create_genesis(self):
        """Crea gen V1 base (semillas verificadas) si no existe."""
        if self.gene_bank.genes:
            # Buscar gen activo
            for gene in self.gene_bank.genes.values():
                gen = self.gene_bank.get_active_generation(gene.gene_id)
                if gen:
                    self.active_gene = gene
                    self.active_generation = gen
                    return

        # Crear semillas base (Gen V1)
        self._create_genesis_genes()

    def _create_genesis_genes(self):
        """Crea familias, clases y gen V1 base."""
        # Familias base
        families = [
            Family(name="reasoning_core", class_ids=[], subclass_ids=[],
                   activation_rules={"mode": "autonomous"},
                   cooperation_protocol="sequential"),
            Family(name="learning_core", class_ids=[], subclass_ids=[],
                   activation_rules={"mode": "adaptive"},
                   cooperation_protocol="feedback"),
            Family(name="memory_consolidation", class_ids=[], subclass_ids=[],
                   activation_rules={"trigger": "retention_drop"},
                   cooperation_protocol="batch"),
            Family(name="paes_m1", class_ids=[], subclass_ids=[],
                   activation_rules={"subject": "M1"},
                   cooperation_protocol="teaching"),
            Family(name="paes_ciencias", class_ids=[], subclass_ids=[],
                   activation_rules={"subject": "Ciencias"},
                   cooperation_protocol="teaching"),
            Family(name="paes_lenguaje", class_ids=[], subclass_ids=[],
                   activation_rules={"subject": "Lenguaje"},
                   cooperation_protocol="teaching"),
        ]

        for fam in families:
            self.gene_bank.add_family(fam)

        # Gen maestro V1
        master_gene = Gene(
            gene_type=GeneType.MASTER,
            name="Gen_V1_Master",
            family_ids=[f.family_id for f in families],
            activation_rules={"default": True},
            cooperation_rules={"mode": "selective"},
            version=1,
            generation=1,
        )
        self.gene_bank.add_gene(master_gene)

        # Generación consolidada
        gen = Generation(
            gene_id=master_gene.gene_id,
            gene_version=1,
            status="active",
            validated_at=time.time(),
            promoted_at=time.time(),
        )
        self.gene_bank.add_generation(gen)
        gen.promote()  # Generation has promote(), not Gene

        self.active_gene = master_gene
        self.active_generation = gen

    def _setup_exercise_provider(self):
        """Configura proveedor externo de ejercicios PAES."""
        from src.infrastructure.adapters.external_exercise_provider import ExerciseProviderFactory

        # Usar create_from_env que respeta el mock inyectado para tests
        self.exercise_provider = ExerciseProviderFactory.create_from_env()

    def _load_state(self):
        """Carga estado COMPLETO previo desde SQLite."""
        if not self.sqlite:
            return

        # 1. Cargar memoria episódica
        episodes = self.sqlite.get_episodes(limit=10000)
        for ep_data in episodes:
            from memory.episodic import Episode, EpisodeType
            ep = Episode(
                episode_id=ep_data["episode_id"],
                episode_type=EpisodeType(ep_data["episode_type"]),
                timestamp=ep_data["timestamp"],
                subject=ep_data["subject"],
                topic=ep_data["topic"],
                content=json.loads(ep_data["content"]) if isinstance(ep_data["content"], str) else ep_data["content"],
                outcome=ep_data["outcome"],
                duration_ms=ep_data["duration_ms"],
                help_level=ep_data["help_level"],
                retention_score=ep_data["retention_score"],
                last_reviewed=ep_data["last_reviewed"],
                review_count=ep_data["review_count"],
                metadata=json.loads(ep_data["metadata"]) if isinstance(ep_data["metadata"], str) else ep_data["metadata"],
            )
            self.episodic.episodes[ep.episode_id] = ep
            self.episodic.timeline.append(ep.episode_id)
            self.episodic.by_subject.setdefault(ep.subject, []).append(ep.episode_id)
            self.episodic.by_topic.setdefault(ep.topic, []).append(ep.episode_id)
            self.episodic.by_type.setdefault(ep.episode_type.value, []).append(ep.episode_id)

        # 2. Cargar memoria semántica
        concepts = self.sqlite.get_concepts(limit=10000)
        for c_data in concepts:
            from memory.semantic import Concept
            concept = Concept(
                concept_id=c_data["concept_id"],
                name=c_data["name"],
                description=c_data.get("description", ""),
                subject=c_data["subject"],
                attributes=json.loads(c_data["attributes"]) if isinstance(c_data["attributes"], str) else c_data["attributes"],
                relationships=json.loads(c_data["relationships"]) if isinstance(c_data["relationships"], str) else c_data["relationships"],
                source_refs=json.loads(c_data["source_refs"]) if isinstance(c_data["source_refs"], str) else c_data["source_refs"],
                confidence=c_data["confidence"],
                version=c_data.get("version", 1),
                created_at=c_data["created_at"],
                updated_at=c_data["updated_at"],
            )
            self.semantic.concepts[concept.concept_id] = concept
            self.semantic.name_index[concept.name] = concept.concept_id
            # by_subject index no existe en SemanticMemory, se omite

        # 3. Cargar memoria procedimental
        procedures = self.sqlite.get_procedures(limit=10000)
        for p_data in procedures:
            from memory.procedural import Procedure
            proc = Procedure(
                proc_id=p_data["proc_id"],
                name=p_data["name"],
                description=p_data.get("description", ""),
                subject=p_data.get("subject", ""),
                skill_tags=json.loads(p_data["skill_tags"]) if isinstance(p_data["skill_tags"], str) else p_data["skill_tags"],
                steps=json.loads(p_data["steps"]) if isinstance(p_data["steps"], str) else p_data["steps"],
                preconditions=json.loads(p_data["preconditions"]) if isinstance(p_data["preconditions"], str) else p_data["preconditions"],
                postconditions=json.loads(p_data["postconditions"]) if isinstance(p_data["postconditions"], str) else p_data["postconditions"],
                applicability=json.loads(p_data["applicability"]) if isinstance(p_data["applicability"], str) else p_data["applicability"],
                success_rate=p_data["success_rate"],
                avg_duration_ms=p_data["avg_duration_ms"],
                usage_count=p_data["usage_count"],
                created_at=p_data["created_at"],
                updated_at=p_data["updated_at"],
                version=p_data.get("version", 1),
                source=p_data.get("source", "learned"),
            )
            self.procedural.procedures[proc.proc_id] = proc
            self.procedural.by_subject.setdefault(proc.subject, []).append(proc.proc_id)
            for skill in proc.skill_tags:
                self.procedural.by_skill.setdefault(skill, []).append(proc.proc_id)

        # 4. Cargar memoria genética (genes, generaciones)
        genes = self.sqlite.get_genes(limit=1000)
        for g_data in genes:
            from genetic.gene import Gene, GeneType
            gene = Gene(
                gene_id=g_data["gene_id"],
                gene_type=GeneType(g_data["gene_type"]),
                name=g_data["name"],
                family_ids=json.loads(g_data["family_ids"]) if isinstance(g_data["family_ids"], str) else g_data["family_ids"],
                activation_rules=json.loads(g_data["activation_rules"]) if isinstance(g_data["activation_rules"], str) else g_data["activation_rules"],
                cooperation_rules=json.loads(g_data["cooperation_rules"]) if isinstance(g_data["cooperation_rules"], str) else g_data["cooperation_rules"],
                version=g_data["version"],
                generation=g_data["generation"],
                metrics=json.loads(g_data["metrics"]) if isinstance(g_data["metrics"], str) else g_data["metrics"],
                cost_estimate=g_data["cost_estimate"],
                status=g_data["status"],
            )
            self.gene_bank.genes[gene.gene_id] = gene

        generations = self.sqlite.get_generations(limit=1000)
        for gen_data in generations:
            from genetic.gene import Generation
            gen = Generation(
                generation_id=gen_data["generation_id"],
                gene_id=gen_data["gene_id"],
                gene_version=gen_data["gene_version"],
                status=gen_data["status"],
                validated_at=gen_data["validated_at"],
                promoted_at=gen_data["promoted_at"],
                metrics=json.loads(gen_data["metrics"]) if isinstance(gen_data["metrics"], str) else gen_data["metrics"],
            )
            self.gene_bank.generations[gen.generation_id] = gen

            # Restaurar gen activo
            if gen_data["status"] == "active":
                gene = self.gene_bank.get_gene(gen_data["gene_id"])
                if gene:
                    self.active_gene = gene
                    self.active_generation = gen

        # 5. Cargar familias
        families = self.sqlite.get_families(limit=1000)
        for f_data in families:
            from genetic.nodes import Family
            fam = Family(
                family_id=f_data["family_id"],
                name=f_data["name"],
                class_ids=json.loads(f_data["class_ids"]) if isinstance(f_data["class_ids"], str) else f_data["class_ids"],
                subclass_ids=json.loads(f_data["subclass_ids"]) if isinstance(f_data["subclass_ids"], str) else f_data["subclass_ids"],
                activation_rules=json.loads(f_data["activation_rules"]) if isinstance(f_data["activation_rules"], str) else f_data["activation_rules"],
                cooperation_protocol=f_data["cooperation_protocol"],
            )
            self.gene_bank.families[fam.family_id] = fam

        # 6. Cargar métricas de sesión
        session_metrics = self.sqlite.get_session_metrics(self.brain_id)
        if session_metrics:
            self.session_metrics = session_metrics

        # 7. Cargar preguntas PAES
        self._load_paes_questions()

        # 8. Cargar estado PAES (examenes, diagnósticos)
        self._load_paes_state()

    def _load_paes_questions(self):
        """Carga preguntas PAES desde SQLite a los bancos en memoria."""
        if not self.sqlite:
            return
        for bank_type_str in ["training", "genetic_validation", "reserved_examination"]:
            from paes.questions import BankType
            bank_type = BankType(bank_type_str)
            questions = self.sqlite.get_questions(bank_type_str, limit=10000)
            for q_data in questions:
                from paes.questions import Question, BankType as QBankType, DifficultyLevel
                # Derivar difficulty de difficulty_estimate
                diff_est = q_data["difficulty_estimate"]
                if diff_est < 0.4:
                    difficulty = DifficultyLevel.BASIC
                elif diff_est < 0.7:
                    difficulty = DifficultyLevel.INTERMEDIATE
                else:
                    difficulty = DifficultyLevel.ADVANCED

                q = Question(
                    question_id=q_data["question_id"],
                    test_type=q_data["test_type"],
                    axis=q_data["axis"],
                    subtopic=q_data["subtopic"],
                    skill=q_data["skill"],
                    difficulty=difficulty,
                    difficulty_estimate=q_data["difficulty_estimate"],
                    source_tier=q_data["source_tier"],
                    source_ref=q_data["source_ref"],
                    question_text=q_data["question_text"],
                    options=json.loads(q_data["options"]) if isinstance(q_data["options"], str) else q_data["options"],
                    correct_answer=q_data["correct_answer"],
                    explanation=q_data["explanation"],
                    prerequisites=json.loads(q_data["prerequisites"]) if isinstance(q_data["prerequisites"], str) else q_data["prerequisites"],
                    distractors_analysis=json.loads(q_data["distractors_analysis"]) if isinstance(q_data["distractors_analysis"], str) else q_data["distractors_analysis"],
                    strategies=json.loads(q_data["strategies"]) if isinstance(q_data["strategies"], str) else q_data["strategies"],
                    verified=bool(q_data["verified"]),
                    bank_type=bank_type,
                    created_at=q_data["created_at"],
                    exposure_count=q_data["exposure_count"],
                )
                self.paes_questions.add_question(q)

    def _load_paes_state(self):
        """Carga estado PAES: exámenes, diagnósticos, métricas."""
        if not self.sqlite:
            return
        # Cargar exámenes
        exams = self.sqlite.get_exams(limit=1000)
        for e_data in exams:
            from paes.examinator import ExamSession, EvaluationMode
            session = ExamSession(
                session_id=e_data["session_id"],
                test_type=e_data["test_type"],
                mode=EvaluationMode(e_data["mode"]),
                num_questions=e_data["num_questions"],
                questions=json.loads(e_data["questions"]) if isinstance(e_data["questions"], str) else e_data["questions"],
                answers=json.loads(e_data["answers"]) if isinstance(e_data["answers"], str) else e_data["answers"],
                started_at=e_data["started_at"],
                completed_at=e_data["completed_at"],
                score=e_data["score"],
                status=e_data["status"],
            )
            self.paes_examinator.sessions[session.session_id] = session

        # Cargar diagnósticos
        diagnostics = self.sqlite.get_diagnostics(limit=1000)
        for d_data in diagnostics:
            from paes.diagnosis import DiagnosticResult
            diag = DiagnosticResult(
                diagnostic_id=d_data["diagnostic_id"],
                test_type=d_data["test_type"],
                timestamp=d_data["timestamp"],
                baseline=json.loads(d_data["baseline"]) if isinstance(d_data["baseline"], str) else d_data["baseline"],
                weaknesses=json.loads(d_data["weaknesses"]) if isinstance(d_data["weaknesses"], str) else d_data["weaknesses"],
                recommendations=json.loads(d_data["recommendations"]) if isinstance(d_data["recommendations"], str) else d_data["recommendations"],
                uncertainty=d_data["uncertainty"],
            )
            self.paes_diagnostics.diagnostics[d_data["diagnostic_id"]] = diag

    def save_state(self):
        """Guarda estado COMPLETO en SQLite usando SQL directo para evitar problemas con métodos wrapper."""
        if not self.sqlite:
            return

        conn = self.sqlite._get_conn()
        cursor = conn.cursor()

        try:
            # 1. Memoria episódica
            for ep in self.episodic.episodes.values():
                cursor.execute("""
                    INSERT OR REPLACE INTO episodic_memory (episode_id, episode_type, timestamp, subject, topic, content,
                        outcome, duration_ms, help_level, retention_score, last_reviewed, review_count, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (ep.episode_id, ep.episode_type.value, ep.timestamp, ep.subject, ep.topic, json.dumps(ep.content),
                      ep.outcome, ep.duration_ms, ep.help_level, ep.retention_score, ep.last_reviewed, ep.review_count,
                      json.dumps(ep.metadata)))

            # 2. Memoria semántica
            for concept in self.semantic.concepts.values():
                cursor.execute("""
                    INSERT OR REPLACE INTO semantic_memory (concept_id, name, description, subject, attributes,
                        relationships, confidence, source_refs, version, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (concept.concept_id, concept.name, concept.description, concept.subject,
                      json.dumps(concept.attributes), json.dumps(concept.relationships), concept.confidence,
                      json.dumps(concept.source_refs), concept.version, concept.created_at, concept.updated_at))

            # 3. Memoria procedimental
            for proc in self.procedural.procedures.values():
                cursor.execute("""
                    INSERT OR REPLACE INTO procedural_memory (proc_id, name, description, subject, skill_tags,
                        steps, preconditions, postconditions, applicability, success_rate, usage_count,
                        avg_duration_ms, source, version, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (proc.proc_id, proc.name, proc.description, proc.subject,
                      json.dumps(proc.skill_tags), json.dumps(proc.steps),
                      json.dumps(proc.preconditions), json.dumps(proc.postconditions),
                      json.dumps(proc.applicability), proc.success_rate, proc.usage_count,
                      proc.avg_duration_ms, proc.source, proc.version, proc.created_at, proc.updated_at))

            # 4. Genético: genes
            for gene in self.gene_bank.genes.values():
                cursor.execute("""
                    INSERT OR REPLACE INTO genes (gene_id, gene_type, name, family_ids, activation_rules,
                        cooperation_rules, parameters, version, parent_gene_id, generation, created_at,
                        metrics, evidence_refs, compatibility, cost_estimate, content_hash, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (gene.gene_id, gene.gene_type.value, gene.name,
                      json.dumps(gene.family_ids), json.dumps(gene.activation_rules),
                      json.dumps(gene.cooperation_rules), json.dumps(gene.parameters),
                      gene.version, gene.parent_gene_id, gene.generation, gene.created_at,
                      json.dumps(gene.metrics), json.dumps(gene.evidence_refs),
                      json.dumps(gene.compatibility), gene.cost_estimate,
                      gene.content_hash, gene.status))

            # 5. Genético: generaciones
            for gen in self.gene_bank.generations.values():
                cursor.execute("""
                    INSERT OR REPLACE INTO generations (generation_id, gene_id, gene_version, status,
                        validated_at, promoted_at, deprecated_at, metrics, evidence_refs, test_results, rollback_info)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (gen.generation_id, gen.gene_id, gen.gene_version, gen.status,
                      gen.validated_at, gen.promoted_at, gen.deprecated_at,
                      json.dumps(gen.metrics), json.dumps(gen.evidence_refs),
                      json.dumps(gen.test_results), json.dumps(gen.rollback_info)))

            # 6. Genético: familias
            for fam in self.gene_bank.families.values():
                cursor.execute("""
                    INSERT OR REPLACE INTO families (family_id, name, class_ids, subclass_ids,
                        activation_rules, cooperation_protocol, version, content_hash, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (fam.family_id, fam.name,
                      json.dumps(fam.class_ids), json.dumps(fam.subclass_ids),
                      json.dumps(fam.activation_rules), fam.cooperation_protocol,
                      fam.version, fam.content_hash, fam.created_at))

            # 7. Métricas de sesión
            self.sqlite.save_session_metrics(self.brain_id, self.session_metrics)

            # 8. Preguntas PAES
            for bank_type, question_ids in self.paes_questions.by_bank.items():
                for qid in question_ids:
                    q = self.paes_questions.questions.get(qid)
                    if q:
                        self.sqlite.add_question(q.to_dict())

            # 9. Exámenes PAES
            for session in self.paes_examinator.sessions.values():
                # Para sesiones completadas, preservar evidence y result ya guardados
                # complete_exam_external ya los guardó con evidencia completa
                existing = self.sqlite.get_exam(session.session_id)
                if existing and existing.get("evidence") and existing.get("result"):
                    # Sesión ya completada con evidencia - no sobrescribir
                    continue
                self.sqlite.add_exam({
                    "session_id": session.session_id,
                    "test_type": session.test_type,
                    "mode": session.mode.value if hasattr(session.mode, 'value') else session.mode,
                    "num_questions": len(session.questions),
                    "questions": session.questions,
                    "answers": session.answers,
                    "started_at": session.started_at,
                    "completed_at": session.ended_at,
                })

            # 10. Métricas de sesión
            self.sqlite.save_session_metrics(self.brain_id, self.session_metrics)

            conn.commit()
        except Exception as e:
            conn.rollback()
            raise

    def load_state(self):
        """Carga estado completo desde SQLite (alias público)."""
        self._load_state()
        # Restaurar gen activo si existe
        if not self.active_gene and self.gene_bank.genes:
            for gene in self.gene_bank.genes.values():
                gen = self.gene_bank.get_active_generation(gene.gene_id)
                if gen:
                    self.active_gene = gene
                    self.active_generation = gen
                    break

    def _audit(self, agent: str, operation: str, entity_type: str = None,
               entity_id: str = None, before: Dict = None, after: Dict = None,
               details: Dict = None):
        """Auditoría automática."""
        if self.sqlite:
            self.sqlite.audit(agent, operation, entity_type, entity_id, before, after, details)

    # ============================================================
    # RAZONAMIENTO AUTÓNOMO (sin LLM)
    # ============================================================

    def solve_autonomous(self, problem: Dict) -> ReasoningResult:
        """
        Resuelve problema usando solo recursos internos (autónomo).
        Clasificación: AUTONOMOUS según §17.
        """
        self.session_metrics["total_attempts"] += 1
        self.session_metrics["autonomous_count"] += 1

        # Seleccionar método por tipo de problema
        problem_type = problem.get("type", "unknown")

        if problem_type == "arithmetic":
            return self._solve_arithmetic(problem)
        elif problem_type == "logic":
            return self._solve_logic(problem)
        elif problem_type == "search":
            return self._solve_search(problem)
        elif problem_type == "probabilistic":
            return self._solve_probabilistic(problem)
        elif problem_type == "constraint":
            return self._solve_constraint(problem)
        else:
            # Fallback: deducción general
            return self._solve_general(problem)

    def _solve_arithmetic(self, problem: Dict) -> ReasoningResult:
        """Resuelve problemas aritméticos con cálculo determinista."""
        expr = problem.get("expression", "")
        try:
            # Evaluación segura (solo operaciones básicas)
            allowed = {"__builtins__": {}}
            result = eval(expr, allowed, {})
            return ReasoningResult(
                success=True, conclusion=result, traces=[],
                method=ReasoningMethod.DEDUCTION, confidence=1.0, cost=0.01
            )
        except Exception as e:
            return ReasoningResult(
                success=False, conclusion=None, traces=[],
                method=ReasoningMethod.DEDUCTION, confidence=0.0, cost=0.01,
                error=str(e)
            )

    def _solve_logic(self, problem: Dict) -> ReasoningResult:
        """Resuelve problemas lógicos con deducción."""
        premises = problem.get("premises", [])
        rules = problem.get("rules", [])
        return self.reasoning.deduce(premises, rules)

    def _solve_search(self, problem: Dict) -> ReasoningResult:
        """Resuelve problemas de búsqueda con A*."""
        start = problem.get("start")
        goal = problem.get("goal")
        neighbors_fn = problem.get("neighbors_fn")
        heuristic_fn = problem.get("heuristic_fn", lambda n, g: 0)

        if not all([start, goal, neighbors_fn]):
            return ReasoningResult(success=False, conclusion=None, traces=[],
                                   method=ReasoningMethod.A_STAR, confidence=0.0,
                                   cost=0.0, error="Parámetros incompletos")

        return self.reasoning.a_star_search(start, goal, neighbors_fn, heuristic_fn)

    def _solve_probabilistic(self, problem: Dict) -> ReasoningResult:
        """Inferencia bayesiana."""
        prior = problem.get("prior", 0.5)
        likelihood = problem.get("likelihood", 0.5)
        evidence = problem.get("evidence", 0.5)
        return self.reasoning.bayes_update(prior, likelihood, evidence)

    def _solve_constraint(self, problem: Dict) -> ReasoningResult:
        """Verificación de restricciones."""
        constraints = problem.get("constraints", [])
        variables = problem.get("variables", {})
        return self.reasoning.verify_constraints(constraints, variables)

    def _solve_general(self, problem: Dict) -> ReasoningResult:
        """Intenta resolver con procedimientos aprendidos."""
        # Buscar procedimiento aplicable
        context = {"type": problem.get("type", ""), "domain": problem.get("domain", "")}
        procedures = self.procedural.find_applicable(context)

        for proc in procedures:
            try:
                # Ejecutar procedimiento (simplificado)
                result = {"success": True, "output": f"proc_{proc.name}"}
                return ReasoningResult(
                    success=True, conclusion=result, traces=[],
                    method=ReasoningMethod.DEDUCTION, confidence=proc.success_rate,
                    cost=proc.avg_duration_ms / 1000.0
                )
            except Exception:
                continue

        return ReasoningResult(
            success=False, conclusion=None, traces=[],
            method=ReasoningMethod.DEDUCTION, confidence=0.0, cost=0.0,
            error="No hay procedimiento aplicable"
        )

    # ============================================================
    # APRENDIZAJE Y PLÁSTICIDAD
    # ============================================================

    def learn_from_experience(self, episode: Episode) -> Dict:
        """Aprende de un episodio: actualiza memorias, procedimientos, métricas."""
        results = {}

        # 1. Memoria episódica
        self.episodic.add(episode)

        # 2. Consolidar a semántica si es conocimiento nuevo
        if episode.outcome == "correct" and episode.episode_type == EpisodeType.EXERCISE:
            self._consolidate_to_semantic(episode)

        # 3. Aprendizaje procedimental (patrones de resolución)
        if episode.episode_type in [EpisodeType.EXERCISE, EpisodeType.ERROR]:
            self._update_procedural(episode)

        # 4. Actualizar métricas
        self._update_metrics(episode)

        # 5. Learning engine (Oja, Q-learning si aplica)
        self._parametric_learning(episode)

        return results

    def _consolidate_to_semantic(self, episode: Episode):
        """Extrae conceptos del episodio a memoria semántica."""
        content = episode.content
        if "concept" in content:
            concept = Concept(
                name=content["concept"],
                subject=episode.subject,
                attributes=content.get("attributes", {}),
                source_refs=[episode.episode_id],
            )
            self.semantic.add_concept(concept)

    def _update_procedural(self, episode: Episode):
        """Actualiza o crea procedimientos basados en experiencia."""
        # Simplificado: registrar patrón de éxito/fracaso
        pass

    def _update_metrics(self, episode: Episode):
        """Actualiza métricas académicas y genéticas."""
        pass

    def _parametric_learning(self, episode: Episode):
        """Aprendizaje paramétrico (Oja, Q-learning)."""
        pass

    # ============================================================
    # CICLO DE VIDA Y ESTADOS
    # ============================================================

    def set_state(self, state: BrainState):
        """Cambia estado operativo y ajusta presupuesto de recursos."""
        self.state = state
        task_map = {
            BrainState.LEARNING: TaskType.TEACHING,
            BrainState.RESEARCHING: TaskType.RESEARCH,
            BrainState.CONSOLIDATING: TaskType.CONSOLIDATION,
            BrainState.EVOLVING: TaskType.EVOLUTION,
            BrainState.RECOVERING: TaskType.PROTECTION,
            BrainState.RESTING: TaskType.TEACHING,  # Default
        }
        self.regulator.set_state(task_map.get(state, TaskType.TEACHING))

    def cycle(self) -> Dict:
        """Ejecuta un ciclo principal: percibe, clasifica, actúa, verifica, registra."""
        results = {"state": self.state.value, "actions": []}

        # 1. Monitoreo inmunológico
        if self.state != BrainState.RESTING:
            metrics = self._collect_health_metrics()
            anomalies = self.detector.check(metrics)
            if anomalies:
                results["anomalies"] = len(anomalies)
                for a in anomalies:
                    self.recovery.auto_recover(a.anomaly_type.value, {"target": "auto"})

        # 2. Limpieza de recursos si necesario
        pressure = self.cleanup.assess_pressure()
        if pressure.value in ["optimization", "purge", "critical"]:
            self.cleanup.run_cleanup(pressure)

        # 3. Sincronización pendiente
        if self.sync.get_pending_count() > 0:
            # En implementación real: push/pull
            pass

        # 4. Consolidación periódica
        if self.state == BrainState.CONSOLIDATING:
            self.metamemory.consolidate({
                "working": self.working,
                "episodic": self.episodic,
                "semantic": self.semantic,
                "procedural": self.procedural,
                "genetic": self.genetic_memory,
            })

        return results

    def _collect_health_metrics(self) -> Dict:
        """Recolecta métricas de salud para detector."""
        return {
            "correctness": 0.8,  # Placeholder
            "autonomy": 0.7,
            "stability": 0.9,
            "memory_usage_pct": 0.3,
            "error_rate": 0.01,
        }

    # ============================================================
    # EVOLUCIÓN GENÉTICA
    # ============================================================

    def run_evolution_cycle(self, candidate_1: Gene, candidate_2: Gene) -> Dict:
        """Ejecuta ciclo de selección: activo vs 2 candidatos."""
        if not self.active_gene:
            return {"error": "No hay gen activo"}

        # Obtener métricas de evaluación (simuladas por ahora)
        metrics = {
            "active": self._evaluate_gene(self.active_gene),
            "candidate_1": self._evaluate_gene(candidate_1),
            "candidate_2": self._evaluate_gene(candidate_2),
        }

        competitors = [
            Competitor(self.active_gene.gene_id, self.active_generation.generation_id,
                       "active", metrics["active"]),
            Competitor(candidate_1.gene_id, "gen_c1", "candidate_1", metrics["candidate_1"]),
            Competitor(candidate_2.gene_id, "gen_c2", "candidate_2", metrics["candidate_2"]),
        ]

        result = self.selector.run_competition(*competitors)

        # Modo sombra
        shadow_passed = True
        if result.winner and result.winner.label != "active":
            shadow_passed = self.selector.get_shadow_mode_result(competitors[0], competitors[1])

        should_promote, reason = self.selector.should_promote(result, shadow_passed)

        return {
            "outcome": result.outcome.value,
            "winner": result.winner.label if result.winner else None,
            "shadow_passed": shadow_passed,
            "should_promote": should_promote,
            "reason": reason,
        }

    def _evaluate_gene(self, gene: Gene) -> Dict:
        """Evalúa gen (placeholder - en real: batería de pruebas)."""
        return {
            "correctness": gene.metrics.get("correctness", 0.5),
            "autonomy": gene.metrics.get("autonomy", 0.5),
            "transfer": gene.metrics.get("transfer", 0.5),
            "stability": gene.metrics.get("stability", 0.5),
            "compute_cost": gene.cost_estimate,
            "storage_cost": 1.0,
        }

    def promote_candidate(self, gene_id: str, generation_id: str) -> bool:
        """Promueve candidato ganador a gen activo."""
        if not self.gene_bank:
            return False

        gen = self.gene_bank.get_generation(generation_id)
        if not gen or gen.gene_id != gene_id:
            return False

        # Snapshot antes de promover
        snapshot_id = f"pre_promote_{gene_id}_{int(time.time())}"

        # Desactivar gen actual
        if self.active_generation:
            self.active_generation.deprecate("Superseded by evolution")

        # Promover nuevo
        gen.promote()
        gene = self.gene_bank.get_gene(gene_id)
        if gene:
            gene.promote()  # type: ignore

        self.active_gene = gene
        self.active_generation = gen

        self._audit("supervisor", "promote_gene", "gene", gene_id,
                    details={"generation_id": generation_id})
        return True

    # ============================================================
    # INTERFAZ LLM (OPCIONAL, CLASIFICACIÓN ESTRICTA)
    # ============================================================

    def enable_llm_adapters(self):
        """Habilita adaptadores LLM (solo si autorizado)."""
        if not self.config.enable_llm_adapters:
            return

        # Ollama local
        ollama = OllamaAdapter(self.config.ollama_model)
        if ollama.is_available():
            self.llm_adapters["ollama"] = ollama

        # NVIDIA (si hay API key)
        nvidia = NVIDIAAdapter()
        if nvidia.is_available():
            self.llm_adapters["nvidia"] = nvidia

        # Gemini (si hay API key)
        gemini = GeminiAdapter()
        if gemini.is_available():
            self.llm_adapters["gemini"] = gemini

    def solve_with_llm(self, problem: Dict, adapter_name: str = "ollama") -> Dict:
        """
        Resuelve con asistencia LLM - CLASIFICA ESTRICTAMENTE según §17.
        """
        if adapter_name not in self.llm_adapters:
            return {"error": f"Adapter {adapter_name} no disponible"}

        adapter = self.llm_adapters[adapter_name]
        self.session_metrics["total_attempts"] += 1

        # Construir prompt según tipo de problema
        prompt = self._build_prompt(problem)

        # Llamar LLM
        result = adapter.call(prompt)

        if "error" in result:
            return result

        # Clasificar resolución
        interaction = adapter.interactions[-1] if adapter.interactions else None
        if interaction:
            interaction.phases = self._analyze_phases(problem, result)
            interaction.resolution_class = self.classifier.classify(interaction)

            # Actualizar métricas de autonomía
            cls = interaction.resolution_class
            if cls == ResolutionClass.AUTONOMOUS:
                self.session_metrics["autonomous_count"] += 1
            elif cls == ResolutionClass.LINGUISTIC_MEDIATED:
                self.session_metrics["mediated_count"] += 1
            elif cls == ResolutionClass.ASSISTED:
                self.session_metrics["assisted_count"] += 1
            elif cls == ResolutionClass.DELEGATED:
                self.session_metrics["delegated_count"] += 1
            else:
                self.session_metrics["unclassifiable_count"] += 1

        return {
            "result": result.get("content", ""),
            "resolution_class": interaction.resolution_class.value if interaction else "unknown",
            "adapter": adapter_name,
        }

    def _build_prompt(self, problem: Dict) -> str:
        return f"Problema: {problem.get('statement', '')}\nContexto: {problem.get('context', '')}"

    def _analyze_phases(self, problem: Dict, result: Dict) -> List[Dict]:
        """Analiza fases de intervención LLM para clasificación."""
        return [{"type": "llm_call", "llm_role": "solve", "llm_involved": True}]

    def get_autonomy_rate(self) -> float:
        """Retorna tasa de autonomía estricta A = N_autónomas / N_totales (§23.9)."""
        total = self.session_metrics["total_attempts"]
        if total == 0:
            return 0.0
        return self.session_metrics["autonomous_count"] / total

    def get_resolution_distribution(self) -> Dict:
        """Distribución de las 4 clases de resolución."""
        return {
            "autonomous": self.session_metrics["autonomous_count"],
            "linguistic_mediated": self.session_metrics["mediated_count"],
            "assisted": self.session_metrics["assisted_count"],
            "delegated": self.session_metrics["delegated_count"],
            "unclassifiable": self.session_metrics["unclassifiable_count"],
            "total": self.session_metrics["total_attempts"],
        }

    # ============================================================
    # AGENTES ESPECIALIZADOS
    # ============================================================

    def initialize_agents(self):
        """Inicializa los 6 agentes con acceso a almacenamiento y bus de eventos."""
        self.agents[AgentRole.MAESTRO] = MaestroAgent(
            self.brain_id, self.sqlite, self.events, self.paes_questions)
        self.agents[AgentRole.PROFESOR_M1] = ProfesorM1Agent(
            self.brain_id, self.sqlite, self.events, self.paes_questions)
        self.agents[AgentRole.PROFESOR_CIENCIAS] = ProfesorCienciasAgent(
            self.brain_id, self.sqlite, self.events, self.paes_questions)
        self.agents[AgentRole.PROFESOR_LENGUAJE] = ProfesorLenguajeAgent(
            self.brain_id, self.sqlite, self.events, self.paes_questions)
        self.agents[AgentRole.EXAMINADOR] = ExaminadorAgent(
            self.brain_id, self.sqlite, self.events, self.paes_questions)
        self.agents[AgentRole.SUPERVISOR] = SupervisorAgent(
            self.brain_id, self.sqlite, self.events, self.gene_bank)

    def get_agent(self, role: AgentRole) -> Optional[BaseAgent]:
        return self.agents.get(role)

    # ============================================================
    # MÓDULO PAES
    # ============================================================

    def load_paes_syllabus(self, test_type: TestType, topics: List[Dict]):
        """Carga temario oficial DEMRE."""
        for t in topics:
            from paes.sources import SyllabusTopic
            topic = SyllabusTopic(
                topic_id=t["id"], test_type=test_type, axis=t["axis"],
                subtopic=t["subtopic"], description=t.get("description", ""),
                prerequisites=t.get("prerequisites", []),
                weight_estimate=t.get("weight", 0.0),
            )
            self.paes_sources.add_syllabus_topic(topic)

    def add_paes_question(self, question: Question):
        """Añade pregunta a banco correspondiente y persiste en SQLite."""
        self.paes_questions.add_question(question)
        if self.sqlite:
            self.sqlite.add_question(question.to_dict())
            self.sqlite.commit()

    def run_diagnostic(self, test_type: str) -> Dict:
        """Ejecuta diagnóstico inicial."""
        return self.paes_diagnostics.run_initial_diagnostic(test_type)

    def schedule_exam(self, test_type: str, mode: EvaluationMode = EvaluationMode.BOT,
                      num_questions: int = 50) -> str:
        """Programa ensayo quincenal (banco interno)."""
        session = self.paes_examinator.create_exam(test_type, mode, num_questions=num_questions)
        return session.session_id

    async def schedule_exam_external(self, test_type: str, mode: EvaluationMode = EvaluationMode.BOT,
                              num_questions: int = 10, time_limit_min: int = 30,
                              skill: str = None, difficulty: str = None,
                              objective: str = "practice") -> str:
        """Programa práctica con proveedor externo (Nemotron, Gemini, Mock)."""
        if not self.paes_examinator.external_provider:
            raise ValueError("No hay proveedor externo configurado. Configure EXERCISE_PROVIDER_TYPE.")

        session = await self.paes_examinator.create_exam_external(
            test_type=test_type,
            mode=mode,
            num_questions=num_questions,
            time_limit_min=30,
            skill=skill,
            difficulty=difficulty,
            objective=objective
        )
        return session.session_id

    def submit_exam_answer(self, session_id: str, question_id: str, answer: str) -> bool:
        return self.paes_examinator.submit_answer(session_id, question_id, answer)

    async def submit_exam_answer_external(self, session_id: str, question_id: str, answer: str) -> Dict:
        """Envía respuesta y evalúa con clasificación de intervención."""
        return self.paes_examinator.submit_answer_external(session_id, question_id, answer)

    def complete_exam(self, session_id: str) -> Dict:
        result = self.paes_examinator.complete_exam(session_id)
        return {
            "eval_id": result.eval_id,
            "correct": result.correct,
            "incorrect": result.incorrect,
            "estimated_score": result.estimated_score,
            "uncertainty": result.score_uncertainty,
            "metadata": result.metadata,
        }

    async def complete_exam_external(self, session_id: str) -> Dict:
        """Completa examen externo y devuelve resultado con metadatos de intervención."""
        result = self.paes_examinator.complete_exam(session_id)

        # Guardar sesión en BD
        session = self.paes_examinator.sessions.get(session_id)
        if session:
            # Preparar evidencia con información real de la sesión
            question_origins = []
            for qid in session.questions:
                # Primero buscar en question_bank (banco interno)
                q = self.paes_examinator.question_bank.get_question(qid)
                if q and q.metadata.get("origin"):
                    question_origin = q.metadata["origin"].copy()
                    question_origin["question_id"] = qid
                    question_origins.append(question_origin)
                # Si no está en question_bank, buscar en _external_exercises
                elif hasattr(self.paes_examinator, '_external_exercises') and qid in self.paes_examinator._external_exercises:
                    ex_data = self.paes_examinator._external_exercises[qid]
                    if ex_data.get("origin"):
                        question_origin = ex_data["origin"].copy()
                        question_origin["question_id"] = qid
                        question_origins.append(question_origin)

            # Determinar verificación real de la primera pregunta (asumiendo 1 ejercicio)
            external_key_verified = False
            external_key = "A"
            # Buscar en almacenamiento temporal de ejercicios externos
            brain_key = None
            external_key = "A"
            discrepancy = False
            external_key_verified = False
            intervention_class = "delegada"

            if session.questions:
                qid = session.questions[0]
                # Primero intentar en question_bank (compatibilidad)
                q = self.paes_examinator.question_bank.get_question(qid)
                origin = None
                if q and q.metadata.get("origin"):
                    origin = q.metadata["origin"]
                # Si no está en question_bank, buscar en _external_exercises
                elif hasattr(self.paes_examinator, '_external_exercises') and qid in self.paes_examinator._external_exercises:
                    origin = self.paes_examinator._external_exercises[qid].get("origin", {})

                if origin:
                    external_key = origin.get("external_key", "A")
                    brain_key = origin.get("brain_key")
                    verification = origin.get("external_key_verified", False)
                    external_key_verified = verification
                    discrepancy = not verification if brain_key is not None else False
                    intervention_class = origin.get("intervention_class", "delegada")

            evidence_data = {
                "strategy_used": session.external_metadata.get("strategy_used", "external_exercise"),
                "intervention_class": intervention_class,
                "external_key_verified": external_key_verified,
                "external_key": external_key,
                "brain_key": brain_key,
                "discrepancy": discrepancy
            }
            self.sqlite.add_exam({
                "session_id": session.session_id,
                "test_type": session.test_type,
                "started_at": session.started_at,
                "ended_at": session.ended_at,
                "duration_planned": session.time_limit_seconds,
                "duration_effective": int(session.ended_at - session.started_at) if session.ended_at else 0,
                "genotype": session.external_metadata.get("genotype", ""),
                "activities": session.external_metadata,  # Dict, add_exam hará json.dumps
                "evidence": evidence_data,  # Dict, add_exam hará json.dumps
                "result": {  # Dict, add_exam hará json.dumps
                    "eval_id": result.eval_id,
                    "correct": result.correct,
                    "incorrect": result.incorrect,
                    "omitted": result.omitted,
                    "total_time_seconds": result.total_time_seconds,
                    "estimated_score": result.estimated_score,
                    "uncertainty": result.score_uncertainty,
                    "metadata": result.metadata
                },
                "closure_criterion": "completed",
                "metadata": result.metadata  # Dict, add_exam hará json.dumps
            })

        # Para fuera de cobertura, correct debe ser null
        correct_value = result.correct
        if brain_key is None:
            correct_value = None

        return {
            "eval_id": result.eval_id,
            "correct": correct_value,
            "incorrect": result.incorrect,
            "omitted": result.omitted,
            "total_time_seconds": result.total_time_seconds,
            "estimated_score": result.estimated_score,
            "uncertainty": result.score_uncertainty,
            "metadata": result.metadata,
        }

    def get_paes_state(self, test_type: str) -> Dict:
        return self.paes_examinator.get_state(test_type)

    # ============================================================
    # ESTADO Y DIAGNÓSTICO
    # ============================================================

    def get_status(self) -> Dict:
        """Estado completo del cerebro para dashboard/monitoreo."""
        return {
            "brain_id": self.brain_id,
            "version": self.version,
            "state": self.state.value,
            "uptime_seconds": time.time() - self.created_at,
            "active_gene": self.active_gene.gene_id if self.active_gene else None,
            "active_generation": self.active_generation.generation_id if self.active_generation else None,
            "memories": {
                "working": self.working.size(),
                "episodic": len(self.episodic.episodes),
                "semantic": len(self.semantic.concepts),
                "procedural": len(self.procedural.procedures),
                "genetic": len(self.gene_bank.genes),
            },
            "autonomy_rate": self.get_autonomy_rate(),
            "resolution_distribution": self.get_resolution_distribution(),
            "paes_states": {
                "M1": self.paes_examinator.get_state("M1").value,
                "Ciencias": self.paes_examinator.get_state("Ciencias").value,
                "Lenguaje": self.paes_examinator.get_state("Lenguaje").value,
            },
            "resources": self.regulator.get_status(),
            "quotas": self.quotas.get_status(),
            "storage_pressure": self.cleanup.assess_pressure().value,
        }

    def health_check(self) -> Dict:
        """Health check para orquestador (K3s, etc.)."""
        return {
            "healthy": True,
            "brain_id": self.brain_id,
            "state": self.state.value,
            "db_connected": self.sqlite is not None,
            "active_gene": bool(self.active_gene),
            "autonomy_rate": self.get_autonomy_rate(),
        }

    def shutdown(self):
        """Apagado limpio: guarda estado, cierra BD."""
        self.save_state()
        if self.sqlite:
            self.sqlite.close()
        self.state = BrainState.RESTING