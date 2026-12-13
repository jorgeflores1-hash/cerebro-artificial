"""
Programador de ensayos quincenales automatizados (§14, §25).
Programa ensayos completos cada 14 días por prueba con condiciones oficiales.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Set
from enum import Enum
from datetime import datetime, timedelta
import time
import time as time_module
import uuid
import heapq
from collections import defaultdict

from .examinator import Examinator, EvaluationMode, ExamSession, ExamResult
from .questions import PAESQuestionBank, BankType
from core.engine import CerebroArtificial


class ExamFrequency(Enum):
    BIWEEKLY = "biweekly"      # Cada 14 días
    WEEKLY = "weekly"          # Cada 7 días
    MONTHLY = "monthly"        # Mensual
    CUSTOM = "custom"          # Intervalo personalizado


class ExamStatus(Enum):
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    MISSED = "missed"
    RESCHEDULED = "rescheduled"


class NotificationType(Enum):
    REMINDER_3_DAYS = "reminder_3_days"
    REMINDER_1_DAY = "reminder_1_day"
    REMINDER_2_HOURS = "reminder_2_hours"
    EXAM_STARTING = "exam_starting"
    EXAM_ENDED = "exam_ended"
    RESULTS_READY = "results_ready"
    RESCHEDULED = "rescheduled"
    CANCELLED = "cancelled"


@dataclass
class Notification:
    """Notificación para el estudiante."""
    notification_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    notification_type: NotificationType = NotificationType.REMINDER_1_DAY
    scheduled_for: float = 0.0  # timestamp
    sent_at: Optional[float] = None
    exam_session_id: str = ""
    message: str = ""
    channels: List[str] = field(default_factory=lambda: ["in_app"])  # in_app, email, push
    status: str = "pending"  # pending, sent, failed


@dataclass
class StudentAvailability:
    """Disponibilidad del estudiante para agendar exámenes."""
    student_id: str = ""
    preferred_days: List[int] = field(default_factory=list)  # 0=Lunes, 6=Domingo
    preferred_time_start: str = "09:00"  # HH:MM
    preferred_time_end: str = "18:00"    # HH:MM
    timezone: str = "America/Santiago"
    blocked_dates: List[str] = field(default_factory=list)  # YYYY-MM-DD
    max_exams_per_week: int = 2
    preferred_gap_days: int = 3  # Días mínimos entre exámenes


@dataclass
class ScheduledExam:
    """Examen programado en el calendario."""
    exam_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    test_type: str = ""  # M1, Ciencias, Lenguaje
    scheduled_start: float = 0.0  # timestamp
    scheduled_end: float = 0.0    # timestamp
    status: ExamStatus = ExamStatus.SCHEDULED
    frequency: ExamFrequency = ExamFrequency.BIWEEKLY
    session_id: Optional[str] = None  # ID de sesión cuando se inicia
    result_id: Optional[str] = None
    notifications: List[Notification] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    rescheduled_from: Optional[str] = None  # exam_id original si es reagendado
    priority: int = 0  # Para ordenar en cola


@dataclass
class ExamSeries:
    """Serie de exámenes recurrentes para un tipo de prueba."""
    test_type: str = ""
    frequency: ExamFrequency = ExamFrequency.BIWEEKLY
    start_date: float = 0.0  # timestamp
    end_date: Optional[float] = None
    preferred_time: str = "09:00"  # HH:MM
    duration_minutes: int = 120
    active: bool = True
    last_exam_date: Optional[float] = None
    next_exam_date: Optional[float] = None
    exams_completed: int = 0
    exams_scheduled: List[str] = field(default_factory=list)  # exam_ids


class BiweeklyExamScheduler:
    """
    Programador de ensayos quincenales automatizados.
    
    Características:
    - Programa exámenes cada 14 días por tipo de prueba
    - Respeta disponibilidad y preferencias del estudiante
    - Envía notificaciones automáticas (3 días, 1 día, 2 horas antes)
    - Maneja reagendamientos y cancelaciones
    - Integra con examinador y bancos de preguntas
    - Calibra planificación con disponibilidad real
    """

    def __init__(self, brain: CerebroArtificial):
        self.brain = brain
        self.examinator = brain.paes_examinator
        self.question_bank = brain.paes_questions
        
        # Estado del programador
        self.scheduled_exams: Dict[str, ScheduledExam] = {}  # exam_id -> ScheduledExam
        self.exam_series: Dict[str, ExamSeries] = {}  # test_type -> ExamSeries
        self.student_availability: Optional[StudentAvailability] = None
        self.notification_queue: List[Notification] = []  # Cola de notificaciones pendientes
        self.sent_notifications: Set[str] = set()  # notification_ids ya enviadas
        
        # Configuración por defecto
        self.default_duration = {
            "M1": 120,      # 2h 10min oficial ~ 130min, usamos 120
            "Ciencias": 120, # 2h 10min oficial ~ 130min
            "Lenguaje": 120, # 2h 10min oficial ~ 130min
        }
        self.default_start_time = "09:00"
        
        # Callbacks para notificaciones (implementar según interfaz)
        self.notification_callback: Optional[Callable[[Notification], None]] = None

    def set_student_availability(self, availability: StudentAvailability):
        """Establece disponibilidad del estudiante."""
        self.student_availability = availability
        self._recalculate_schedule()

    def set_notification_callback(self, callback: Callable[[Notification], None]):
        """Registra callback para envío de notificaciones."""
        self.notification_callback = callback

    def create_exam_series(self, test_type: str, frequency: ExamFrequency = ExamFrequency.BIWEEKLY,
                          start_date: datetime = None, end_date: datetime = None,
                          preferred_time: str = "09:00", duration_minutes: int = None) -> ExamSeries:
        """Crea una serie de exámenes recurrentes para un tipo de prueba."""
        if start_date is None:
            start_date = datetime.now() + timedelta(days=7)  # Primera semana
        
        series = ExamSeries(
            test_type=test_type,
            frequency=frequency,
            start_date=start_date.timestamp(),
            end_date=end_date.timestamp() if end_date else None,
            preferred_time=preferred_time,
            duration_minutes=duration_minutes or self.default_duration.get(test_type, 120),
        )
        
        self.exam_series[test_type] = series
        self._schedule_next_exam(series)
        return series

    def _schedule_next_exam(self, series: ExamSeries) -> Optional[ScheduledExam]:
        """Programa el próximo examen en una serie."""
        if not series.active:
            return None
        
        if series.end_date and time_module.time() > series.end_date:
            series.active = False
            return None
        
        # Calcular próxima fecha
        if series.last_exam_date is None:
            # Primer examen: usar start_date ajustado a día preferido
            next_date = self._find_next_preferred_date(
                datetime.fromtimestamp(series.start_date),
                series.frequency
            )
        else:
            # Examen siguiente: último + frecuencia
            last = datetime.fromtimestamp(series.last_exam_date)
            next_date = self._add_frequency(last, series.frequency)
        
        # Verificar que no pase end_date
        if series.end_date and next_date.timestamp() > series.end_date:
            series.active = False
            return None
        
        # Verificar disponibilidad del estudiante
        if self.student_availability:
            next_date = self._adjust_to_availability(next_date)
        
        # Crear examen programado
        exam = ScheduledExam(
            test_type=series.test_type,
            scheduled_start=next_date.timestamp(),
            scheduled_end=(next_date + timedelta(minutes=self.default_duration.get(series.test_type, 120))).timestamp(),
            frequency=series.frequency,
        )
        
        # Generar notificaciones
        exam.notifications = self._generate_notifications(exam)
        
        # Guardar
        self.scheduled_exams[exam.exam_id] = exam
        series.exams_scheduled.append(exam.exam_id)
        series.next_exam_date = exam.scheduled_start
        
        return exam

    def _find_next_preferred_date(self, start: datetime, frequency: ExamFrequency) -> datetime:
        """Encuentra la próxima fecha que coincide con días preferidos."""
        if not self.student_availability or not self.student_availability.preferred_days:
            return start
        
        current = start
        preferred = set(self.student_availability.preferred_days)
        
        # Buscar hasta 14 días adelante
        for i in range(14):
            if current.weekday() in preferred:
                return current
            current += timedelta(days=1)
        
        return start  # Fallback

    def _add_frequency(self, date: datetime, frequency: ExamFrequency) -> datetime:
        """Añade frecuencia a una fecha."""
        if frequency == ExamFrequency.BIWEEKLY:
            return date + timedelta(days=14)
        elif frequency == ExamFrequency.WEEKLY:
            return date + timedelta(days=7)
        elif frequency == ExamFrequency.MONTHLY:
            # Aproximado: siguiente mes mismo día
            month = date.month + 1
            year = date.year + (month // 13)
            month = ((month - 1) % 12) + 1
            day = min(date.day, [31, 29 if year % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
            return date.replace(year=year, month=month, day=day)
        else:
            return date + timedelta(days=14)

    def _adjust_to_availability(self, target: datetime) -> datetime:
        """Ajusta fecha/hora a disponibilidad del estudiante."""
        if not self.student_availability:
            return target
        
        avail = self.student_availability
        
        # Ajustar día si no es preferido
        if avail.preferred_days and target.weekday() not in avail.preferred_days:
            # Buscar próximo día preferido (máx 6 días)
            for i in range(1, 7):
                next_day = target + timedelta(days=i)
                if next_day.weekday() in avail.preferred_days:
                    target = next_day
                    break
        
        # Ajustar hora
        try:
            start_h, start_m = map(int, avail.preferred_time_start.split(":"))
            target = target.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
        except:
            pass
        
        # Verificar fechas bloqueadas
        target_str = target.strftime("%Y-%m-%d")
        if target_str in avail.blocked_dates:
            # Buscar siguiente día libre
            for i in range(1, 14):
                next_day = target + timedelta(days=i)
                if next_day.strftime("%Y-%m-%d") not in avail.blocked_dates:
                    if not avail.preferred_days or next_day.weekday() in avail.preferred_days:
                        target = next_day
                        break
        
        return target

    def _generate_notifications(self, exam: ScheduledExam) -> List[Notification]:
        """Genera notificaciones automáticas para un examen."""
        notifications = []
        start_time = exam.scheduled_start
        
        # 3 días antes
        notifications.append(Notification(
            notification_type=NotificationType.REMINDER_3_DAYS,
            scheduled_for=start_time - 3 * 24 * 3600,
            exam_session_id=exam.exam_id,
            message=f"Recordatorio: Examen {exam.test_type} en 3 días ({datetime.fromtimestamp(start_time).strftime('%d/%m/%Y %H:%M')})",
        ))
        
        # 1 día antes
        notifications.append(Notification(
            notification_type=NotificationType.REMINDER_1_DAY,
            scheduled_for=start_time - 24 * 3600,
            exam_session_id=exam.exam_id,
            message=f"Mañana tienes examen {exam.test_type} a las {datetime.fromtimestamp(start_time).strftime('%H:%M')}",
        ))
        
        # 2 horas antes
        notifications.append(Notification(
            notification_type=NotificationType.REMINDER_2_HOURS,
            scheduled_for=start_time - 2 * 3600,
            exam_session_id=exam.exam_id,
            message=f"Tu examen {exam.test_type} comienza en 2 horas. Prepara tu material.",
        ))
        
        # Inicio de examen
        notifications.append(Notification(
            notification_type=NotificationType.EXAM_STARTING,
            scheduled_for=start_time,
            exam_session_id=exam.exam_id,
            message=f"¡Examen {exam.test_type} comenzando ahora! Buena suerte.",
        ))
        
        return notifications

    def _recalculate_schedule(self):
        """Recalcula todo el calendario basado en disponibilidad actual."""
        # Cancelar exámenes futuros no iniciados
        for exam in list(self.scheduled_exams.values()):
            if exam.status == ExamStatus.SCHEDULED and exam.scheduled_start > time_module.time():
                exam.status = ExamStatus.CANCELLED
        
        # Recrear series activas
        for series in self.exam_series.values():
            if series.active:
                self._schedule_next_exam(series)

    def process_notifications(self) -> List[Notification]:
        """Procesa cola de notificaciones pendientes."""
        now = time_module.time()
        sent = []
        
        for exam in self.scheduled_exams.values():
            for notif in exam.notifications:
                if (notif.status == "pending" and 
                    notif.scheduled_for <= now and 
                    notif.notification_id not in self.sent_notifications):
                    
                    # Enviar notificación
                    if self.notification_callback:
                        try:
                            self.notification_callback(notif)
                            notif.status = "sent"
                            notif.sent_at = time_module.time()
                            sent.append(notif)
                            self.sent_notifications.add(notif.notification_id)
                        except Exception as e:
                            notif.status = "failed"
                            # Log error
                    else:
                        # Sin callback: marcar como enviada (simulado)
                        notif.status = "sent"
                        notif.sent_at = time.time()
                        sent.append(notif)
                        self.sent_notifications.add(notif.notification_id)
        
        return sent

    def start_exam(self, exam_id: str) -> Optional[ExamSession]:
        """Inicia un examen programado."""
        if exam_id not in self.scheduled_exams:
            return None
        
        exam = self.scheduled_exams[exam_id]
        if exam.status != ExamStatus.SCHEDULED:
            return None
        
        # Verificar que hay preguntas disponibles
        questions_available = len(self.question_bank.get_questions(
            BankType.RESERVED_EXAMINATION,
            test_type=exam.test_type,
            limit=1,
            exclude_exposed=True
        ))
        
        if questions_available == 0:
            exam.status = ExamStatus.CANCELLED
            return None
        
        # Crear sesión de examen
        duration = self.default_duration.get(exam.test_type, 120)
        session = self.examinator.create_exam(
            test_type=exam.test_type,
            mode=EvaluationMode.BOT,
            num_questions=55,  # Examen completo
            bank_type="reserved_examination",
            conditions={"scheduled_exam_id": exam.exam_id}
        )
        
        # Actualizar estado
        exam.status = ExamStatus.IN_PROGRESS
        exam.session_id = session.session_id
        
        # Actualizar serie
        series = self.exam_series.get(exam.test_type)
        if series:
            series.last_exam_date = exam.scheduled_start
            series.exams_completed += 1
            # Programar siguiente
            self._schedule_next_exam(series)
        
        return session

    def complete_exam(self, exam_id: str, session_id: str) -> Optional[ExamResult]:
        """Completa un examen y actualiza estado."""
        if exam_id not in self.scheduled_exams:
            return None
        
        exam = self.scheduled_exams[exam_id]
        result = self.examinator.complete_exam(session_id)
        
        exam.status = ExamStatus.COMPLETED
        exam.result_id = result.eval_id
        
        # Generar notificación de resultados
        notif = Notification(
            notification_type=NotificationType.RESULTS_READY,
            scheduled_for=time_module.time(),
            exam_session_id=exam.exam_id,
            message=f"Resultados de {exam.test_type}: {result.correct}/{len(result.answers)} correctas. Puntaje estimado: {result.estimated_score:.0f}",
        )
        exam.notifications.append(notif)
        
        return result

    def reschedule_exam(self, exam_id: str, new_start: datetime) -> bool:
        """Reagenda un examen."""
        if exam_id not in self.scheduled_exams:
            return False
        
        exam = self.scheduled_exams[exam_id]
        if exam.status not in [ExamStatus.SCHEDULED, ExamStatus.RESCHEDULED]:
            return False
        
        old_start = exam.scheduled_start
        exam.scheduled_start = new_start.timestamp()
        exam.scheduled_end = (new_start + timedelta(minutes=self.default_duration.get(exam.test_type, 120))).timestamp()
        exam.status = ExamStatus.RESCHEDULED
        exam.rescheduled_from = exam_id
        
        # Regenerar notificaciones
        exam.notifications = self._generate_notifications(exam)
        
        # Notificar cambio
        notif = Notification(
            notification_type=NotificationType.RESCHEDULED,
            scheduled_for=time_module.time(),
            exam_session_id=exam.exam_id,
            message=f"Examen {exam.test_type} reagendado: {datetime.fromtimestamp(old_start).strftime('%d/%m/%Y %H:%M')} → {new_start.strftime('%d/%m/%Y %H:%M')}",
        )
        exam.notifications.append(notif)
        
        return True

    def cancel_exam(self, exam_id: str) -> bool:
        """Cancela un examen programado."""
        if exam_id not in self.scheduled_exams:
            return False
        
        exam = self.scheduled_exams[exam_id]
        if exam.status not in [ExamStatus.SCHEDULED, ExamStatus.RESCHEDULED]:
            return False
        
        exam.status = ExamStatus.CANCELLED
        
        # Notificar cancelación
        notif = Notification(
            notification_type=NotificationType.CANCELLED,
            scheduled_for=time_module.time(),
            exam_session_id=exam.exam_id,
            message=f"Examen {exam.test_type} cancelado para el {datetime.fromtimestamp(exam.scheduled_start).strftime('%d/%m/%Y %H:%M')}",
        )
        exam.notifications.append(notif)
        
        # Programar siguiente en la serie
        series = self.exam_series.get(exam.test_type)
        if series:
            self._schedule_next_exam(series)
        
        return True

    def get_upcoming_exams(self, days: int = 30) -> List[ScheduledExam]:
        """Obtiene exámenes próximos en los próximos N días."""
        now = time_module.time()
        cutoff = now + days * 24 * 3600
        
        upcoming = [
            exam for exam in self.scheduled_exams.values()
            if exam.status in [ExamStatus.SCHEDULED, ExamStatus.RESCHEDULED]
            and exam.scheduled_start <= cutoff
        ]
        
        upcoming.sort(key=lambda e: e.scheduled_start)
        return upcoming

    def get_exam_history(self, test_type: str = None, limit: int = 50) -> List[ScheduledExam]:
        """Obtiene historial de exámenes."""
        exams = list(self.scheduled_exams.values())
        
        if test_type:
            exams = [e for e in exams if e.test_type == test_type]
        
        exams.sort(key=lambda e: e.scheduled_start, reverse=True)
        return exams[:limit]

    def get_next_exam(self, test_type: str) -> Optional[ScheduledExam]:
        """Obtiene el próximo examen programado para un tipo."""
        series = self.exam_series.get(test_type)
        if not series or not series.next_exam_date:
            return None
        
        for exam_id in series.exams_scheduled:
            exam = self.scheduled_exams.get(exam_id)
            if exam and exam.scheduled_start == series.next_exam_date:
                return exam
        return None

    def get_schedule_status(self) -> Dict:
        """Estado general del programador."""
        now = time_module.time()
        upcoming = self.get_upcoming_exams(30)
        
        return {
            "series": {
                test_type: {
                    "active": series.active,
                    "frequency": series.frequency.value,
                    "exams_completed": series.exams_completed,
                    "next_exam": datetime.fromtimestamp(series.next_exam_date).isoformat() if series.next_exam_date else None,
                    "start_date": datetime.fromtimestamp(series.start_date).isoformat(),
                }
                for test_type, series in self.exam_series.items()
            },
            "upcoming_exams": [
                {
                    "exam_id": exam.exam_id,
                    "test_type": exam.test_type,
                    "scheduled_start": datetime.fromtimestamp(exam.scheduled_start).isoformat(),
                    "scheduled_end": datetime.fromtimestamp(exam.scheduled_end).isoformat(),
                    "status": exam.status.value,
                }
                for exam in upcoming
            ],
            "pending_notifications": sum(
                1 for exam in self.scheduled_exams.values()
                for n in exam.notifications
                if n.status == "pending" and n.scheduled_for <= time_module.time()
            ),
            "student_availability": self.student_availability.__dict__ if self.student_availability else None,
        }

    def run_scheduler_tick(self) -> Dict:
        """Ejecuta un tick del programador (llamar periódicamente, ej. cada hora)."""
        results = {
            "notifications_sent": 0,
            "exams_started": 0,
            "exams_completed": 0,
            "exams_rescheduled": 0,
        }
        
        # Procesar notificaciones pendientes
        sent = self.process_notifications()
        results["notifications_sent"] = len(sent)
        
        # Iniciar exámenes que deben comenzar
        now = time_module.time()
        for exam in list(self.scheduled_exams.values()):
            if (exam.status == ExamStatus.SCHEDULED and 
                exam.scheduled_start <= now and
                exam.scheduled_start + 300 > now):  # Ventana de 5 min
                
                session = self.start_exam(exam.exam_id)
                if session:
                    results["exams_started"] += 1
        
        # Verificar exámenes que deberían haber terminado
        for exam in list(self.scheduled_exams.values()):
            if (exam.status == ExamStatus.IN_PROGRESS and 
                exam.scheduled_end <= now):
                # Examen pasado de tiempo - marcar completado si hay sesión
                if exam.session_id:
                    # En implementación real: verificar si sesión terminó
                    pass
        
        return results

    # ============================================================
    # PERSISTENCIA DEL SCHEDULER
    # ============================================================

    def save_state(self):
        """Guarda estado completo del scheduler en SQLite."""
        if not self.brain.sqlite:
            return

        # 1. Guardar series de exámenes
        for test_type, series in self.exam_series.items():
            self.brain.sqlite.save_exam_series(test_type, {
                "frequency": series.frequency.value,
                "start_date": series.start_date,
                "end_date": series.end_date,
                "preferred_time": series.preferred_time,
                "duration_minutes": series.duration_minutes,
                "active": series.active,
                "last_exam_date": series.last_exam_date,
                "next_exam_date": series.next_exam_date,
                "exams_completed": series.exams_completed,
                "exams_scheduled": series.exams_scheduled,
            })

        # 2. Guardar exámenes programados
        for exam in self.scheduled_exams.values():
            self.brain.sqlite.save_scheduled_exam({
                "exam_id": exam.exam_id,
                "test_type": exam.test_type,
                "scheduled_start": exam.scheduled_start,
                "scheduled_end": exam.scheduled_end,
                "frequency": exam.frequency.value,
                "status": exam.status.value,
                "session_id": exam.session_id,
                "result_id": exam.result_id,
                "rescheduled_from": exam.rescheduled_from,
                "notifications": [
                    {
                        "notification_id": n.notification_id,
                        "notification_type": n.notification_type.value,
                        "scheduled_for": n.scheduled_for,
                        "exam_session_id": n.exam_session_id,
                        "message": n.message,
                        "status": n.status,
                        "sent_at": n.sent_at,
                    }
                    for n in exam.notifications
                ],
            })

        # 3. Guardar disponibilidad del estudiante
        if self.student_availability:
            self.brain.sqlite.save_student_availability(self.brain.brain_id, {
                "preferred_days": self.student_availability.preferred_days,
                "preferred_time_start": self.student_availability.preferred_time_start,
                "preferred_time_end": self.student_availability.preferred_time_end,
                "blocked_dates": self.student_availability.blocked_dates,
                "timezone": self.student_availability.timezone,
            })

        # 4. Guardar notificaciones pendientes/enviadas
        for exam in self.scheduled_exams.values():
            for notif in exam.notifications:
                self.brain.sqlite.save_scheduler_notification({
                    "notification_id": notif.notification_id,
                    "notification_type": notif.notification_type.value,
                    "scheduled_for": notif.scheduled_for,
                    "exam_session_id": notif.exam_session_id,
                    "message": notif.message,
                    "status": notif.status,
                    "sent_at": notif.sent_at,
                })

    def load_state(self):
        """Carga estado completo del scheduler desde SQLite."""
        if not self.brain.sqlite:
            return

        # 1. Cargar series de exámenes
        all_series = self.brain.sqlite.get_all_exam_series()
        for series_data in all_series:
            from paes.scheduler import ExamSeries, ExamFrequency
            series = ExamSeries(
                test_type=series_data["test_type"],
                frequency=ExamFrequency(series_data["frequency"]),
                start_date=series_data["start_date"],
                end_date=series_data["end_date"],
                preferred_time=series_data["preferred_time"],
                duration_minutes=series_data["duration_minutes"],
            )
            series.active = series_data["active"]
            series.last_exam_date = series_data["last_exam_date"]
            series.next_exam_date = series_data["next_exam_date"]
            series.exams_completed = series_data["exams_completed"]
            series.exams_scheduled = series_data["exams_scheduled"]
            self.exam_series[series.test_type] = series

        # 2. Cargar exámenes programados
        all_exams = self.brain.sqlite.get_scheduled_exams(limit=1000)
        from paes.scheduler import ScheduledExam, ExamStatus, ExamFrequency, Notification, NotificationType
        for exam_data in all_exams:
            exam = ScheduledExam(
                exam_id=exam_data["exam_id"],
                test_type=exam_data["test_type"],
                scheduled_start=exam_data["scheduled_start"],
                scheduled_end=exam_data["scheduled_end"],
                frequency=ExamFrequency(exam_data["frequency"]),
            )
            exam.status = ExamStatus(exam_data["status"])
            exam.session_id = exam_data["session_id"]
            exam.result_id = exam_data["result_id"]
            exam.rescheduled_from = exam_data["rescheduled_from"]
            
            # Cargar notificaciones
            notifications = []
            for n_data in exam_data["notifications"]:
                notif = Notification(
                    notification_id=n_data["notification_id"],
                    notification_type=NotificationType(n_data["notification_type"]),
                    scheduled_for=n_data["scheduled_for"],
                    exam_session_id=n_data.get("exam_session_id"),
                    message=n_data["message"],
                )
                notif.status = n_data.get("status", "pending")
                notif.sent_at = n_data.get("sent_at")
                notifications.append(notif)
            exam.notifications = notifications

            self.scheduled_exams[exam.exam_id] = exam

            # Actualizar serie
            series = self.exam_series.get(exam.test_type)
            if series and exam.exam_id not in series.exams_scheduled:
                series.exams_scheduled.append(exam.exam_id)

        # 3. Cargar disponibilidad del estudiante
        avail_data = self.brain.sqlite.get_student_availability(self.brain.brain_id)
        if avail_data:
            from paes.scheduler import StudentAvailability
            self.student_availability = StudentAvailability(
                student_id=avail_data.get("student_id", self.brain.brain_id),
                preferred_days=avail_data["preferred_days"],
                preferred_time_start=avail_data.get("preferred_time_start"),
                preferred_time_end=avail_data.get("preferred_time_end"),
                blocked_dates=avail_data["blocked_dates"],
                timezone=avail_data.get("timezone", "UTC"),
            )

        # 4. Cargar notificaciones (ya cargadas con exámenes)
        # Marcar notificaciones ya enviadas
        for exam in self.scheduled_exams.values():
            for notif in exam.notifications:
                if notif.status == "sent":
                    self.sent_notifications.add(notif.notification_id)


# Función de conveniencia para crear scheduler desde brain
def create_scheduler(brain: CerebroArtificial) -> BiweeklyExamScheduler:
    return BiweeklyExamScheduler(brain)


# Función para crear disponibilidad estándar
def create_standard_availability(student_id: str, 
                                 preferred_days: List[int] = None,
                                 start_time: str = "09:00",
                                 end_time: str = "18:00") -> StudentAvailability:
    """Crea disponibilidad estándar (lunes-viernes 9-18)."""
    return StudentAvailability(
        student_id=student_id,
        preferred_days=preferred_days or [0, 1, 2, 3, 4],  # Lun-Vie
        preferred_time_start=start_time,
        preferred_time_end=end_time,
    )