"""Tests para el programador de ensayos quincenales."""

import pytest
import sys
import tempfile
import os
import time as time_module
from datetime import datetime, timedelta, time
sys.path.insert(0, "src")

from paes.scheduler import (
    BiweeklyExamScheduler, ExamFrequency, ExamStatus, NotificationType,
    StudentAvailability, ScheduledExam, ExamSeries, Notification,
    create_standard_availability, create_scheduler
)
from core.engine import CerebroArtificial, BrainConfig
from paes.examinator import EvaluationMode
from paes.questions import Question, BankType, DifficultyLevel


class TestBiweeklyExamScheduler:
    def test_scheduler_creation(self):
        """Test creación básica del scheduler."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="sched_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            assert scheduler is not None
            assert scheduler.brain == brain
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_create_exam_series(self):
        """Test creación de serie de exámenes."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="sched_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            start = datetime.now() + timedelta(days=7)
            series = scheduler.create_exam_series(
                test_type="M1",
                frequency=ExamFrequency.BIWEEKLY,
                start_date=start,
                preferred_time="09:00",
                duration_minutes=120
            )
            
            assert series.test_type == "M1"
            assert series.frequency == ExamFrequency.BIWEEKLY
            assert series.active == True
            assert series.exams_completed == 0
            
            # Verificar que se programó el primer examen
            assert series.next_exam_date is not None
            assert len(series.exams_scheduled) == 1
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_schedule_next_exam_biweekly(self):
        """Test programación de examen quincenal."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="sched_test2", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            start = datetime.now() + timedelta(days=7)
            series = scheduler.create_exam_series(
                test_type="M1",
                frequency=ExamFrequency.BIWEEKLY,
                start_date=start
            )
            
            # Verificar primer examen
            exam_id = series.exams_scheduled[0]
            exam = scheduler.scheduled_exams[exam_id]
            
            assert exam.test_type == "M1"
            assert exam.frequency == ExamFrequency.BIWEEKLY
            assert exam.status == ExamStatus.SCHEDULED
            
            # Verificar que el siguiente examen es 14 días después
            first_start = datetime.fromtimestamp(exam.scheduled_start)
            
            # Simular que el primer examen se completó
            series.last_exam_date = exam.scheduled_start
            
            next_exam = scheduler._schedule_next_exam(series)
            
            if next_exam:
                second_start = datetime.fromtimestamp(next_exam.scheduled_start)
                diff = (second_start - first_start).days
                assert diff == 14  # Quincenal
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_student_availability(self):
        """Test disponibilidad del estudiante."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="avail_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            # Crear disponibilidad: Lunes a Viernes 10:00-16:00
            availability = StudentAvailability(
                student_id="student_1",
                preferred_days=[0, 1, 2, 3, 4],  # Lun-Vie
                preferred_time_start="10:00",
                preferred_time_end="16:00",
                blocked_dates=["2025-01-01"],  # Año nuevo
                max_exams_per_week=2,
                preferred_gap_days=3
            )
            
            scheduler.set_student_availability(availability)
            assert scheduler.student_availability is not None
            assert scheduler.student_availability.student_id == "student_1"
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_availability_adjustment(self):
        """Test ajuste de fechas a disponibilidad."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="avail_test2", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            # Disponibilidad: solo Martes y Jueves
            availability = StudentAvailability(
                student_id="student_1",
                preferred_days=[1, 3],  # Martes, Jueves
                preferred_time_start="10:00",
                preferred_time_end="14:00"
            )
            scheduler.set_student_availability(availability)
            
            # Fecha inicial: Lunes
            monday = datetime(2025, 1, 6, 14, 30)  # Un lunes
            adjusted = scheduler._adjust_to_availability(monday)
            
            # Debe moverse al martes (día preferido siguiente) a las 10:00
            assert adjusted.weekday() == 1  # Martes
            assert adjusted.hour == 10
            assert adjusted.minute == 0
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_notification_generation(self):
        """Test generación de notificaciones."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="notif_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            # Crear examen dentro de 5 días
            exam = ScheduledExam(
                test_type="M1",
                scheduled_start=(time_module.time() + 5 * 24 * 3600),
                scheduled_end=(time_module.time() + 5 * 24 * 3600 + 2 * 3600),
            )
            
            notifications = scheduler._generate_notifications(exam)
            
            # Debe generar 4 notificaciones: 3 días, 1 día, 2 horas, inicio
            assert len(notifications) == 4
            
            types = [n.notification_type for n in notifications]
            assert NotificationType.REMINDER_3_DAYS in types
            assert NotificationType.REMINDER_1_DAY in types
            assert NotificationType.REMINDER_2_HOURS in types
            assert NotificationType.EXAM_STARTING in types
            
            # Verificar tiempos
            exam_start = notifications[0].exam_session_id  # exam_id
            assert exam_start == exam.exam_id
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_exam_lifecycle(self):
        """Test ciclo de vida completo de examen."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="lifecycle_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            # Poblar banco reservado
            from paes.questions import Question, BankType
            for i in range(60):
                q = Question(
                    test_type="M1", question_text=f"Lifecycle Q{i}",
                    options=["a", "b", "c", "d"], correct_answer="a",
                    bank_type=BankType.RESERVED_EXAMINATION,
                )
                brain.add_paes_question(q)
            
            scheduler = BiweeklyExamScheduler(brain)
            
            # Crear serie y programar examen inmediato
            series = scheduler.create_exam_series(
                test_type="M1",
                frequency=ExamFrequency.BIWEEKLY,
                start_date=datetime.now() + timedelta(seconds=5),  # En 5 segundos
            )
            
            exam_id = series.exams_scheduled[0]
            exam = scheduler.scheduled_exams[exam_id]
            
            # Esperar a que pase la hora programada
            import time
            time.sleep(6)
            
            # Ejecutar tick del scheduler
            results = scheduler.run_scheduler_tick()
            
            # Verificar que se inició
            assert results["exams_started"] == 1
            assert exam.status == "in_progress" or exam.status == ExamStatus.IN_PROGRESS
            
            # Completar examen
            if exam.session_id:
                result = scheduler.complete_exam(exam.exam_id, exam.session_id)
                assert result is not None
                assert exam.status == ExamStatus.COMPLETED
                assert exam.result_id is not None
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_reschedule_exam(self):
        """Test reagendar examen."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="resched_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            # Crear examen para mañana
            exam = ScheduledExam(
                test_type="M1",
                scheduled_start=time_module.time() + 24 * 3600,
                scheduled_end=time_module.time() + 26 * 3600,
            )
            scheduler.scheduled_exams[exam.exam_id] = exam
            
            # Reagendar para pasado mañana
            new_time = datetime.now() + timedelta(days=2)
            success = scheduler.reschedule_exam(exam.exam_id, new_time)
            
            assert success == True
            assert exam.status == "rescheduled" or exam.status == ExamStatus.RESCHEDULED
            assert abs(exam.scheduled_start - new_time.timestamp()) < 60
            assert exam.rescheduled_from == exam.exam_id
            
            # Verificar notificación de reagendamiento
            resched_notifs = [n for n in exam.notifications if n.notification_type == NotificationType.RESCHEDULED]
            assert len(resched_notifs) == 1
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_cancel_exam(self):
        """Test cancelar examen."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="cancel_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            exam = ScheduledExam(
                test_type="M1",
                scheduled_start=time_module.time() + 2 * 24 * 3600,
                scheduled_end=time_module.time() + 2 * 24 * 3600 + 2 * 3600,
            )
            scheduler.scheduled_exams[exam.exam_id] = exam
            
            success = scheduler.cancel_exam(exam.exam_id)
            
            assert success == True
            assert exam.status == ExamStatus.CANCELLED
            
            # Verificar notificación de cancelación
            cancel_notifs = [n for n in exam.notifications if n.notification_type == NotificationType.CANCELLED]
            assert len(cancel_notifs) == 1
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_get_upcoming_exams(self):
        """Test obtener exámenes próximos."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="upcoming_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            # Crear varios exámenes
            for days in [1, 3, 7, 14, 30, 60]:
                exam = ScheduledExam(
                    test_type="M1",
                    scheduled_start=time_module.time() + days * 24 * 3600,
                    scheduled_end=time_module.time() + days * 24 * 3600 + 2 * 3600,
                )
                scheduler.scheduled_exams[exam.exam_id] = exam
            
            # Exámenes en próximos 14 días (incluye día 14)
            upcoming = scheduler.get_upcoming_exams(14)
            assert len(upcoming) == 4  # 1, 3, 7, 14 días
            
            # Verificar orden cronológico
            for i in range(len(upcoming) - 1):
                assert upcoming[i].scheduled_start <= upcoming[i + 1].scheduled_start
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_exam_history(self):
        """Test historial de exámenes."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="history_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            # Crear exámenes pasados y futuros
            for days in [-30, -14, -7, 7, 14]:
                exam = ScheduledExam(
                    test_type="M1",
                    scheduled_start=time_module.time() + days * 24 * 3600,
                    scheduled_end=time_module.time() + days * 24 * 3600 + 2 * 3600,
                    status="completed" if days < 0 else "scheduled"
                )
                scheduler.scheduled_exams[exam.exam_id] = exam
            
            history = scheduler.get_exam_history("M1", limit=10)
            assert len(history) == 5
            
            # Verificar orden descendente (más reciente primero)
            for i in range(len(history) - 1):
                assert history[i].scheduled_start >= history[i + 1].scheduled_start
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_schedule_status(self):
        """Test estado del programador."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="status_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            # Crear serie
            series = scheduler.create_exam_series("M1", ExamFrequency.BIWEEKLY)
            
            # Agregar disponibilidad
            avail = create_standard_availability("student_1")
            scheduler.set_student_availability(avail)
            
            status = scheduler.get_schedule_status()
            
            assert "series" in status
            assert "M1" in status["series"]
            assert status["series"]["M1"]["active"] == True
            assert status["series"]["M1"]["exams_completed"] == 0
            assert "upcoming_exams" in status
            assert "student_availability" in status
            assert status["student_availability"]["student_id"] == "student_1"
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_scheduler_tick(self):
        """Test tick del programador."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="tick_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            # Crear examen que debe iniciar ahora
            exam = ScheduledExam(
                test_type="M1",
                scheduled_start=time_module.time() - 1,  # Hace 1 segundo
                scheduled_end=time_module.time() + 2 * 3600,
            )
            scheduler.scheduled_exams[exam.exam_id] = exam
            
            # Poblar banco reservado
            from paes.questions import Question, BankType
            for i in range(60):
                q = Question(
                    test_type="M1", question_text=f"Tick Q{i}",
                    options=["a", "b", "c", "d"], correct_answer="a",
                    bank_type=BankType.RESERVED_EXAMINATION,
                )
                brain.add_paes_question(q)
            
            # Ejecutar tick
            results = scheduler.run_scheduler_tick()
            
            assert results["exams_started"] == 1
            assert results["notifications_sent"] >= 0
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_create_standard_availability(self):
        """Test helper para crear disponibilidad estándar."""
        avail = create_standard_availability("student_1")
        
        assert avail.student_id == "student_1"
        assert avail.preferred_days == [0, 1, 2, 3, 4]  # Lun-Vie
        assert avail.preferred_time_start == "09:00"
        assert avail.preferred_time_end == "18:00"

    def test_scheduler_integration_with_brain(self):
        """Test integración completa con brain."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="integrated_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            # Poblar banco reservado M1
            from paes.questions import Question, BankType
            for i in range(60):
                q = Question(
                    test_type="M1", question_text=f"Int Q{i}",
                    options=["a", "b", "c", "d"], correct_answer="a",
                    bank_type=BankType.RESERVED_EXAMINATION,
                )
                brain.add_paes_question(q)
            
            # Crear scheduler via helper
            scheduler = create_scheduler(brain)
            
            # Crear serie M1
            series = scheduler.create_exam_series("M1", ExamFrequency.BIWEEKLY)
            
            # Verificar integración
            assert series.test_type == "M1"
            assert len(scheduler.scheduled_exams) == 1
            
            # Verificar examen programado
            exam_id = series.exams_scheduled[0]
            exam = scheduler.scheduled_exams[exam_id]
            assert exam.test_type == "M1"
            assert exam.frequency == ExamFrequency.BIWEEKLY
        finally:
            brain.sqlite.close()
            os.unlink(path)

    def test_notification_processing(self):
        """Test procesamiento de notificaciones."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="notif_proc_test", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            scheduler = BiweeklyExamScheduler(brain)
            
            # Crear examen con notificación ya vencida
            exam = ScheduledExam(
                test_type="M1",
                scheduled_start=time_module.time() - 3600,  # Hace 1 hora
                scheduled_end=time_module.time() + 3600,
            )
            exam.notifications = scheduler._generate_notifications(exam)
            scheduler.scheduled_exams[exam.exam_id] = exam
            
            # Procesar notificaciones
            sent = scheduler.process_notifications()
            
            # Debe haber enviado al menos las notificaciones vencidas
            assert len(sent) >= 2  # EXAM_STARTING y REMINDER_2_HOURS
            
            # Verificar que se marcaron como enviadas
            for notif in sent:
                assert notif.status == "sent"
                assert notif.sent_at is not None
        finally:
            brain.sqlite.close()
            os.unlink(path)


class TestSchedulerIntegration:
    """Tests de integración con el engine principal."""
    
    def test_scheduler_via_engine(self):
        """Test acceso a scheduler desde engine."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="engine_sched", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            # Poblar banco
            from paes.questions import Question, BankType
            for i in range(60):
                q = Question(
                    test_type="M1", question_text=f"Eng Q{i}",
                    options=["a", "b", "c", "d"], correct_answer="a",
                    bank_type=BankType.RESERVED_EXAMINATION,
                )
                brain.add_paes_question(q)
            
            # Verificar que se puede crear scheduler desde brain
            scheduler = create_scheduler(brain)
            assert scheduler is not None
            assert scheduler.brain == brain
        finally:
            brain.sqlite.close()
            os.unlink(path)


