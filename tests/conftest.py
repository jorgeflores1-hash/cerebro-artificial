"""Configuración global de pytest para tests del Cerebro Artificial."""
import pytest
import tempfile
import os

from src.infrastructure.adapters.external_exercise_provider import (
    MockExerciseProvider, ExerciseResponse
)


@pytest.fixture
def mock_exercise_provider():
    """Proveedor mock de ejercicios para tests."""
    return MockExerciseProvider()


@pytest.fixture
def temp_db():
    """Base de datos temporal para tests."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    yield db_path
    os.unlink(db_path)


@pytest.fixture
def mock_exercise_provider_with_cases():
    """Proveedor mock con casos predefinidos para tests."""
    return MockExerciseProvider(exercises={
        "ecuaciones_cuadraticas:medium": ExerciseResponse(
            exercise_id="eq_001",
            content="Resuelve: x² - 5x + 6 = 0",
            options=["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
            proposed_key="A",
            explanation="Factorización: (x-2)(x-3)=0 → x=2, x=3",
            metadata={"skill": "ecuaciones_cuadraticas", "difficulty": "medium"},
            provider_type="mock",
            intervention_class="delegada"
        ),
        "ecuaciones_cuadraticas:hard": ExerciseResponse(
            exercise_id="eq_002",
            content="Resuelve: 2x² - 8x + 6 = 0",
            options=["A: x=1, x=3", "B: x=-1, x=-3", "C: x=2, x=2", "D: x=0, x=3"],
            proposed_key="B",  # CLAVE ERRÓNEA - cerebro calcula A
            explanation="Factorización incorrecta a propósito",
            metadata={"skill": "ecuaciones_cuadraticas", "difficulty": "hard"},
            provider_type="mock",
            intervention_class="delegada"
        )
    })