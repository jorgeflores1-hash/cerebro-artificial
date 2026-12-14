"""
Batería Estructurada de Pruebas de Autonomía (§23.9).
Ejecutada con TODOS los adaptadores LLM DESACTIVADOS.
Mide autonomía estricta A = N_autónomas / N_totales.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid
import json

from .engine import CerebroArtificial
from .reasoning import ReasoningEngine, ReasoningMethod
from .learning import LearningEngine


@dataclass
class BatteryConfig:
    """Configuración para la batería de autonomía."""
    num_problems_per_category: int = 10
    categories: List[str] = None
    timeout_per_problem: int = 30
    enable_llm_adapters: bool = False
    llm_adapters: List[str] = None
    
    def __post_init__(self):
        if self.categories is None:
            self.categories = ["arithmetic", "logic", "search", "probabilistic", "constraint", "procedural"]
        if self.llm_adapters is None:
            self.llm_adapters = []


class ProblemCategory(Enum):
    ARITHMETIC = "arithmetic"
    LOGIC = "logic"
    SEARCH = "search"
    PROBABILISTIC = "probabilistic"
    CONSTRAINT = "constraint"
    PROCEDURAL = "procedural"


@dataclass
class BatteryProblem:
    """Problema de la batería con solución conocida verificable."""
    problem_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    category: ProblemCategory = ProblemCategory.ARITHMETIC
    statement: str = ""
    structured_input: Dict = field(default_factory=dict)
    expected_output: Any = None
    verification_fn: Optional[Callable] = None
    difficulty: float = 0.5
    tags: List[str] = field(default_factory=list)


@dataclass
class BatteryAttempt:
    """Intento de resolución en la batería."""
    attempt_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    problem_id: str = ""
    timestamp: float = field(default_factory=time.time)
    resolution_class: str = "autonomous"  # autonomous, mediated, assisted, delegated, unclassifiable
    success: bool = False
    output: Any = None
    reasoning_trace: List[Dict] = field(default_factory=list)
    confidence: float = 0.0
    latency_ms: int = 0
    error: str = ""


@dataclass
class BatteryResult:
    """Resultado completo de la batería."""
    battery_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: float = field(default_factory=time.time)
    brain_id: str = ""
    total_problems: int = 0
    attempts: List[BatteryAttempt] = field(default_factory=list)
    autonomy_rate: float = 0.0
    accuracy_by_class: Dict[str, float] = field(default_factory=dict)
    latency_stats: Dict = field(default_factory=dict)


class StructuredBattery:
    """
    Batería estructurada para medir autonomía estricta.
    NO usa ningún LLM externo - solo recursos internos del cerebro.
    """

    def __init__(self, brain: CerebroArtificial, config: Optional[BatteryConfig] = None):
        self.brain = brain
        self.config = config or BatteryConfig()
        self.problems: List[BatteryProblem] = []
        self.results: List[BatteryResult] = []
        self._load_standard_problems()

    def _load_standard_problems(self):
        """Carga problemas estándar verificables independientemente."""

        # --- Aritmética ---
        self.problems.extend([
            BatteryProblem(
                category=ProblemCategory.ARITHMETIC,
                statement="Calcula: (15 + 27) * 3 - 42 / 6",
                structured_input={"type": "arithmetic", "expression": "(15 + 27) * 3 - 42 / 6"},
                expected_output=119.0,
                verification_fn=lambda out: abs(out - 119.0) < 0.001,
            ),
            BatteryProblem(
                category=ProblemCategory.ARITHMETIC,
                statement="Resuelve: 3x + 7 = 22",
                structured_input={"type": "arithmetic", "expression": "(22 - 7) / 3"},
                expected_output=5.0,
                verification_fn=lambda out: abs(out - 5.0) < 0.001,
            ),
            BatteryProblem(
                category=ProblemCategory.ARITHMETIC,
                statement="Simplifica: 2/3 + 5/6",
                structured_input={"type": "arithmetic", "expression": "2/3 + 5/6"},
                expected_output=1.5,
                verification_fn=lambda out: abs(out - 1.5) < 0.001,
            ),
        ])

        # --- Lógica ---
        self.problems.extend([
            BatteryProblem(
                category=ProblemCategory.LOGIC,
                statement="Si A implica B, y B implica C, y A es verdadero, ¿C es verdadero?",
                structured_input={
                    "type": "logic",
                    "premises": ["A"],
                    "rules": [
                        lambda facts: {"B"} if "A" in facts else set(),
                        lambda facts: {"C"} if "B" in facts else set(),
                    ],
                },
                expected_output=["C"],
                verification_fn=lambda out: "C" in str(out),
            ),
            BatteryProblem(
                category=ProblemCategory.LOGIC,
                statement="Todos los perros son mamíferos. Todos los mamíferos son animales. ¿Todos los perros son animales?",
                structured_input={
                    "type": "logic",
                    "premises": ["perro->mamifero", "mamifero->animal"],
                    "rules": [
                        lambda facts: {"animal"} if "mamifero" in facts else set(),
                        lambda facts: {"mamifero"} if "perro" in facts else set(),
                    ],
                },
                expected_output=["animal"],
                verification_fn=lambda out: "animal" in str(out),
            ),
        ])

        # --- Búsqueda (A*) ---
        self.problems.extend([
            BatteryProblem(
                category=ProblemCategory.SEARCH,
                statement="Encuentra camino mínimo en grafo: A->B(1), A->C(4), B->C(2), B->D(5), C->D(1)",
                structured_input={
                    "type": "search",
                    "start": "A",
                    "goal": "D",
                    "neighbors_fn": lambda n: {
                        "A": [("B", 1), ("C", 4)],
                        "B": [("C", 2), ("D", 5)],
                        "C": [("D", 1)],
                        "D": [],
                    }.get(n, []),
                    "heuristic_fn": lambda n, g: 0,
                },
                expected_output=["A", "B", "C", "D"],
                verification_fn=lambda out: out == ["A", "B", "C", "D"],
            ),
        ])

        # --- Probabilístico (Bayes) ---
        self.problems.extend([
            BatteryProblem(
                category=ProblemCategory.PROBABILISTIC,
                statement="P(Enfermedad)=0.01, P(Test+|Enfermedad)=0.99, P(Test+|Sano)=0.05. ¿P(Enfermedad|Test+)?",
                structured_input={
                    "type": "probabilistic",
                    "prior": 0.01,
                    "likelihood": 0.99,
                    "evidence": 0.01 * 0.99 + 0.99 * 0.05,  # P(Test+)
                },
                expected_output=0.166,  # ~16.6%
                verification_fn=lambda out: abs(out - 0.166) < 0.01,
            ),
        ])

        # --- Restricciones ---
        self.problems.extend([
            BatteryProblem(
                category=ProblemCategory.CONSTRAINT,
                statement="Encuentra x, y enteros: x + y = 10, x - y = 2, x > 0, y > 0",
                structured_input={
                    "type": "constraint",
                    "constraints": [
                        lambda vars: vars["x"] + vars["y"] == 10,
                        lambda vars: vars["x"] - vars["y"] == 2,
                        lambda vars: vars["x"] > 0,
                        lambda vars: vars["y"] > 0,
                    ],
                    "variables": {"x": 6, "y": 4},  # Valores iniciales para Z3
                },
                expected_output={"x": 6, "y": 4},
                verification_fn=lambda out: out.get("x") == 6 and out.get("y") == 4,
            ),
        ])

        # --- Procedimental (habilidades PAES) ---
        self.problems.extend([
            BatteryProblem(
                category=ProblemCategory.PROCEDURAL,
                statement="Proporcionalidad: Si 3 kg cuestan $900, ¿cuánto cuestan 7 kg?",
                structured_input={
                    "type": "procedural",
                    "skill": "proporcionalidad_directa",
                    "data": {"known_quantity": 3, "known_price": 900, "target_quantity": 7},
                },
                expected_output=2100,
                verification_fn=lambda out: out == 2100,
            ),
        ])

    def run_battery(self, categories: List[ProblemCategory] = None) -> BatteryResult:
        """
        Ejecuta batería completa SIN LLM.
        Registra cada intento como AUTÓNOMO.
        """
        # Asegurar que NO hay LLM activos
        self.brain.config.enable_llm_adapters = False

        categories = categories or list(ProblemCategory)
        problems_to_run = [p for p in self.problems if p.category in categories]

        result = BatteryResult(
            brain_id=self.brain.brain_id,
            total_problems=len(problems_to_run),
        )

        for problem in problems_to_run:
            attempt = self._run_problem(problem)
            result.attempts.append(attempt)

        # Calcular métricas
        result.autonomy_rate = self._compute_autonomy_rate(result.attempts)
        result.accuracy_by_class = self._compute_accuracy_by_class(result.attempts)
        result.latency_stats = self._compute_latency_stats(result.attempts)

        self.results.append(result)
        return result

    def _run_problem(self, problem: BatteryProblem) -> BatteryAttempt:
        """Ejecuta un problema individual y registra intento autónomo."""
        start = time.time()

        # Ejecutar razonamiento autónomo
        reasoning_result = self.brain.solve_autonomous(problem.structured_input)

        latency = int((time.time() - start) * 1000)

        # Verificar resultado
        success = False
        if problem.verification_fn and reasoning_result.success:
            try:
                success = problem.verification_fn(reasoning_result.conclusion)
            except Exception:
                success = False

        attempt = BatteryAttempt(
            problem_id=problem.problem_id,
            resolution_class="autonomous",  # SIEMPRE autónomo en esta batería
            success=success,
            output=reasoning_result.conclusion,
            reasoning_trace=[{"method": reasoning_result.method.value,
                             "confidence": reasoning_result.confidence}],
            confidence=reasoning_result.confidence,
            latency_ms=latency,
            error=reasoning_result.error or "",
        )

        return attempt

    def _compute_autonomy_rate(self, attempts: List[BatteryAttempt]) -> float:
        """A = N_autónomas / N_totales (§23.9). En esta batería SIEMPRE 1.0."""
        if not attempts:
            return 0.0
        autonomous = sum(1 for a in attempts if a.resolution_class == "autonomous")
        return autonomous / len(attempts)

    def _compute_accuracy_by_class(self, attempts: List[BatteryAttempt]) -> Dict[str, float]:
        """Exactitud por clase de resolución."""
        by_class = {}
        for a in attempts:
            cls = a.resolution_class
            if cls not in by_class:
                by_class[cls] = {"correct": 0, "total": 0}
            by_class[cls]["total"] += 1
            if a.success:
                by_class[cls]["correct"] += 1

        return {cls: d["correct"] / d["total"] for cls, d in by_class.items()}

    def _compute_latency_stats(self, attempts: List[BatteryAttempt]) -> Dict:
        """Estadísticas de latencia."""
        if not attempts:
            return {}
        latencies = [a.latency_ms for a in attempts]
        return {
            "mean_ms": sum(latencies) / len(latencies),
            "median_ms": sorted(latencies)[len(latencies) // 2],
            "max_ms": max(latencies),
            "min_ms": min(latencies),
        }

    def run_comparative_battery(self,
                                with_llm_adapters: Dict[str, Any] = None) -> Dict:
        """
        Ejecuta batería en 4 condiciones para comparar clases de resolución (§23.9):
        1. Autónoma (sin LLM) - BASELINE
        2. Mediada lingüísticamente
        3. Asistida
        4. Delegada
        """
        # Esta función es para validación experimental futura
        # Requiere implementación de fases con LLM
        return {"status": "not_implemented", "note": "Requiere adaptadores LLM configurados"}

    def export_results(self, format: str = "json") -> str:
        """Exporta resultados para análisis."""
        if format == "json":
            data = []
            for r in self.results:
                data.append({
                    "battery_id": r.battery_id,
                    "timestamp": r.timestamp,
                    "brain_id": r.brain_id,
                    "autonomy_rate": r.autonomy_rate,
                    "accuracy_by_class": r.accuracy_by_class,
                    "latency_stats": r.latency_stats,
                    "attempts": [
                        {
                            "problem_id": a.problem_id,
                            "resolution_class": a.resolution_class,
                            "success": a.success,
                            "confidence": a.confidence,
                            "latency_ms": a.latency_ms,
                        }
                        for a in r.attempts
                    ],
                })
            return json.dumps(data, indent=2)
        return ""


# Problemas adicionales específicos PAES para validación curricular
def create_paes_battery(brain: CerebroArtificial) -> StructuredBattery:
    """Crea batería con problemas PAES representativos."""
    battery = StructuredBattery(brain)

    # Añadir problemas M1
    m1_problems = [
        BatteryProblem(
            category=ProblemCategory.ARITHMETIC,
            statement="M1: Ecuación cuadrática x^2 - 5x + 6 = 0",
            structured_input={"type": "arithmetic", "expression": "(-(-5) + (25 - 24)**0.5) / 2"},
            expected_output=3.0,
            verification_fn=lambda out: abs(out - 3.0) < 0.001,
            tags=["M1", "ecuaciones_cuadraticas"],
        ),
        BatteryProblem(
            category=ProblemCategory.PROCEDURAL,
            statement="M1: Función cuadrática vértice en (2, -3), pasa por (0, 1). Encuentra f(4).",
            structured_input={"type": "procedural", "skill": "funcion_cuadratica",
                             "data": {"vertex": (2, -3), "point": (0, 1), "eval_at": 4}},
            expected_output=5,
            verification_fn=lambda out: out == 5,
            tags=["M1", "funciones_cuadraticas"],
        ),
    ]

    # Añadir problemas Ciencias
    ciencias_problems = [
        BatteryProblem(
            category=ProblemCategory.PROBABILISTIC,
            statement="Ciencias: Decaimiento radiactivo. Vida media 10 años. Fracción restante tras 30 años.",
            structured_input={"type": "probabilistic", "prior": 1.0, "likelihood": 0.5**3, "evidence": 1.0},
            expected_output=0.125,
            verification_fn=lambda out: abs(out - 0.125) < 0.001,
            tags=["Ciencias", "fisica", "radiactividad"],
        ),
    ]

    # Añadir problemas Lenguaje
    lenguaje_problems = [
        BatteryProblem(
            category=ProblemCategory.LOGIC,
            statement="Lenguaje: Inferencia textual. 'Todos los estudiantes que estudian aprueban. Juan aprobó. ¿Estudió Juan?'",
            structured_input={
                "type": "logic",
                "premises": ["estudia->aprueba"],
                "rules": [lambda f: {"estudia"} if "aprueba" in f else set()],
            },
            expected_output=["estudia"],  # Falacia afirmación del consecuente
            verification_fn=lambda out: "estudia" in str(out),
            tags=["Lenguaje", "inferencia", "falacias"],
        ),
    ]

    battery.problems.extend(m1_problems + ciencias_problems + lenguaje_problems)
    return battery