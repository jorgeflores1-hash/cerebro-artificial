"""Pruebas unitarias para sistema de memorias."""

import pytest
import sys
sys.path.insert(0, "src")

from memory.working import WorkingMemory, WorkingMemoryItem
from memory.episodic import EpisodicMemory, Episode, EpisodeType
from memory.semantic import SemanticMemory, Concept
from memory.procedural import ProceduralMemory, Procedure
from memory.metamemory import Metamemory, MemoryTrace, MemoryState


class TestWorkingMemory:
    def test_add_get(self):
        wm = WorkingMemory(capacity=10)
        item_id = wm.add("test content", priority=5)
        assert item_id is not None

        content = wm.get(item_id)
        assert content == "test content"

    def test_eviction(self):
        wm = WorkingMemory(capacity=3, default_ttl=3600)
        wm.add("item1", priority=1)
        wm.add("item2", priority=2)
        wm.add("item3", priority=3)
        wm.add("item4", priority=1)  # Debe evictar item1 (menor prioridad)

        assert wm.size() == 3
        # item1 debería haber sido evictado
        items = wm.get_all()
        ids = [i[0] for i in items]
        # No podemos saber exacto cuál, pero size es 3

    def test_ttl_expiration(self):
        wm = WorkingMemory(capacity=10, default_ttl=0.001)  # 1ms
        item_id = wm.add("expiring")
        import time
        time.sleep(0.01)
        assert wm.get(item_id) is None  # Expirado

    def test_priority_order(self):
        wm = WorkingMemory(capacity=5)
        wm.add("low", priority=1)
        wm.add("high", priority=10)
        wm.add("med", priority=5)

        # Acceder a low para actualizar LRU
        wm.get([i for i, c in wm.get_all() if c == "low"][0])

        # Añadir más para forzar evicción
        wm.add("new1", priority=2)
        wm.add("new2", priority=2)

        # high y med deberían sobrevivir por prioridad
        items = dict(wm.get_all())
        contents = set(items.values())
        assert "high" in contents or "med" in contents


class TestEpisodicMemory:
    def test_add_episode(self):
        em = EpisodicMemory()
        ep = Episode(episode_type=EpisodeType.EXERCISE, subject="M1", topic="proporcionalidad",
                     content={"q": "test"}, outcome="correct", duration_ms=5000)
        ep_id = em.add(ep)
        assert ep_id is not None

    def test_get_by_subject(self):
        em = EpisodicMemory()
        for i in range(5):
            ep = Episode(episode_type=EpisodeType.EXERCISE, subject="M1", topic=f"t{i}",
                         content={}, outcome="correct" if i % 2 == 0 else "incorrect")
            em.add(ep)

        m1_eps = em.get_by_subject("M1")
        assert len(m1_eps) == 5

    def test_get_errors(self):
        em = EpisodicMemory()
        ep1 = Episode(episode_type=EpisodeType.ERROR, subject="M1", topic="prop",
                      content={}, outcome="incorrect")
        ep2 = Episode(episode_type=EpisodeType.EXERCISE, subject="M1", topic="func",
                      content={}, outcome="correct")
        em.add(ep1)
        em.add(ep2)

        errors = em.get_errors("M1")
        assert len(errors) == 1
        assert errors[0].episode_type == EpisodeType.ERROR

    def test_retention_update(self):
        em = EpisodicMemory()
        ep = Episode(episode_type=EpisodeType.EXERCISE, subject="M1", topic="test", content={})
        em.add(ep)
        em.update_retention(ep.episode_id, 0.8)
        retrieved = em.get(ep.episode_id)
        assert retrieved.retention_score == 0.8
        assert retrieved.review_count == 1


class TestSemanticMemory:
    def test_add_concept(self):
        sm = SemanticMemory()
        c = Concept(name="proporcionalidad", subject="M1", attributes={"type": "math"})
        cid = sm.add_concept(c)
        assert cid is not None

    def test_relationships(self):
        sm = SemanticMemory()
        c1 = Concept(name="A", subject="M1")
        c2 = Concept(name="B", subject="M1")
        id1 = sm.add_concept(c1)
        id2 = sm.add_concept(c2)

        sm.add_relationship(id1, "depends_on", id2)
        related = sm.get_related(id1, "depends_on")
        assert len(related) == 1
        assert related[0].concept_id == id2

    def test_find_by_attribute(self):
        sm = SemanticMemory()
        c1 = Concept(name="A", subject="M1", attributes={"difficulty": "high"})
        c2 = Concept(name="B", subject="M1", attributes={"difficulty": "low"})
        sm.add_concept(c1)
        sm.add_concept(c2)

        high = sm.find_by_attribute("difficulty", "high")
        assert len(high) == 1
        assert high[0].name == "A"


class TestProceduralMemory:
    def test_add_procedure(self):
        pm = ProceduralMemory()
        p = Procedure(name="resolver_proporcion", subject="M1", skill_tags=["math"],
                      steps=[{"step": 1, "action": "identificar"}, {"step": 2, "action": "calcular"}])
        pid = pm.add_procedure(p)
        assert pid is not None

    def test_find_applicable(self):
        pm = ProceduralMemory()
        p1 = Procedure(name="p1", subject="M1", skill_tags=["proporcion"],
                       applicability={"topic_proporcion": 1.0, "level_basic": 0.8})
        p2 = Procedure(name="p2", subject="M1", skill_tags=["funciones"],
                       applicability={"topic_funciones": 0.5, "level_advanced": 0.9})
        pm.add_procedure(p1)
        pm.add_procedure(p2)

        applicable = pm.find_applicable({"topic_proporcion": 1.0, "level_basic": 0.8})
        assert len(applicable) == 1
        assert applicable[0].name == "p1"

    def test_record_execution(self):
        pm = ProceduralMemory()
        p = Procedure(name="test", subject="M1", steps=[])
        pid = pm.add_procedure(p)

        pm.record_execution(pid, True, 1000)
        pm.record_execution(pid, False, 2000)

        proc = pm.get_procedure(pid)
        assert proc.usage_count == 2
        assert proc.success_rate == 0.5


class TestMetamemory:
    def test_register_trace(self):
        mm = Metamemory()
        trace = MemoryTrace(memory_type="episodic", element_id="ep1", reliability=0.9)
        tid = mm.register_trace(trace)
        assert tid is not None

    def test_update_access(self):
        mm = Metamemory()
        trace = MemoryTrace(memory_type="semantic", element_id="c1", relevance=0.5)
        tid = mm.register_trace(trace)

        mm.update_access(tid)
        updated = mm.traces[tid]
        assert updated.access_count == 1
        assert updated.relevance == 0.51  # Incrementa por acceso (0.5 + 0.01)

    def test_quality_report(self):
        mm = Metamemory()
        for i in range(5):
            t = MemoryTrace(memory_type="episodic", element_id=f"e{i}", reliability=0.8)
            mm.register_trace(t)

        report = mm.get_quality_report("episodic")
        assert report["count"] == 5
        assert report["avg_reliability"] == 0.8

    def test_optimize_retention(self):
        mm = Metamemory()
        for i in range(10):
            t = MemoryTrace(memory_type="episodic", element_id=f"e{i}",
                            retention_priority=0.1 * i, relevance=0.5, reliability=0.5)
            mm.register_trace(t)

        result = mm.optimize_retention(max_active=5)
        assert result["archived"] == 5
        assert result["remaining_active"] == 5