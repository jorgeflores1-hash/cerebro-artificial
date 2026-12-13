"""
Agente Profesor Lenguaje: competencia lectora, análisis de distractores, razonamientos.
"""

from .base import BaseAgent, AgentRole
from paes.questions import PAESQuestionBank
from memory.procedural import ProceduralMemory
from typing import Any, Dict, List, Optional
import time


class ProfesorLenguajeAgent(BaseAgent):
    """
    Profesor Lenguaje: trabaja habilidades de competencia lectora con evidencia textual.
    Analiza distractores y razonamientos; evita confundir interpretaciones con claves oficiales.
    """

    def __init__(self, brain_id: str, storage: Any = None, event_bus: Any = None,
                 question_bank: PAESQuestionBank = None):
        super().__init__(brain_id, AgentRole.PROFESOR_LENGUAJE, storage, event_bus)
        self.question_bank = question_bank
        self.procedural_memory = ProceduralMemory()
        self.skills = [
            "localizar_informacion",
            "integrar_informacion",
            "interpretar_sentido",
            "evaluar_argumentos",
            "reflexionar_forma_contenido",
        ]

    def teach_skill(self, skill: str, text: str = "", student_level: float = 0.5) -> Dict:
        """Genera sesión para habilidad de competencia lectora."""
        if skill not in self.skills:
            skill = "interpretar_sentido"

        questions = []
        if self.question_bank and text:
            from ..paes.questions import BankType
            questions = self.question_bank.get_questions(
                bank_type=BankType.TRAINING,
                test_type="Lenguaje",
                topic=skill,
                limit=3,
            )

        return {
            "skill": skill,
            "text": text,
            "strategy": self._get_strategy(skill, student_level),
            "questions": [q.to_dict() for q in questions],
            "modeling_example": self._get_modeling_example(skill),
            "estimated_duration_min": 40,
        }

    def _get_strategy(self, skill: str, level: float) -> Dict:
        strategies = {
            "localizar_informacion": {"method": "busqueda_palabras_clave", "scaffolding": "alto"},
            "integrar_informacion": {"method": "sintesis_parrafos", "scaffolding": "medio"},
            "interpretar_sentido": {"method": "inferencia_contextual", "scaffolding": "alto"},
            "evaluar_argumentos": {"method": "analisis_fallas_logicas", "scaffolding": "medio"},
            "reflexionar_forma_contenido": {"method": "analisis_retorico", "scaffolding": "bajo"},
        }
        return strategies.get(skill, {"method": "lectura_guiada", "scaffolding": "medio"})

    def _get_modeling_example(self, skill: str) -> Dict:
        return {
            "skill": skill,
            "think_aloud": f"Ejemplo de razonamiento para {skill}...",
            "key_steps": ["Identificar pregunta", "Buscar evidencia", "Evaluar opciones", "Justificar elección"],
        }

    def analyze_distractors(self, question_id: str, student_answer: str,
                            correct_answer: str, all_options: List[str]) -> Dict:
        """Analiza por qué el estudiante eligió un distractor."""
        if student_answer == correct_answer:
            return {"correct": True, "distractor_analysis": None}

        # Análisis de distractor elegido
        distractor_index = all_options.index(student_answer) if student_answer in all_options else -1
        correct_index = all_options.index(correct_answer)

        analysis = {
            "chosen": student_answer,
            "correct": correct_answer,
            "distractor_position": distractor_index,
            "correct_position": correct_index,
            "likely_confusion": self._identify_confusion_type(student_answer, correct_answer, all_options),
        }
        return {"correct": False, "distractor_analysis": analysis}

    def _identify_confusion_type(self, chosen: str, correct: str, options: List[str]) -> str:
        # Heurísticas simples
        if len(chosen) > len(correct) * 1.5:
            return "sobreespecificacion"
        if chosen.lower() in correct.lower() or correct.lower() in chosen.lower():
            return "inclusion_parcial"
        return "confusion_conceptual"

    def evaluate_reasoning(self, question_id: str, student_justification: str,
                           expected_reasoning: str) -> Dict:
        """Evalúa razonamiento del estudiante vs oficial."""
        # En implementación real: comparación semántica
        overlap = len(set(student_justification.lower().split()) & set(expected_reasoning.lower().split()))
        total = len(set(expected_reasoning.lower().split()))
        match = overlap / total if total > 0 else 0

        return {
            "match_score": match,
            "missing_elements": [],  # Identificar elementos faltantes
            "extra_elements": [],    # Identificar elementos extra
            "feedback": "Razonamiento alineado" if match > 0.7 else "Revisar evidencia textual",
        }