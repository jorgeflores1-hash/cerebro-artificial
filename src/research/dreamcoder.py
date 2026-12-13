"""
Adquisición de procedimientos inspirada en DreamCoder (§23.8).
Abstracciones y procedimientos reutilizables en dominios concretos.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Set
import uuid
import time


@dataclass
class Abstraction:
    """Abstracción aprendida (procedimiento generalizado)."""
    abs_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = ""
    domain: str = ""
    pattern: Any = None              # Patrón abstracto (AST, regla, template)
    parameters: List[str] = field(default_factory=list)
    examples: List[Any] = field(default_factory=list)  # Ejemplos que la generaron
    confidence: float = 0.0
    usage_count: int = 0
    created_at: float = field(default_factory=time.time)


@dataclass
class LearnedProcedure:
    """Procedimiento aprendido reutilizable."""
    proc_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = ""
    abstraction_id: str = ""
    instantiated_params: Dict = field(default_factory=dict)
    code: str = ""                   # Código ejecutable (Python, DSL, etc.)
    preconditions: List[Callable] = field(default_factory=list)
    postconditions: List[Callable] = field(default_factory=list)
    success_rate: float = 0.0
    domain: str = ""


class AbstractionLearner:
    """
    Aprende abstracciones a partir de ejemplos (inspirado en DreamCoder).
    1. Recopila ejemplos de soluciones exitosas
    2. Encuentra patrones comunes
    3. Genera abstracciones parametrizadas
    4. Valida en nuevos problemas
    """

    def __init__(self):
        self.abstractions: Dict[str, Abstraction] = {}
        self.procedures: Dict[str, LearnedProcedure] = {}
        self.examples: Dict[str, List[Any]] = {}  # domain -> examples

    def add_example(self, domain: str, example: Any, metadata: Dict = None):
        self.examples.setdefault(domain, []).append({
            "example": example,
            "metadata": metadata or {},
            "timestamp": time.time(),
        })

    def learn_abstraction(self, domain: str, pattern_fn: Callable) -> Optional[Abstraction]:
        """Intenta aprender abstracción a partir de ejemplos del dominio."""
        examples = self.examples.get(domain, [])
        if len(examples) < 3:  # Mínimo ejemplos
            return None

        try:
            pattern = pattern_fn([e["example"] for e in examples])
            if pattern is None:
                return None

            abs_obj = Abstraction(
                name=f"{domain}_pattern_{len(self.abstractions)}",
                domain=domain,
                pattern=pattern,
                examples=[e["example"] for e in examples],
                confidence=0.5,  # Inicial
            )
            self.abstractions[abs_obj.abs_id] = abs_obj
            return abs_obj
        except Exception:
            return None

    def instantiate_procedure(self, abstraction_id: str, params: Dict,
                              code_generator: Callable) -> Optional[LearnedProcedure]:
        """Instancia procedimiento concreto a partir de abstracción."""
        if abstraction_id not in self.abstractions:
            return None

        abs_obj = self.abstractions[abstraction_id]
        try:
            code = code_generator(abs_obj.pattern, params)
            proc = LearnedProcedure(
                name=f"{abs_obj.name}_inst_{len(self.procedures)}",
                abstraction_id=abstraction_id,
                instantiated_params=params,
                code=code,
                domain=abs_obj.domain,
            )
            self.procedures[proc.proc_id] = proc
            abs_obj.usage_count += 1
            return proc
        except Exception:
            return None

    def validate_procedure(self, proc_id: str, test_cases: List[Any],
                           executor: Callable) -> float:
        """Valida procedimiento en casos de prueba."""
        if proc_id not in self.procedures:
            return 0.0

        proc = self.procedures[proc_id]
        passed = 0
        for case in test_cases:
            try:
                result = executor(proc.code, case)
                if result.get("success", False):
                    passed += 1
            except Exception:
                pass

        proc.success_rate = passed / len(test_cases) if test_cases else 0
        return proc.success_rate

    def get_best_abstraction(self, domain: str) -> Optional[Abstraction]:
        domain_abs = [a for a in self.abstractions.values() if a.domain == domain]
        if not domain_abs:
            return None
        return max(domain_abs, key=lambda a: a.confidence * a.usage_count)


class DreamCoderInspired:
    """
    Wrapper estilo DreamCoder: wake-sleep, abstracción, reescritura.
    """

    def __init__(self):
        self.learner = AbstractionLearner()
        self.wake_sleep_cycles = 0

    def wake_phase(self, domain: str, problems: List[Any],
                   solver: Callable, pattern_fn: Callable) -> List[LearnedProcedure]:
        """Wake: resolver problemas, recopilar ejemplos, aprender."""
        procedures = []
        for problem in problems:
            solution = solver(problem)
            if solution and solution.get("success"):
                self.learner.add_example(domain, solution)

        # Intentar aprender abstracción
        abs_obj = self.learner.learn_abstraction(domain, pattern_fn)
        if abs_obj:
            # Instanciar para cada problema
            for problem in problems:
                params = self._extract_params(problem, abs_obj)
                proc = self.learner.instantiate_procedure(
                    abs_obj.abs_id, params,
                    lambda p, params: f"# Generated from {abs_obj.name}"
                )
                if proc:
                    procedures.append(proc)

        return procedures

    def sleep_phase(self, domain: str, test_cases: List[Any],
                    executor: Callable) -> Dict:
        """Sleep: validar procedimientos, refinar abstracciones."""
        results = {"validated": 0, "refined": 0, "discarded": 0}

        for proc in list(self.learner.procedures.values()):
            if proc.domain != domain:
                continue
            sr = self.learner.validate_procedure(proc.proc_id, test_cases, executor)
            if sr > 0.7:
                results["validated"] += 1
                proc.confidence = sr
            elif sr > 0.3:
                results["refined"] += 1
                # Podría refinarse
            else:
                results["discarded"] += 1
                # Eliminar procedimiento débil
                del self.learner.procedures[proc.proc_id]

        self.wake_sleep_cycles += 1
        return results

    def _extract_params(self, problem: Any, abstraction: Abstraction) -> Dict:
        # Placeholder: extraer parámetros del problema para la abstracción
        return {}

    def get_learned_procedures(self, domain: str) -> List[LearnedProcedure]:
        return [p for p in self.learner.procedures.values() if p.domain == domain]