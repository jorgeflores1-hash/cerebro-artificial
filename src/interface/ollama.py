"""
Adaptador Ollama local con métricas de calidad/dependencia/costo por clase de resolución.
"""

from .base import LLMAdapter, LLMInteraction, ResolutionClass, StructuredInput, StructuredOutput
from typing import Any, Dict, List, Optional
import time
import json


class OllamaAdapter(LLMAdapter):
    """Adaptador para modelos locales vía Ollama con métricas de calidad/dependencia."""

    def __init__(self, model: str = "qwen2.5:1.5b", base_url: str = "http://localhost:11434"):
        super().__init__("ollama", model)
        self.base_url = base_url
        self.client = None
        self._init_client()
        
        # Métricas por clase de resolución
        self.metrics_by_class: Dict[str, Dict] = {
            "autonomous": {"count": 0, "correct": 0, "latency_sum": 0, "tokens_sum": 0, "cost_sum": 0.0},
            "linguistic_mediated": {"count": 0, "correct": 0, "latency_sum": 0, "tokens_sum": 0, "cost_sum": 0.0},
            "assisted": {"count": 0, "correct": 0, "latency_sum": 0, "tokens_sum": 0, "cost_sum": 0.0},
            "delegated": {"count": 0, "correct": 0, "latency_sum": 0, "tokens_sum": 0, "cost_sum": 0.0},
            "unclassifiable": {"count": 0, "correct": 0, "latency_sum": 0, "tokens_sum": 0, "cost_sum": 0.0},
        }
        
        # Configuración de calidad
        self.quality_threshold = 0.7
        self.max_latency_ms = 30000
        self.max_tokens = 4096

    def _init_client(self):
        try:
            import ollama
            self.client = ollama.Client(host=self.base_url)
        except ImportError:
            self.enabled = False

    def is_available(self) -> bool:
        if not self.enabled or not self.client:
            return False
        try:
            self.client.list()
            return True
        except Exception:
            return False

    def call(self, prompt: str, system_prompt: str = "", **kwargs) -> Dict:
        if not self.client:
            return {"error": "Cliente no disponible"}

        start = time.time()
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            response = self.client.chat(model=self.model, messages=messages, **kwargs)
            latency = int((time.time() - start) * 1000)

            interaction = LLMInteraction(
                adapter=self.name,
                model=self.model,
                prompt=prompt,
                response=response.get("message", {}).get("content", ""),
                resolution_class=ResolutionClass.UNCLASSIFIABLE,  # Se clasifica después
                latency_ms=latency,
                tokens_used=response.get("eval_count", 0) + response.get("prompt_eval_count", 0),
                cost=0.0,
            )
            self.record_interaction(interaction)

            return {"content": interaction.response, "interaction_id": interaction.interaction_id}
        except Exception as e:
            return {"error": str(e)}

    def structured_call(self, structured_input: StructuredInput,
                        schema: Dict) -> StructuredOutput:
        """Llamada con salida estructurada (JSON mode si disponible)."""
        # Construir prompt con esquema
        prompt = self._build_structured_prompt(structured_input, schema)
        result = self.call(prompt, system_prompt="Responde solo con JSON válido según el esquema.")

        if "error" in result:
            return StructuredOutput(verification_passed=False)

        try:
            parsed = json.loads(result["content"])
            # Validar contra esquema (simplificado)
            valid = self._validate_schema(parsed, schema)
            return StructuredOutput(
                result=parsed,
                reasoning_trace=[],
                confidence=0.8 if valid else 0.3,
                verification_passed=valid,
            )
        except json.JSONDecodeError:
            return StructuredOutput(verification_passed=False)

    def _build_structured_prompt(self, structured_input: StructuredInput, schema: Dict) -> str:
        return f"""
Problema: {structured_input.problem_type}
Datos: {json.dumps(structured_input.data)}
Restricciones: {structured_input.constraints}
Esquema de salida esperado: {json.dumps(schema)}
Responde SOLO con JSON válido.
"""

    def _validate_schema(self, data: Dict, schema: Dict) -> bool:
        # Validación simple: claves requeridas presentes
        required = schema.get("required", [])
        return all(k in data for k in required)

    def list_models(self) -> List[str]:
        if not self.client:
            return []
        try:
            models = self.client.list()
            return [m["name"] for m in models.get("models", [])]
        except Exception:
            return []

    def record_metrics(self, interaction: LLMInteraction, correct: bool = False):
        """Registra métricas por clase de resolución."""
        cls = interaction.resolution_class.value
        if cls in self.metrics_by_class:
            m = self.metrics_by_class[cls]
            m["count"] += 1
            m["latency_sum"] += interaction.latency_ms
            m["tokens_sum"] += interaction.tokens_used
            m["cost_sum"] += interaction.cost
            if correct:
                m["correct"] += 1

    def get_metrics_by_class(self) -> Dict:
        """Retorna métricas agregadas por clase de resolución."""
        result = {}
        for cls, m in self.metrics_by_class.items():
            if m["count"] > 0:
                result[cls] = {
                    "count": m["count"],
                    "accuracy": m["correct"] / m["count"] if m["count"] > 0 else 0.0,
                    "avg_latency_ms": m["latency_sum"] / m["count"],
                    "avg_tokens": m["tokens_sum"] / m["count"],
                    "avg_cost": m["cost_sum"] / m["count"],
                }
            else:
                result[cls] = {"count": 0, "accuracy": 0.0, "avg_latency_ms": 0, "avg_tokens": 0, "avg_cost": 0.0}
        return result

    def get_dependency_score(self) -> float:
        """Calcula score de dependencia (0-1): proporción de interacciones no autónomas."""
        total = sum(m["count"] for m in self.metrics_by_class.values())
        if total == 0:
            return 0.0
        non_autonomous = total - self.metrics_by_class["autonomous"]["count"]
        return non_autonomous / total

    def get_quality_score(self) -> float:
        """Calcula score de calidad ponderado por clase."""
        total = sum(m["count"] for m in self.metrics_by_class.values())
        if total == 0:
            return 0.0
        # Peso: autónoma=1.0, mediada=0.8, asistida=0.6, delegada=0.4
        weights = {"autonomous": 1.0, "linguistic_mediated": 0.8, "assisted": 0.6, "delegated": 0.4, "unclassifiable": 0.0}
        score = sum(self.metrics_by_class[cls]["count"] * weights.get(cls, 0) for cls in self.metrics_by_class) / total
        return score

    def get_cost_per_interaction(self) -> float:
        """Costo promedio por interacción (Ollama local = $0)."""
        total = sum(m["count"] for m in self.metrics_by_class.values())
        if total == 0:
            return 0.0
        total_cost = sum(m["cost_sum"] for m in self.metrics_by_class.values())
        return total_cost / total