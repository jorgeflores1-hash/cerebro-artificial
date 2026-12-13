"""
Agente Profesor Ciencias/Química: electivo Química + módulo común (Física, Biología, Química).
"""

from .base import BaseAgent, AgentRole
from paes.questions import PAESQuestionBank
from memory.procedural import ProceduralMemory
from typing import Any, Dict, List, Optional
import time


class ProfesorCienciasAgent(BaseAgent):
    """
    Profesor Ciencias/Química: cubre electivo Química y módulo común según DEMRE.
    Identifica causas científicas, matemáticas y lectoras; verifica procedimientos y respuestas.
    """

    def __init__(self, brain_id: str, storage: Any = None, event_bus: Any = None,
                 question_bank: PAESQuestionBank = None):
        super().__init__(brain_id, AgentRole.PROFESOR_CIENCIAS, storage, event_bus)
        self.question_bank = question_bank
        self.procedural_memory = ProceduralMemory()
        self.module_weights = {
            "quimica_electivo": 0.5,
            "fisica_comun": 0.2,
            "biologia_comun": 0.2,
            "quimica_comun": 0.1,
        }

    def teach_topic(self, topic: str, module: str = "quimica_electivo",
                    student_level: float = 0.5) -> Dict:
        """Genera sesión para tema de Ciencias/Química."""
        questions = []
        if self.question_bank:
            from ..paes.questions import BankType
            questions = self.question_bank.get_questions(
                bank_type=BankType.TRAINING,
                test_type="Ciencias",
                topic=topic,
                limit=5,
            )

        return {
            "topic": topic,
            "module": module,
            "weight": self.module_weights.get(module, 0.1),
            "questions": [q.to_dict() for q in questions],
            "prerequisites": self._get_prerequisites(topic, module),
            "estimated_duration_min": 50,
        }

    def _get_prerequisites(self, topic: str, module: str) -> List[str]:
        prereqs = {
            "estoicoimetria": ["moles", "ecuaciones_quimicas", "proporcionalidad_M1"],
            "termocromica": ["energia", "calor", "proporcionalidad_M1"],
            "cinetica": ["velocidad", "graficas", "funciones_M1"],
            "equilibrio": ["reacciones_reversibles", "algebra", "proporcionalidad_M1"],
            "electroquimica": ["redox", "electricidad", "fisica_comun"],
            "organica": ["enlaces", "nomenclatura", "quimica_comun"],
        }
        return prereqs.get(topic, [])

    def diagnose_scientific_error(self, question_id: str, student_answer: str,
                                   correct_answer: str, context: Dict) -> Dict:
        """Identifica causa: científica, matemática, lectora."""
        # Análisis multinivel
        causes = []

        # Verificar si error es matemático (proporcionalidad, algebra)
        if "calculo" in student_answer.lower() or "proporcion" in student_answer.lower():
            causes.append("matematica")

        # Verificar si error es de comprensión lectora
        if len(student_answer) < 10 and "no_se" not in student_answer:
            causes.append("lectora")

        # Verificar error conceptual científico
        if not causes:
            causes.append("cientifica")

        return {
            "question_id": question_id,
            "primary_cause": causes[0] if causes else "desconocida",
            "all_causes": causes,
            "module": context.get("module", "quimica_electivo"),
            "remediation": self._get_remediation(causes[0] if causes else "cientifica"),
        }

    def _get_remediation(self, cause: str) -> str:
        remediations = {
            "cientifica": "Revisar modelo conceptual y evidencia experimental",
            "matematica": "Reforzar prerrequisito matemático (M1)",
            "lectora": "Practicar análisis de enunciados científicos",
        }
        return remediations.get(cause, "Revisar fundamentos")

    def verify_procedure(self, procedure_steps: List[str], expected_outcome: str) -> Dict:
        """Verifica procedimiento experimental/resolutivo paso a paso."""
        # En implementación real: comparar con procedimiento canónico
        return {
            "valid": True,
            "missing_steps": [],
            "incorrect_steps": [],
            "safety_issues": [],
        }