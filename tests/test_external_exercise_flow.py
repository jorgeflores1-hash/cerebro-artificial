"""
Test end-to-end para flujo de ejercicios externos PAES.
Verifica: sesión → ejercicio → respuesta → evidencia guardada.
Incluye caso con clave externa errónea.
"""
import pytest
import asyncio
import tempfile
import os
import json
import sqlite3
from src.core.engine import CerebroArtificial, BrainConfig
from src.paes.examinator import Examinator, EvaluationMode
from src.infrastructure.adapters.external_exercise_provider import (
    MockExerciseProvider, ExerciseRequest, ExerciseResponse
)


@pytest.fixture
def temp_db():
    """Base de datos temporal para test."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    yield db_path
    os.unlink(db_path)


@pytest.fixture
def mock_provider():
    """Proveedor mock con ejercicios configurables."""
    return MockExerciseProvider(exercises={
        "ecuaciones_cuadraticas:medium": ExerciseResponse(
            exercise_id="eq_001",
            content="Resuelve: x² - 5x + 6 = 0",
            options=["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
            proposed_key="A",  # CLAVE CORRECTA - coincide con cerebro
            explanation="Factorización: (x-2)(x-3)=0 → x=2, x=3",
            metadata={},
            provider_type="mock",
            intervention_class="delegada"
        ),
        "ecuaciones_cuadraticas:hard": ExerciseResponse(
            exercise_id="eq_002",
            content="Resuelve: 2x² - 8x + 6 = 0",
            options=["A: x=1, x=3", "B: x=-1, x=-3", "C: x=2, x=2", "D: x=0, x=3"],
            proposed_key="B",  # CLAVE ERRÓNEA - cerebro calcula A
            explanation="Factorización incorrecta a propósito",
            metadata={},
            provider_type="mock",
            intervention_class="delegada"
        )
    })


@pytest.mark.asyncio
async def test_practice_m1_one_exercise_key_matches(mock_exercise_provider_with_cases):
    """Caso 1: Clave del proveedor coincide con cálculo del cerebro."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
        await cerebro.initialize(db_path)

        cerebro.paes_examinator.external_provider = mock_exercise_provider_with_cases

        # 1. Iniciar práctica M1 de UN ejercicio
        session_id = await cerebro.schedule_exam_external(
            "M1",
            num_questions=1,
            skill="ecuaciones_cuadraticas",
            difficulty="medium",
            objective="diagnostic"
        )

        # Obtener ejercicio de la sesión (ahora en _external_exercises)
        session = cerebro.paes_examinator.sessions[session_id]
        exercise_id = session.questions[0]
        exercise_data = cerebro.paes_examinator._external_exercises[exercise_id]

        # Verificar metadatos de procedencia
        origin = exercise_data["origin"]
        assert origin["provider"] == "mock"
        assert origin["intervention_class"] == "delegada"
        assert origin["external_key"] == "A"
        assert origin["brain_key"] == "A"

        # 2. Cerebro calcula su propia clave (factorización: x²-5x+6=0 → x=2,3 → A)
        brain_key = cerebro.paes_examinator._compute_brain_key(
            ExerciseRequest(skill="ecuaciones_cuadraticas", difficulty="medium", objective="diagnostic")
        )
        assert brain_key == "A"

        # 3. Estudiante responde con clave del proveedor (A = correcta)
        await cerebro.submit_exam_answer_external(session_id, exercise_id, "A")
        result = await cerebro.complete_exam_external(session_id)

        # Verificaciones
        assert result["correct"] == 1
        assert result["metadata"]["external_key_verified"] == True
        assert result["metadata"]["intervention_class"] == "delegada"
        assert result["metadata"]["brain_key"] == "A"
        assert result["metadata"]["external_key"] == "A"
        assert "discrepancy" not in result["metadata"] or result["metadata"].get("discrepancy") == False

        # Verificar evidencia en SQLite (reabrir BD)
        await _verify_evidence_in_sqlite(db_path, session_id, expected_verified=True)
    finally:
        os.unlink(db_path)


@pytest.mark.asyncio
async def test_practice_key_contradiction(mock_exercise_provider_with_cases):
    """Caso 2: Clave del proveedor CONTRADICE al cerebro."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
        await cerebro.initialize(db_path)
        cerebro.paes_examinator.external_provider = mock_exercise_provider_with_cases

        session_id = await cerebro.schedule_exam_external(
            "M1", num_questions=1,
            skill="ecuaciones_cuadraticas", difficulty="hard",
            objective="diagnostic"
        )

        session = cerebro.paes_examinator.sessions[session_id]
        exercise_id = session.questions[0]
        exercise_data = cerebro.paes_examinator._external_exercises[exercise_id]

        # Cerebro calcula: 2x²-8x+6=0 → x=1,3 → A
        brain_key = cerebro.paes_examinator._compute_brain_key(
            ExerciseRequest(skill="ecuaciones_cuadraticas", difficulty="hard", objective="diagnostic")
        )
        assert brain_key == "A"

        # Proveedor propone B (INCORRECTA)
        provider_key = "B"

        # Estudiante responde con la VERDAD (A)
        await cerebro.submit_exam_answer_external(session_id, exercise_id, "A")
        result = await cerebro.complete_exam_external(session_id)

        # Verificaciones de discrepancia
        assert result["metadata"]["external_key_verified"] == False
        assert result["metadata"]["brain_key"] == "A"
        assert result["metadata"]["external_key"] == "B"
        assert result["metadata"]["discrepancy"] == True
        assert result["metadata"]["intervention_class"] == "delegada"
        assert result["metadata"]["origin"] == "external_provider"
        assert result["correct"] == 1  # Estudiante tuvo razón

        # Verificar en SQLite que quedó registrada la discrepancia
        await _verify_discrepancy_in_sqlite(db_path, session_id)
    finally:
        os.unlink(db_path)


async def _verify_evidence_in_sqlite(db_path: str, session_id: str, expected_verified: bool = True):
    """Verifica evidencia guardada en SQLite reabriendo la BD."""
    import sqlite3
    conn = sqlite3.connect(db_path)
    # Forzar checkpoint para ver cambios en modo WAL
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    cursor = conn.cursor()
    cursor.execute("SELECT evidence FROM paes_sessions WHERE session_id = ?", (session_id,))
    row = cursor.fetchone()
    conn.close()

    assert row is not None
    evidence = json.loads(row[0])
    assert evidence["strategy_used"] is not None
    assert evidence["intervention_class"] == "delegada"
    assert evidence["external_key_verified"] == expected_verified
    assert "brain_key" in evidence
    assert "external_key" in evidence


async def _verify_discrepancy_in_sqlite(db_path: str, session_id: str):
    """Verifica que la discrepancia quedó registrada."""
    import sqlite3, json
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    cursor = conn.cursor()
    cursor.execute("SELECT evidence FROM paes_sessions WHERE session_id = ?", (session_id,))
    row = cursor.fetchone()
    conn.close()

    assert row is not None
    evidence = json.loads(row[0])
    assert evidence["external_key_verified"] == False
    assert evidence["discrepancy"] == True
    assert evidence["intervention_class"] == "delegada"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])