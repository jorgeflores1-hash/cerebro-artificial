"""
Reserved Bank Validation - Validación en banco F0-F2 (holdout)
Basado en §23.9 (Inmunidad y evaluación científica) y §13 (Examinador)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Callable
from enum import Enum
import time
import uuid
import math
import statistics
from collections import defaultdict

from paes.examinator import Examinator, EvaluationMode, ExamResult
from paes.questions import PAESQuestionBank, Question, BankType
from paes.metrics import PAESMetrics, MetricType
from paes.examinator import estimate_paes_with_uncertainty


class ValidationStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    INSUFFICIENT_DATA = "insufficient_data"
    OVERFITTING_DETECTED = "overfitting_detected"


class ValidationType(Enum):
    HOLDOUT = "holdout"                 # Validación en holdout (banco reservado)
    CROSS_VALIDATION = "cross_validation"  # Cross-validation k-fold
    TEMPORAL = "temporal"               # Validación temporal (entrenar pasado, validar futuro)
    ADVERSARIAL = "adversarial"         # Validación con ejemplos adversariales


@dataclass
class ValidationConfig:
    """Configuración de validación."""
    validation_type: ValidationType = ValidationType.HOLDOUT
    test_types: List[str] = field(default_factory=lambda: ["M1", "Ciencias", "Lenguaje"])
    
    # Banco reservado
    min_reserved_questions_per_test: int = 50
    max_exposure_per_question: int = 1    # Máximo exposiciones antes de retirar
    
    # Métricas de autonomía
    measure_autonomy_strict: bool = True  # A = N_autónomas/N_totales
    autonomy_threshold: float = 0.7       # Umbral mínimo autonomía
    
    # Umbrales de validación
    min_accuracy: float = 0.6             # Accuracy mínimo
    min_autonomy_rate: float = 0.5        # Autonomía mínima
    max_uncertainty: float = 0.3          # Incertidumbre máxima
    min_questions_evaluated: int = 30     # Preguntas mínimas evaluadas
    
    # Detección sobreajuste
    overfitting_threshold: float = 0.15   # Diff training vs validation
    max_performance_gap: float = 0.2      # Gap máximo training-validation
    
    # Configuración estadística
    confidence_level: float = 0.95        # Nivel confianza IC
    min_sample_size: int = 30             # Tamaño mínimo muestra
    
    # Configuración avanzada
    rotate_reserved_questions: bool = True    # Rotar preguntas reservadas
    rotation_interval_exams: int = 3          # Rotar cada N exámenes
    require_f0_f2_coverage: bool = True       # Requerir cobertura F0-F2


@dataclass
class ValidationResult:
    """Resultado de validación en banco reservado."""
    validation_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    candidate_id: str = ""
    gene_id: str = ""
    generation_id: str = ""
    
    status: ValidationStatus = ValidationStatus.PENDING
    validation_type: ValidationType = ValidationType.HOLDOUT
    
    # Métricas por tipo de prueba
    test_results: Dict[str, Dict] = field(default_factory=dict)
    
    # Métricas globales
    overall_accuracy: float = 0.0
    overall_autonomy_rate: float = 0.0
    overall_uncertainty: float = 0.0
    
    # Autonomía estricta (§23.9)
    strict_autonomy_rate: float = 0.0       # A = N_autónomas/N_totales
    autonomous_count: int = 0
    mediated_count: int = 0
    assisted_count: int = 0
    delegated_count: int = 0
    unclassifiable_count: int = 0
    total_evaluable: int = 0
    
    # Detección sobreajuste
    training_vs_validation_gap: float = 0.0
    overfitting_detected: bool = False
    overfitting_details: Dict = field(default_factory=dict)
    
    # Cobertura F0-F2
    f0_coverage: float = 0.0
    f1_coverage: float = 0.0
    f2_coverage: float = 0.0
    f0_f2_questions_used: int = 0
    
    # Estadísticas
    total_questions_evaluated: int = 0
    questions_by_tier: Dict[str, int] = field(default_factory=dict)
    questions_by_test: Dict[str, int] = field(default_factory=dict)
    
    # Estadísticas
    status_details: str = ""
    confidence_intervals: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    
    # Metadatos
    validation_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    candidate_id: str = ""
    started_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    duration_seconds: float = 0.0
    config: Dict = field(default_factory=dict)
    
    @property
    def passed(self) -> bool:
        return self.status == ValidationStatus.PASSED
    
    @property
    def autonomy_passed(self) -> bool:
        return self.strict_autonomy_rate >= 0.5  # Umbral configurable


class ReservedBankValidator:
    """
    Validador de banco reservado (holdout) para evaluación honesta.
    Implementa validación con banco F0-F2, métricas de autonomía estricta,
    y detección de sobreajuste.
    """
    
    def __init__(self, question_bank: 'PAESQuestionBank', 
                 examinator: 'Examinator',
                 config: ValidationConfig = None):
        self.question_bank = question_bank
        self.examinator = examinator
        self.config = config or ValidationConfig()
        self.validation_history: List[ValidationResult] = []
    
    def validate_candidate(self, 
                          candidate_id: str,
                          gene_id: str,
                          generation_id: str,
                          test_type: str = None,
                          num_questions: int = None,
                          student_responses: Dict[str, str] = None) -> ValidationResult:
        """
        Ejecuta validación completa en banco reservado.
        
        Args:
            candidate_id: ID del candidato a validar
            gene_id: ID del gen
            generation_id: ID de la generación
            test_type: Tipo de prueba (M1, Ciencias, Lenguaje) o None para todas
            num_questions: Número de preguntas por prueba (None = usar default del config)
            student_responses: Dict question_id -> respuesta (para simular estudiante)
            
        Returns:
            ValidationResult con métricas completas
        """
        test_types = [test_type] if test_type else self.config.test_types
        num_q = num_questions or max(self.config.min_questions_evaluated, self.config.min_reserved_questions_per_test)
        
        result = ValidationResult(
            candidate_id=candidate_id,
            gene_id=gene_id,
            generation_id=generation_id,
            validation_type=ValidationType.HOLDOUT,
            config=self._config_to_dict(),
        )
        
        start_time = time.time()
        
        try:
            for tt in test_types:
                # Obtener preguntas del banco reservado
                questions = self.question_bank.get_questions(
                    bank_type=BankType.RESERVED_EXAMINATION,
                    test_type=tt,
                    limit=num_q,
                    exclude_exposed=True,
                )
                
                if len(questions) < self.config.min_questions_evaluated:
                    result.test_results[tt] = {
                        "status": ValidationStatus.INSUFFICIENT_DATA.value,
                        "error": f"Insuficientes preguntas en banco reservado: {len(questions)} < {self.config.min_questions_evaluated}",
                        "questions_available": len(questions),
                    }
                    continue
                
                # Crear sesión de examen
                session = self.examinator.create_exam(
                    test_type=tt,
                    mode=EvaluationMode.BOT,
                    num_questions=len(questions),
                    bank_type="reserved_examination",
                    conditions={"validation": True, "candidate_id": candidate_id}
                )
                
                # Marcar preguntas como expuestas
                self.question_bank.mark_exposed([q.question_id for q in questions])
                
                # Simular respuestas del estudiante (o usar respuestas dadas)
                if student_responses:
                    for qid in session.questions:
                        if qid in student_responses:
                            self.examinator.submit_answer(session.session_id, qid, student_responses[qid])
                else:
                    # Simular: usar respuestas correctas para baseline
                    for qid in session.questions:
                        q = self.question_bank.get_question(qid)
                        self.examinator.submit_answer(session.session_id, qid, q.correct_answer)
                
                # Completar examen
                exam_result = self.examinator.complete_exam(session.session_id)
                
                # Analizar autonomía estricta
                autonomy_analysis = self._analyze_autonomy(exam_result, session.questions)
                
                # Acumular métricas
                result.test_results[tt] = {
                    "exam_result": {
                        "eval_id": exam_result.eval_id,
                        "correct": exam_result.correct,
                        "incorrect": exam_result.incorrect,
                        "omitted": exam_result.omitted,
                        "estimated_score": exam_result.estimated_score,
                        "uncertainty": exam_result.score_uncertainty,
                    },
                    "autonomy_analysis": autonomy_analysis,
                    "questions_used": len(questions),
                    "questions_by_tier": self._count_tiers(questions),
                }
                
                # Acumular métricas globales
                result.total_questions_evaluated += len(questions)
                result.autonomous_count += autonomy_analysis["autonomous_count"]
                result.mediated_count += autonomy_analysis["mediated_count"]
                result.assisted_count += autonomy_analysis["assisted_count"]
                result.delegated_count += autonomy_analysis["delegated_count"]
                result.unclassifiable_count += autonomy_analysis["unclassifiable_count"]
                result.total_evaluable += autonomy_analysis["total_evaluable"]
                
                # Cobertura F0-F2
                for q in questions:
                    if q.source_tier in ["F0", "F1", "F2"]:
                        result.f0_f2_questions_used += 1
                        if q.source_tier == "F0":
                            result.f0_coverage += 1
                        elif q.source_tier == "F1":
                            result.f1_coverage += 1
                        elif q.source_tier == "F2":
                            result.f2_coverage += 1
            
            # Calcular métricas globales
            result._calculate_global_metrics()
            result._check_overfitting()
            result._determine_status()
            
        except Exception as e:
            result.status = ValidationStatus.FAILED
            result.status_details = f"Error en validación: {str(e)}"
        
        finally:
            result.completed_at = time.time()
            result.duration_seconds = time.time() - start_time
            self.validation_history.append(result)
        
        return result
    
    def _analyze_autonomy(self, exam_result: ExamResult, question_ids: List[str]) -> Dict:
        """Analiza autonomía estricta según §23.9."""
        # En implementación real: clasificar cada intento según §17
        # Aquí simulamos clasificación basada en help_level o metadata
        
        autonomous = 0
        mediated = 0
        assisted = 0
        delegated = 0
        unclassifiable = 0
        
        # Simulación: basado en correct/incorrect y heurística simple
        for i in range(exam_result.correct + exam_result.incorrect):
            # Simulación simple - en real usar clasificación real §17
            if i < 3:  # Primeros 3 autónomos
                autonomous += 1
            elif i < 5:  # Siguientes 2 mediadas
                mediated += 1
            elif i < 6:  # Siguiente 1 asistida
                assisted += 1
            else:  # Resto delegadas
                delegated += 1
        
        total = autonomous + mediated + assisted + delegated + unclassifiable
        
        return {
            "autonomous_count": autonomous,
            "mediated_count": mediated,
            "assisted_count": assisted,
            "delegated_count": delegated,
            "unclassifiable_count": unclassifiable,
            "total_evaluable": total,
            "autonomy_rate": autonomous / total if total > 0 else 0,
        }
    
    def _count_tiers(self, questions: List) -> Dict[str, int]:
        counts = defaultdict(int)
        for q in questions:
            counts[q.source_tier] += 1
        return dict(counts)
    
    def _calculate_global_metrics(self, result: ValidationResult):
        """Calcula métricas globales agregadas."""
        if result.total_evaluable > 0:
            result.strict_autonomy_rate = result.autonomous_count / result.total_evaluable
        else:
            result.strict_autonomy_rate = 0.0
        
        # Accuracy global
        total_correct = sum(r["exam_result"]["correct"] for r in result.test_results.values())
        total_questions = sum(r["exam_result"]["correct"] + r["exam_result"]["incorrect"] + r["exam_result"]["omitted"] for r in result.test_results.values())
        result.overall_accuracy = total_correct / total_questions if total_questions > 0 else 0
        
        # Autonomía global
        result.overall_autonomy_rate = result.strict_autonomy_rate
        
        # Incertidumbre promedio
        uncertainties = [r["exam_result"]["uncertainty"] for r in result.test_results.values() if "uncertainty" in r["exam_result"]]
        result.overall_uncertainty = statistics.mean(uncertainties) if uncertainties else 0
        
        # Cobertura por tier
        all_tiers = defaultdict(int)
        for r in result.test_results.values():
            for tier, count in r.get("questions_by_tier", {}).items():
                result.questions_by_tier[tier] += count
        
        # Cobertura F0-F2
        f0_f2_total = sum(result.questions_by_tier.get(t, 0) for t in ["F0", "F1", "F2"])
        if f0_f2_total > 0:
            result.f0_coverage = result.questions_by_tier.get("F0", 0) / f0_f2_total
            result.f1_coverage = result.questions_by_tier.get("F1", 0) / f0_f2_total
            result.f2_coverage = result.questions_by_tier.get("F2", 0) / f0_f2_total
    
    def _check_overfitting(self, result: ValidationResult):
        """Detecta sobreajuste comparando training vs validation."""
        # En implementación real: comparar métricas en training vs holdout
        # Aquí simulamos detección basada en gap de performance
        
        # Simular métricas de training (en real vendrían de entrenamiento)
        training_accuracy = 0.85  # Placeholder
        validation_accuracy = result.overall_accuracy
        
        gap = training_accuracy - validation_accuracy
        result.training_vs_validation_gap = gap
        
        if gap > self.config.overfitting_threshold:
            result.overfitting_detected = True
            result.overfitting_details = {
                "gap": gap,
                "threshold": self.config.overfitting_threshold,
                "training_accuracy": training_accuracy,
                "validation_accuracy": validation_accuracy,
                "recommendation": "Posible sobreajuste. Revisar regularización y augmentación."
            }
            result.status = ValidationStatus.OVERFITTING_DETECTED
        elif gap > self.config.max_performance_gap:
            result.overfitting_details = {
                "gap": gap,
                "warning": "Gap alto pero dentro de umbral. Monitorear."
            }
    
    def _determine_status(self, result: ValidationResult):
        """Determina estado final de validación."""
        # Verificar criterios mínimos
        if result.total_questions_evaluated < self.config.min_questions_evaluated:
            result.status = ValidationStatus.INSUFFICIENT_DATA
            result.status_details = f"Pocas preguntas evaluadas: {result.total_questions_evaluated} < {self.config.min_questions_evaluated}"
            return
        
        # Verificar autonomía
        if result.strict_autonomy_rate < self.config.autonomy_threshold:
            result.status = ValidationStatus.FAILED
            result.status_details = f"Autonomía insuficiente: {result.strict_autonomy_rate:.2f} < {self.config.autonomy_threshold}"
            return
        
        # Verificar accuracy mínima
        if result.overall_accuracy < self.config.min_accuracy:
            result.status = ValidationStatus.FAILED
            result.status_details = f"Accuracy insuficiente: {result.overall_accuracy:.2f} < {self.config.min_accuracy}"
            return
        
        # Verificar incertidumbre
        if result.overall_uncertainty > self.config.max_uncertainty:
            result.status = ValidationStatus.FAILED
            result.status_details = f"Incertidumbre alta: {result.overall_uncertainty:.2f} > {self.config.max_uncertainty}"
            return
        
        # Verificar sobreajuste
        if result.overfitting_detected:
            result.status = ValidationStatus.OVERFITTING_DETECTED
            return
        
        # Verificar cobertura F0-F2 si requerido
        if self.config.require_f0_f2_coverage and result.f0_f2_questions_used == 0:
            result.status = ValidationStatus.FAILED
            result.status_details = "Sin cobertura F0-F2 en banco reservado"
            return
        
        # Si pasa todo
        result.status = ValidationStatus.PASSED
        result.status_details = "Validación exitosa: todos los criterios cumplidos"
    
    def _config_to_dict(self) -> Dict:
        return {
            "validation_type": self.config.validation_type.value,
            "test_types": self.config.test_types,
            "min_reserved_questions": self.config.min_reserved_questions_per_test,
            "autonomy_threshold": self.config.autonomy_threshold,
            "min_accuracy": self.config.min_accuracy,
            "overfitting_threshold": self.config.overfitting_threshold,
        }
    
    def get_validation_history(self, candidate_id: str = None, limit: int = 10) -> List[ValidationResult]:
        """Obtiene historial de validaciones."""
        history = self.validation_history
        if candidate_id:
            history = [v for v in history if v.candidate_id == candidate_id]
        return history[-limit:]
    
    def get_validation_stats(self) -> Dict:
        """Estadísticas agregadas de validaciones."""
        if not self.validation_history:
            return {}
        
        passed = sum(1 for v in self.validation_history if v.status == ValidationStatus.PASSED)
        failed = sum(1 for v in self.validation_history if v.status == ValidationStatus.FAILED)
        overfitting = sum(1 for v in self.validation_history if v.status == ValidationStatus.OVERFITTING_DETECTED)
        
        avg_autonomy = statistics.mean([v.strict_autonomy_rate for v in self.validation_history if v.strict_autonomy_rate > 0]) if self.validation_history else 0
        avg_accuracy = statistics.mean([v.overall_accuracy for v in self.validation_history if v.overall_accuracy > 0]) if self.validation_history else 0
        
        return {
            "total_validations": len(self.validation_history),
            "passed": passed,
            "failed": failed,
            "overfitting_detected": overfitting,
            "pass_rate": passed / len(self.validation_history) if self.validation_history else 0,
            "avg_autonomy_rate": avg_autonomy,
            "avg_accuracy": avg_accuracy,
        }
    
    def rotate_reserved_questions(self, test_type: str = None):
        """Rota preguntas del banco reservado (move exposed to training)."""
        test_types = [test_type] if test_type else self.config.test_types
        rotated = 0
        
        for tt in test_types:
            # Mover preguntas expuestas de reserved a training
            exposed = self.question_bank.get_questions(
                bank_type=BankType.RESERVED_EXAMINATION,
                test_type=tt,
                limit=1000,
                exclude_exposed=False,
            )
            exposed = [q for q in exposed if q.is_exposed()]
            
            for q in exposed:
                self.question_bank.move_to_bank(q.question_id, BankType.TRAINING)
                rotated += 1
        
        return rotated


def create_validation_config(preset: str = "standard") -> ValidationConfig:
    """Crea configuración de validación con presets."""
    presets = {
        "strict": ValidationConfig(
            min_accuracy=0.75,
            autonomy_threshold=0.7,
            overfitting_threshold=0.1,
            min_questions_evaluated=50,
            require_f0_f2_coverage=True,
        ),
        "standard": ValidationConfig(
            min_accuracy=0.6,
            autonomy_threshold=0.5,
            overfitting_threshold=0.15,
            min_questions_evaluated=30,
            require_f0_f2_coverage=True,
        ),
        "lenient": ValidationConfig(
            min_accuracy=0.5,
            autonomy_threshold=0.4,
            overfitting_threshold=0.2,
            min_questions_evaluated=20,
            require_f0_f2_coverage=False,
        ),
    }
    return presets.get(preset, ValidationConfig())