"""
Test end-to-end HTTP para flujo de ejercicios externos PAES M1.
Usa FastAPI TestClient con Mock explícito y SQLite temporal.
Verifica: start → answer → complete por HTTP, evidencia en SQLite.
"""
import pytest
import asyncio
import tempfile
import os
import json
import sqlite3
from typing import Dict, Any
from fastapi.testclient import TestClient

from src.cerebro.server import create_app
from src.infrastructure.adapters.external_exercise_provider import (
    MockExerciseProvider, ExerciseResponse, set_test_mock_provider, get_test_mock_provider
)
from src.paes.questions import BankType


@pytest.fixture
def temp_db():
    """Base de datos temporal para test."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    yield db_path
    if os.path.exists(db_path):
        os.unlink(db_path)


@pytest.fixture
def mock_provider():
    """Proveedor mock con ejercicios M1 deterministas - cuadráticas verificables."""
    return MockExerciseProvider(exercises={
        # Ecuación: x² - 5x + 6 = 0 → raíces 2, 3 → opción A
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
        # MISMA ecuación pero respuesta correcta en B
        "ecuaciones_cuadraticas:medium_b": ExerciseResponse(
            exercise_id="eq_001b",
            content="Resuelve: x² - 5x + 6 = 0",
            options=["A: x=-2, x=-3", "B: x=2, x=3", "C: x=1, x=6", "D: x=-1, x=-6"],
            proposed_key="B",
            explanation="Factorización: (x-2)(x-3)=0 → x=2, x=3",
            metadata={"skill": "ecuaciones_cuadraticas", "difficulty": "medium"},
            provider_type="mock",
            intervention_class="delegada"
        ),
        # Ecuación: 2x² - 8x + 6 = 0 → x² - 4x + 3 = 0 → raíces 1, 3 → opción A
        "ecuaciones_cuadraticas:hard": ExerciseResponse(
            exercise_id="eq_002",
            content="Resuelve: 2x² - 8x + 6 = 0",
            options=["A: x=1, x=3", "B: x=-1, x=-3", "C: x=2, x=2", "D: x=0, x=3"],
            proposed_key="B",  # ERRÓNEA - cerebro calcula A
            explanation="Factorización incorrecta a propósito",
            metadata={"skill": "ecuaciones_cuadraticas", "difficulty": "hard"},
            provider_type="mock",
            intervention_class="delegada"
        ),
        # Ecuación: x² - 3x + 2 = 0 → raíces 1, 2 → opción A
        "ecuaciones_cuadraticas:easy": ExerciseResponse(
            exercise_id="eq_003",
            content="Resuelve: x² - 3x + 2 = 0",
            options=["A: x=1, x=2", "B: x=-1, x=-2", "C: x=3, x=1", "D: x=0, x=2"],
            proposed_key="A",
            explanation="Factorización: (x-1)(x-2)=0 → x=1, x=2",
            metadata={"skill": "ecuaciones_cuadraticas", "difficulty": "easy"},
            provider_type="mock",
            intervention_class="delegada"
        ),
        # Sin cobertura: tema desconocido
        "tema_desconocido:medium": ExerciseResponse(
            exercise_id="ext_001",
            content="Problema de tema no cubierto por el cerebro",
            options=["A", "B", "C", "D"],
            proposed_key="C",
            explanation="Explicación genérica",
            metadata={"skill": "tema_desconocido", "difficulty": "medium"},
            provider_type="mock",
            intervention_class="delegada"
        ),
        # REGRESIÓN: Cuadrática con raíces racionales distintas 2x² - 5x + 2 = 0
        # Raíces: 2, 1/2 → opción C: x=2, x=1/2
        "ecuaciones_cuadraticas:rational_roots": ExerciseResponse(
            exercise_id="rat_001",
            content="Resuelve la ecuación cuadrática: $2x^2 - 5x + 2 = 0$.",
            options=["A: x=2, x=1", "B: x=1, x=2", "C: x=2, x=1/2", "D: x=-2, x=-1"],
            proposed_key="C",
            explanation="Discriminante: 25 - 16 = 9. Raíces: (5 ± 3)/4 = 2, 1/2",
            metadata={"skill": "ecuaciones_cuadraticas", "difficulty": "medium"},
            provider_type="mock",
            intervention_class="delegada"
        ),
        # REGRESIÓN: Ecuación con parámetro k fuera de cobertura
        "ecuaciones_cuadraticas:parameter_k": ExerciseResponse(
            exercise_id="k_001",
            content="Sea la ecuación cuadrática: $2x^2 - 5x + k = 0$. Si sus raíces son reales e iguales, ¿cuál es el valor de $k$?",
            options=["A: 25/8", "B: 25/4", "C: 5/2", "D: 5/8"],
            proposed_key="A",
            explanation="Raíces iguales → Δ = 0 → 25 - 8k = 0 → k = 25/8",
            metadata={"skill": "ecuaciones_cuadraticas", "difficulty": "medium"},
            provider_type="mock",
            intervention_class="delegada"
        ),
    })


@pytest.fixture
def app(temp_db, mock_provider):
    """App FastAPI configurada con proveedor mock inyectado."""
    os.environ["CEREBRO_DB_PATH"] = temp_db
    os.environ["EXERCISE_PROVIDER_TYPE"] = "mock"

    set_test_mock_provider(mock_provider)

    app = create_app()
    yield app

    set_test_mock_provider(None)
    if "CEREBRO_DB_PATH" in os.environ:
        del os.environ["CEREBRO_DB_PATH"]
    if "EXERCISE_PROVIDER_TYPE" in os.environ:
        del os.environ["EXERCISE_PROVIDER_TYPE"]


@pytest.fixture
def client(app):
    """TestClient usando context manager para lifespan correcto."""
    with TestClient(app) as test_client:
        response = test_client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"
        yield test_client


class TestPracticeM1HTTP:
    """Tests del flujo M1 completo por HTTP."""

    def test_health_check(self, client):
        """Verifica que la app arranca correctamente."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "brain_id" in data
        assert data["state"] == "resting"

    def test_exercise_external_excludes_sensitive_fields(self, client):
        """POST /exercise/external NO devuelve explanation, proposed_key, brain_key, external_key."""
        response = client.post(
            "/api/v1/paes/exercise/external",
            json={
                "skill": "ecuaciones_cuadraticas",
                "difficulty": "medium",
                "objective": "practice",
                "format": "multiple_choice"
            }
        )
        assert response.status_code == 200
        data = response.json()

        # Campos públicos permitidos
        assert "exercise_id" in data
        assert "content" in data
        assert "options" in data
        assert "metadata" in data

        # NO debe revelar campos sensibles
        assert "explanation" not in data, "explanation no debe revelarse en /exercise/external"
        assert "proposed_key" not in data, "proposed_key no debe revelarse en /exercise/external"

        # metadata no debe tener brain_key ni external_key
        metadata = data.get("metadata", {})
        assert "brain_key" not in metadata, "brain_key no debe estar en metadata"
        assert "external_key" not in metadata, "external_key no debe estar en metadata"
        assert "proposed_key" not in metadata, "proposed_key no debe estar en metadata"

    def test_practice_start_excludes_sensitive_fields(self, client):
        """POST /practice/start devuelve enunciado y opciones SIN campos sensibles."""
        response = client.post(
            "/api/v1/paes/practice/start",
            params={
                "skill": "ecuaciones_cuadraticas",
                "difficulty": "medium",
                "objective": "practice"
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert "session_id" in data
        assert "exercise" in data
        exercise = data["exercise"]
        assert "exercise_id" in exercise
        assert "content" in exercise
        assert "options" in exercise
        assert "metadata" in exercise

        # NO debe revelar campos sensibles
        assert "explanation" not in exercise, "explanation no debe revelarse en start"
        assert "correct_answer" not in exercise, "correct_answer no debe revelarse en start"
        assert "proposed_key" not in exercise, "proposed_key no debe revelarse en start"

        # metadata no debe tener brain_key ni external_key
        metadata = exercise.get("metadata", {})
        assert "brain_key" not in metadata, "brain_key no debe estar en metadata"
        assert "external_key" not in metadata, "external_key no debe estar en metadata"
        assert "proposed_key" not in metadata, "proposed_key no debe estar en metadata"
        assert "explanation" not in metadata, "explanation no debe estar en metadata"

    def test_practice_answer_evaluates(self, client):
        """POST /practice/answer evalúa respuesta y retorna intervención."""
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={
                "skill": "ecuaciones_cuadraticas",
                "difficulty": "medium",
                "objective": "practice"
            }
        )
        assert start_resp.status_code == 200
        session_data = start_resp.json()
        session_id = session_data["session_id"]
        exercise_id = session_data["exercise"]["exercise_id"]

        answer_resp = client.post(
            "/api/v1/paes/practice/answer",
            params={
                "session_id": session_id,
                "question_id": exercise_id,
                "answer": "A"
            }
        )
        assert answer_resp.status_code == 200
        result = answer_resp.json()
        assert "correct" in result
        assert "external_key_verified" in result
        assert "intervention_class" in result
        assert "discrepancy" in result
        assert "brain_key" in result
        assert "external_key" in result

    def test_practice_complete_persists_evidence(self, client):
        """POST /practice/complete cierra sesión y persiste en SQLite."""
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={
                "skill": "ecuaciones_cuadraticas",
                "difficulty": "medium",
                "objective": "practice"
            }
        )
        session_id = start_resp.json()["session_id"]
        exercise_id = start_resp.json()["exercise"]["exercise_id"]

        client.post(
            "/api/v1/paes/practice/answer",
            params={"session_id": session_id, "question_id": exercise_id, "answer": "A"}
        )

        complete_resp = client.post(
            "/api/v1/paes/practice/complete",
            params={"session_id": session_id}
        )
        assert complete_resp.status_code == 200
        result = complete_resp.json()
        assert "eval_id" in result
        assert "metadata" in result

        # Verificar en SQLite
        db_path = client.app.state.db_path
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        cursor = conn.cursor()
        cursor.execute("SELECT evidence FROM paes_sessions WHERE session_id = ?", (session_id,))
        row = cursor.fetchone()
        conn.close()

        assert row is not None
        evidence = json.loads(row[0])
        assert evidence["external_key_verified"] == True
        assert evidence["discrepancy"] == False
        assert evidence["intervention_class"] == "delegada"

    def test_key_match_medium_verified_answer_in_A(self, client):
        """Caso 1: Clave medium con respuesta correcta en A - verificada."""
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
        )
        session_id = start_resp.json()["session_id"]
        exercise_id = start_resp.json()["exercise"]["exercise_id"]

        # Responder A (clave correcta en posición A)
        client.post(
            "/api/v1/paes/practice/answer",
            params={"session_id": session_id, "question_id": exercise_id, "answer": "A"}
        )
        complete_resp = client.post(
            "/api/v1/paes/practice/complete",
            params={"session_id": session_id}
        )

        result = complete_resp.json()
        assert result["correct"] == 1
        assert result["metadata"]["external_key_verified"] == True
        assert result["metadata"]["discrepancy"] == False
        # brain_key se revela tras responder para verificación
        assert "brain_key" in result["metadata"]
        assert result["metadata"]["brain_key"] == "A"
        # external_key no debe estar en el JSON público
        assert "external_key" not in result["metadata"]

    def test_key_match_medium_verified_answer_in_B(self, client):
        """Caso 2: MISMA ecuación con respuesta correcta en B - verificada."""
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium_b", "objective": "practice"}
        )
        session_id = start_resp.json()["session_id"]
        exercise_id = start_resp.json()["exercise"]["exercise_id"]

        # Responder B (clave correcta en posición B)
        client.post(
            "/api/v1/paes/practice/answer",
            params={"session_id": session_id, "question_id": exercise_id, "answer": "B"}
        )
        complete_resp = client.post(
            "/api/v1/paes/practice/complete",
            params={"session_id": session_id}
        )

        result = complete_resp.json()
        assert result["correct"] == 1
        assert result["metadata"]["external_key_verified"] == True
        assert result["metadata"]["discrepancy"] == False
        # brain_key se revela tras responder para verificación
        assert "brain_key" in result["metadata"]
        assert result["metadata"]["brain_key"] == "B"
        # external_key no debe estar en el JSON público
        assert "external_key" not in result["metadata"]

    def test_key_contradiction_hard_discrepancy(self, client):
        """Caso 3: Clave hard contradice - discrepancia registrada."""
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={"skill": "ecuaciones_cuadraticas", "difficulty": "hard", "objective": "practice"}
        )
        session_id = start_resp.json()["session_id"]
        exercise_id = start_resp.json()["exercise"]["exercise_id"]

        # Estudiante responde A (cerebro calcula A, proveedor dice B)
        client.post(
            "/api/v1/paes/practice/answer",
            params={"session_id": session_id, "question_id": exercise_id, "answer": "A"}
        )
        complete_resp = client.post(
            "/api/v1/paes/practice/complete",
            params={"session_id": session_id}
        )

        result = complete_resp.json()
        assert result["correct"] == 1  # Estudiante acierta
        assert result["metadata"]["external_key_verified"] == False
        assert result["metadata"]["discrepancy"] == True
        assert result["metadata"]["intervention_class"] == "delegada"
        # brain_key se revela tras responder para verificación
        assert "brain_key" in result["metadata"]
        assert result["metadata"]["brain_key"] == "A"
        # external_key no debe estar en el JSON público
        assert "external_key" not in result["metadata"]

    def test_key_match_easy_verified(self, client):
        """Caso 4: Clave easy en posición A - verificada."""
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={"skill": "ecuaciones_cuadraticas", "difficulty": "easy", "objective": "practice"}
        )
        session_id = start_resp.json()["session_id"]
        exercise_id = start_resp.json()["exercise"]["exercise_id"]

        client.post(
            "/api/v1/paes/practice/answer",
            params={"session_id": session_id, "question_id": exercise_id, "answer": "A"}
        )
        complete_resp = client.post(
            "/api/v1/paes/practice/complete",
            params={"session_id": session_id}
        )

        result = complete_resp.json()
        assert result["correct"] == 1
        assert result["metadata"]["external_key_verified"] == True
        assert result["metadata"]["discrepancy"] == False
        # brain_key se revela tras responder para verificación
        assert "brain_key" in result["metadata"]
        assert result["metadata"]["brain_key"] == "A"
        # external_key no debe estar en el JSON público
        assert "external_key" not in result["metadata"]

    def test_out_of_coverage_unverified(self, client):
        """Caso 5: Tema fuera de cobertura - brain_key=null, correct=null, external_key_verified=false, no discrepancy."""
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={"skill": "tema_desconocido", "difficulty": "medium", "objective": "practice"}
        )
        session_id = start_resp.json()["session_id"]
        exercise_id = start_resp.json()["exercise"]["exercise_id"]

        client.post(
            "/api/v1/paes/practice/answer",
            params={"session_id": session_id, "question_id": exercise_id, "answer": "A"}
        )
        complete_resp = client.post(
            "/api/v1/paes/practice/complete",
            params={"session_id": session_id}
        )

        result = complete_resp.json()
        # Fuera de cobertura: brain_key=null, correct=null, no verificado, NO discrepancy
        assert result["metadata"]["external_key_verified"] == False
        assert result["metadata"]["discrepancy"] == False, "Fuera de cobertura NO es discrepancia"
        # brain_key es None fuera de cobertura, no debe estar en metadata (o ser None)
        assert "brain_key" not in result["metadata"] or result["metadata"].get("brain_key") is None
        # external_key no debe estar en el JSON público
        assert "external_key" not in result["metadata"]
        assert result["correct"] is None, "correct debe ser null fuera de cobertura"

    def test_exercise_not_in_memory_bank(self, client):
        """Ejercicio externo NO está en question_bank en memoria tras start."""
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
        )
        session_id = start_resp.json()["session_id"]
        exercise_id = start_resp.json()["exercise"]["exercise_id"]

        # Verificar en question_bank en memoria via server en app.state
        server = client.app.state.server
        examiner = server.brain.paes_examinator
        q = examiner.question_bank.get_question(exercise_id)
        assert q is None, f"Ejercicio {exercise_id} no debe estar en question_bank en memoria"
        
        # Verificar que SÍ está en _external_exercises
        ex_data = examiner._external_exercises.get(exercise_id)
        assert ex_data is not None, f"Ejercicio {exercise_id} debe estar en _external_exercises"
        assert ex_data.get("origin", {}).get("brain_key") is not None

    def test_exercise_not_in_any_paes_bank(self, client):
        """Ejercicios externos NO aparecen en PAESQuestionBank (ningún banco) en SQLite."""
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
        )
        session_id = start_resp.json()["session_id"]

        db_path = client.app.state.db_path
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        cursor = conn.cursor()

        # Verificar que no hay preguntas externas en NINGÚN banco
        for bank_type in ['training', 'genetic_validation', 'reserved_examination']:
            cursor.execute("""
                SELECT COUNT(*) FROM paes_questions
                WHERE bank_type = ? AND question_id LIKE 'ext_%'
            """, (bank_type,))
            count = cursor.fetchone()[0]
            assert count == 0, f"Ejercicios externos no deben estar en banco {bank_type}"

        conn.close()

    def test_evidence_available_after_reopening_sqlite(self, client):
        """Evidencia disponible al reabrir SQLite tras complete."""
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
        )
        session_id = start_resp.json()["session_id"]
        exercise_id = start_resp.json()["exercise"]["exercise_id"]

        client.post(
            "/api/v1/paes/practice/answer",
            params={"session_id": session_id, "question_id": exercise_id, "answer": "A"}
        )
        complete_resp = client.post(
            "/api/v1/paes/practice/complete",
            params={"session_id": session_id}
        )

        # Reabrir BD y verificar evidencia
        db_path = client.app.state.db_path
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        cursor = conn.cursor()
        cursor.execute("SELECT evidence FROM paes_sessions WHERE session_id = ?", (session_id,))
        row = cursor.fetchone()
        conn.close()

        assert row is not None
        evidence = json.loads(row[0])
        assert evidence["external_key_verified"] == True
        assert evidence["discrepancy"] == False
        assert evidence["intervention_class"] == "delegada"
        assert evidence["brain_key"] == "A"
        assert evidence["external_key"] == "A"

    def test_evidence_persists_after_shutdown_restart(self):
        """Evidencia y resultado persisten tras apagar y reabrir (simula shutdown/restart)."""
        import tempfile
        import os
        import json
        import sqlite3
        from src.cerebro.server import create_app
        from fastapi.testclient import TestClient
        from src.infrastructure.adapters.external_exercise_provider import (
            MockExerciseProvider, ExerciseResponse, set_test_mock_provider
        )
        
        # Crear mock provider local para aislamiento total
        mock_provider = MockExerciseProvider(exercises={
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
        })
        
        # Usar base de datos única para este test
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            temp_db = f.name
        
        try:
            # 1. Primera app - crear sesión y completarla
            os.environ["CEREBRO_DB_PATH"] = temp_db
            os.environ["EXERCISE_PROVIDER_TYPE"] = "mock"
            set_test_mock_provider(mock_provider)
            
            app1 = create_app()
            with TestClient(app1) as client1:
                start_resp = client1.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )
                session_id = start_resp.json()["session_id"]
                exercise_id = start_resp.json()["exercise"]["exercise_id"]
                
                client1.post(
                    "/api/v1/paes/practice/answer",
                    params={"session_id": session_id, "question_id": exercise_id, "answer": "A"}
                )
                complete_resp = client1.post(
                    "/api/v1/paes/practice/complete",
                    params={"session_id": session_id}
                )
                
                # Verificar evidencia original
                conn = sqlite3.connect(temp_db)
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                cursor = conn.cursor()
                cursor.execute("SELECT evidence, result FROM paes_sessions WHERE session_id = ?", (session_id,))
                row = cursor.fetchone()
                conn.close()
                
                original_evidence = json.loads(row[0])
                # Handle potential double-encoding of result
                result_raw = row[1]
                original_result = json.loads(result_raw)
                if isinstance(original_result, str):
                    # Double-encoded - decode again
                    original_result = json.loads(original_result)
                
                assert original_evidence["external_key_verified"] == True
                assert original_evidence["brain_key"] == "A"
                assert original_result["correct"] == 1
                
                # Simular shutdown: save_state
                brain = client1.app.state.server.brain
                brain.save_state()
            
            # 2. Segunda app con misma BD (simula restart)
            os.environ["CEREBRO_DB_PATH"] = temp_db
            os.environ["CEREBRO_BRAIN_ID"] = "cerebro-test-restart"
            os.environ["EXERCISE_PROVIDER_TYPE"] = "mock"
            set_test_mock_provider(mock_provider)
            
            app2 = create_app()
            with TestClient(app2) as client2:
                # Verificar que la evidencia sigue intacta
                conn = sqlite3.connect(temp_db)
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                cursor = conn.cursor()
                cursor.execute("SELECT evidence, result FROM paes_sessions WHERE session_id = ?", (session_id,))
                row = cursor.fetchone()
                conn.close()
                
                assert row is not None, "Sesión debe seguir existiendo tras restart"
                evidence = json.loads(row[0])
                result_raw = row[1]
                result = json.loads(result_raw)
                if isinstance(result, str):
                    # Double-encoded - decode again
                    result = json.loads(result)
                
                # La evidencia debe ser IDÉNTICA al objeto original
                assert evidence == original_evidence, f"Evidencia cambió: {evidence} vs {original_evidence}"
                assert result == original_result, f"Resultado cambió: {result} vs {original_result}"
                assert evidence["external_key_verified"] == True
                assert evidence["brain_key"] == "A"
                assert evidence["discrepancy"] == False
                assert result["correct"] == 1
        
        finally:
            set_test_mock_provider(None)
            for k in ["CEREBRO_DB_PATH", "CEREBRO_BRAIN_ID", "EXERCISE_PROVIDER_TYPE"]:
                if k in os.environ:
                    del os.environ[k]
            if os.path.exists(temp_db):
                os.unlink(temp_db)


    def test_quadratic_rational_roots_verified(self, client):
        """Regresión: cuadrática con raíces racionales distintas y única alternativa correcta.
        Ejercicio: 2x² - 5x + 2 = 0 → raíces 2, 1/2 (opción C).
        Verifica que brain_key coincide con external_key y external_key_verified=true.
        """
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={"skill": "ecuaciones_cuadraticas", "difficulty": "rational_roots", "objective": "practice"}
        )
        assert start_resp.status_code == 200
        session_id = start_resp.json()["session_id"]
        exercise_id = start_resp.json()["exercise"]["exercise_id"]
        
        # Verificar que el ejercicio tiene coeficientes numéricos y raíces racionales
        content = start_resp.json()["exercise"]["content"]
        assert "x²" in content or "x^2" in content
        
        # Responder con la clave correcta (C: x=-1/2, x=2)
        answer_resp = client.post(
            "/api/v1/paes/practice/answer",
            params={"session_id": session_id, "question_id": exercise_id, "answer": "C"}
        )
        assert answer_resp.status_code == 200
        answer_data = answer_resp.json()
        
        # Verificar coincidencia brain_key == external_key
        assert answer_data["correct"] is True
        assert answer_data["brain_key"] == answer_data["external_key"]
        assert answer_data["external_key_verified"] is True
        assert answer_data["discrepancy"] is False
        
        # Complete
        complete_resp = client.post(
            "/api/v1/paes/practice/complete",
            params={"session_id": session_id}
        )
        assert complete_resp.status_code == 200
        complete_data = complete_resp.json()
        assert complete_data["correct"] == 1
        assert complete_data["metadata"]["brain_key"] == "C"
        assert complete_data["metadata"]["external_key_verified"] is True
        assert complete_data["metadata"]["discrepancy"] is False

    def test_out_of_coverage_parameter_k(self, client):
        """Regresión: ecuación con parámetro k fuera de cobertura.
        Ejercicio: 2x² - 5x + k = 0 (raíces iguales).
        Verifica: brain_key=null, external_key_verified=false, discrepancy=false.
        """
        start_resp = client.post(
            "/api/v1/paes/practice/start",
            params={"skill": "ecuaciones_cuadraticas", "difficulty": "parameter_k", "objective": "practice"}
        )
        assert start_resp.status_code == 200
        session_id = start_resp.json()["session_id"]
        exercise_id = start_resp.json()["exercise"]["exercise_id"]
        
        # El ejercicio tiene k como parámetro
        content = start_resp.json()["exercise"]["content"]
        # Responder cualquier opción
        answer_resp = client.post(
            "/api/v1/paes/practice/answer",
            params={"session_id": session_id, "question_id": exercise_id, "answer": "A"}
        )
        assert answer_resp.status_code == 200
        answer_data = answer_resp.json()
        
        # Fuera de cobertura: brain_key=null, external_key_verified=false, NO discrepancy
        assert answer_data["correct"] is None
        assert answer_data["brain_key"] is None
        assert answer_data["external_key_verified"] is False
        assert answer_data["discrepancy"] is False
        assert answer_data["intervention_class"] == "delegada"
        
        # Complete
        complete_resp = client.post(
            "/api/v1/paes/practice/complete",
            params={"session_id": session_id}
        )
        assert complete_resp.status_code == 200
        complete_data = complete_resp.json()
        assert complete_data["correct"] is None
        assert complete_data["metadata"]["brain_key"] is None
        assert complete_data["metadata"]["external_key_verified"] is False
        assert complete_data["metadata"]["discrepancy"] is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])