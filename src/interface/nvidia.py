"""
Adaptador NVIDIA API / NIM (§17) con métricas de calidad/dependencia/costo.
Placeholder - requiere credenciales y cuota verificadas.
"""

from .base import LLMAdapter, LLMInteraction, ResolutionClass, StructuredInput, StructuredOutput
from typing import Any, Dict, List, Optional
import time
import os


class NVIDIAAdapter(LLMAdapter):
    """Adaptador para NVIDIA API / NIM con métricas de calidad/dependencia."""

    def __init__(self, model: str = "nemotron-3-ultra", api_key: str = None,
                 base_url: str = "https://integrate.api.nvidia.com/v1"):
        super().__init__("nvidia", model)
        self.base_url = base_url
        self.api_key = api_key or os.getenv("NVIDIA_API_KEY")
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
        
        # Configuración de costos (NIM pricing varía; placeholder)
        self.cost_per_input_token = 0.00001
        self.cost_per_output_token = 0.00003

    def _init_client(self):
        if not self.api_key:
            self.enabled = False
            return
        try:
            import openai
            self.client = openai.OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
            )
        except ImportError:
            self.enabled = False

    def is_available(self) -> bool:
        if not self.enabled or not self.client or not self.api_key:
            return False
        try:
            # Verificar conectividad básica
            self.client.models.list()
            return True
        except Exception:
            return False

    def call(self, prompt: str, system_prompt: str = "", **kwargs) -> Dict:
        if not self.client:
            return {"error": "Cliente no disponible o sin API key"}

        start = time.time()
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                **kwargs,
            )
            latency = int((time.time() - start) * 1000)

            content = response.choices[0].message.content if response.choices else ""
            usage = response.usage

            # Calcular costo
            cost = self._estimate_cost(usage) if usage else 0.0

            interaction = LLMInteraction(
                adapter=self.name,
                model=self.model,
                prompt=prompt,
                response=content,
                resolution_class=ResolutionClass.UNCLASSIFIABLE,
                latency_ms=latency,
                tokens_used=usage.total_tokens if usage else 0,
                cost=cost,
            )
            self.record_interaction(interaction)

            return {"content": content, "interaction_id": interaction.interaction_id}
        except Exception as e:
            return {"error": str(e)}

    def structured_call(self, structured_input: StructuredInput,
                        schema: Dict) -> StructuredOutput:
        # Similar a Ollama pero con function calling si disponible
        prompt = f"""
Problema: {structured_input.problem_type}
Datos: {structured_input.data}
Restricciones: {structured_input.constraints}
Esquema: {schema}
Responde en JSON válido.
"""
        result = self.call(prompt, system_prompt="Responde solo con JSON válido.")

        if "error" in result:
            return StructuredOutput(verification_passed=False)

        try:
            import json
            parsed = json.loads(result["content"])
            valid = self._validate_schema(parsed, schema)
            return StructuredOutput(
                result=parsed,
                reasoning_trace=[],
                confidence=0.85 if valid else 0.3,
                verification_passed=valid,
            )
        except json.JSONDecodeError:
            return StructuredOutput(verification_passed=False)

    def _validate_schema(self, data: Dict, schema: Dict) -> bool:
        required = schema.get("required", [])
        return all(k in data for k in required)

    def _estimate_cost(self, usage) -> float:
        # Estimación aproximada (verificar pricing real)
        if not usage:
            return 0.0
        # NIM pricing varía; placeholder
        return (usage.prompt_tokens * 0.00001 + usage.completion_tokens * 0.00003)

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
        weights = {"autonomous": 1.0, "linguistic_mediated": 0.8, "assisted": 0.6, "delegated": 0.4, "unclassifiable": 0.0}
        score = sum(self.metrics_by_class[cls]["count"] * weights.get(cls, 0) for cls in self.metrics_by_class) / total
        return score

    def get_cost_per_interaction(self) -> float:
        """Costo promedio por interacción."""
        total = sum(m["count"] for m in self.metrics_by_class.values())
        if total == 0:
            return 0.0
        total_cost = sum(m["cost_sum"] for m in self.metrics_by_class.values())
        return total_cost / total