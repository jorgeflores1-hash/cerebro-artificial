"""
Diagnóstico inicial y adaptativo (§13).
Evaluación representativa, diagnóstico adaptativo de debilidades,
prerrequisitos y causas de errores, línea base multidimensional con incertidumbre.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple
from enum import Enum
import time
import uuid
import math
from collections import defaultdict

from .questions import PAESQuestionBank, Question, BankType, DifficultyLevel
from .examinator import Examinator, EvaluationMode, ExamSession, ExamResult


class ErrorType(Enum):
    CONCEPTUAL = "conceptual"
    PROCEDURAL = "procedural"
    INTERPRETATION = "interpretation"
    TIME_PRESSURE = "time_pressure"
    HELP_DEPENDENCY = "help_dependency"
    EVIDENCE_GAP = "evidence_gap"
    CARELESS = "careless"


class QuestionSourceTier(Enum):
    F0_OFFICIAL = "F0"       # Pruebas oficiales liberadas
    F1_SYLLABUS = "F1"       # Temarios oficiales
    F2_KEYS = "F2"           # Clavijeros y resoluciones oficiales
    F3_VERIFIED = "F3"       # Material educativo verificado
    F4_EXTERNAL = "F4"       # Ensayos externos verificados
    F5_GENERATED = "F5"      # Preguntas generadas y verificadas
    F6_HYPOTHETICAL = "F6"   # Hipótesis experimentales


@dataclass
class SkillAssessment:
    """Evaluación de una habilidad específica."""
    skill: str
    test_type: str
    correct: int = 0
    total: int = 0
    mastery: float = 0.0  # 0-1
    uncertainty: float = 1.0
    error_breakdown: Dict[ErrorType, int] = field(default_factory=lambda: defaultdict(int))
    evidence_questions: List[str] = field(default_factory=list)  # question_ids
    time_avg_ms: float = 0.0
    help_level_avg: float = 0.0  # 0=autónomo, 1=pista, 2=asistido, 3=delegado

    def update(self, correct: bool, error_type: ErrorType = None, time_ms: int = 0, help_level: int = 0):
        self.total += 1
        if correct:
            self.correct += 1
        if error_type:
            self.error_breakdown[error_type] += 1
        self.time_avg_ms = (self.time_avg_ms * (self.total - 1) + time_ms) / self.total
        self.help_level_avg = (self.help_level_avg * (self.total - 1) + help_level) / self.total
        self._recalculate()

    def _recalculate(self):
        if self.total > 0:
            self.mastery = self.correct / self.total
            # Incertidumbre: Wilson score interval approximation
            n = self.total
            p = self.mastery
            z = 1.96  # 95% CI
            denominator = 1 + z**2 / n
            centre = (p + z**2 / (2 * n)) / denominator
            half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denominator
            self.uncertainty = 2 * half  # CI width


@dataclass
class DiagnosticResult:
    """Resultado de diagnóstico completo."""
    diagnostic_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    test_type: str = ""
    student_profile: Dict = field(default_factory=dict)
    baseline: Dict[str, float] = field(default_factory=dict)  # skill -> mastery 0-1
    skill_assessments: Dict[str, SkillAssessment] = field(default_factory=dict)
    weaknesses: List[Dict] = field(default_factory=list)  # {skill, error_type, severity, evidence}
    cross_subject_links: List[Dict] = field(default_factory=list)  # Prerrequisitos entre materias
    uncertainty: Dict[str, float] = field(default_factory=dict)  # skill -> uncertainty
    recommendations: List[str] = field(default_factory=list)
    diagnostic_confidence: float = 0.0  # 0-1 confidence en el diagnóstico global
    created_at: float = field(default_factory=time.time)
    questions_used: int = 0
    source_tier_distribution: Dict[str, int] = field(default_factory=dict)


# Mapeo de prerrequisitos cruzados entre materias
CROSS_SUBJECT_PREREQS = {
    # M1 -> Ciencias
    "proporcionalidad_directa": ["estequiometria", "leyes_gases", "soluciones"],
    "proporcionalidad_inversa": ["ley_boyle", "velocidad_reaccion"],
    "ecuaciones_lineales": ["balanceo_ecuaciones", "calculos_estequiometricos", "ph_calculos"],
    "ecuaciones_cuadraticas": ["equilibrio_quimico", "cinetica_quimica"],
    "funciones": ["graficas_velocidad", "leyes_graficas", "modelos_matematicos"],
    "logaritmos": ["ph_poh", "cinetica_orden_primero", "equilibrio_ionico"],
    "potencias_raices": ["energia_activacion", "constantes_equilibrio", "diluciones"],
    "probabilidad": ["genetica_mendeliana", "mecanica_estadistica", "radioactividad"],
    "estadistica_descriptiva": ["analisis_datos_experimentales", "incertidumbre_mediciones"],
    "trigonometria": ["movimiento_parabolico", "fuerzas_vectoriales", "optica_geometrica"],
    "geometria_analitica": ["campo_electrico", "movimiento_circular", "orbitales"],
    "sucesiones": ["crecimiento_poblacional", "desintegracion_radioactiva", "reacciones_encadenadas"],
    
    # Ciencias -> M1 (menos común pero posible)
    "conservacion_energia": ["ecuaciones_cuadraticas", "sistemas_ecuaciones"],
    "leyes_newton": ["sistemas_ecuaciones", "vectores"],
    
    # Lenguaje -> Otras (habilidades transversales)
    "interpretar_texto": ["comprension_enunciados_cientificos", "analisis_argumentos_matematicos"],
    "evaluar_argumentos": ["demostracion_matematica", "razonamiento_cientifico"],
    "integrar_informacion": ["sintesis_conocimientos", "resolucion_problemas_complejos"],
}

# Mapeo de skills a tipos de error típicos
SKILL_ERROR_PATTERNS = {
    "proporcionalidad_directa": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL],
    "proporcionalidad_inversa": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL],
    "ecuaciones_lineales": [ErrorType.PROCEDURAL, ErrorType.CARELESS],
    "ecuaciones_cuadraticas": [ErrorType.PROCEDURAL, ErrorType.CONCEPTUAL],
    "funciones": [ErrorType.CONCEPTUAL, ErrorType.INTERPRETATION],
    "logaritmos": [ErrorType.PROCEDURAL, ErrorType.CONCEPTUAL],
    "trigonometria": [ErrorType.CONCEPTUAL, ErrorType.INTERPRETATION],
    "probabilidad": [ErrorType.CONCEPTUAL, ErrorType.INTERPRETATION],
    "estadistica_descriptiva": [ErrorType.PROCEDURAL, ErrorType.INTERPRETATION],
    "trigonometria": [ErrorType.CONCEPTUAL, ErrorType.INTERPRETATION],
    "geometria_analitica": [ErrorType.PROCEDURAL, ErrorType.CONCEPTUAL],
    "proporcionalidad_m1": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL],
    
    # Ciencias
    "estequiometria": [ErrorType.PROCEDURAL, ErrorType.CONCEPTUAL, ErrorType.CARELESS],
    "equilibrio_quimico": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL, ErrorType.INTERPRETATION],
    "cinetica_quimica": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL],
    "electroquimica": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL],
    "ph_poh": [ErrorType.PROCEDURAL, ErrorType.CONCEPTUAL],
    "leyes_gases": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL],
    "termoquimica": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL],
    "equilibrio_ionico": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL],
    "electroquimica_basica": [ErrorType.PROCEDURAL, ErrorType.CONCEPTUAL],
    "quimica_organica": [ErrorType.CONCEPTUAL, ErrorType.INTERPRETATION],
    "termocromica": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL],
    "cineetica": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL],
    "nucleos": [ErrorType.CONCEPTUAL, ErrorType.INTERPRETATION],
    "celular": [ErrorType.CONCEPTUAL, ErrorType.INTERPRETATION],
    "genetica": [ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL, ErrorType.INTERPRETATION],
    "evolucion": [ErrorType.CONCEPTUAL, ErrorType.INTERPRETATION],
    "ecologia": [ErrorType.CONCEPTUAL, ErrorType.INTERPRETATION],
    
    # Lenguaje
    "localizar_informacion": [ErrorType.INTERPRETATION, ErrorType.CARELESS],
    "integrar_informacion": [ErrorType.INTERPRETATION, ErrorType.CONCEPTUAL],
    "interpretar_sentido": [ErrorType.INTERPRETATION, ErrorType.CONCEPTUAL],
    "evaluar_argumentos": [ErrorType.CONCEPTUAL, ErrorType.INTERPRETATION],
    "reflexionar_forma_contenido": [ErrorType.INTERPRETATION, ErrorType.CONCEPTUAL],
}


class DiagnosticsEngine:
    """
    Motor de diagnóstico completo:
    - Evaluación representativa con preguntas F0-F2 no vistas
    - Diagnóstico adaptativo de debilidades por habilidad
    - Detección de prerrequisitos entre materias
    - Línea base multidimensional con incertidumbre
    - Clasificación de errores por tipo
    """

    def __init__(self, question_bank: PAESQuestionBank, examinator: Examinator):
        self.question_bank = question_bank
        self.examinator = examinator
        self.prereq_map = CROSS_SUBJECT_PREREQS
        self.skill_error_patterns = SKILL_ERROR_PATTERNS

    def run_initial_diagnostic(self, test_type: str, num_questions: int = 30,
                               student_id: str = None) -> Tuple[DiagnosticResult, ExamSession]:
        """
        Ejecuta diagnóstico inicial representativo antes de fijar plan definitivo.
        Usa preguntas no vistas de F0-F2 preferentemente.
        Retorna (DiagnosticResult, ExamSession) para poder procesar respuestas.
        """
        diagnostic_id = str(uuid.uuid4())[:12]
        
        # 1. Seleccionar preguntas diagnósticas (F0-F2 prioritario, no expuestas)
        diagnostic_questions = self._select_diagnostic_questions(test_type, num_questions)
        
        if len(diagnostic_questions) < max(15, num_questions // 2):
            # Completar con validación genética si faltan
            more = self.question_bank.get_questions(
                bank_type=BankType.GENETIC_VALIDATION,
                test_type=test_type,
                limit=num_questions - len(diagnostic_questions),
                exclude_exposed=True,
            )
            diagnostic_questions.extend(more)
        
        if len(diagnostic_questions) < 10:
            raise ValueError(f"Insuficientes preguntas para diagnóstico {test_type}: {len(diagnostic_questions)}")

        # 2. Crear sesión diagnóstica
        session = self.examinator.create_exam(
            test_type=test_type,
            mode=EvaluationMode.BOT,
            num_questions=len(diagnostic_questions),
            bank_type="training",  # Usa preguntas del pool diagnóstico
            conditions={"diagnostic": True, "student_id": student_id},
        )
        
        # Reemplazar preguntas con las seleccionadas diagnósticamente
        session.questions = [q.question_id for q in diagnostic_questions]
        
        # 3. Marcar preguntas como expuestas (solo para tracking, no mover banco)
        for q in diagnostic_questions:
            q.expose()
        
        # 4. Retornar estructura para que la interfaz la use
        # En implementación real: la interfaz presenta preguntas y recoge respuestas
        result = DiagnosticResult(
            diagnostic_id=session.session_id,  # Usar session_id como diagnostic_id
            test_type=test_type,
            student_profile={"student_id": student_id} if student_id else {},
            baseline={},
            skill_assessments={},
            weaknesses=[],
            cross_subject_links=[],
            uncertainty={},
            recommendations=[
                "Completar evaluación representativa con preguntas oficiales no vistas (F0-F2)",
                "Identificar prerrequisitos faltantes entre materias",
                "Diferenciar tipo de error: conceptual, procedimental, interpretación, tiempo, descuido",
                "Establecer línea base por habilidad con intervalos de confianza",
            ],
            diagnostic_confidence=0.0,
            questions_used=len(diagnostic_questions),
            source_tier_distribution=self._count_source_tiers(diagnostic_questions),
        )
        
        return result, session

    def _select_diagnostic_questions(self, test_type: str, num_questions: int) -> List[Question]:
        """Selecciona preguntas para diagnóstico priorizando F0-F2 no expuestas."""
        questions = []
        
        # Prioridad 1: F0 (oficiales liberadas) + F1 (temarios) + F2 (clavijeros)
        for tier in ["F0", "F1", "F2"]:
            tier_questions = self.question_bank.get_questions(
                bank_type=BankType.TRAINING,
                test_type=test_type,
                limit=num_questions,
                exclude_exposed=True,
                source_tier=tier,
            )
            questions.extend(tier_questions)
            if len(questions) >= num_questions:
                break
        
        # Si aún faltan, usar validación genética
        if len(questions) < num_questions:
            more = self.question_bank.get_questions(
                bank_type=BankType.GENETIC_VALIDATION,
                test_type=test_type,
                limit=num_questions - len(questions),
                exclude_exposed=True,
            )
            questions.extend(more)
        
        return questions[:num_questions]

    def _count_source_tiers(self, questions: List[Question]) -> Dict[str, int]:
        counts = defaultdict(int)
        for q in questions:
            counts[q.source_tier] += 1
        return dict(counts)

    def process_diagnostic_answers(self, session: ExamSession, 
                                   student_answers: Dict[str, str],
                                   time_per_question: Dict[str, int] = None,
                                   help_levels: Dict[str, int] = None) -> DiagnosticResult:
        """
        Procesa respuestas del diagnóstico y genera resultado completo.
        """
        time_per_question = time_per_question or {}
        help_levels = help_levels or {}
        
        # Inicializar evaluaciones por skill
        skill_assessments: Dict[str, SkillAssessment] = {}
        
        # Procesar cada pregunta
        for qid in session.questions:
            question = self.question_bank.get_question(qid)
            if not question:
                continue
            
            skill = question.skill
            if skill not in skill_assessments:
                skill_assessments[skill] = SkillAssessment(
                    skill=skill,
                    test_type=session.test_type
                )
            
            assessment = skill_assessments[skill]
            student_answer = student_answers.get(qid)
            time_ms = time_per_question.get(qid, 0)
            help_level = help_levels.get(qid, 0)
            
            # Evaluar respuesta
            is_correct = False
            error_type = None
            
            if student_answer is None:
                error_type = ErrorType.EVIDENCE_GAP
            elif student_answer == question.correct_answer:
                is_correct = True
            else:
                # Clasificar tipo de error
                error_type = self._classify_error(question, student_answer, session.test_type)
            
            assessment.update(is_correct, error_type, time_ms, help_level)
            assessment.evidence_questions.append(qid)
        
        # Construir resultado
        result = DiagnosticResult(
            diagnostic_id=str(uuid.uuid4())[:12],
            test_type=session.test_type,
            student_profile={"student_id": session.conditions.get("student_id")},
            skill_assessments=skill_assessments,
            questions_used=len(session.questions),
            source_tier_distribution=self._count_source_tiers(
                [self.question_bank.get_question(qid) for qid in session.questions]
            ),
        )
        
        # Calcular baseline por skill
        result.baseline = {skill: assess.mastery for skill, assess in skill_assessments.items()}
        
        # Calcular uncertainty
        result.uncertainty = {skill: assess.uncertainty for skill, assess in skill_assessments.items()}
        
        # Identificar debilidades
        result.weaknesses = self._identify_weaknesses(skill_assessments)
        
        # Encontrar prerrequisitos cruzados
        weak_skills = [w["skill"] for w in result.weaknesses]
        result.cross_subject_links = self.find_cross_subject_prereqs(weak_skills)
        
        # Generar recomendaciones
        result.recommendations = self._generate_recommendations(result)
        
        # Calcular confianza diagnóstica global
        result.diagnostic_confidence = self._calculate_diagnostic_confidence(skill_assessments)
        
        return result

    def _classify_error(self, question: Question, student_answer: str, test_type: str) -> ErrorType:
        """Clasifica tipo de error basado en respuesta y patrón de la skill."""
        skill = question.skill
        patterns = self.skill_error_patterns.get(skill, [
            ErrorType.CONCEPTUAL, ErrorType.PROCEDURAL, ErrorType.INTERPRETATION
        ])
        
        # Heurísticas simples (en real: análisis más sofisticado)
        if not student_answer or student_answer.strip() == "":
            return ErrorType.EVIDENCE_GAP
        
        # Si la respuesta es muy corta y no es la correcta -> posible gap conceptual
        if len(student_answer.strip()) < 3:
            return ErrorType.CONCEPTUAL
        
        # Si la respuesta tiene números pero incorrecta -> posible error procedimental/descuidado
        if any(c.isdigit() for c in student_answer):
            if ErrorType.PROCEDURAL in patterns:
                return ErrorType.PROCEDURAL
            if ErrorType.CARELESS in patterns:
                return ErrorType.CARELESS
        
        # Default al primer patrón típico de la skill
        return patterns[0]

    def _identify_weaknesses(self, skill_assessments: Dict[str, SkillAssessment]) -> List[Dict]:
        """Identifica habilidades débiles con severidad y evidencia."""
        weaknesses = []
        
        for skill, assessment in skill_assessments.items():
            if assessment.total < 2:
                continue  # Evidencia insuficiente
            
            if assessment.mastery < 0.6:  # Umbral de debilidad
                # Determinar tipo de error predominante
                error_counts = assessment.error_breakdown
                primary_error = max(error_counts.items(), key=lambda x: x[1])[0] if error_counts else ErrorType.CONCEPTUAL
                
                severity = "high" if assessment.mastery < 0.3 else "medium" if assessment.mastery < 0.5 else "low"
                
                weaknesses.append({
                    "skill": skill,
                    "mastery": round(assessment.mastery, 3),
                    "error_type": primary_error.value,
                    "severity": severity,
                    "evidence_count": assessment.total,
                    "evidence_questions": assessment.evidence_questions,
                    "error_breakdown": {k.value: v for k, v in error_counts.items()},
                    "avg_time_ms": round(assessment.time_avg_ms, 1),
                    "help_dependency": round(assessment.help_level_avg, 2),
                })
        
        # Ordenar por severidad y mastery
        severity_order = {"high": 0, "medium": 1, "low": 2}
        weaknesses.sort(key=lambda w: (severity_order[w["severity"]], w["mastery"]))
        
        return weaknesses

    def find_cross_subject_prereqs(self, weak_skills: List[str]) -> List[Dict]:
        """Encuentra prerrequisitos entre materias para skills débiles."""
        links = []
        for skill in weak_skills:
            if skill in self.prereq_map:
                for prereq in self.prereq_map[skill]:
                    links.append({
                        "target_skill": skill,
                        "prerequisite": prereq,
                        "evidence": "cross_subject_analysis",
                        "priority": "high" if skill in ["proporcionalidad_directa", "ecuaciones_lineales", "logaritmos"] else "medium",
                    })
        return links

    def _generate_recommendations(self, result: DiagnosticResult) -> List[str]:
        """Genera recomendaciones basadas en diagnóstico."""
        recs = []
        
        if not result.weaknesses:
            recs.append("No se detectaron debilidades significativas en la muestra diagnóstica.")
            return recs
        
        # Agrupar por test_type
        high_severity = [w for w in result.weaknesses if w["severity"] == "high"]
        if high_severity:
            skills = ", ".join(w["skill"] for w in high_severity[:3])
            recs.append(f"PRIORIDAD ALTA: Reforzar {skills} (mastery < 30%)")
        
        medium_severity = [w for w in result.weaknesses if w["severity"] == "medium"]
        if medium_severity:
            skills = ", ".join(w["skill"] for w in medium_severity[:3])
            recs.append(f"Reforzar {skills} (mastery 30-50%)")
        
        # Recomendaciones por tipo de error
        error_types = defaultdict(list)
        for w in result.weaknesses:
            error_types[w["error_type"]].append(w["skill"])
        
        for error_type, skills in error_types.items():
            if len(skills) >= 2:
                recs.append(f"Patrón de error {error_type} en: {', '.join(skills[:3])} - trabajar estrategia específica")
        
        # Prerrequisitos cruzados
        if result.cross_subject_links:
            cross = defaultdict(list)
            for link in result.cross_subject_links:
                cross[link["target_skill"]].append(link["prerequisite"])
            for target, prereqs in cross.items():
                recs.append(f"Prerrequisito para {target}: reforzar {', '.join(prereqs[:2])}")
        
        # Incertidumbre alta
        high_uncertainty = [s for s, u in result.uncertainty.items() if u > 0.5]
        if high_uncertainty:
            recs.append(f"Incertidumbre alta en: {', '.join(high_uncertainty[:3])} - necesita más evidencia")
        
        recs.append("Programar re-evaluación en 2 semanas para medir progreso")
        return recs

    def _calculate_diagnostic_confidence(self, skill_assessments: Dict[str, SkillAssessment]) -> float:
        """Calcula confianza global del diagnóstico (0-1)."""
        if not skill_assessments:
            return 0.0
        
        # Factores: evidencia por skill, consistencia, cobertura
        total_evidence = sum(a.total for a in skill_assessments.values())
        avg_evidence = total_evidence / len(skill_assessments) if skill_assessments else 0
        
        # Evidencia suficiente si promedio >= 3 preguntas por skill
        evidence_score = min(1.0, avg_evidence / 3.0)
        
        # Consistencia: mastery correlaciona con evidencia
        consistency_scores = []
        for assess in skill_assessments.values():
            if assess.total >= 2:
                # Si mastery alta y evidencia alta, consistente
                consistency = 1.0 - assess.uncertainty
                consistency_scores.append(consistency)
        
        consistency_score = sum(consistency_scores) / len(consistency_scores) if consistency_scores else 0.5
        
        # Confianza global
        confidence = (evidence_score * 0.4 + consistency_score * 0.6)
        return round(confidence, 3)

    def estimate_uncertainty(self, skill: str, evidence_count: int, consistency: float) -> float:
        """Estima incertidumbre en diagnóstico de una habilidad."""
        base = 1.0 / (1.0 + evidence_count * 0.5)
        return min(1.0, base * (1.0 - consistency))


# Función de conveniencia para crear motor de diagnóstico
def create_diagnostics_engine(question_bank: PAESQuestionBank, examinator: Examinator) -> DiagnosticsEngine:
    return DiagnosticsEngine(question_bank, examinator)