"""Pruebas unitarias para infraestructura."""

import pytest
import sys
import tempfile
import os
sys.path.insert(0, "src")

from infrastructure.sqlite import SQLiteManager, BrainSchema
from infrastructure.events import EventBus, Event, EventPriority
from infrastructure.sync import SyncManager, SyncOperation, SyncStatus, ConflictResolution


class TestSQLiteManager:
    @pytest.fixture
    def db(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        mgr = SQLiteManager(path, "test_brain")
        yield mgr
        mgr.close()
        os.unlink(path)

    def test_init_creates_tables(self, db):
        stats = db.get_stats()
        assert stats["brain_id"] == "test_brain"
        # Verificar que tablas principales existen
        assert "nodes" in stats
        assert "genes" in stats
        assert "episodic_memory" in stats

    def test_audit_log(self, db):
        db.audit("test_agent", "create", "node", "n1", before=None, after={"data": "test"})
        db.commit()

        # Verificar en audit_log
        row = db.execute("SELECT * FROM audit_log WHERE entity_id = ?", ("n1",)).fetchone()
        assert row is not None
        assert row["agent"] == "test_agent"
        assert row["operation"] == "create"

    def test_upsert_node(self, db):
        node_data = {
            "node_id": "test_n1",
            "node_type": "knowledge",
            "definition": {"concept": "test"},
            "behavior_ref": "",
            "parameters": {},
            "dependencies": [],
            "evidence_refs": [],
            "metrics": {},
            "cost_estimate": 1.0,
            "compatibility": {},
            "version": 1,
            "content_hash": "abc123",
        }
        db.upsert_node(node_data)
        db.commit()

        retrieved = db.get_node("test_n1")
        assert retrieved is not None
        assert retrieved["node_id"] == "test_n1"

    def test_upsert_gene(self, db):
        gene_data = {
            "gene_id": "test_g1",
            "gene_type": "specialized",
            "name": "Test Gene",
            "family_ids": ["f1"],
            "activation_rules": {},
            "cooperation_rules": {},
            "parameters": {},
            "version": 1,
            "parent_gene_id": None,
            "generation": 1,
            "created_at": 1234567890.0,
            "metrics": {},
            "evidence_refs": [],
            "compatibility": {},
            "cost_estimate": 0.0,
            "content_hash": "def456",
        }
        db.upsert_gene(gene_data)
        db.commit()

        retrieved = db.get_gene("test_g1")
        assert retrieved is not None
        assert retrieved["name"] == "Test Gene"

    def test_episodic_memory(self, db):
        episode = {
            "episode_id": "ep1",
            "episode_type": "exercise",
            "timestamp": time.time(),
            "subject": "M1",
            "topic": "proporcionalidad",
            "content": {"question": "test"},
            "outcome": "correct",
            "duration_ms": 5000,
            "help_level": 0,
            "retention_score": 1.0,
            "last_reviewed": 0,
            "review_count": 0,
            "metadata": {},
        }
        db.add_episode(episode)
        db.commit()

        episodes = db.get_episodes("M1", limit=10)
        assert len(episodes) == 1
        assert episodes[0]["subject"] == "M1"

    def test_paes_questions(self, db):
        question = {
            "question_id": "q1",
            "test_type": "M1",
            "axis": "algebra",
            "subtopic": "proporcionalidad",
            "skill": "resolucion",
            "difficulty_estimate": 0.5,
            "source_tier": "F0",
            "source_ref": "PAES_2023",
            "question_text": "¿Cuánto es 2+2?",
            "options": ["2", "3", "4", "5"],
            "correct_answer": "4",
            "explanation": "Suma básica",
            "prerequisites": [],
            "distractors_analysis": {},
            "strategies": ["suma_directa"],
            "verified": True,
            "bank_type": "training",
            "created_at": time.time(),
            "exposure_count": 0,
        }
        db.add_question(question)
        db.commit()

        questions = db.get_questions("training", "M1", limit=10)
        assert len(questions) == 1
        assert questions[0]["correct_answer"] == "4"

    def test_pending_operations(self, db):
        op = {
            "op_id": "op1",
            "priority": 1,
            "dependencies": [],
            "expires_at": time.time() + 3600,
            "estimated_cost": 0.0,
            "retries": 0,
            "status": "pending",
            "confirmed": False,
            "payload": {"action": "test"},
        }
        db.add_pending_op(op)
        db.commit()

        pending = db.get_pending_ops("pending", limit=10)
        assert len(pending) == 1
        assert pending[0]["op_id"] == "op1"

        db.update_op_status("op1", "completed")
        db.commit()

        pending = db.get_pending_ops("pending", limit=10)
        assert len(pending) == 0


import time


class TestEventBus:
    def test_publish_subscribe(self):
        bus = EventBus()
        received = []

        def handler(event):
            received.append(event)

        bus.subscribe("test_event", handler)

        event = Event(event_type="test_event", payload={"data": "test"}, source="test")
        bus.publish(event)

        assert len(received) == 1
        assert received[0].payload["data"] == "test"

    def test_role_subscription(self):
        bus = EventBus()
        received = []

        def role_handler(event):
            received.append(event)

        bus.subscribe_role("maestro", role_handler)

        event = Event(event_type="any", payload={}, source="test", target_roles=["maestro"])
        bus.publish(event)

        assert len(received) == 1

    def test_deduplication(self):
        bus = EventBus()
        count = 0

        def handler(event):
            nonlocal count
            count += 1

        bus.subscribe("dedup_test", handler)

        event = Event(event_type="dedup_test", payload={"id": 1}, source="test")
        bus.publish(event)
        bus.publish(event)  # Duplicado inmediato

        assert count == 1  # Solo uno por deduplicación

    def test_priority_routing(self):
        bus = EventBus()
        critical_received = []
        info_received = []

        def critical_handler(e):
            critical_received.append(e)

        def info_handler(e):
            info_received.append(e)

        bus.subscribe_role("supervisor", critical_handler)
        bus.subscribe_role("maestro", info_handler)

        critical_event = Event(event_type="critical", payload={}, source="test",
                              target_roles=["supervisor"], priority=EventPriority.CRITICAL)
        info_event = Event(event_type="info", payload={}, source="test",
                          target_roles=["maestro"], priority=EventPriority.INFORMATIVE)

        bus.publish(critical_event)
        bus.publish(info_event)

        assert len(critical_received) == 1
        assert len(info_received) == 1


class TestSyncManager:
    def test_queue_operation(self):
        sm = SyncManager("brain_1")
        op = SyncOperation(entity_type="gene", entity_id="g1", operation="update",
                          payload={"data": "test"}, version=1)
        op_id = sm.queue_operation(op)
        assert op_id == op.op_id
        assert sm.get_pending_count() == 1

    def test_idempotency(self):
        sm = SyncManager("brain_1")
        op1 = SyncOperation(entity_type="gene", entity_id="g1", operation="update",
                           payload={"data": "test"}, version=1)
        op2 = SyncOperation(entity_type="gene", entity_id="g1", operation="update",
                           payload={"data": "test"}, version=1)  # Mismo

        id1 = sm.queue_operation(op1)
        id2 = sm.queue_operation(op2)

        assert id1 == id2  # Idempotente
        assert sm.get_pending_count() == 1

    def test_conflict_resolution(self):
        sm = SyncManager("brain_1")

        def handler(local, remote, details):
            return ConflictResolution.LOCAL_WINS

        sm.register_conflict_handler("gene", handler)
        assert "gene" in sm.conflict_handlers