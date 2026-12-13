"""Pruebas unitarias para módulos core."""

import pytest
import sys
sys.path.insert(0, "src")

from core.units import CognitiveUnit, UnitType, create_deterministic_calc
from core.graph import CognitiveGraph, Node, Relation, RelationType
from core.reasoning import ReasoningEngine, ReasoningMethod
from core.learning import LearningEngine, OjaRule, QLearning


class TestCognitiveUnit:
    def test_create_unit(self):
        unit = CognitiveUnit(unit_type=UnitType.DETERMINISTIC_CALC, name="test_unit")
        assert unit.unit_id is not None
        assert unit.unit_type == UnitType.DETERMINISTIC_CALC

    def test_deterministic_calc_factory(self):
        def add_fn(inputs, state, params):
            return inputs.get("a", 0) + inputs.get("b", 0)

        unit = create_deterministic_calc("adder", add_fn)
        transition = unit.execute({"a": 2, "b": 3}, {})
        assert transition.outputs["result"] == 5

    def test_unit_preconditions(self):
        def check_positive(inputs, state):
            return inputs.get("x", 0) > 0

        unit = CognitiveUnit(
            unit_type=UnitType.DETERMINISTIC_CALC,
            name="positive_only",
            preconditions=[check_positive],
        )
        unit.transition_fn = lambda i, s, p: type('T', (), {
            'outputs': {'result': i['x'] * 2}, 'next_state': s, 'cost': 1, 'errors': []
        })()

        # Precondición falla
        t = unit.execute({"x": -1}, {})
        assert len(t.errors) > 0

        # Precondición pasa
        t = unit.execute({"x": 5}, {})
        assert t.outputs["result"] == 10


class TestCognitiveGraph:
    def test_add_node(self):
        g = CognitiveGraph()
        node = Node(node_id="n1", content={"concept": "test"}, node_type="concept")
        g.add_node(node)
        assert "n1" in g.nodes

    def test_add_relation(self):
        g = CognitiveGraph()
        n1 = Node(node_id="n1", content={})
        n2 = Node(node_id="n2", content={})
        g.add_node(n1)
        g.add_node(n2)

        rel = Relation(source="n1", target="n2", rel_type=RelationType.DEPENDS_ON)
        g.add_relation(rel)
        assert rel.relation_id in g.relations

    def test_get_neighbors(self):
        g = CognitiveGraph()
        n1 = Node(node_id="n1", content={})
        n2 = Node(node_id="n2", content={})
        n3 = Node(node_id="n3", content={})
        g.add_node(n1)
        g.add_node(n2)
        g.add_node(n3)

        g.add_relation(Relation(source="n1", target="n2", rel_type=RelationType.DEPENDS_ON))
        g.add_relation(Relation(source="n1", target="n3", rel_type=RelationType.COMPLEMENTS))

        neighbors = g.get_neighbors("n1", direction="out")
        assert len(neighbors) == 2

    def test_find_paths(self):
        g = CognitiveGraph()
        for i in range(4):
            g.add_node(Node(node_id=f"n{i}", content={}))

        g.add_relation(Relation(source="n0", target="n1", rel_type=RelationType.DEPENDS_ON))
        g.add_relation(Relation(source="n1", target="n2", rel_type=RelationType.DEPENDS_ON))
        g.add_relation(Relation(source="n2", target="n3", rel_type=RelationType.DEPENDS_ON))

        paths = g.find_paths("n0", "n3", max_depth=5)
        assert len(paths) == 1
        assert len(paths[0]) == 3


class TestReasoningEngine:
    def test_deduction(self):
        engine = ReasoningEngine()

        def rule1(facts):
            if "A" in facts:
                return {"B"}
            return set()

        result = engine.deduce(["A"], [rule1])
        assert result.success
        assert "B" in result.conclusion

    def test_bayes_update(self):
        engine = ReasoningEngine()
        # P(H)=0.3, P(E|H)=0.8, P(E)=0.5 -> P(H|E)=0.48
        result = engine.bayes_update(0.3, 0.8, 0.5)
        assert result.success
        assert abs(result.conclusion - 0.48) < 0.01

    def test_a_star(self):
        engine = ReasoningEngine()

        def neighbors(node):
            graph = {
                "A": [("B", 1), ("C", 4)],
                "B": [("C", 2), ("D", 5)],
                "C": [("D", 1)],
                "D": [],
            }
            return graph.get(node, [])

        def heuristic(node, goal):
            return 0  # Dijkstra

        result = engine.a_star_search("A", "D", neighbors, heuristic)
        assert result.success
        assert result.conclusion == ["A", "B", "C", "D"]


class TestLearningEngine:
    def test_oja_rule(self):
        engine = LearningEngine()
        oja = engine.create_oja("test_oja", input_dim=3, lr=0.1)

        x = [1.0, 2.0, 3.0]
        y = oja.forward(x)
        oja.update(x, y)

        assert len(oja.weights) == 3

    def test_q_learning(self):
        engine = LearningEngine()
        ql = engine.create_qlearner("test_ql", actions=["left", "right"], alpha=0.1)

        state = (0, 0)
        action = ql.choose_action(state)
        assert action in ["left", "right"]

        ql.update(state, action, 1.0, (0, 1))
        assert ql.get_q(state, action) > 0

    def test_procedure_registration(self):
        engine = LearningEngine()

        def my_proc(x):
            return x * 2

        engine.register_procedure("double", my_proc, {"domain": "math"})
        proc = engine.get_procedure("double")
        assert proc is not None
        assert proc(5) == 10

    def test_compose_procedures(self):
        engine = LearningEngine()

        def add1(x): return x + 1
        def mul2(x): return x * 2

        engine.register_procedure("add1", add1)
        engine.register_procedure("mul2", mul2)

        composed = engine.compose_procedures(["add1", "mul2"])
        assert composed(3) == 8  # (3+1)*2