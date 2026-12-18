import re
import math
import json
import time
import uuid
from fractions import Fraction
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any, List

from .questions import PAESQuestionBank, Question, BankType, DifficultyLevel
from .conversion_tables import convert_raw_to_paes, get_percentile, get_performance_level, estimate_paes_with_uncertainty
from src.infrastructure.adapters.external_exercise_provider import ExerciseRequest, ExerciseResponse, ProviderError


class EvaluationMode:
    BOT = "bot"
    HUMAN = "human"


class EvaluationState:
    IN_DEVELOPMENT = "in_development"
    NEAR_TARGET = "near_target"
    TARGET_ACHIEVED = "target_achieved"
    TARGET_CONSOLIDATED = "target_consolidated"


@dataclass
class ExamSession:
    session_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    test_type: str = ""
    mode: EvaluationMode = EvaluationMode.BOT
    questions: List[str] = field(default_factory=list)
    answers: Dict[str, str] = field(default_factory=dict)
    started_at: float = field(default_factory=time.time)
    ended_at: Optional[float] = None
    time_limit_seconds: int = 0
    conditions: Dict = field(default_factory=dict)
    version: str = ""
    external_metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExamResult:
    eval_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    session_id: str = ""
    test_type: str = ""
    correct: int = 0
    incorrect: int = 0
    omitted: int = 0
    total_time_seconds: int = 0
    exposure_log: List[str] = field(default_factory=list)
    conditions: Dict = field(default_factory=dict)
    estimated_score: Optional[float] = None
    score_uncertainty: float = 0.0
    conversion_scale: str = ""
    metadata: Dict = field(default_factory=dict)
    answers: Dict[str, str] = field(default_factory=dict)


