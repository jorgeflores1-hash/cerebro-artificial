"""
Motor de razonamiento propio (§23.4).
Métodos: deducción, inducción, abducción, inferencia probabilística, búsqueda A*, verificación Z3.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Callable, Tuple
import heapq
import math


class ReasoningMethod(Enum):
    """Métodos de razonamiento disponibles."""
    DEDUCTION = "deduction"           # Deducción con reglas lógicas
    INDUCTION = "induction"           # Inducción como hipótesis generalizable
    ABDUCTION = "abduction"           # Abducción como explicación candidata
    PROBABILISTIC = "probabilistic"   # Inferencia probabilística (Bayes)
    A_STAR = "a_star"                 # Búsqueda A* con f(n) = g(n) + h(n)
    CONSTRAINT_SOLVING = "z3"         # Verificación restricciones (Z3)


@dataclass
class ReasoningTrace:
    """Traza de un paso de razonamiento."""
    step_id: str
    method: ReasoningMethod
    premises: List[Any]
    conclusion: Any
    confidence: float
    justification: str
    metadata: Dict = field(default_factory=dict)


@dataclass
class ReasoningResult:
    """Resultado de un proceso de razonamiento."""
    success: bool
    conclusion: Any
    traces: List[ReasoningTrace]
    method: ReasoningMethod
    confidence: float
    cost: float
    error: Optional[str] = None


class ReasoningEngine:
    """
    Motor de razonamiento que selecciona método por tipo de problema.
    """

    def __init__(self):
        self.traces: List[ReasoningTrace] = []
        self.knowledge_base: Dict[str, Any] = {}  # Base de conocimiento simbólica

    # --- Deducción ---
    def deduce(self, premises: List[str], rules: List[Callable]) -> ReasoningResult:
        """Deducción con reglas lógicas y trazas."""
        traces = []
        current_facts = set(premises)
        conclusions = []

        for rule in rules:
            try:
                # Handle both callable and string rules
                if callable(rule):
                    new_facts = rule(current_facts)
                    rule_name = getattr(rule, '__name__', 'lambda')
                else:
                    # String rule - simple forward chaining
                    rule_str = str(rule)
                    new_facts = self._apply_string_rule(rule_str, current_facts)
                    rule_name = rule_str[:50]
                
                for fact in new_facts:
                    if fact not in current_facts:
                        current_facts.add(fact)
                        conclusions.append(fact)
                        traces.append(ReasoningTrace(
                            step_id=f"deduce_{len(traces)}",
                            method=ReasoningMethod.DEDUCTION,
                            premises=list(current_facts - {fact}),
                            conclusion=fact,
                            confidence=1.0,
                            justification=f"Regla: {rule_name}"
                        ))
            except Exception as e:
                rule_name = getattr(rule, '__name__', str(rule)[:50]) if callable(rule) else str(rule)[:50]
                traces.append(ReasoningTrace(
                    step_id=f"deduce_{len(traces)}",
                    method=ReasoningMethod.DEDUCTION,
                    premises=list(current_facts),
                    conclusion=None,
                    confidence=0.0,
                    justification=f"Error en regla {rule_name}: {e}"
                ))

        return ReasoningResult(
            success=len(conclusions) > 0,
            conclusion=conclusions,
            traces=traces,
            method=ReasoningMethod.DEDUCTION,
            confidence=1.0 if conclusions else 0.0,
            cost=len(rules) * 0.1
        )

    def _apply_string_rule(self, rule_str: str, facts: set) -> set:
        """Aplica regla string simple (modus ponens, silogismo disyuntivo)."""
        new_facts = set()
        rule_lower = rule_str.lower()
        
        # Modus ponens: "A → B, A" -> B
        if "→" in rule_lower and "," in rule_lower:
            parts = rule_str.split(",")
            if len(parts) == 2:
                premise = parts[0].strip()
                conclusion = parts[1].strip()
                if "→" in premise:
                    ant, cons = premise.split("→")
                    ant = ant.strip()
                    cons = cons.strip()
                    if ant in facts:
                        new_facts.add(cons)
        
        # Disjunctive syllogism: "A ∨ B, ¬A" -> B
        if "∨" in rule_str and "¬" in rule_str:
            parts = rule_str.split(",")
            if len(parts) == 2:
                disj = parts[0].strip()
                neg = parts[1].strip()
                if "∨" in disj and neg.startswith("¬"):
                    a, b = [x.strip() for x in disj.split("∨")]
                    negated = neg[1:].strip()
                    if negated in facts:
                        other = b if negated == a else a
                        new_facts.add(other)
                    elif negated == b:
                        new_facts.add(a)
        
        return new_facts

    # --- Inducción ---
    def induce(self, observations: List[Dict], hypothesis_space: List[Callable]) -> ReasoningResult:
        """Inducción: buscar hipótesis que explique observaciones."""
        traces = []
        best_hypothesis = None
        best_score = -1

        for h in hypothesis_space:
            score = 0
            for obs in observations:
                try:
                    if h(obs):
                        score += 1
                except Exception:
                    pass
            if score > best_score:
                best_score = score
                best_hypothesis = h
                traces.append(ReasoningTrace(
                    step_id=f"induce_{len(traces)}",
                    method=ReasoningMethod.INDUCTION,
                    premises=observations,
                    conclusion=h.__name__,
                    confidence=score / len(observations) if observations else 0,
                    justification=f"Cubre {score}/{len(observations)} observaciones"
                ))

        return ReasoningResult(
            success=best_hypothesis is not None,
            conclusion=best_hypothesis,
            traces=traces,
            method=ReasoningMethod.INDUCTION,
            confidence=best_score / len(observations) if observations else 0,
            cost=len(hypothesis_space) * 0.2
        )

    # --- Abducción ---
    def abduct(self, observation: Any, explanations: List[Callable]) -> ReasoningResult:
        """Abducción: mejor explicación candidata para una observación."""
        traces = []
        best_explanation = None
        best_confidence = 0.0

        for exp in explanations:
            try:
                confidence = exp(observation)  # Debe retornar 0-1
                if confidence > best_confidence:
                    best_confidence = confidence
                    best_explanation = exp
                    traces.append(ReasoningTrace(
                        step_id=f"abduct_{len(traces)}",
                        method=ReasoningMethod.ABDUCTION,
                        premises=[observation],
                        conclusion=exp.__name__,
                        confidence=confidence,
                        justification=f"Explicación con confianza {confidence:.2f}"
                    ))
            except Exception as e:
                traces.append(ReasoningTrace(
                    step_id=f"abduct_{len(traces)}",
                    method=ReasoningMethod.ABDUCTION,
                    premises=[observation],
                    conclusion=exp.__name__,
                    confidence=0.0,
                    justification=f"Error: {e}"
                ))

        return ReasoningResult(
            success=best_explanation is not None,
            conclusion=best_explanation,
            traces=traces,
            method=ReasoningMethod.ABDUCTION,
            confidence=best_confidence,
            cost=len(explanations) * 0.15
        )

    # --- Inferencia Probabilística (Bayes) ---
    def bayes_update(self, prior: float, likelihood: float, evidence_prob: float) -> ReasoningResult:
        """Bayes: P(H|E) = P(E|H)P(H)/P(E). Requiere P(E)>0 y probabilidades coherentes."""
        if evidence_prob <= 0:
            return ReasoningResult(
                success=False, conclusion=None, traces=[],
                method=ReasoningMethod.PROBABILISTIC, confidence=0.0, cost=0.1,
                error="P(E) debe ser > 0"
            )
        if not (0 <= prior <= 1 and 0 <= likelihood <= 1):
            return ReasoningResult(
                success=False, conclusion=None, traces=[],
                method=ReasoningMethod.PROBABILISTIC, confidence=0.0, cost=0.1,
                error="Probabilidades deben estar en [0,1]"
            )

        posterior = (likelihood * prior) / evidence_prob
        posterior = min(1.0, max(0.0, posterior))  # Clamp

        trace = ReasoningTrace(
            step_id="bayes_1",
            method=ReasoningMethod.PROBABILISTIC,
            premises=[f"P(H)={prior}", f"P(E|H)={likelihood}", f"P(E)={evidence_prob}"],
            conclusion=posterior,
            confidence=1.0,
            justification=f"P(H|E) = ({likelihood} * {prior}) / {evidence_prob} = {posterior:.4f}"
        )

        return ReasoningResult(
            success=True, conclusion=posterior, traces=[trace],
            method=ReasoningMethod.PROBABILISTIC, confidence=1.0, cost=0.05
        )

    # --- Búsqueda A* ---
    def a_star_search(self, start: Any, goal: Any,
                      neighbors_fn: Callable[[Any], List[Tuple[Any, float]]],
                      heuristic_fn: Callable[[Any, Any], float],
                      max_nodes: int = 10000) -> ReasoningResult:
        """
        A* con f(n) = g(n) + h(n).
        Garantiza optimalidad si heurística es admisible (h(n) ≤ costo real a goal).
        """
        traces = []
        open_set = [(heuristic_fn(start, goal), 0, start, [])]  # (f, g, node, path)
        closed_set = set()
        g_scores = {start: 0}
        nodes_expanded = 0

        while open_set and nodes_expanded < max_nodes:
            f, g, current, path = heapq.heappop(open_set)

            if current == goal:
                traces.append(ReasoningTrace(
                    step_id=f"astar_{nodes_expanded}",
                    method=ReasoningMethod.A_STAR,
                    premises=[start], conclusion=path + [goal],
                    confidence=1.0, justification=f"Goal reached, cost={g}"
                ))
                return ReasoningResult(
                    success=True, conclusion=path + [goal], traces=traces,
                    method=ReasoningMethod.A_STAR, confidence=1.0,
                    cost=nodes_expanded * 0.001
                )

            if current in closed_set:
                continue
            closed_set.add(current)
            nodes_expanded += 1

            # Handle both neighbors returning (neighbor, cost) tuples or just neighbor nodes
            neighbors_result = neighbors_fn(current)
            for item in neighbors_result:
                if isinstance(item, tuple):
                    neighbor, cost = item
                else:
                    neighbor = item
                    cost = 1.0
                if neighbor in closed_set:
                    continue
                new_g = g + cost
                if neighbor not in g_scores or new_g < g_scores[neighbor]:
                    g_scores[neighbor] = new_g
                    new_f = new_g + heuristic_fn(neighbor, goal)
                    heapq.heappush(open_set, (new_f, new_g, neighbor, path + [current]))

        traces.append(ReasoningTrace(
            step_id=f"astar_{nodes_expanded}",
            method=ReasoningMethod.A_STAR,
            premises=[start], conclusion=None,
            confidence=0.0, justification=f"No path found after {nodes_expanded} nodes"
        ))
        return ReasoningResult(
            success=False, conclusion=None, traces=traces,
            method=ReasoningMethod.A_STAR, confidence=0.0,
            cost=nodes_expanded * 0.001, error="No path found"
        )

    # --- Verificación de restricciones (Z3) ---
    def verify_constraints(self, constraints: List[str], variables: Dict[str, Any]) -> ReasoningResult:
        """Verificación con Z3 (requiere z3-solver instalado)."""
        try:
            from z3 import Solver, Bool, Int, Real, sat, unsat
        except ImportError:
            return ReasoningResult(
                success=False, conclusion=None, traces=[],
                method=ReasoningMethod.CONSTRAINT_SOLVING, confidence=0.0, cost=0.0,
                error="z3-solver no instalado"
            )

        traces = []
        solver = Solver()

        # Crear variables Z3
        z3_vars = {}
        for name, value in variables.items():
            if isinstance(value, bool):
                z3_vars[name] = Bool(name)
                solver.add(z3_vars[name] == value)
            elif isinstance(value, int):
                z3_vars[name] = Int(name)
                solver.add(z3_vars[name] == value)
            elif isinstance(value, float):
                z3_vars[name] = Real(name)
                solver.add(z3_vars[name] == value)

        # Añadir restricciones (simplificado - en realidad parsearía strings)
        # Para demo, asumimos constraints como lambdas
        for constraint in constraints:
            if callable(constraint):
                try:
                    result = constraint(z3_vars)
                    if result is not None:
                        solver.add(result)
                except Exception as e:
                    traces.append(ReasoningTrace(
                        step_id=f"z3_{len(traces)}",
                        method=ReasoningMethod.CONSTRAINT_SOLVING,
                        premises=[constraint], conclusion=None,
                        confidence=0.0, justification=f"Error en constraint: {e}"
                    ))

        result = solver.check()
        if result == sat:
            model = solver.model()
            solution = {str(k): model[k] for k in model.decls()}
            traces.append(ReasoningTrace(
                step_id="z3_final",
                method=ReasoningMethod.CONSTRAINT_SOLVING,
                premises=constraints, conclusion=solution,
                confidence=1.0, justification="SAT - modelo encontrado"
            ))
            return ReasoningResult(
                success=True, conclusion=solution, traces=traces,
                method=ReasoningMethod.CONSTRAINT_SOLVING, confidence=1.0, cost=0.5
            )
        else:
            traces.append(ReasoningTrace(
                step_id="z3_final",
                method=ReasoningMethod.CONSTRAINT_SOLVING,
                premises=constraints, conclusion=None,
                confidence=0.0, justification="UNSAT - restricciones insatisfacibles"
            ))
            return ReasoningResult(
                success=False, conclusion=None, traces=traces,
                method=ReasoningMethod.CONSTRAINT_SOLVING, confidence=0.0, cost=0.5,
                error="UNSAT"
            )

    def get_all_traces(self) -> List[ReasoningTrace]:
        return self.traces.copy()

    def clear_traces(self):
        self.traces.clear()