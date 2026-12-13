"""
Motor de aprendizaje y plasticidad (§23.5).
Tres niveles: paramétrico (Oja), funcional (Q-learning), estructural (NEAT-inspired).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Tuple
import random
import math
import numpy as np


@dataclass
class OjaRule:
    """
    Regla de Oja para neurona lineal apropiada:
    Δw_i = η * y * (x_i - y * w_i)
    Solo aplicar a unidades neuronales lineales bajo condiciones de convergencia.
    """
    learning_rate: float = 0.01
    weights: np.ndarray = field(default_factory=lambda: np.array([]))
    input_dim: int = 0

    def __post_init__(self):
        if self.input_dim > 0 and len(self.weights) == 0:
            self.weights = np.random.randn(self.input_dim) * 0.01

    def forward(self, x: np.ndarray) -> float:
        """Calcula salida y = w·x"""
        if len(x) != len(self.weights):
            raise ValueError(f"Dimensión entrada {len(x)} != pesos {len(self.weights)}")
        return float(np.dot(self.weights, x))

    def update(self, x: np.ndarray, y: Optional[float] = None) -> np.ndarray:
        """
        Aplica regla de Oja.
        Si y no se proporciona, se calcula como forward(x).
        """
        if y is None:
            y = self.forward(x)
        # Δw = η * y * (x - y * w)
        delta = self.learning_rate * y * (x - y * self.weights)
        self.weights += delta
        return self.weights.copy()

    def reset(self):
        self.weights = np.random.randn(self.input_dim) * 0.01


@dataclass
class QLearning:
    """
    Q-learning para decisiones secuenciales:
    Q(s,a) ← Q(s,a) + α[r + γ·max_a' Q(s',a') - Q(s,a)]
    Requiere condiciones de exploración/visitas y tasa de aprendizaje para convergencia.
    """
    alpha: float = 0.1      # Tasa de aprendizaje
    gamma: float = 0.95     # Factor de descuento
    epsilon: float = 0.1    # Exploración ε-greedy
    q_table: Dict[Tuple, Dict[Any, float]] = field(default_factory=dict)
    actions: List[Any] = field(default_factory=list)

    def __post_init__(self):
        if not self.actions:
            raise ValueError("QLearning requiere lista de acciones")

    def get_q(self, state: Tuple, action: Any) -> float:
        return self.q_table.get(state, {}).get(action, 0.0)

    def choose_action(self, state: Tuple) -> Any:
        """Política ε-greedy."""
        if random.random() < self.epsilon:
            return random.choice(self.actions)
        q_vals = {a: self.get_q(state, a) for a in self.actions}
        max_q = max(q_vals.values())
        best_actions = [a for a, q in q_vals.items() if q == max_q]
        return random.choice(best_actions)

    def update(self, state: Tuple, action: Any, reward: float, next_state: Tuple):
        """Actualización Q-learning."""
        if state not in self.q_table:
            self.q_table[state] = {}
        old_q = self.q_table[state].get(action, 0.0)
        next_max_q = max((self.get_q(next_state, a) for a in self.actions), default=0.0)
        new_q = old_q + self.alpha * (reward + self.gamma * next_max_q - old_q)
        self.q_table[state][action] = new_q

    def decay_epsilon(self, decay: float = 0.995, min_epsilon: float = 0.01):
        self.epsilon = max(min_epsilon, self.epsilon * decay)

    def get_policy(self, state: Tuple) -> Dict[Any, float]:
        return {a: self.get_q(state, a) for a in self.actions}


@dataclass
class NEATInspired:
    """
    Cambios de topología inspirados en NEAT (Stanley & Miikkulainen, 2002).
    No valida cualquier mutación; solo inspira mutaciones estructurales.
    """
    genome: Dict = field(default_factory=dict)  # Estructura de red
    innovation_counter: int = 0
    mutation_rates: Dict[str, float] = field(default_factory=lambda: {
        "add_node": 0.03,
        "add_connection": 0.05,
        "weight_mutate": 0.8,
        "enable_disable": 0.01,
    })

    def mutate_add_node(self, connection_key: Tuple) -> bool:
        """Divide una conexión añadiendo nodo intermedio."""
        if connection_key not in self.genome.get("connections", {}):
            return False
        # Implementación simplificada
        self.innovation_counter += 1
        new_node_id = f"node_{self.innovation_counter}"
        # ... lógica de división de conexión
        return True

    def mutate_add_connection(self, from_node: str, to_node: str) -> bool:
        """Añade nueva conexión entre nodos existentes."""
        key = (from_node, to_node)
        if key in self.genome.get("connections", {}):
            return False
        self.innovation_counter += 1
        self.genome.setdefault("connections", {})[key] = {
            "weight": random.uniform(-1, 1),
            "enabled": True,
            "innovation": self.innovation_counter
        }
        return True

    def mutate_weights(self):
        """Mutación de pesos (gaussiana)."""
        for conn in self.genome.get("connections", {}).values():
            if conn["enabled"] and random.random() < self.mutation_rates["weight_mutate"]:
                conn["weight"] += random.gauss(0, 0.1)
                conn["weight"] = max(-5, min(5, conn["weight"]))

    def crossover(self, other: "NEATInspired") -> "NEATInspired":
        """Cruce inspirado en NEAT (genes de innovación coincidentes)."""
        child = NEATInspired()
        child.innovation_counter = max(self.innovation_counter, other.innovation_counter)
        # Heredar conexiones coincidentes aleatoriamente, demás del más apto
        # Implementación simplificada
        return child

    def compatibility_distance(self, other: "NEATInspired") -> float:
        """Distancia de compatibilidad para especiación."""
        # Genes coincidentes, disjuntos, exceso
        # Simplificado
        return 0.0


class LearningEngine:
    """
    Motor de aprendizaje unificado con tres niveles:
    1. Paramétrico (Oja, Q-learning)
    2. Funcional (adquisición de procedimientos - DreamCoder inspired)
    3. Estructural (NEAT-inspired)
    """

    def __init__(self):
        self.oja_rules: Dict[str, OjaRule] = {}
        self.q_learners: Dict[str, QLearning] = {}
        self.neat_genomes: Dict[str, NEATInspired] = {}
        self.procedures: Dict[str, Callable] = {}  # Procedimientos aprendidos

    # Nivel paramétrico
    def create_oja(self, name: str, input_dim: int, lr: float = 0.01) -> OjaRule:
        rule = OjaRule(learning_rate=lr, input_dim=input_dim)
        self.oja_rules[name] = rule
        return rule

    def create_qlearner(self, name: str, actions: List[Any],
                        alpha: float = 0.1, gamma: float = 0.95, epsilon: float = 0.1) -> QLearning:
        learner = QLearning(alpha=alpha, gamma=gamma, epsilon=epsilon, actions=actions)
        self.q_learners[name] = learner
        return learner

    def create_neat(self, name: str) -> NEATInspired:
        genome = NEATInspired()
        self.neat_genomes[name] = genome
        return genome

    # Nivel funcional - procedimientos aprendidos
    def register_procedure(self, name: str, fn: Callable, metadata: Dict = None):
        """Registra procedimiento aprendido (inspirado en DreamCoder)."""
        self.procedures[name] = fn
        if metadata:
            fn._metadata = metadata

    def get_procedure(self, name: str) -> Optional[Callable]:
        return self.procedures.get(name)

    def compose_procedures(self, names: List[str]) -> Optional[Callable]:
        """Componer procedimientos secuencialmente."""
        procs = [self.procedures[n] for n in names if n in self.procedures]
        if not procs:
            return None
        def composed(*args, **kwargs):
            result = procs[0](*args, **kwargs)
            for p in procs[1:]:
                result = p(result)
            return result
        return composed

    # Métricas de aprendizaje
    def get_learning_stats(self) -> Dict:
        return {
            "oja_rules": {n: {"weights": len(r.weights), "lr": r.learning_rate}
                          for n, r in self.oja_rules.items()},
            "q_learners": {n: {"states": len(l.q_table), "epsilon": l.epsilon}
                           for n, l in self.q_learners.items()},
            "neat_genomes": {n: {"connections": len(g.genome.get("connections", {})),
                                 "innovations": g.innovation_counter}
                             for n, g in self.neat_genomes.items()},
            "procedures": list(self.procedures.keys()),
        }