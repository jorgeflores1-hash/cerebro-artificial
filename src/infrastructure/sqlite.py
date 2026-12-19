"""
SQLite Manager: autoridad de memoria, estado y cola por cerebro individual (§11.2).
"""

import sqlite3
import json
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Iterator
from pathlib import Path
import threading


@dataclass
class BrainSchema:
    """Esquema de tablas para cerebro individual (DDL híbrido evolutivo)."""
    VERSION = 1

    TABLES = {
        # Núcleo protegido: IDs, integridad, auditoría, versionado, evidencias, recuperación
        "brain_metadata": """
            CREATE TABLE IF NOT EXISTS brain_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,
        "audit_log": """
            CREATE TABLE IF NOT EXISTS audit_log (
                log_id TEXT PRIMARY KEY,
                timestamp REAL NOT NULL,
                agent TEXT NOT NULL,
                operation TEXT NOT NULL,
                entity_type TEXT,
                entity_id TEXT,
                before_hash TEXT,
                after_hash TEXT,
                details TEXT,
                CHECK (operation IN ('create','update','delete','promote','quarantine','recover','initialize'))
            )
        """,
        "snapshots": """
            CREATE TABLE IF NOT EXISTS snapshots (
                snapshot_id TEXT PRIMARY KEY,
                timestamp REAL NOT NULL,
                type TEXT NOT NULL,  -- pre_promotion, pre_migration, periodic, manual
                data_hash TEXT NOT NULL,
                size_bytes INTEGER,
                description TEXT
            )
        """,

        # Genético
        "nodes": """
            CREATE TABLE IF NOT EXISTS nodes (
                node_id TEXT PRIMARY KEY,
                node_type TEXT NOT NULL,
                definition TEXT NOT NULL,  -- JSON
                behavior_ref TEXT,
                parameters TEXT,  -- JSON
                dependencies TEXT,  -- JSON array
                evidence_refs TEXT,  -- JSON array
                metrics TEXT,  -- JSON
                cost_estimate REAL,
                compatibility TEXT,  -- JSON
                version INTEGER DEFAULT 1,
                content_hash TEXT NOT NULL,
                created_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,
        "classes": """
            CREATE TABLE IF NOT EXISTS classes (
                class_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT,
                node_ids TEXT NOT NULL,  -- JSON array
                behavior_spec TEXT,  -- JSON
                parameters TEXT,  -- JSON
                invariants TEXT,  -- JSON array
                version INTEGER DEFAULT 1,
                ancestors TEXT,  -- JSON array
                content_hash TEXT NOT NULL,
                created_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,
        "families": """
            CREATE TABLE IF NOT EXISTS families (
                family_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                class_ids TEXT NOT NULL,  -- JSON array
                subclass_ids TEXT,  -- JSON array
                activation_rules TEXT,  -- JSON
                cooperation_protocol TEXT,
                version INTEGER DEFAULT 1,
                content_hash TEXT NOT NULL,
                created_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,
        "genes": """
            CREATE TABLE IF NOT EXISTS genes (
                gene_id TEXT PRIMARY KEY,
                gene_type TEXT NOT NULL,
                name TEXT,
                family_ids TEXT NOT NULL,  -- JSON array
                activation_rules TEXT,  -- JSON
                cooperation_rules TEXT,  -- JSON
                parameters TEXT,  -- JSON
                version INTEGER DEFAULT 1,
                parent_gene_id TEXT,
                generation INTEGER DEFAULT 1,
                created_at REAL DEFAULT (strftime('%s', 'now')),
                metrics TEXT,  -- JSON
                evidence_refs TEXT,  -- JSON array
                compatibility TEXT,  -- JSON
                cost_estimate REAL,
                content_hash TEXT NOT NULL
            )
        """,
        "generations": """
            CREATE TABLE IF NOT EXISTS generations (
                generation_id TEXT PRIMARY KEY,
                gene_id TEXT NOT NULL,
                gene_version INTEGER NOT NULL,
                status TEXT NOT NULL,  -- candidate, validated, active, deprecated, quarantined
                validated_at REAL,
                promoted_at REAL,
                deprecated_at REAL,
                metrics TEXT,  -- JSON
                evidence_refs TEXT,  -- JSON array
                test_results TEXT,  -- JSON
                rollback_info TEXT,  -- JSON
                created_at REAL DEFAULT (strftime('%s', 'now')),
                FOREIGN KEY (gene_id) REFERENCES genes(gene_id)
            )
        """,

        # Memorias
        "episodic_memory": """
            CREATE TABLE IF NOT EXISTS episodic_memory (
                episode_id TEXT PRIMARY KEY,
                episode_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                subject TEXT,
                topic TEXT,
                content TEXT NOT NULL,  -- JSON
                outcome TEXT,
                duration_ms INTEGER,
                help_level INTEGER DEFAULT 0,
                retention_score REAL DEFAULT 1.0,
                last_reviewed REAL,
                review_count INTEGER DEFAULT 0,
                metadata TEXT  -- JSON
            )
        """,
        "semantic_memory": """
            CREATE TABLE IF NOT EXISTS semantic_memory (
                concept_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT,
                subject TEXT,
                attributes TEXT,  -- JSON
                relationships TEXT,  -- JSON
                confidence REAL DEFAULT 1.0,
                source_refs TEXT,  -- JSON array
                version INTEGER DEFAULT 1,
                created_at REAL DEFAULT (strftime('%s', 'now')),
                updated_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,
        "procedural_memory": """
            CREATE TABLE IF NOT EXISTS procedural_memory (
                proc_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT,
                subject TEXT,
                skill_tags TEXT,  -- JSON array
                steps TEXT NOT NULL,  -- JSON array
                preconditions TEXT,  -- JSON array
                postconditions TEXT,  -- JSON array
                applicability TEXT,  -- JSON
                success_rate REAL DEFAULT 0.0,
                usage_count INTEGER DEFAULT 0,
                avg_duration_ms REAL DEFAULT 0.0,
                source TEXT DEFAULT 'learned',
                version INTEGER DEFAULT 1,
                created_at REAL DEFAULT (strftime('%s', 'now')),
                updated_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,

        # PAES
        "paes_questions": """
            CREATE TABLE IF NOT EXISTS paes_questions (
                question_id TEXT PRIMARY KEY,
                test_type TEXT NOT NULL,  -- M1, Ciencias, Lenguaje
                axis TEXT,
                subtopic TEXT,
                skill TEXT,
                difficulty_estimate REAL,
                source_tier TEXT,  -- F0-F6
                source_ref TEXT,
                question_text TEXT NOT NULL,
                options TEXT,  -- JSON array
                correct_answer TEXT,  -- Nullable para ejercicios fuera de cobertura
                explanation TEXT,
                prerequisites TEXT,  -- JSON array
                distractors_analysis TEXT,  -- JSON
                strategies TEXT,  -- JSON array
                verified BOOLEAN DEFAULT 0,
                bank_type TEXT NOT NULL,  -- training, validation, reserved
                created_at REAL DEFAULT (strftime('%s', 'now')),
                exposure_count INTEGER DEFAULT 0
            )
        """,
        "paes_sessions": """
            CREATE TABLE IF NOT EXISTS paes_sessions (
                session_id TEXT PRIMARY KEY,
                test_type TEXT NOT NULL,
                started_at REAL NOT NULL,
                ended_at REAL,
                duration_planned INTEGER,
                duration_effective INTEGER,
                genotype TEXT,  -- gene_id:version
                activities TEXT,  -- JSON
                evidence TEXT,  -- JSON
                result TEXT,  -- JSON
                closure_criterion TEXT,
                metadata TEXT  -- JSON
            )
        """,
        "paes_evaluations": """
            CREATE TABLE IF NOT EXISTS paes_evaluations (
                eval_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                test_type TEXT NOT NULL,
                questions TEXT NOT NULL,  -- JSON array of question_ids
                answers TEXT NOT NULL,  -- JSON
                scores TEXT,  -- JSON
                conditions TEXT,  -- JSON
                conversion_scale TEXT,
                estimated_score REAL,
                uncertainty REAL,
                exam_version TEXT,
                FOREIGN KEY (session_id) REFERENCES paes_sessions(session_id)
            )
        """,

        # Operacional
        "pending_operations": """
            CREATE TABLE IF NOT EXISTS pending_operations (
                op_id TEXT PRIMARY KEY,
                priority INTEGER DEFAULT 5,
                dependencies TEXT,  -- JSON array
                expires_at REAL,
                estimated_cost REAL,
                retries INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',  -- pending, running, completed, failed
                confirmed BOOLEAN DEFAULT 0,
                payload TEXT NOT NULL,  -- JSON
                created_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,

        # Integridad
        "incidents": """
            CREATE TABLE IF NOT EXISTS incidents (
                incident_id TEXT PRIMARY KEY,
                timestamp REAL NOT NULL,
                severity TEXT NOT NULL,
                type TEXT NOT NULL,
                description TEXT,
                affected_entities TEXT,  -- JSON
                resolution TEXT,
                resolved_at REAL,
                rollback_performed BOOLEAN DEFAULT 0
            )
        """,
        
        # Scheduler - Series de exámenes
        "exam_series": """
            CREATE TABLE IF NOT EXISTS exam_series (
                test_type TEXT PRIMARY KEY,
                frequency TEXT NOT NULL,
                start_date REAL NOT NULL,
                end_date REAL,
                preferred_time TEXT NOT NULL,
                duration_minutes INTEGER NOT NULL,
                active INTEGER DEFAULT 1,
                last_exam_date REAL,
                next_exam_date REAL,
                exams_completed INTEGER DEFAULT 0,
                exams_scheduled TEXT,  -- JSON array of exam_ids
                created_at REAL DEFAULT (strftime('%s', 'now')),
                updated_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,
        
        # Scheduler - Exámenes programados
        "scheduled_exams": """
            CREATE TABLE IF NOT EXISTS scheduled_exams (
                exam_id TEXT PRIMARY KEY,
                test_type TEXT NOT NULL,
                scheduled_start REAL NOT NULL,
                scheduled_end REAL NOT NULL,
                frequency TEXT NOT NULL,
                status TEXT NOT NULL,  -- SCHEDULED, RESCHEDULED, IN_PROGRESS, COMPLETED, CANCELLED
                session_id TEXT,
                result_id TEXT,
                rescheduled_from TEXT,
                notifications TEXT,  -- JSON array
                created_at REAL DEFAULT (strftime('%s', 'now')),
                updated_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,
        
        # Scheduler - Disponibilidad del estudiante
        "student_availability": """
            CREATE TABLE IF NOT EXISTS student_availability (
                brain_id TEXT PRIMARY KEY,
                preferred_days TEXT,  -- JSON array of weekdays (0-6)
                preferred_time_start TEXT,
                preferred_time_end TEXT,
                blocked_dates TEXT,  -- JSON array of YYYY-MM-DD
                timezone TEXT DEFAULT 'UTC',
                created_at REAL DEFAULT (strftime('%s', 'now')),
                updated_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,
        
        # Scheduler - Notificaciones
        "scheduler_notifications": """
            CREATE TABLE IF NOT EXISTS scheduler_notifications (
                notification_id TEXT PRIMARY KEY,
                notification_type TEXT NOT NULL,
                scheduled_for REAL NOT NULL,
                exam_session_id TEXT,
                message TEXT NOT NULL,
                status TEXT NOT NULL,  -- pending, sent, failed
                sent_at REAL,
                created_at REAL DEFAULT (strftime('%s', 'now'))
            )
        """,
    }

    INDEXES = [
        "CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp)",
        "CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_log(entity_type, entity_id)",
        "CREATE INDEX IF NOT EXISTS idx_episodic_subject ON episodic_memory(subject, timestamp)",
        "CREATE INDEX IF NOT EXISTS idx_episodic_topic ON episodic_memory(topic)",
        "CREATE INDEX IF NOT EXISTS idx_semantic_subject ON semantic_memory(subject)",
        "CREATE INDEX IF NOT EXISTS idx_procedural_subject ON procedural_memory(subject)",
        "CREATE INDEX IF NOT EXISTS idx_paes_bank ON paes_questions(bank_type, test_type)",
        "CREATE INDEX IF NOT EXISTS idx_paes_session ON paes_sessions(test_type, started_at)",
        "CREATE INDEX IF NOT EXISTS idx_pending_status ON pending_operations(status, priority)",
        "CREATE INDEX IF NOT EXISTS idx_pending_expires ON pending_operations(expires_at)",
        # Scheduler indexes
        "CREATE INDEX IF NOT EXISTS idx_scheduled_exams_test_type ON scheduled_exams(test_type)",
        "CREATE INDEX IF NOT EXISTS idx_scheduled_exams_status ON scheduled_exams(status)",
        "CREATE INDEX IF NOT EXISTS idx_scheduled_exams_start ON scheduled_exams(scheduled_start)",
        "CREATE INDEX IF NOT EXISTS idx_scheduler_notifications_status ON scheduler_notifications(status)",
        "CREATE INDEX IF NOT EXISTS idx_scheduler_notifications_scheduled ON scheduler_notifications(scheduled_for)",
    ]


class SQLiteManager:
    """
    Gestor SQLite por cerebro individual.
    Thread-safe, transaccional, con auditoría automática.
    """

    def __init__(self, db_path: str, brain_id: str = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.brain_id = brain_id or str(uuid.uuid4())[:8]
        self._local = threading.local()
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            self._local.conn = conn
        return self._local.conn

    def _init_db(self):
        conn = self._get_conn()
        for table_sql in BrainSchema.TABLES.values():
            conn.execute(table_sql)
        for index_sql in BrainSchema.INDEXES:
            conn.execute(index_sql)

        # Migración: agregar columna status a genes si no existe
        try:
            conn.execute("ALTER TABLE genes ADD COLUMN status TEXT DEFAULT 'candidate'")
        except sqlite3.OperationalError:
            pass  # Columna ya existe

        # Migración: agregar columna created_at a generations si no existe
        try:
            conn.execute("ALTER TABLE generations ADD COLUMN created_at REAL DEFAULT (strftime('%s', 'now'))")
        except sqlite3.OperationalError:
            pass  # Columna ya existe

        # Inicializar metadata
        conn.execute("""
            INSERT OR IGNORE INTO brain_metadata (key, value) VALUES
            ('schema_version', ?),
            ('brain_id', ?),
            ('created_at', ?)
        """, (str(BrainSchema.VERSION), self.brain_id, str(time.time())))
        conn.commit()

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        conn = self._get_conn()
        return conn.execute(sql, params)

    def executemany(self, sql: str, params_list: List[tuple]):
        conn = self._get_conn()
        conn.executemany(sql, params_list)

    def transaction(self):
        """Context manager para transacciones."""
        return self._get_conn()

    def commit(self):
        self._get_conn().commit()

    def rollback(self):
        self._get_conn().rollback()

    def close(self):
        if hasattr(self._local, 'conn') and self._local.conn:
            self._local.conn.close()
            self._local.conn = None

    # Helpers de auditoría
    def audit(self, agent: str, operation: str, entity_type: str = None,
              entity_id: str = None, before: Dict = None, after: Dict = None,
              details: Dict = None):
        import hashlib
        log_id = str(uuid.uuid4())[:12]
        before_hash = hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()[:16] if before else None
        after_hash = hashlib.sha256(json.dumps(after, sort_keys=True).encode()).hexdigest()[:16] if after else None
        self.execute("""
            INSERT INTO audit_log (log_id, timestamp, agent, operation, entity_type, entity_id, before_hash, after_hash, details)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (log_id, time.time(), agent, operation, entity_type, entity_id, before_hash, after_hash, json.dumps(details or {})))
        self.commit()

    # Genético
    def upsert_node(self, node_data: Dict):
        self.execute("""
            INSERT OR REPLACE INTO nodes (node_id, node_type, definition, behavior_ref, parameters,
                dependencies, evidence_refs, metrics, cost_estimate, compatibility, version, content_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (node_data["node_id"], node_data["node_type"], json.dumps(node_data.get("definition", {})),
              node_data.get("behavior_ref", ""), json.dumps(node_data.get("parameters", {})),
              json.dumps(node_data.get("dependencies", [])), json.dumps(node_data.get("evidence_refs", [])),
              json.dumps(node_data.get("metrics", {})), node_data.get("cost_estimate", 1.0),
              json.dumps(node_data.get("compatibility", {})), node_data.get("version", 1),
              node_data["content_hash"]))
        self.commit()

    def get_node(self, node_id: str) -> Optional[Dict]:
        row = self.execute("SELECT * FROM nodes WHERE node_id = ?", (node_id,)).fetchone()
        return dict(row) if row else None

    def add_gene(self, gene_data: Dict):
        """Agrega o actualiza un gen."""
        self.execute("""
            INSERT OR REPLACE INTO genes (gene_id, gene_type, name, family_ids, activation_rules,
                cooperation_rules, parameters, version, parent_gene_id, generation, created_at,
                metrics, evidence_refs, compatibility, cost_estimate, content_hash, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (gene_data["gene_id"], gene_data["gene_type"], gene_data.get("name", ""),
              json.dumps(gene_data.get("family_ids", [])), json.dumps(gene_data.get("activation_rules", {})),
              json.dumps(gene_data.get("cooperation_rules", {})), json.dumps(gene_data.get("parameters", {})),
              gene_data.get("version", 1), gene_data.get("parent_gene_id"),
              gene_data.get("generation", 1), gene_data.get("created_at", time.time()),
              json.dumps(gene_data.get("metrics", {})), json.dumps(gene_data.get("evidence_refs", [])),
              json.dumps(gene_data.get("compatibility", {})), gene_data.get("cost_estimate", 0.0),
              gene_data.get("content_hash", ""), gene_data.get("status", "candidate")))
        self.commit()

    def upsert_gene(self, gene_data: Dict):
        """Alias para compatibilidad."""
        self.add_gene(gene_data)

    def get_gene(self, gene_id: str) -> Optional[Dict]:
        row = self.execute("SELECT * FROM genes WHERE gene_id = ?", (gene_id,)).fetchone()
        return dict(row) if row else None

    def add_generation(self, gen_data: Dict):
        """Agrega o actualiza una generación."""
        self.execute("""
            INSERT OR REPLACE INTO generations (generation_id, gene_id, gene_version, status,
                validated_at, promoted_at, deprecated_at, metrics, evidence_refs, test_results, rollback_info)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (gen_data["generation_id"], gen_data["gene_id"], gen_data["gene_version"],
              gen_data["status"], gen_data.get("validated_at"), gen_data.get("promoted_at"),
              gen_data.get("deprecated_at"), json.dumps(gen_data.get("metrics", {})),
              json.dumps(gen_data.get("evidence_refs", [])), json.dumps(gen_data.get("test_results", {})),
              json.dumps(gen_data.get("rollback_info", {}))))
        self.commit()

    def upsert_generation(self, gen_data: Dict):
        """Alias para compatibilidad."""
        self.add_generation(gen_data)

    def get_active_generation(self, gene_id: str) -> Optional[Dict]:
        row = self.execute("""
            SELECT * FROM generations WHERE gene_id = ? AND status = 'active'
            ORDER BY promoted_at DESC LIMIT 1
        """, (gene_id,)).fetchone()
        return dict(row) if row else None

    # Memorias
    def add_episode(self, episode: Dict):
        self.execute("""
            INSERT INTO episodic_memory (episode_id, episode_type, timestamp, subject, topic, content,
                outcome, duration_ms, help_level, retention_score, last_reviewed, review_count, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (episode["episode_id"], episode["episode_type"], episode["timestamp"],
              episode.get("subject", ""), episode.get("topic", ""), json.dumps(episode.get("content", {})),
              episode.get("outcome", ""), episode.get("duration_ms", 0), episode.get("help_level", 0),
              episode.get("retention_score", 1.0), episode.get("last_reviewed", 0),
              episode.get("review_count", 0), json.dumps(episode.get("metadata", {}))))
        self.commit()

    def get_episodes(self, subject: str = None, limit: int = 100) -> List[Dict]:
        if subject:
            rows = self.execute("""
                SELECT * FROM episodic_memory WHERE subject = ? ORDER BY timestamp DESC LIMIT ?
            """, (subject, limit)).fetchall()
        else:
            rows = self.execute("""
                SELECT * FROM episodic_memory ORDER BY timestamp DESC LIMIT ?
            """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    def upsert_concept(self, concept: Dict):
        self.execute("""
            INSERT OR REPLACE INTO semantic_memory (concept_id, name, description, subject, attributes,
                relationships, confidence, source_refs, version, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (concept["concept_id"], concept["name"], concept.get("description", ""),
              concept.get("subject", ""), json.dumps(concept.get("attributes", {})),
              json.dumps(concept.get("relationships", {})), concept.get("confidence", 1.0),
              json.dumps(concept.get("source_refs", [])), concept.get("version", 1),
              concept.get("created_at", time.time()), time.time()))
        self.commit()

    def upsert_procedure(self, proc: Dict):
        self.execute("""
            INSERT OR REPLACE INTO procedural_memory (proc_id, name, description, subject, skill_tags,
                steps, preconditions, postconditions, applicability, success_rate, usage_count,
                avg_duration_ms, source, version, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (proc["proc_id"], proc["name"], proc.get("description", ""), proc.get("subject", ""),
              json.dumps(proc.get("skill_tags", [])), json.dumps(proc.get("steps", [])),
              json.dumps(proc.get("preconditions", [])), json.dumps(proc.get("postconditions", [])),
              json.dumps(proc.get("applicability", {})), proc.get("success_rate", 0.0),
              proc.get("usage_count", 0), proc.get("avg_duration_ms", 0.0), proc.get("source", "learned"),
              proc.get("version", 1), proc.get("created_at", time.time()), time.time()))
        self.commit()

    # PAES
    def add_question(self, question: Dict):
        self.execute("""
            INSERT OR REPLACE INTO paes_questions (question_id, test_type, axis, subtopic, skill,
                difficulty_estimate, source_tier, source_ref, question_text, options, correct_answer,
                explanation, prerequisites, distractors_analysis, strategies, verified, bank_type, created_at, exposure_count)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (question["question_id"], question["test_type"], question.get("axis", ""),
              question.get("subtopic", ""), question.get("skill", ""), question.get("difficulty_estimate", 0.5),
              question.get("source_tier", "F5"), question.get("source_ref", ""), question["question_text"],
              json.dumps(question.get("options", [])), question["correct_answer"],
              question.get("explanation", ""), json.dumps(question.get("prerequisites", [])),
              json.dumps(question.get("distractors_analysis", {})), json.dumps(question.get("strategies", [])),
              1 if question.get("verified", False) else 0, question["bank_type"],
              question.get("created_at", time.time()), question.get("exposure_count", 0)))
        self.commit()

    def add_question(self, question: Dict):
        """Alias para compatibilidad."""
        # Llama a la implementación original (línea 500)
        self._get_conn().execute("""
            INSERT OR REPLACE INTO paes_questions (question_id, test_type, axis, subtopic, skill,
                difficulty_estimate, source_tier, source_ref, question_text, options, correct_answer,
                explanation, prerequisites, distractors_analysis, strategies, verified, bank_type, created_at, exposure_count)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (question["question_id"], question["test_type"], question.get("axis", ""),
              question.get("subtopic", ""), question.get("skill", ""), question.get("difficulty_estimate", 0.5),
              question.get("source_tier", "F5"), question.get("source_ref", ""), question["question_text"],
              json.dumps(question.get("options", [])), question["correct_answer"],
              question.get("explanation", ""), json.dumps(question.get("prerequisites", [])),
              json.dumps(question.get("distractors_analysis", {})), json.dumps(question.get("strategies", [])),
              1 if question.get("verified", False) else 0, question["bank_type"],
              question.get("created_at", time.time()), question.get("exposure_count", 0)))
        self.commit()

    def add_exam(self, exam: Dict):
        """Agrega o actualiza un examen PAES."""
        self.execute("""
            INSERT OR REPLACE INTO paes_sessions (session_id, test_type, started_at, ended_at,
                duration_planned, duration_effective, genotype, activities, evidence, result,
                closure_criterion, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (exam["session_id"], exam["test_type"], exam.get("started_at", time.time()),
              exam.get("ended_at"), exam.get("duration_planned"), exam.get("duration_effective"),
              exam.get("genotype", ""), json.dumps(exam.get("activities", [])),
              json.dumps(exam.get("evidence", [])), json.dumps(exam.get("result", {})),
              exam.get("closure_criterion", ""), json.dumps(exam.get("metadata", {}))))
        self.commit()

    def add_diagnostic(self, diag: Dict):
        """Agrega o actualiza un diagnóstico PAES."""
        self.execute("""
            INSERT OR REPLACE INTO paes_evaluations (eval_id, session_id, test_type, questions,
                answers, scores, conditions, conversion_scale, estimated_score, uncertainty,
                exam_version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (diag.get("diagnostic_id", ""), diag.get("session_id", ""), diag.get("test_type", ""),
              json.dumps(diag.get("questions", [])), json.dumps(diag.get("answers", {})),
              json.dumps(diag.get("scores", {})), json.dumps(diag.get("conditions", {})),
              diag.get("conversion_scale", ""), diag.get("estimated_score", 0.0),
              diag.get("uncertainty", 0.0), diag.get("exam_version", "")))
        self.commit()

    def add_family(self, family_data: Dict):
        """Agrega o actualiza una familia genética."""
        self.execute("""
            INSERT OR REPLACE INTO families (family_id, name, class_ids, subclass_ids,
                activation_rules, cooperation_protocol, version, content_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (family_data["family_id"], family_data["name"],
              json.dumps(family_data.get("class_ids", [])), json.dumps(family_data.get("subclass_ids", [])),
              json.dumps(family_data.get("activation_rules", {})), family_data.get("cooperation_protocol", ""),
              family_data.get("version", 1), family_data.get("content_hash", ""),
              family_data.get("created_at", time.time())))
        self.commit()

    def add_concept(self, concept: Dict):
        """Agrega o actualiza un concepto semántico."""
        self.execute("""
            INSERT OR REPLACE INTO semantic_memory (concept_id, name, description, subject, attributes,
                relationships, confidence, source_refs, version, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (concept["concept_id"], concept["name"], concept.get("description", ""),
              concept.get("subject", ""), json.dumps(concept.get("attributes", {})),
              json.dumps(concept.get("relationships", {})), concept.get("confidence", 1.0),
              json.dumps(concept.get("source_refs", [])), concept.get("version", 1),
              concept.get("created_at", time.time()), time.time()))
        self.commit()

    def add_procedure(self, proc: Dict):
        """Agrega o actualiza un procedimiento."""
        self.execute("""
            INSERT OR REPLACE INTO procedural_memory (proc_id, name, description, subject, skill_tags,
                steps, preconditions, postconditions, applicability, success_rate, usage_count,
                avg_duration_ms, source, version, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (proc["proc_id"], proc["name"], proc.get("description", ""), proc.get("subject", ""),
              json.dumps(proc.get("skill_tags", [])), json.dumps(proc.get("steps", [])),
              json.dumps(proc.get("preconditions", [])), json.dumps(proc.get("postconditions", [])),
              json.dumps(proc.get("applicability", {})), proc.get("success_rate", 0.0),
              proc.get("usage_count", 0), proc.get("avg_duration_ms", 0.0), proc.get("source", "learned"),
              proc.get("version", 1), proc.get("created_at", time.time()), time.time()))
        self.commit()

    def get_questions(self, bank_type: str, test_type: str = None, limit: int = 100) -> List[Dict]:
        if test_type:
            rows = self.execute("""
                SELECT * FROM paes_questions WHERE bank_type = ? AND test_type = ?
                ORDER BY created_at DESC LIMIT ?
            """, (bank_type, test_type, limit)).fetchall()
        else:
            rows = self.execute("""
                SELECT * FROM paes_questions WHERE bank_type = ? ORDER BY created_at DESC LIMIT ?
            """, (bank_type, limit)).fetchall()
        return [dict(r) for r in rows]

    # Operaciones pendientes
    def add_pending_op(self, op: Dict):
        self.execute("""
            INSERT INTO pending_operations (op_id, priority, dependencies, expires_at, estimated_cost,
                retries, status, confirmed, payload)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (op["op_id"], op.get("priority", 5), json.dumps(op.get("dependencies", [])),
              op.get("expires_at"), op.get("estimated_cost", 0), op.get("retries", 0),
              op.get("status", "pending"), 1 if op.get("confirmed", False) else 0,
              json.dumps(op.get("payload", {}))))
        self.commit()

    def get_pending_ops(self, status: str = "pending", limit: int = 100) -> List[Dict]:
        rows = self.execute("""
            SELECT * FROM pending_operations WHERE status = ? ORDER BY priority DESC, created_at ASC LIMIT ?
        """, (status, limit)).fetchall()
        return [dict(r) for r in rows]

    def update_op_status(self, op_id: str, status: str, retries: int = None):
        if retries is not None:
            self.execute("UPDATE pending_operations SET status = ?, retries = ? WHERE op_id = ?",
                         (status, retries, op_id))
        else:
            self.execute("UPDATE pending_operations SET status = ? WHERE op_id = ?", (status, op_id))
        self.commit()

    # Stats
    def get_stats(self) -> Dict:
        stats = {"brain_id": self.brain_id, "db_path": str(self.db_path)}
        for table in ["nodes", "classes", "families", "genes", "generations",
                      "episodic_memory", "semantic_memory", "procedural_memory",
                      "paes_questions", "paes_sessions", "paes_evaluations",
                      "pending_operations", "audit_log", "snapshots", "incidents"]:
            row = self.execute(f"SELECT COUNT(*) as c FROM {table}").fetchone()
            stats[table] = row["c"] if row else 0
        return stats


    # ============================================================
    # MÉTODOS FALTANTES PARA PERSISTENCIA COMPLETA
    # ============================================================

    # Conceptos semánticos
    def get_concepts(self, limit: int = 100) -> List[Dict]:
        rows = self.execute("""
            SELECT * FROM semantic_memory ORDER BY updated_at DESC LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    # Procedimientos
    def get_procedures(self, limit: int = 100) -> List[Dict]:
        rows = self.execute("""
            SELECT * FROM procedural_memory ORDER BY updated_at DESC LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    # Genético: genes
    def get_genes(self, limit: int = 100) -> List[Dict]:
        rows = self.execute("""
            SELECT * FROM genes ORDER BY created_at DESC LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    # Genético: generaciones
    def get_generations(self, limit: int = 100) -> List[Dict]:
        rows = self.execute("""
            SELECT * FROM generations ORDER BY created_at DESC LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    # Genético: familias
    def get_families(self, limit: int = 100) -> List[Dict]:
        rows = self.execute("""
            SELECT * FROM families ORDER BY created_at DESC LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    # Métricas de sesión
    def save_session_metrics(self, brain_id: str, metrics: Dict):
        import json
        self.execute("""
            INSERT OR REPLACE INTO brain_metadata (key, value) VALUES (?, ?)
        """, (f"session_metrics_{brain_id}", json.dumps(metrics)))
        self.commit()

    def get_session_metrics(self, brain_id: str) -> Optional[Dict]:
        import json
        row = self.execute("SELECT value FROM brain_metadata WHERE key = ?", 
                          (f"session_metrics_{brain_id}",)).fetchone()
        if row:
            return json.loads(row["value"])
        return None

    # PAES: exámenes
    def add_exam(self, exam: Dict):
        self.execute("""
            INSERT OR REPLACE INTO paes_sessions (session_id, test_type, started_at, ended_at,
                duration_planned, duration_effective, genotype, activities, evidence, result,
                closure_criterion, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (exam["session_id"], exam["test_type"], exam.get("started_at", time.time()),
              exam.get("ended_at"), exam.get("duration_planned"), exam.get("duration_effective"),
              exam.get("genotype", ""), json.dumps(exam.get("activities", [])),
              json.dumps(exam.get("evidence", [])), json.dumps(exam.get("result", {})),
              exam.get("closure_criterion", ""), json.dumps(exam.get("metadata", {}))))
        self.commit()

    def get_exams(self, limit: int = 100) -> List[Dict]:
        rows = self.execute("""
            SELECT * FROM paes_sessions ORDER BY started_at DESC LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_exam(self, session_id: str) -> Optional[Dict]:
        """Obtiene un examen por session_id."""
        row = self.execute("""
            SELECT * FROM paes_sessions WHERE session_id = ?
        """, (session_id,)).fetchone()
        return dict(row) if row else None

    # PAES: diagnósticos
    def add_diagnostic(self, diag: Dict):
        self.execute("""
            INSERT OR REPLACE INTO paes_evaluations (eval_id, session_id, test_type, questions,
                answers, scores, conditions, conversion_scale, estimated_score, uncertainty,
                exam_version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (diag.get("diagnostic_id", ""), diag.get("session_id", ""), diag.get("test_type", ""),
              json.dumps(diag.get("questions", [])), json.dumps(diag.get("answers", {})),
              json.dumps(diag.get("scores", {})), json.dumps(diag.get("conditions", {})),
              diag.get("conversion_scale", ""), diag.get("estimated_score", 0.0),
              diag.get("uncertainty", 0.0), diag.get("exam_version", "")))
        self.commit()

    def get_diagnostics(self, limit: int = 100) -> List[Dict]:
        rows = self.execute("""
            SELECT * FROM paes_evaluations ORDER BY eval_id DESC LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ============================================================
    # MÉTODOS ADICIONALES DE CONSULTA
    # ============================================================

    def get_all_genes(self) -> List[Dict]:
        rows = self.execute("SELECT * FROM genes ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def get_all_generations(self) -> List[Dict]:
        rows = self.execute("SELECT * FROM generations ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def get_all_families(self) -> List[Dict]:
        rows = self.execute("SELECT * FROM families ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def get_all_nodes(self, limit: int = 1000) -> List[Dict]:
        rows = self.execute("SELECT * FROM nodes ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_all_concepts(self, limit: int = 1000) -> List[Dict]:
        rows = self.execute("SELECT * FROM semantic_memory ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_all_procedures(self, limit: int = 1000) -> List[Dict]:
        rows = self.execute("SELECT * FROM procedural_memory ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_all_episodes(self, limit: int = 1000) -> List[Dict]:
        rows = self.execute("SELECT * FROM episodic_memory ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # Helpers de stats adicionales
    def get_detailed_stats(self) -> Dict:
        stats = self.get_stats()
        # Agregar conteos por tipo
        stats["genes_by_type"] = {}
        for row in self.execute("SELECT gene_type, COUNT(*) as c FROM genes GROUP BY gene_type").fetchall():
            stats["genes_by_type"][row["gene_type"]] = row["c"]
        stats["generations_by_status"] = {}
        for row in self.execute("SELECT status, COUNT(*) as c FROM generations GROUP BY status").fetchall():
            stats["generations_by_status"][row["status"]] = row["c"]
        stats["questions_by_bank"] = {}
        for row in self.execute("SELECT bank_type, COUNT(*) as c FROM paes_questions GROUP BY bank_type").fetchall():
            stats["questions_by_bank"][row["bank_type"]] = row["c"]
        return stats

    # ============================================================
    # SCHEDULER PERSISTENCE
    # ============================================================

    # Exam Series
    def save_exam_series(self, test_type: str, series_data: Dict):
        """Guarda o actualiza una serie de exámenes."""
        self.execute("""
            INSERT OR REPLACE INTO exam_series (test_type, frequency, start_date, end_date,
                preferred_time, duration_minutes, active, last_exam_date, next_exam_date,
                exams_completed, exams_scheduled, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (test_type,
              series_data.get("frequency", "biweekly"),
              series_data.get("start_date", time.time()),
              series_data.get("end_date"),
              series_data.get("preferred_time", "09:00"),
              series_data.get("duration_minutes", 120),
              1 if series_data.get("active", True) else 0,
              series_data.get("last_exam_date"),
              series_data.get("next_exam_date"),
              series_data.get("exams_completed", 0),
              json.dumps(series_data.get("exams_scheduled", [])),
              time.time()))
        self.commit()

    def get_exam_series(self, test_type: str) -> Optional[Dict]:
        """Obtiene una serie de exámenes."""
        row = self.execute("SELECT * FROM exam_series WHERE test_type = ?", (test_type,)).fetchone()
        if row:
            data = dict(row)
            data["active"] = bool(data["active"])
            data["exams_scheduled"] = json.loads(data["exams_scheduled"]) if data["exams_scheduled"] else []
            return data
        return None

    def get_all_exam_series(self) -> List[Dict]:
        """Obtiene todas las series de exámenes."""
        rows = self.execute("SELECT * FROM exam_series").fetchall()
        result = []
        for row in rows:
            data = dict(row)
            data["active"] = bool(data["active"])
            data["exams_scheduled"] = json.loads(data["exams_scheduled"]) if data["exams_scheduled"] else []
            result.append(data)
        return result

    def delete_exam_series(self, test_type: str):
        """Elimina una serie de exámenes."""
        self.execute("DELETE FROM exam_series WHERE test_type = ?", (test_type,))
        self.commit()

    # Scheduled Exams
    def save_scheduled_exam(self, exam_data: Dict):
        """Guarda o actualiza un examen programado."""
        self.execute("""
            INSERT OR REPLACE INTO scheduled_exams (exam_id, test_type, scheduled_start, scheduled_end,
                frequency, status, session_id, result_id, rescheduled_from, notifications, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (exam_data["exam_id"],
              exam_data["test_type"],
              exam_data["scheduled_start"],
              exam_data["scheduled_end"],
              exam_data.get("frequency", "biweekly"),
              exam_data.get("status", "scheduled"),
              exam_data.get("session_id"),
              exam_data.get("result_id"),
              exam_data.get("rescheduled_from"),
              json.dumps(exam_data.get("notifications", [])),
              time.time()))
        self.commit()

    def get_scheduled_exam(self, exam_id: str) -> Optional[Dict]:
        """Obtiene un examen programado por ID."""
        row = self.execute("SELECT * FROM scheduled_exams WHERE exam_id = ?", (exam_id,)).fetchone()
        if row:
            data = dict(row)
            data["notifications"] = json.loads(data["notifications"]) if data["notifications"] else []
            return data
        return None

    def get_scheduled_exams(self, test_type: str = None, status: str = None, limit: int = 100) -> List[Dict]:
        """Obtiene exámenes programados con filtros opcionales."""
        query = "SELECT * FROM scheduled_exams WHERE 1=1"
        params = []
        if test_type:
            query += " AND test_type = ?"
            params.append(test_type)
        if status:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY scheduled_start ASC LIMIT ?"
        params.append(limit)
        rows = self.execute(query, tuple(params)).fetchall()
        result = []
        for row in rows:
            data = dict(row)
            data["notifications"] = json.loads(data["notifications"]) if data["notifications"] else []
            result.append(data)
        return result

    def get_upcoming_scheduled_exams(self, days: int = 30, limit: int = 50) -> List[Dict]:
        """Obtiene exámenes programados próximos en N días."""
        cutoff = time.time() + days * 24 * 3600
        rows = self.execute("""
            SELECT * FROM scheduled_exams 
            WHERE status IN ('scheduled', 'rescheduled') 
            AND scheduled_start <= ?
            ORDER BY scheduled_start ASC LIMIT ?
        """, (cutoff, limit)).fetchall()
        result = []
        for row in rows:
            data = dict(row)
            data["notifications"] = json.loads(data["notifications"]) if data["notifications"] else []
            result.append(data)
        return result

    def update_scheduled_exam_status(self, exam_id: str, status: str, session_id: str = None, result_id: str = None):
        """Actualiza el estado de un examen programado."""
        self.execute("""
            UPDATE scheduled_exams SET status = ?, session_id = COALESCE(?, session_id), 
                result_id = COALESCE(?, result_id), updated_at = ?
            WHERE exam_id = ?
        """, (status, session_id, result_id, time.time(), exam_id))
        self.commit()

    # Student Availability
    def save_student_availability(self, brain_id: str, availability_data: Dict):
        """Guarda la disponibilidad del estudiante."""
        self.execute("""
            INSERT OR REPLACE INTO student_availability (brain_id, preferred_days, preferred_time_start,
                preferred_time_end, blocked_dates, timezone, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (brain_id,
              json.dumps(availability_data.get("preferred_days", [])),
              availability_data.get("preferred_time_start"),
              availability_data.get("preferred_time_end"),
              json.dumps(availability_data.get("blocked_dates", [])),
              availability_data.get("timezone", "UTC"),
              time.time()))
        self.commit()

    def get_student_availability(self, brain_id: str) -> Optional[Dict]:
        """Obtiene la disponibilidad del estudiante."""
        row = self.execute("SELECT * FROM student_availability WHERE brain_id = ?", (brain_id,)).fetchone()
        if row:
            data = dict(row)
            data["preferred_days"] = json.loads(data["preferred_days"]) if data["preferred_days"] else []
            data["blocked_dates"] = json.loads(data["blocked_dates"]) if data["blocked_dates"] else []
            return data
        return None

    # Scheduler Notifications
    def save_scheduler_notification(self, notification_data: Dict):
        """Guarda una notificación del scheduler."""
        self.execute("""
            INSERT OR REPLACE INTO scheduler_notifications (notification_id, notification_type,
                scheduled_for, exam_session_id, message, status, sent_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (notification_data["notification_id"],
              notification_data["notification_type"],
              notification_data["scheduled_for"],
              notification_data.get("exam_session_id"),
              notification_data["message"],
              notification_data.get("status", "pending"),
              notification_data.get("sent_at")))
        self.commit()

    def get_pending_scheduler_notifications(self, before_time: float = None) -> List[Dict]:
        """Obtiene notificaciones pendientes del scheduler."""
        if before_time is None:
            before_time = time.time()
        rows = self.execute("""
            SELECT * FROM scheduler_notifications 
            WHERE status = 'pending' AND scheduled_for <= ?
            ORDER BY scheduled_for ASC
        """, (before_time,)).fetchall()
        return [dict(r) for r in rows]

    def update_scheduler_notification_status(self, notification_id: str, status: str, sent_at: float = None):
        """Actualiza el estado de una notificación del scheduler."""
        self.execute("""
            UPDATE scheduler_notifications SET status = ?, sent_at = COALESCE(?, sent_at)
            WHERE notification_id = ?
        """, (status, sent_at, notification_id))
        self.commit()


# Import time
import time