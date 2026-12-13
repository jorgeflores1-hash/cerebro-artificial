"""
Bancos de preguntas PAES: entrenamiento, validación genética, examinación reservada (§12).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set
from enum import Enum
import time
import uuid
import random


class BankType(Enum):
    TRAINING = "training"           # Entrenamiento
    GENETIC_VALIDATION = "genetic_validation"  # Validación genética
    RESERVED_EXAMINATION = "reserved_examination"  # Examinación reservada


class DifficultyLevel(Enum):
    BASIC = 1
    INTERMEDIATE = 2
    ADVANCED = 3


@dataclass
class Question:
    """Pregunta PAES con metadatos completos (§12)."""
    question_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    test_type: str = ""             # M1, Ciencias, Lenguaje
    axis: str = ""
    subtopic: str = ""
    skill: str = ""
    difficulty: DifficultyLevel = DifficultyLevel.INTERMEDIATE
    difficulty_estimate: float = 0.5
    source_tier: str = "F5"
    source_ref: str = ""
    question_text: str = ""
    options: List[str] = field(default_factory=list)  # 4-5 opciones
    correct_answer: str = ""
    explanation: str = ""
    prerequisites: List[str] = field(default_factory=list)
    distractors_analysis: Dict = field(default_factory=dict)
    strategies: List[str] = field(default_factory=list)
    verified: bool = False
    bank_type: BankType = BankType.TRAINING
    created_at: float = field(default_factory=time.time)
    exposure_count: int = 0
    last_exposed: float = 0
    metadata: Dict = field(default_factory=dict)

    def expose(self):
        """Marca pregunta como expuesta."""
        self.exposure_count += 1
        self.last_exposed = time.time()

    def is_exposed(self) -> bool:
        return self.exposure_count > 0

    def to_dict(self) -> Dict:
        return {
            "question_id": self.question_id,
            "test_type": self.test_type,
            "axis": self.axis,
            "subtopic": self.subtopic,
            "skill": self.skill,
            "difficulty": self.difficulty.value,
            "difficulty_estimate": self.difficulty_estimate,
            "source_tier": self.source_tier,
            "source_ref": self.source_ref,
            "question_text": self.question_text,
            "options": self.options,
            "correct_answer": self.correct_answer,
            "explanation": self.explanation,
            "prerequisites": self.prerequisites,
            "distractors_analysis": self.distractors_analysis,
            "strategies": self.strategies,
            "verified": self.verified,
            "bank_type": self.bank_type.value,
        }


class PAESQuestionBank:
    """
    Bancos separados: entrenamiento, validación genética, examinación reservada.
    Prevención de filtración mediante permisos, etiquetado, control de exposición.
    """

    def __init__(self):
        self.questions: Dict[str, Question] = {}
        self.by_bank: Dict[BankType, Set[str]] = {bt: set() for bt in BankType}
        self.by_test: Dict[str, Set[str]] = {}
        self.by_topic: Dict[str, Set[str]] = {}
        self.by_skill: Dict[str, Set[str]] = {}

    def add_question(self, question: Question) -> str:
        if question.question_id in self.questions:
            raise ValueError(f"Pregunta {question.question_id} ya existe")

        self.questions[question.question_id] = question
        self.by_bank[question.bank_type].add(question.question_id)
        self.by_test.setdefault(question.test_type, set()).add(question.question_id)
        self.by_topic.setdefault(question.subtopic, set()).add(question.question_id)
        self.by_skill.setdefault(question.skill, set()).add(question.question_id)
        return question.question_id

    def get_question(self, question_id: str) -> Optional[Question]:
        return self.questions.get(question_id)

    def get_questions(self, bank_type: BankType, test_type: str = None,
                      topic: str = None, skill: str = None,
                      source_tier: str = None,
                      limit: int = 100, exclude_exposed: bool = False) -> List[Question]:
        candidates = self.by_bank[bank_type].copy()

        if test_type:
            candidates &= self.by_test.get(test_type, set())
        if topic:
            candidates &= self.by_topic.get(topic, set())
        if skill:
            candidates &= self.by_skill.get(skill, set())

        questions = [self.questions[qid] for qid in candidates if qid in self.questions]

        if exclude_exposed:
            questions = [q for q in questions if not q.is_exposed()]
        
        if source_tier:
            questions = [q for q in questions if q.source_tier == source_tier]

        # Ordenar por dificultad, luego por menos expuestas
        questions.sort(key=lambda q: (q.difficulty_estimate, q.exposure_count))

        return questions[:limit]

    def move_to_bank(self, question_id: str, new_bank: BankType) -> bool:
        """Mueve pregunta entre bancos (ej. vistas → entrenamiento)."""
        if question_id not in self.questions:
            return False

        q = self.questions[question_id]
        old_bank = q.bank_type
        if old_bank == new_bank:
            return True

        self.by_bank[old_bank].discard(question_id)
        self.by_bank[new_bank].add(question_id)
        q.bank_type = new_bank
        return True

    def mark_exposed(self, question_ids: List[str]):
        """Marca preguntas como expuestas (ej. tras ensayo)."""
        for qid in question_ids:
            if qid in self.questions:
                self.questions[qid].expose()

    def detect_duplicates(self, threshold: float = 0.9) -> List[List[str]]:
        """Detecta duplicados/variantes cercanas (simplificado)."""
        # En implementación real: similitud semántica, embeddings
        duplicates = []
        seen = set()
        for qid, q in self.questions.items():
            if qid in seen:
                continue
            similar = [qid]
            for qid2, q2 in self.questions.items():
                if qid2 != qid and qid2 not in seen:
                    if self._similar(q, q2) >= threshold:
                        similar.append(qid2)
                        seen.add(qid2)
            if len(similar) > 1:
                duplicates.append(similar)
            seen.add(qid)
        return duplicates

    def _similar(self, q1: Question, q2: Question) -> float:
        # Similitud simple por texto
        if q1.question_text == q2.question_text:
            return 1.0
        if q1.correct_answer == q2.correct_answer and q1.options == q2.options:
            return 0.95
        return 0.0

    def stats(self) -> Dict:
        return {
            "total": len(self.questions),
            "by_bank": {bt.value: len(ids) for bt, ids in self.by_bank.items()},
            "by_test": {k: len(v) for k, v in self.by_test.items()},
            "exposed": len([q for q in self.questions.values() if q.is_exposed()]),
            "verified": len([q for q in self.questions.values() if q.verified]),
        }