class TestSchedulerPersistence:
    """Tests para persistencia del scheduler."""

    def test_scheduler_save_load_state(self):
        """Test guardar y cargar estado del scheduler."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        try:
            config = BrainConfig(brain_id="sched_persist", db_path=path)
            brain = CerebroArtificial(config)
            brain.initialize()
            
            # Poblar banco
            from paes.questions import Question, BankType
            for i in range(60):
                q = Question(
                    test_type="M1", question_text=f"Persist Q{i}",
                    options=["a", "b", "c", "d"], correct_answer="a",
                    bank_type=BankType.RESERVED_EXAMINATION,
                )
                brain.add_paes_question(q)
            
            # Crear scheduler y configurar
            scheduler = BiweeklyExamScheduler(brain)
            scheduler.set_student_availability(StudentAvailability(
                student_id=brain.brain_id,
                preferred_days=[0, 1, 2, 3, 4],  # Lun-Vie
                preferred_time_start="09:00",
                preferred_time_end="18:00",
            ))
            
            # Crear serie
            series = scheduler.create_exam_series(
                test_type="M1",
                frequency=ExamFrequency.BIWEEKLY,
                start_date=datetime.now() + timedelta(days=7),
            )
            
            exam_id = series.exams_scheduled[0]
            
            # Guardar estado
            scheduler.save_state()
            
            # Crear nuevo brain y scheduler
            brain2 = CerebroArtificial(BrainConfig(brain_id="sched_persist", db_path=path))
            brain2.initialize()
            scheduler2 = BiweeklyExamScheduler(brain2)
            
            # Cargar estado
            scheduler2.load_state()
            
            # Verificar que se cargó correctamente
            assert "M1" in scheduler2.exam_series
            assert scheduler2.exam_series["M1"].active == True
            assert exam_id in scheduler2.scheduled_exams
            assert scheduler2.student_availability is not None
            assert scheduler2.student_availability.preferred_days == [0, 1, 2, 3, 4]
            
        finally:
            brain.sqlite.close()
            os.unlink(path)