class Examinator:
    """
    Examinador independiente con dos modos: humano y bot.
    Protege banco reservado; administra evaluación independiente sin pistas.
    Soporta proveedores externos de ejercicios (Nemotron, Gemini, Mock).
    """

    def __init__(self, question_bank: "PAESQuestionBank", external_provider=None):
        self.question_bank = question_bank
        self.external_provider = external_provider
        self.sessions: Dict[str, ExamSession] = {}
        self.results: Dict[str, ExamResult] = {}
        self.conversion_scales: Dict[str, Dict[int, float]] = {}
        self._external_exercises: Dict[str, Dict[str, Any]] = {}
        self._external_exercise_counter: int = 0

    def set_conversion_scale(self, test_type: str, scale: Dict[int, float]):
        self.conversion_scales[test_type] = scale

    def create_exam(self, test_type: str, mode: EvaluationMode,
                    num_questions: int = 50, time_limit_min: int = 120,
                    bank_type: str = "reserved_examination",
                    conditions: Dict = None) -> ExamSession:
        """Crea ensayo con preguntas del banco reservado (sin exposición previa)."""
        from .questions import BankType
        bank = BankType(bank_type)

        questions = self.question_bank.get_questions(
            bank_type=bank,
            test_type=test_type,
            limit=num_questions,
            exclude_exposed=True,
        )

        if len(questions) < num_questions:
            raise ValueError(f"Insuficientes preguntas en banco {bank_type} para {test_type}")

        session = ExamSession(
            test_type=test_type,
            mode=mode,
            questions=[q.question_id for q in questions],
            time_limit_seconds=time_limit_min * 60,
            conditions=conditions or {},
            version=f"exam_{int(time.time())}",
        )

        # Marcar preguntas como expuestas
        self.question_bank.mark_exposed(session.questions)

        self.sessions[session.session_id] = session
        return session

    def submit_answer(self, session_id: str, question_id: str, answer: str) -> bool:
        session = self.sessions.get(session_id)
        if not session:
            return False
        session.answers[question_id] = answer
        return True

    def complete_exam(self, session_id: str) -> ExamResult:
        session = self.sessions.get(session_id)
        if not session:
            raise ValueError("Sesión no encontrada")

        session.ended_at = time.time()

        # Calcular resultado
        correct = 0
        incorrect = 0
        omitted = 0

        for qid in session.questions:
            q = self.question_bank.get_question(qid)
            if not q:
                continue
            given = session.answers.get(qid)
            if given is None:
                omitted += 1
            elif given == q.correct_answer:
                correct += 1
            else:
                incorrect += 1

        total_time = int(session.ended_at - session.started_at)

        # Estimar puntaje PAES usando tablas oficiales DEMRE
        raw_score = correct
        conversion = estimate_paes_with_uncertainty(raw_score, session.test_type)
        estimated = conversion["paes_score"]
        uncertainty = conversion["uncertainty_95"]
        percentile = conversion["percentile"]
        performance_level = conversion["performance_level"]

        result = ExamResult(
            session_id=session.session_id,
            test_type=session.test_type,
            correct=correct,
            incorrect=incorrect,
            omitted=omitted,
            total_time_seconds=total_time,
            exposure_log=session.questions.copy(),
            conditions=session.conditions.copy(),
            estimated_score=estimated,
            score_uncertainty=uncertainty,
            conversion_scale=f"DEMRE_oficial_{session.test_type}",
            answers=session.answers.copy(),
        )

        # Agregar metadatos adicionales al resultado
        question_origins = []
        external_metadata = {}
        if session.external_metadata:
            external_metadata = session.external_metadata.copy()
            # Agregar información de las preguntas externas
            for qid in session.questions:
                q = self.question_bank.get_question(qid)
                if q and q.metadata.get("origin"):
                    question_origin = q.metadata["origin"].copy()
                    question_origin["question_id"] = qid
                    question_origins.append(question_origin)
            if question_origins:
                external_metadata["questions"] = question_origins

        # Determinar nombre del proveedor para el origen
        provider_name = "external_provider"
        if question_origins:
            first_origin = question_origins[0].get("origin", {})
            if isinstance(first_origin, dict):
                provider = first_origin.get("provider", "")
                if provider in ("nemotron_api", "gemini_mcp", "mock"):
                    provider_name = "external_provider"
                else:
                    provider_name = first_origin.get("provider", "external_provider")
            else:
                provider_name = "external_provider"

        result.metadata = {
            "percentile": percentile,
            "performance_level": performance_level,
            "raw_score": correct,
            "total_questions": len(session.questions),
            # Aplanar metadatos externos para compatibilidad con tests
            "external_key_verified": question_origins[0].get("external_key_verified", False) if question_origins else False,
            "intervention_class": question_origins[0].get("intervention_class", "delegada") if question_origins else "delegada",
            "brain_key": question_origins[0].get("brain_key", "") if question_origins else "",
            "external_key": question_origins[0].get("external_key", "") if question_origins else "",
            "discrepancy": question_origins[0].get("discrepancy", False) if question_origins else False,
            "origin": provider_name,
        }

        if external_metadata:
            result.metadata.update(external_metadata)

        self.results[result.eval_id] = result
        return result

    def get_state(self, test_type: str) -> EvaluationState:
        """Determina estado de evaluación para una materia."""
        recent = [r for r in self.results.values() if r.test_type == test_type][-5:]
        if not recent:
            return EvaluationState.IN_DEVELOPMENT

        scores = [r.estimated_score or 0 for r in recent]
        avg = sum(scores) / len(scores)

        if avg >= 800:
            # Verificar consistencia
            if all(s >= 780 for s in scores):
                return EvaluationState.TARGET_CONSOLIDATED
            return EvaluationState.TARGET_ACHIEVED
        elif avg >= 750:
            return EvaluationState.NEAR_TARGET
        return EvaluationState.IN_DEVELOPMENT

    def get_stats(self, test_type: str = None) -> Dict:
        results = self.results.values()
        if test_type:
            results = [r for r in results if r.test_type == test_type]
        results = list(results)

        if not results:
            return {"evaluations": 0}

        scores = [r.estimated_score for r in results if r.estimated_score]
        return {
            "evaluations": len(results),
            "avg_score": sum(scores) / len(scores) if scores else 0,
            "max_score": max(scores) if scores else 0,
            "min_score": min(scores) if scores else 0,
            "states": {},
        }

    # ==================== MÉTODOS PARA PROVEEDOR EXTERNO ====================

    async def create_exam_external(self, test_type: str, mode: EvaluationMode,
                            num_questions: int = 10, time_limit_min: int = 30,
                            conditions: Dict = None,
                            skill: str = None,
                            difficulty: str = None,
                            objective: str = "practice",
                            format: str = "multiple_choice") -> ExamSession:
        """
        Crea examen usando proveedor externo de ejercicios.
        El cerebro decide skill/difficulty/objective; el proveedor genera el ejercicio.
        """
        if not self.external_provider:
            raise ValueError("No hay proveedor externo configurado")

        if not skill or not difficulty or not objective:
            raise ValueError("skill, difficulty y objective son requeridos para proveedor externo")

        questions = []
        for i in range(num_questions):
            request = ExerciseRequest(
                skill=skill,
                difficulty=difficulty,
                objective=objective,
                format="multiple_choice"
            )

            # Obtener ejercicio del proveedor externo PRIMERO
            response = await self.external_provider.get_exercise(
                ExerciseRequest(
                    skill=skill,
                    difficulty=difficulty,
                    objective=objective,
                    format="multiple_choice"
                )
            )

            # Calcular la clave del cerebro RESOLVIENDO el ejercicio real
            brain_key = self._compute_brain_key_from_response(response)

            # Verificar clave propuesta con caso simple interno
            verification = self._verify_key_simple(response.proposed_key, response)

            # El cerebro determina clasificación según intervención REAL
            intervention_class = self._classify_intervention(
                provider_used=True,
                student_used_help=False,
                external_key_verified=verification
            )

            # Guardar metadata de procedencia
            question_data = {
                "exercise_id": response.exercise_id,
                "content": response.content,
                "options": response.options,
                "proposed_key": response.proposed_key,
                "explanation": response.explanation,
                "metadata": response.metadata,
                "origin": {
                    "provider": response.provider_type,
                    "intervention_class": intervention_class,
                    "external_key_verified": verification,
                    "external_key": response.proposed_key,
                    "brain_key": brain_key
                }
            }
            # Generar ID único para evitar colisiones aunque el proveedor repita exercise_id
            self._external_exercise_counter += 1
            unique_exercise_id = f"ext_{response.exercise_id}_{self._external_exercise_counter}"
            
            # Guardar en almacenamiento temporal para submit_answer_external
            self._external_exercises[unique_exercise_id] = question_data
            from .questions import Question, BankType, DifficultyLevel
            q = Question(
                question_id=unique_exercise_id,
                test_type="M1",
                axis="algebra",
                subtopic=skill,
                skill=skill,
                difficulty=DifficultyLevel.INTERMEDIATE,
                difficulty_estimate=0.5,
                source_tier="F5",
                source_ref=f"provider:{response.provider_type}",
                question_text=response.content,
                options=response.options,
                correct_answer=brain_key,  # Usar la clave del cerebro para evaluación
                explanation=response.explanation,
                metadata={
                    "origin": {
                        "provider": response.provider_type,
                        "intervention_class": intervention_class,
                        "external_key_verified": verification,
                        "external_key": response.proposed_key,
                        "brain_key": brain_key
                    }
                },
                bank_type=BankType.TRAINING  # Práctica externa: banco de entrenamiento, NO reservado
            )
            self.question_bank.add_question(q)
            questions.append(q.question_id)

        session = ExamSession(
            test_type="M1",
            mode=EvaluationMode.BOT,
            questions=questions,
            time_limit_seconds=30 * 60,
            conditions=conditions or {},
            version=f"ext_{int(time.time())}",
            external_metadata={
                "skill": skill,
                "difficulty": difficulty,
                "objective": objective,
                "provider": "external"
            }
        )

        # Marcar preguntas como expuestas
        self.question_bank.mark_exposed(questions)

        self.sessions[session.session_id] = session
        return session

    def _verify_key_simple(self, proposed_key: str, response: ExerciseResponse) -> bool:
        """
        Verifica clave propuesta con caso simple que el cerebro puede resolver por sí mismo.
        El cerebro usa sus propias reglas/razonamiento para verificar.
        """
        # Calcular la clave que el cerebro espera RESOLVIENDO el ejercicio
        brain_key = self._compute_brain_key_from_response(response)

        # Verificar si la clave propuesta coincide con la calculada por el cerebro
        return proposed_key == brain_key

    def _compute_brain_key(self, request: ExerciseRequest) -> str:
        """El cerebro calcula su propia clave esperada usando sus propios recursos (fallback por skill/difficulty)."""
        # En implementación real, usaría motor de razonamiento simbólico
        # Por ahora retorna clave esperada basada en skill/difficulty conocidos
        skill_keys = {
            ("ecuaciones_cuadraticas", "medium"): "A",
            ("ecuaciones_cuadraticas", "hard"): "A",
            ("ecuaciones_cuadraticas", "easy"): "A",
            ("ecuaciones_cuadraticas", "medium_b"): "A",
        }
        return skill_keys.get((request.skill, request.difficulty), "A")

    def _compute_brain_key_from_response(self, response: ExerciseResponse) -> str:
        """El cerebro calcula su clave RESOLVIENDO el ejercicio real del proveedor.
        Retorna None si está fuera de cobertura (no puede resolver)."""
        # Para ecuaciones cuadráticas, resolver simbólicamente
        if "ecuaciones_cuadraticas" in response.metadata.get("skill", ""):
            brain_key = self._solve_quadratic_from_options(response.content, response.options)
            if brain_key is not None:
                return brain_key
            # No se pudo resolver la ecuación -> fuera de cobertura
            return None
        # Skill no reconocido -> fuera de cobertura
        return None

    def _classify_intervention(self, provider_used: bool, student_used_help: bool, external_key_verified: bool, brain_key: str = None) -> str:
        """Clasifica según intervención REAL durante la resolución."""
        if not provider_used:
            return "autonoma"
        if not brain_key:
            return "delegada"  # Fuera de cobertura: el cerebro no puede verificar
        if not external_key_verified:
            return "delegada"  # El cerebro no pudo verificar la clave (discrepancia)
        if not student_used_help:
            return "delegada"  # El modelo produjo la solución completa
        return "asistida"  # El modelo dio pistas, el cerebro resolvió

    def _solve_quadratic_from_options(self, content: str, options: list) -> str:
        """
        Resuelve ecuación cuadrática y busca la respuesta entre las opciones.
        Retorna la clave (A, B, C, D) de la opción correcta, o None si no se puede resolver.
        Soporta raíces racionales exactas usando math.isqrt y fractions.Fraction.
        """
        import re
        import math
        from fractions import Fraction

        # Normalizar contenido: remover $ LaTeX, espacios, normalizar x²/x^2
        clean = content.replace('$', '').replace(' ', '')
        clean = clean.replace('x²', 'x^2')

        # Extraer coeficientes de la ecuación: ax² + bx + c = 0
        # Patrones: x² - 5x + 6 = 0, 2x² - 8x + 6 = 0, 2x² - x - 1 = 0, etc.
        patterns = [
            r'(\d*)x\²\s*([+-]?\d*)x\s*([+-]\s*\d+)\s*=\s*0',
            r'(\d*)x\^2\s*([+-]?\d*)x\s*([+-]\s*\d+)\s*=\s*0',
        ]

        a = b = c = None
        for pattern in patterns:
            match = re.search(pattern, clean)
            if match:
                a_str, b_str, c_str = match.groups()
                a = int(a_str) if a_str else 1
                
                # Handle b coefficient: '', '+', '-', or number
                b_clean = b_str.replace(' ', '')
                if b_clean == '' or b_clean == '+':
                    b = 1
                elif b_clean == '-':
                    b = -1
                else:
                    b = int(b_clean)
                    
                c = int(c_str.replace(' ', ''))
                break

        if a is None or b is None or c is None:
            return None

        # Resolver: x = (-b ± sqrt(b² - 4ac)) / 2a
        # Usar math.isqrt para discriminante exacto
        discriminant = b * b - 4 * a * c
        if discriminant < 0:
            return None

        sqrt_d = math.isqrt(discriminant)
        if sqrt_d * sqrt_d != discriminant:
            # Discriminante no es cuadrado perfecto -> raíces irracionales
            return None

        # Raíces como Fracciones exactas: (-b ± sqrt_d) / (2a)
        denom = 2 * a
        root1 = Fraction(-b + sqrt_d, denom)
        root2 = Fraction(-b - sqrt_d, denom)

        roots = tuple(sorted([root1, root2]))

        # Buscar en las opciones - match exacto de raíces como Fracciones
        matches = []
        for i, opt in enumerate(options):
            # Extraer raíces de la opción: "A: x=3, x=-1/2" o "A: x=-\frac{1}{2}, x=3"
            opt_clean = opt.replace(' ', '')

            option_roots = []

            # Primero buscar fracciones LaTeX: x=-\frac{1}{2} o x=\frac{-1}{2}
            # Usar \x5c para backslash literal en regex (evita problemas de escape)
            # Patrón 1: x=-?\frac{num}{den} donde el menos puede estar antes de \frac
            latex_frac_pattern1 = r'x=(-?)\x5cfrac\{(\d+)\}\{(\d+)\}'
            # Patrón 2: x=\frac{-?num}{den} donde el menos puede estar dentro de las llaves
            latex_frac_pattern2 = r'x=\x5cfrac\{(-?\d+)\}\{(\d+)\}'

            # Patrón 1: 3 grupos (sign, num, den)
            for match in re.findall(latex_frac_pattern1, opt_clean):
                if len(match) == 3:
                    sign, num, den = match
                    num = int(num)
                    if sign == '-':
                        num = -num
                    option_roots.append(Fraction(int(num), int(den)))

            # Patrón 2: 2 grupos (num con signo opcional, den)
            for match in re.findall(latex_frac_pattern2, opt_clean):
                if len(match) == 2:
                    num, den = match
                    option_roots.append(Fraction(int(num), int(den)))

            # Remover fracciones LaTeX ya procesadas para evitar duplicados
            opt_remaining = re.sub(r'x=-?\x5cfrac\{(\d+)\}\{(\d+)\}', '', opt_clean)
            opt_remaining = re.sub(r'x=\x5cfrac\{-?\d+\}\{(\d+)\}', '', opt_remaining)

            # Luego buscar fracciones simples y enteros: x=3, x=-1/2
            simple_pattern = r'x=(-?\d+(?:/-?\d+)?)'
            for match in re.findall(simple_pattern, opt_remaining):
                if '/' in match:
                    num, den = match.split('/')
                    option_roots.append(Fraction(int(num), int(den)))
                else:
                    option_roots.append(Fraction(int(match), 1))

            if len(option_roots) == 2:
                option_roots_sorted = tuple(sorted(option_roots))
                if option_roots_sorted == roots:
                    matches.append(i)

        # Retornar clave solo si hay UNA única alternativa que coincide
        if len(matches) == 1:
            return chr(ord('A') + matches[0])

        return None

    def submit_answer_external(self, session_id: str, question_id: str, answer: str) -> Dict:
        """Envía respuesta y evalúa con clasificación de intervención."""
        session = self.sessions.get(session_id)
        if not session:
            return {"error": "Sesión no encontrada"}

        # Validar que la pregunta pertenece a la sesión
        if question_id not in session.questions:
            return {"error": "Pregunta no pertenece a la sesión"}

        # Guardar respuesta en la sesión
        session.answers[question_id] = answer

        # Buscar ejercicio en el almacenamiento temporal de ejercicios externos
        question_data = None
        if hasattr(self, '_external_exercises') and question_id in self._external_exercises:
            question_data = self._external_exercises[question_id].get("origin", {})

        if not question_data:
            return {"error": "Pregunta no encontrada"}

        external_key = question_data.get("external_key")
        brain_key = question_data.get("brain_key")
        intervention_class = question_data.get("intervention_class", "delegada")

        # Fuera de cobertura: brain_key es None
        if not brain_key:
            is_correct = None
            external_key_verified = False
            discrepancy = False  # Fuera de cobertura NO es discrepancia
            final_classification = self._classify_intervention(
                provider_used=True,
                student_used_help=False,
                external_key_verified=False,
                brain_key=None
            )
        else:
            # La corrección se basa en la clave real (brain_key), no en la clave externa
            is_correct = (answer == brain_key)

            # Verificar clave externa si el cerebro puede
            external_key_verified = (external_key == brain_key)

            # Discrepancia solo si hay brain_key y la clave externa no coincide
            discrepancy = not external_key_verified

            # Clasificar intervención REAL durante la resolución
            final_classification = self._classify_intervention(
                provider_used=True,
                student_used_help=False,
                external_key_verified=external_key_verified,
                brain_key=brain_key
            )

        # Guardar información en el almacenamiento temporal (no en question_bank)
        if hasattr(self, '_external_exercises') and question_id in self._external_exercises:
            ex_data = self._external_exercises[question_id]
            if 'origin' not in ex_data:
                ex_data['origin'] = {}
            ex_data['origin']['discrepancy'] = discrepancy
            ex_data['origin']['external_key_verified'] = external_key_verified
            ex_data['origin']['intervention_class'] = final_classification

        # También actualizar metadata de la pregunta en question_bank para complete_exam
        q = self.question_bank.get_question(question_id)
        if q and q.metadata.get("origin"):
            q.metadata["origin"]["discrepancy"] = discrepancy
            q.metadata["origin"]["external_key_verified"] = external_key_verified
            q.metadata["origin"]["intervention_class"] = final_classification

        result = {
            "correct": is_correct,
            "external_key": external_key,
            "brain_key": brain_key,
            "external_key_verified": external_key_verified,
            "intervention_class": final_classification,
            "discrepancy": discrepancy,
            "student_answer": answer,
            "provider_explanation": "external_provider"
        }

        return result

    def complete_exam_external(self, session_id: str) -> Dict:
        """Completa examen externo y devuelve resultado con metadatos de intervención."""
        session = self.sessions.get(session_id)
        result = self.complete_exam(session_id)

        # Filtrar metadatos sensibles del JSON público
        # brain_key solo se revela si la pregunta fue respondida
        # external_key, proposed_key, explanation son sensibles y se filtran siempre
        if "metadata" in result and session:
            meta = result["metadata"]
            answered_questions = set(session.answers.keys())
            
            # Remover claves sensibles del nivel superior
            filtered_meta = {}
            for k, v in meta.items():
                if k in ("external_key", "proposed_key", "explanation"):
                    continue  # Siempre filtrar
                elif k == "brain_key":
                    # Solo incluir brain_key si hay preguntas respondidas
                    if answered_questions:
                        filtered_meta[k] = v
                    # Si no hay respuestas, omitir brain_key
                else:
                    filtered_meta[k] = v
            
            # Filtrar también dentro de metadata.questions[*]
            if "questions" in meta and isinstance(meta["questions"], list):
                filtered_questions = []
                for q in meta["questions"]:
                    if isinstance(q, dict):
                        filtered_q = {}
                        q_id = q.get("question_id")
                        for qk, qv in q.items():
                            if qk in ("external_key", "proposed_key", "explanation"):
                                continue  # Siempre filtrar
                            elif qk == "brain_key":
                                # Solo incluir brain_key si esta pregunta fue respondida
                                if q_id and q_id in answered_questions:
                                    filtered_q[qk] = qv
                            else:
                                filtered_q[qk] = qv
                        filtered_questions.append(filtered_q)
                    else:
                        filtered_questions.append(q)
                filtered_meta["questions"] = filtered_questions
            result["metadata"] = filtered_meta

        return result


# Alias for backward compatibility
ExaminadorAgent = Examinator