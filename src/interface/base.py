"""
Adaptador base LLM y clasificación de resoluciones (§17).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from enum import Enum
import time
import uuid


class ResolutionClass(Enum):
    """Clasificación excluyente de resoluciones (§17)."""
    AUTONOMOUS = "autonomous"                    # Cerebro interpreta, selecciona, produce, verifica sin LLM
    LINGUISTIC_MEDIATED = "linguistic_mediated"  # LLM solo traduce entrada/salida
    ASSISTED = "assisted"                        # LLM aporta pistas, hipótesis, pasos
    DELEGATED = "delegated"                      # LLM produce solución/razonamiento decisivo
    UNCLASSIFIABLE = "unclassifiable"            # Trazas incompletas


@dataclass
class LLMInteraction:
    """Registro de interacción con LLM."""
    interaction_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    adapter: str = ""              # nvidia, gemini, ollama
    model: str = ""
    prompt: str = ""
    response: str = ""
    resolution_class: ResolutionClass = ResolutionClass.UNCLASSIFIABLE
    phases: List[Dict] = field(default_factory=list)  # Fases del intento
    tokens_used: int = 0
    latency_ms: int = 0
    cost: float = 0.0
    timestamp: float = field(default_factory=time.time)
    metadata: Dict = field(default_factory=dict)


@dataclass
class StructuredInput:
    """Entrada estructurada para razonamiento autónomo."""
    problem_type: str = ""
    data: Dict = field(default_factory=dict)
    constraints: List[str] = field(default_factory=list)
    expected_output_schema: Dict = field(default_factory=dict)


@dataclass
class StructuredOutput:
    """Salida estructurada validada."""
    result: Any = None
    reasoning_trace: List[Dict] = field(default_factory=list)
    confidence: float = 0.0
    verification_passed: bool = False


class LLMAdapter:
    """
    Adaptador base para LLMs auxiliares.
    El núcleo racional, memoria, verificación y evolución pertenecen al cerebro.
    """

    def __init__(self, name: str, model: str = ""):
        self.name = name
        self.model = model
        self.interactions: List[LLMInteraction] = []
        self.enabled = True

    def is_available(self) -> bool:
        """Verifica disponibilidad (cuota, credenciales, conectividad)."""
        return self.enabled

    def classify_resolution(self, interaction: LLMInteraction) -> ResolutionClass:
        """
        Clasifica según mayor intervención racional externa.
        Regla: delegada > asistida > mediada lingüísticamente > autónoma.
        """
        # La clasificación se hace externamente por ResolutionClassifier
        return interaction.resolution_class

    def call(self, prompt: str, system_prompt: str = "", **kwargs) -> Dict:
        """Llamada al LLM (implementar en subclases)."""
        raise NotImplementedError

    def structured_call(self, structured_input: StructuredInput,
                        schema: Dict) -> StructuredOutput:
        """Llamada con entrada/salida estructurada validada."""
        raise NotImplementedError

    def record_interaction(self, interaction: LLMInteraction):
        self.interactions.append(interaction)

    def get_stats(self) -> Dict:
        total = len(self.interactions)
        if total == 0:
            return {"total": 0}

        by_class = {}
        for i in self.interactions:
            by_class[i.resolution_class.value] = by_class.get(i.resolution_class.value, 0) + 1

        return {
            "adapter": self.name,
            "model": self.model,
            "total_interactions": total,
            "by_class": by_class,
            "total_tokens": sum(i.tokens_used for i in self.interactions),
            "total_cost": sum(i.cost for i in self.interactions),
            "avg_latency_ms": sum(i.latency_ms for i in self.interactions) / total,
        }

    def disable(self):
        self.enabled = False

    def enable(self):
        self.enabled = True