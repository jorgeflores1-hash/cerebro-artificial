"""
Unidad cognitiva heterogénea fundamental (§23.1).
Modelo: U_i = (X_i, Y_i, S_i, θ_i, F_i, L_i)
- Entradas, salidas, estado, parámetros, transición, regla de aprendizaje
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Callable
import uuid


class UnitType(Enum):
    """Tipos de unidades cognitivas iniciales."""
    DETERMINISTIC_CALC = "deterministic_calc"      # Cálculo determinista
    SYMBOLIC_RULE = "symbolic_rule"                # Regla simbólica
    SEARCH = "search"                              # Búsqueda (A*, etc.)
    RETRIEVAL = "retrieval"                        # Recuperación de memoria
    PROBABILISTIC_EST = "probabilistic_est"        # Estimación probabilística
    VERIFIER = "verifier"                          # Verificador de restricciones
    RESOURCE_SELECTOR = "resource_selector"        # Selector de recursos
    NEURAL_BOUNDED = "neural_bounded"              # Componente neuronal acotado


@dataclass
class UnitTransition:
    """Transición de una unidad: (y_i(t), s_i(t+1)) = F_i(x_i(t), s_i(t); θ_i)"""
    inputs: Dict[str, Any]          # x_i(t)
    state: Dict[str, Any]           # s_i(t)
    params: Dict[str, Any]          # θ_i
    outputs: Dict[str, Any]         # y_i(t)
    next_state: Dict[str, Any]      # s_i(t+1)
    cost: float                     # Costo computacional estimado
    errors: List[str] = field(default_factory=list)


@dataclass
class CognitiveUnit:
    """
    Unidad cognitiva heterogénea fundamental.
    Cada una declara tipos, precondiciones, efectos, costo y fallos.
    """
    unit_id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    unit_type: UnitType = UnitType.DETERMINISTIC_CALC
    name: str = ""
    description: str = ""

    # Definición de interfaz
    input_schema: Dict[str, type] = field(default_factory=dict)   # Tipos de entrada esperados
    output_schema: Dict[str, type] = field(default_factory=dict)  # Tipos de salida
    state_schema: Dict[str, type] = field(default_factory=dict)   # Tipos de estado

    # Parámetros y configuración
    params: Dict[str, Any] = field(default_factory=dict)
    preconditions: List[Callable] = field(default_factory=list)   # Precondiciones
    effects: List[str] = field(default_factory=list)              # Efectos declarados

    # Métricas
    cost_estimate: float = 1.0
    reliability: float = 1.0
    invocation_count: int = 0
    error_count: int = 0

    # Función de transición (se asigna dinámicamente)
    transition_fn: Optional[Callable[[Dict, Dict, Dict], UnitTransition]] = None

    def __post_init__(self):
        if not self.name:
            self.name = f"{self.unit_type.value}_{self.unit_id}"

    def execute(self, inputs: Dict[str, Any], state: Dict[str, Any]) -> UnitTransition:
        """Ejecuta la transición de la unidad."""
        if self.transition_fn is None:
            raise RuntimeError(f"Unidad {self.unit_id} sin transition_fn")

        # Verificar precondiciones
        for pre in self.preconditions:
            if not pre(inputs, state):
                return UnitTransition(
                    inputs=inputs, state=state, params=self.params,
                    outputs={}, next_state=state, cost=0,
                    errors=[f"Precondición fallida: {pre.__name__}"]
                )

        # Ejecutar transición
        transition = self.transition_fn(inputs, state, self.params)

        # Actualizar métricas
        self.invocation_count += 1
        if transition.errors:
            self.error_count += 1

        return transition

    def verify_outputs(self, transition: UnitTransition) -> bool:
        """Verifica que las salidas coinciden con el schema esperado."""
        for key, expected_type in self.output_schema.items():
            if key not in transition.outputs:
                return False
            if not isinstance(transition.outputs[key], expected_type):
                return False
        return True

    def reset_state(self) -> Dict[str, Any]:
        """Retorna estado inicial por defecto."""
        return {k: v() if callable(v) else v for k, v in self.state_schema.items()}

    def get_reliability(self) -> float:
        """Calcula fiabilidad basada en invocaciones."""
        if self.invocation_count == 0:
            return self.reliability
        return 1.0 - (self.error_count / self.invocation_count)


# Fábricas de unidades básicas
def create_deterministic_calc(name: str, fn: Callable, **kwargs) -> CognitiveUnit:
    """Crea unidad de cálculo determinista."""
    unit = CognitiveUnit(
        unit_type=UnitType.DETERMINISTIC_CALC,
        name=name,
        **kwargs
    )
    unit.transition_fn = lambda inputs, state, params: UnitTransition(
        inputs=inputs, state=state, params=params,
        outputs={"result": fn(inputs, state, params)},
        next_state=state, cost=unit.cost_estimate
    )
    return unit


def create_symbolic_rule(name: str, rule_fn: Callable, **kwargs) -> CognitiveUnit:
    """Crea unidad de regla simbólica."""
    unit = CognitiveUnit(
        unit_type=UnitType.SYMBOLIC_RULE,
        name=name,
        **kwargs
    )
    unit.transition_fn = lambda inputs, state, params: UnitTransition(
        inputs=inputs, state=state, params=params,
        outputs=rule_fn(inputs, state, params),
        next_state=state, cost=unit.cost_estimate
    )
    return unit