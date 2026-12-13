"""
Clasificador estricto de resoluciones en 4 clases excluyentes (§17, §23.9).
Incluye test de batería de autonomía estricta (sin LLM).
"""

from typing import Any, Dict, List, Optional
from .base import ResolutionClass, LLMInteraction


class ResolutionClassifier:
    """
    Clasifica cada resolución según la mayor intervención racional externa registrada.
    Jerarquía: delegada > asistida > mediada lingüísticamente > autónoma.
    """

    # Palabras clave que indican cada nivel
    DELEGATED_INDICATORS = [
        "aquí está la solución", "la respuesta es", "el razonamiento completo",
        "paso a paso:", "solución:", "respuesta final:",
    ]

    ASSISTED_INDICATORS = [
        "pista:", "sugiero", "podrías intentar", "considera",
        "hipótesis:", "método recomendado", "estrategia:",
    ]

    LINGUISTIC_INDICATORS = [
        "traducción:", "reformulo:", "en formato estructurado:",
        "json:", "salida:", "formateado:",
    ]

    def __init__(self):
        self.manual_overrides: Dict[str, ResolutionClass] = {}

    def classify(self, interaction: LLMInteraction) -> ResolutionClass:
        """
        Clasifica interacción basándose en fases registradas y contenido.
        Requiere que interaction.phases contenga información de qué hizo el LLM.
        """
        # Verificar override manual
        if interaction.interaction_id in self.manual_overrides:
            return self.manual_overrides[interaction.interaction_id]

        # Análisis de fases
        phases = interaction.phases
        if not phases:
            return ResolutionClass.UNCLASSIFIABLE

        # Verificar cada fase para encontrar la máxima intervención
        max_class = ResolutionClass.AUTONOMOUS

        for phase in phases:
            phase_class = self._classify_phase(phase)
            if self._class_rank(phase_class) > self._class_rank(max_class):
                max_class = phase_class

        return max_class

    def _classify_phase(self, phase: Dict) -> ResolutionClass:
        """Clasifica una fase individual."""
        phase_type = phase.get("type", "")
        content = phase.get("content", "").lower()
        llm_role = phase.get("llm_role", "")

        # Si LLM no participó en esta fase
        if llm_role == "none" or not phase.get("llm_involved", False):
            return ResolutionClass.AUTONOMOUS

        # Delegada: LLM produce solución/razonamiento decisivo
        if llm_role in ["solve", "reason", "generate_solution"]:
            return ResolutionClass.DELEGATED

        # Asistida: LLM aporta pistas, hipótesis, pasos
        if llm_role in ["hint", "hypothesis", "suggest_method", "partial_reasoning"]:
            return ResolutionClass.ASSISTED

        # Mediada lingüísticamente: solo traducción/formato
        if llm_role in ["translate", "format", "structure"]:
            return ResolutionClass.LINGUISTIC_MEDIATED

        # Análisis de contenido como fallback
        for indicator in self.DELEGATED_INDICATORS:
            if indicator in content:
                return ResolutionClass.DELEGATED
        for indicator in self.ASSISTED_INDICATORS:
            if indicator in content:
                return ResolutionClass.ASSISTED
        for indicator in self.LINGUISTIC_INDICATORS:
            if indicator in content:
                return ResolutionClass.LINGUISTIC_MEDIATED

        return ResolutionClass.UNCLASSIFIABLE

    def _class_rank(self, cls: ResolutionClass) -> int:
        """Rango para comparación (mayor = más dependencia)."""
        ranks = {
            ResolutionClass.DELEGATED: 4,
            ResolutionClass.ASSISTED: 3,
            ResolutionClass.LINGUISTIC_MEDIATED: 2,
            ResolutionClass.AUTONOMOUS: 1,
            ResolutionClass.UNCLASSIFIABLE: 0,
        }
        return ranks.get(cls, 0)

    def set_manual_override(self, interaction_id: str, cls: ResolutionClass):
        self.manual_overrides[interaction_id] = cls

    def classify_batch(self, interactions: List[LLMInteraction]) -> Dict[str, ResolutionClass]:
        return {i.interaction_id: self.classify(i) for i in interactions}

    def get_class_distribution(self, interactions: List[LLMInteraction]) -> Dict[str, int]:
        dist = {c.value: 0 for c in ResolutionClass}
        for i in interactions:
            cls = self.classify(i)
            dist[cls.value] += 1
        return dist

    def get_dependency_metrics(self, interactions: List[LLMInteraction]) -> Dict:
        """Calcula métricas de dependencia para un lote de interacciones."""
        dist = self.get_class_distribution(interactions)
        total = sum(dist.values())
        if total == 0:
            return {"dependency_score": 0.0, "quality_score": 0.0, "distribution": dist}

        # Dependency score: proporción no autónoma
        non_autonomous = total - dist.get("autonomous", 0)
        dependency_score = non_autonomous / total if total > 0 else 0.0

        # Quality score: ponderado
        weights = {"autonomous": 1.0, "linguistic_mediated": 0.8, "assisted": 0.6, "delegated": 0.4, "unclassifiable": 0.0}
        quality_score = sum(dist.get(cls, 0) * weights.get(cls, 0) for cls in weights) / total if total > 0 else 0.0

        return {
            "dependency_score": dependency_score,
            "quality_score": quality_score,
            "distribution": dist,
            "total_interactions": total,
        }