"""Pruebas unitarias para módulo genético."""

import pytest
import sys
sys.path.insert(0, "src")

from genetic.nodes import Node, Class, Subclass, Family, NodeType
from genetic.gene import Gene, Generation, GeneBank, GeneType
from genetic.selection import ChampionChallenger, Competitor, SelectionCriteria, CompetitionOutcome
from genetic.multiobjective import NSGAIISelector, Individual


class TestNodes:
    def test_node_creation(self):
        node = Node(node_type=NodeType.KNOWLEDGE, definition={"concept": "test"})
        assert node.node_id is not None
        assert node.content_hash != ""

    def test_node_deduplication(self):
        n1 = Node(node_type=NodeType.KNOWLEDGE, definition={"a": 1})
        n2 = Node(node_type=NodeType.KNOWLEDGE, definition={"a": 1})
        assert n1.content_hash == n2.content_hash

    def test_class_creation(self):
        cls = Class(name="TestClass", node_ids=["n1", "n2"])
        assert cls.class_id is not None
        assert len(cls.node_ids) == 2

    def test_family_creation(self):
        fam = Family(name="TestFamily", class_ids=["c1"], subclass_ids=["sc1"])
        assert fam.family_id is not None


class TestGene:
    def test_gene_creation(self):
        gene = Gene(gene_type=GeneType.SPECIALIZED, name="M1_Gene", family_ids=["f1"])
        assert gene.gene_id is not None
        assert gene.gene_type == GeneType.SPECIALIZED

    def test_generation_promotion(self):
        gen = Generation(gene_id="g1", gene_version=1, status="candidate")
        assert gen.status == "candidate"
        gen.promote()
        assert gen.status == "active"
        assert gen.promoted_at is not None

    def test_gene_bank(self):
        bank = GeneBank()
        gene = Gene(name="TestGene", family_ids=["f1"])
        bank.add_gene(gene)

        retrieved = bank.get_gene(gene.gene_id)
        assert retrieved is not None
        assert retrieved.name == "TestGene"

    def test_gene_bank_deduplication(self):
        bank = GeneBank()
        g1 = Gene(name="Gene", family_ids=["f1"])
        g2 = Gene(name="Gene", family_ids=["f1"])  # Mismo contenido

        id1 = bank.add_gene(g1)
        id2 = bank.add_gene(g2)
        assert id1 == id2  # Deduplicado por hash


class TestSelection:
    def test_champion_challenger_basic(self):
        selector = ChampionChallenger()

        active = Competitor("gene_1", "gen_1", "active",
                           metrics={"correctness": 0.8, "autonomy": 0.7, "stability": 0.9})
        c1 = Competitor("gene_2", "gen_2", "candidate_1",
                       metrics={"correctness": 0.85, "autonomy": 0.75, "stability": 0.85})
        c2 = Competitor("gene_3", "gen_3", "candidate_2",
                       metrics={"correctness": 0.75, "autonomy": 0.8, "stability": 0.9})

        result = selector.run_competition(active, c1, c2)

        assert result.outcome in [CompetitionOutcome.ACTIVE_WINS,
                                  CompetitionOutcome.CANDIDATE_1_WINS,
                                  CompetitionOutcome.CANDIDATE_2_WINS,
                                  CompetitionOutcome.TIE,
                                  CompetitionOutcome.INSUFFICIENT_EVIDENCE]

    def test_selection_criteria_score(self):
        criteria = SelectionCriteria()
        # compute_cost y storage_cost tienen pesos negativos, usar valores pequeños
        metrics = {"correctness": 0.9, "autonomy": 0.8, "compute_cost": 0.1, "storage_cost": 0.1}
        score = criteria.compute_score(metrics)
        assert score > 0

    def test_shadow_mode(self):
        selector = ChampionChallenger()
        active = Competitor("g1", "gen1", "active", metrics={"latency": 100})
        candidate = Competitor("g2", "gen2", "candidate", metrics={"latency": 50})

        # Candidato mejor en métricas técnicas
        assert selector.get_shadow_mode_result(active, candidate) == True


class TestMultiobjective:
    def test_pareto_dominance(self):
        selector = NSGAIISelector(maximize=["correctness"], minimize=["cost"])

        ind1 = Individual(id="1", objectives={"correctness": 0.9, "cost": 100})
        ind2 = Individual(id="2", objectives={"correctness": 0.8, "cost": 50})

        # ind1 domina en correctness, ind2 en cost -> no dominancia mutua
        assert not selector.pareto.dominates(ind1, ind2)
        assert not selector.pareto.dominates(ind2, ind1)

    def test_pareto_selection(self):
        selector = NSGAIISelector(maximize=["correctness"], minimize=["cost"])

        population = [
            Individual(id="1", objectives={"correctness": 0.9, "cost": 100}),
            Individual(id="2", objectives={"correctness": 0.8, "cost": 50}),
            Individual(id="3", objectives={"correctness": 0.7, "cost": 200}),  # Dominado
        ]

        best = selector.pareto.select_best(population, 2)
        assert len(best) == 2
        # El dominado (id=3) no debe estar
        assert all(b.id != "3" for b in best)