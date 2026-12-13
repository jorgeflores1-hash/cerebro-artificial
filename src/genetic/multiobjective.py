"""
Selección multiobjetivo inspirada en NSGA-II (§23.6).
Pareto evita colapsar criterios en score arbitrario.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Set
import random
import math


@dataclass
class Individual:
    """Individuo en población multiobjetivo."""
    id: str
    objectives: Dict[str, float]  # Valores de cada objetivo
    genotype: Any = None          # Gen/genotipo asociado
    rank: int = 0                 # Rango de Pareto (0 = no dominado)
    crowding_distance: float = 0.0


class ParetoFront:
    """
    Frente de Pareto para selección multiobjetivo.
    No domina = no hay otro que sea mejor en todos los objetivos.
    """

    def __init__(self, maximize: List[str] = None, minimize: List[str] = None):
        self.maximize = maximize or []
        self.minimize = minimize or []
        self.front: List[Individual] = []

    def dominates(self, a: Individual, b: Individual) -> bool:
        """A domina B si es >= en todos (maximize) / <= en todos (minimize) y >/< en al menos uno."""
        better_in_any = False

        for obj in self.maximize:
            val_a = a.objectives.get(obj, -float('inf'))
            val_b = b.objectives.get(obj, -float('inf'))
            if val_a < val_b:
                return False
            if val_a > val_b:
                better_in_any = True

        for obj in self.minimize:
            val_a = a.objectives.get(obj, float('inf'))
            val_b = b.objectives.get(obj, float('inf'))
            if val_a > val_b:
                return False
            if val_a < val_b:
                better_in_any = True

        return better_in_any

    def fast_non_dominated_sort(self, population: List[Individual]) -> List[List[Individual]]:
        """Algoritmo fast non-dominated sort de NSGA-II."""
        fronts = [[]]
        domination_count = {}
        dominated_solutions = {}

        for p in population:
            domination_count[p.id] = 0
            dominated_solutions[p.id] = []
            for q in population:
                if self.dominates(p, q):
                    dominated_solutions[p.id].append(q.id)
                elif self.dominates(q, p):
                    domination_count[p.id] += 1

            if domination_count[p.id] == 0:
                p.rank = 0
                fronts[0].append(p)

        i = 0
        while i < len(fronts) and fronts[i]:
            next_front = []
            for p in fronts[i]:
                for q_id in dominated_solutions[p.id]:
                    domination_count[q_id] -= 1
                    if domination_count[q_id] == 0:
                        # Encontrar individuo q
                        q = next(ind for ind in population if ind.id == q_id)
                        q.rank = i + 1
                        next_front.append(q)
            i += 1
            if next_front:
                fronts.append(next_front)

        return fronts

    def calculate_crowding_distance(self, front: List[Individual]):
        """Calcula distancia de crowding para diversidad."""
        if len(front) <= 2:
            for ind in front:
                ind.crowding_distance = float('inf')
            return

        for ind in front:
            ind.crowding_distance = 0.0

        all_objectives = list(set(self.maximize + self.minimize))

        for obj in all_objectives:
            front.sort(key=lambda x: x.objectives.get(obj, 0))
            front[0].crowding_distance = float('inf')
            front[-1].crowding_distance = float('inf')

            obj_min = front[0].objectives.get(obj, 0)
            obj_max = front[-1].objectives.get(obj, 0)
            obj_range = obj_max - obj_min

            if obj_range == 0:
                continue

            for i in range(1, len(front) - 1):
                prev_val = front[i-1].objectives.get(obj, 0)
                next_val = front[i+1].objectives.get(obj, 0)
                front[i].crowding_distance += (next_val - prev_val) / obj_range

    def select_best(self, population: List[Individual], n: int) -> List[Individual]:
        """Selecciona los n mejores individuos según NSGA-II."""
        # Ordenar por rango y crowding distance
        fronts = self.fast_non_dominated_sort(population)

        selected = []
        for front in fronts:
            if len(selected) + len(front) <= n:
                self.calculate_crowding_distance(front)
                selected.extend(front)
            else:
                self.calculate_crowding_distance(front)
                # Ordenar por crowding distance descendente
                front.sort(key=lambda x: x.crowding_distance, reverse=True)
                selected.extend(front[:n - len(selected)])
                break

        return selected


class NSGAIISelector:
    """
    Selector NSGA-II adaptado para nuestra terna (3 competidores).
    Una terna no es una ejecución completa de NSGA-II, pero usa sus principios.
    """

    def __init__(self, maximize: List[str] = None, minimize: List[str] = None):
        self.pareto = ParetoFront(maximize=maximize, minimize=minimize)
        self.objectives_config = {
            "maximize": maximize or ["correctness", "autonomy", "transfer", "stability"],
            "minimize": minimize or ["compute_cost", "storage_cost"],
        }

    def create_individual(self, competitor, label: str) -> Individual:
        """Convierte competidor en individuo para NSGA-II."""
        return Individual(
            id=f"{label}_{competitor.gene_id}_{competitor.generation_id}",
            objectives=competitor.metrics.copy(),
            genotype={"gene_id": competitor.gene_id, "gen_id": competitor.generation_id, "label": label},
        )

    def select_from_ternary(self,
                            active: "Competitor",
                            candidate_1: "Competitor",
                            candidate_2: "Competitor") -> Tuple["Competitor", str]:
        """
        Selecciona de la terna usando principios NSGA-II.
        Retorna (ganador, razón).
        """
        individuals = [
            self.create_individual(active, "active"),
            self.create_individual(candidate_1, "candidate_1"),
            self.create_individual(candidate_2, "candidate_2"),
        ]

        # Encontrar frente de Pareto
        fronts = self.pareto.fast_non_dominated_sort(individuals)
        pareto_front = fronts[0]

        if len(pareto_front) == 1:
            # Solo uno en el frente → ganador claro
            winner = pareto_front[0]
            return self._get_competitor(winner, active, candidate_1, candidate_2), "Pareto dominant"

        # Múltiples en frente → usar crowding distance
        self.pareto.calculate_crowding_distance(pareto_front)
        pareto_front.sort(key=lambda x: x.crowding_distance, reverse=True)
        winner = pareto_front[0]

        return self._get_competitor(winner, active, candidate_1, candidate_2), "Pareto + crowding"

    def _get_competitor(self, individual: Individual,
                        active: "Competitor", c1: "Competitor", c2: "Competitor"):
        label = individual.genotype["label"]
        if label == "active":
            return active
        elif label == "candidate_1":
            return c1
        else:
            return c2

    def get_pareto_front(self, competitors: List["Competitor"]) -> List["Competitor"]:
        """Obtiene competidores en el frente de Pareto."""
        individuals = [self.create_individual(c, f"c{i}") for i, c in enumerate(competitors)]
        fronts = self.pareto.fast_non_dominated_sort(individuals)
        pareto_individuals = fronts[0]
        return [self._get_competitor(ind, None, None, None) for ind in pareto_individuals]