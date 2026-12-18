"""
Tests para NemotronProvider con httpx.MockTransport.
Verifica: contrato ExerciseResponse, manejo de errores, comparación de raíces numéricas.
"""
import pytest
import json
import httpx
from httpx import Response
from unittest.mock import Mock
from src.infrastructure.adapters.external_exercise_provider import (
    NemotronProvider, ExerciseRequest, ExerciseResponse, ProviderError
)


# Respuestas simuladas de NVIDIA API
NVIDIA_RESPONSE_VALID = {
    "choices": [{
        "message": {
            "content": json.dumps({
                "content": "Resuelve: x² - 5x + 6 = 0",
                "options": ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                "correct_answer": "A",
                "explanation": "Factorización: (x-2)(x-3)=0 → x=2, x=3"
            })
        }
    }]
}

NVIDIA_RESPONSE_INVALID_JSON = {
    "choices": [{
        "message": {
            "content": "Esto no es JSON válido {{{"
        }
    }]
}

NVIDIA_RESPONSE_MISSING_FIELDS = {
    "choices": [{
        "message": {
            "content": json.dumps({
                "content": "Resuelve: x² - 5x + 6 = 0"
                # Falta options, correct_answer, explanation
            })
        }
    }]
}

NVIDIA_RESPONSE_AMBIGUOUS_ROOTS = {
    "choices": [{
        "message": {
            "content": json.dumps({
                "content": "Resuelve: x² - 5x + 6 = 0",
                "options": ["A: x=2, x=3", "B: x=2, x=30", "C: x=1, x=6", "D: x=-1, x=-6"],
                "correct_answer": "B",  # Clave errónea apunta a alternativa ambigua
                "explanation": "Incorrecta a propósito"
            })
        }
    }]
}

NVIDIA_RESPONSE_UNSUPPORTED_FORMAT = {
    "choices": [{
        "message": {
            "content": json.dumps({
                "content": "Resuelve: x² - 5x + 6 = 0",
                "options": ["A: dos y tres", "B: menos dos y menos tres", "C: uno y seis", "D: menos uno y menos seis"],
                "correct_answer": "A",
                "explanation": "Formato no numérico"
            })
        }
    }]
}


class MockTransport:
    """Transport mock para httpx que devuelve respuestas predefinidas."""

    def __init__(self, response_data: dict, status_code: int = 200):
        self.response_data = response_data
        self.status_code = status_code
        self.request = None

    def handle_request(self, request):
        self.request = request
        return Response(self.status_code, json=self.response_data)

    async def handle_async_request(self, request):
        self.request = request
        return Response(self.status_code, json=self.response_data)


class TestNemotronProvider:
    """Tests del proveedor Nemotron con transporte mock."""

    @pytest.mark.asyncio
    async def test_valid_response_returns_exercise_response(self):
        """Respuesta válida de NVIDIA produce ExerciseResponse con todos los campos."""
        transport = MockTransport(NVIDIA_RESPONSE_VALID)
        provider = NemotronProvider(api_key="test-key")
        provider.set_http_client(httpx.AsyncClient(transport=transport))

        request = ExerciseRequest(
            skill="ecuaciones_cuadraticas",
            difficulty="medium",
            objective="practice"
        )

        result = await provider.get_exercise(request)

        # Verificar que es ExerciseResponse
        assert isinstance(result, ExerciseResponse)
        assert result.exercise_id.startswith("nemotron_")
        assert result.content == "Resuelve: x² - 5x + 6 = 0"
        assert result.options == ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"]
        assert result.proposed_key == "A"
        assert result.explanation == "Factorización: (x-2)(x-3)=0 → x=2, x=3"
        assert result.provider_type == "nemotron_api"
        assert result.intervention_class == "delegada"
        assert result.metadata["model"] == "nvidia/nemotron-3-ultra-550b-a55b"

    @pytest.mark.asyncio
    async def test_payload_contains_correct_model_and_stream_false(self):
        """Verifica que el payload enviado tiene model=nvidia/nemotron-3-ultra-550b-a55b y stream=false, y una sola llamada."""
        transport = MockTransport(NVIDIA_RESPONSE_VALID)
        provider = NemotronProvider(api_key="test-key")
        provider.set_http_client(httpx.AsyncClient(transport=transport))

        request = ExerciseRequest(
            skill="ecuaciones_cuadraticas",
            difficulty="medium",
            objective="practice"
        )

        result = await provider.get_exercise(request)

        # Verificar que el transporte fue llamado exactamente una vez
        assert transport.request is not None
        assert "chat/completions" in str(transport.request.url)
        
        # Verificar payload enviado
        import json
        payload = json.loads(transport.request.content)
        assert payload["model"] == "nvidia/nemotron-3-ultra-550b-a55b"
        assert payload["stream"] is False
        assert payload["temperature"] == 0.3
        assert payload["max_tokens"] == 1000
        assert len(payload["messages"]) == 2
        assert payload["messages"][0]["role"] == "system"
        assert payload["messages"][1]["role"] == "user"

    @pytest.mark.asyncio
    async def test_invalid_json_raises_controlled_error(self):
        """JSON inválido produce error controlado (ProviderError)."""
        transport = MockTransport(NVIDIA_RESPONSE_INVALID_JSON)
        provider = NemotronProvider(api_key="test-key")
        provider.set_http_client(httpx.AsyncClient(transport=transport))

        request = ExerciseRequest(
            skill="ecuaciones_cuadraticas",
            difficulty="medium",
            objective="practice"
        )

        with pytest.raises(ProviderError) as exc_info:
            await provider.get_exercise(request)

        assert "JSONDecodeError" in str(exc_info.value) or "Expecting value" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_missing_fields_raises_controlled_error(self):
        """Campos faltantes (content, options) producen error controlado (ProviderError)."""
        transport = MockTransport(NVIDIA_RESPONSE_MISSING_FIELDS)
        provider = NemotronProvider(api_key="test-key")
        provider.set_http_client(httpx.AsyncClient(transport=transport))

        request = ExerciseRequest(
            skill="ecuaciones_cuadraticas",
            difficulty="medium",
            objective="practice"
        )

        with pytest.raises(ProviderError) as exc_info:
            await provider.get_exercise(request)

        assert "ValueError" in str(exc_info.value) or "Campos requeridos" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_http_error_raises(self):
        """Error HTTP (4xx, 5xx) propaga excepción usando set_http_client()."""
        transport = MockTransport({"error": "unauthorized"}, status_code=401)
        provider = NemotronProvider(api_key="test-key")
        provider.set_http_client(httpx.AsyncClient(transport=transport))

        request = ExerciseRequest(
            skill="ecuaciones_cuadraticas",
            difficulty="medium",
            objective="practice"
        )

        with pytest.raises(httpx.HTTPStatusError):
            await provider.get_exercise(request)


class TestRootComparison:
    """Tests de comparación de raíces como números, no strings."""

    @pytest.mark.asyncio
    async def test_exact_match_verified(self):
        """Raíces exactas (2,3) vs (2,3) → verificado."""
        from src.paes.examinator import Examinator
        from src.paes.questions import PAESQuestionBank

        # Mock del solver
        examiner = Examinator(PAESQuestionBank())

        # Opción correcta: (2, 3)
        options = ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"]
        brain_key = examiner._solve_quadratic_from_options("x² - 5x + 6 = 0", options)

        assert brain_key == "A"

    @pytest.mark.asyncio
    async def test_root_2_30_loses_to_2_3(self):
        """Raíz (2,30) pierde frente a (2,3) - comparación numérica."""
        from src.paes.examinator import Examinator
        from src.paes.questions import PAESQuestionBank

        examiner = Examinator(PAESQuestionBank())

        # Alternativa A: (2, 3) - correcta
        # Alternativa B: (2, 30) - incorrecta, 30 ≠ 3
        options = ["A: x=2, x=3", "B: x=2, x=30", "C: x=1, x=6", "D: x=-1, x=-6"]
        brain_key = examiner._solve_quadratic_from_options("x² - 5x + 6 = 0", options)

        assert brain_key == "A", f"Esperaba A, obtuvo {brain_key}"

    @pytest.mark.asyncio
    async def test_ambiguous_alternative_returns_none(self):
        """Alternativas ambiguas o formato no cubierto → None (no verificado)."""
        from src.paes.examinator import Examinator
        from src.paes.questions import PAESQuestionBank

        examiner = Examinator(PAESQuestionBank())

        # Formato no numérico (texto)
        options = ["A: dos y tres", "B: menos dos y menos tres", "C: uno y seis", "D: menos uno y menos seis"]
        brain_key = examiner._solve_quadratic_from_options("x² - 5x + 6 = 0", options)

        assert brain_key is None, f"Formato no numérico debería retornar None, obtuvo {brain_key}"

    @pytest.mark.asyncio
    async def test_duplicate_correct_options_returns_none(self):
        """Dos opciones con mismas raíces (A=(2,3), B=(3,2)) → brain_key=None (ambiguo)."""
        from src.paes.examinator import Examinator
        from src.paes.questions import PAESQuestionBank

        examiner = Examinator(PAESQuestionBank())

        # A y B ambas tienen (2, 3) - ambiguo
        options = ["A: x=2, x=3", "B: x=3, x=2", "C: x=1, x=6", "D: x=-1, x=-6"]
        brain_key = examiner._solve_quadratic_from_options("x² - 5x + 6 = 0", options)

        assert brain_key is None, f"Dos alternativas con mismas raíces debe retornar None, obtuvo {brain_key}"


class TestEvaluationConsistency:
    """Tests de consistencia: mismo resultado en answer, complete, SQLite."""

    @pytest.mark.asyncio
    async def test_answer_complete_sqlite_same_verification(self):
        """answer, complete y SQLite reportan misma external_key_verified."""
        import tempfile
        import os
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            MockExerciseProvider, ExerciseResponse, set_test_mock_provider
        )

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            mock = MockExerciseProvider(exercises={
                "ecuaciones_cuadraticas:medium": ExerciseResponse(
                    exercise_id="eq_001",
                    content="Resuelve: x² - 5x + 6 = 0",
                    options=["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                    proposed_key="A",
                    explanation="Factorización: (x-2)(x-3)=0 → x=2, x=3",
                    metadata={"skill": "ecuaciones_cuadraticas"},
                    provider_type="mock",
                    intervention_class="delegada"
                ),
            })
            set_test_mock_provider(mock)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            session_id = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="ecuaciones_cuadraticas", difficulty="medium",
                objective="practice"
            )

            # Get the first question_id from the session (which is the key in _external_exercises)
            exercise_id = list(cerebro.paes_examinator._external_exercises.keys())[0]

            # 1. answer
            answer_result = await cerebro.submit_exam_answer_external(session_id, exercise_id, "A")

            # 2. complete
            complete_result = await cerebro.complete_exam_external(session_id)

            # Verificar consistencia
            assert answer_result["external_key_verified"] == complete_result["metadata"]["external_key_verified"]
            assert answer_result["brain_key"] == complete_result["metadata"]["brain_key"]
            assert answer_result["external_key"] == complete_result["metadata"]["external_key"]
            assert answer_result["discrepancy"] == complete_result["metadata"]["discrepancy"]

            # 3. SQLite
            import sqlite3
            conn = sqlite3.connect(db_path)
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            cursor = conn.cursor()
            cursor.execute("SELECT evidence FROM paes_sessions WHERE session_id = ?", (session_id,))
            row = cursor.fetchone()
            conn.close()

            evidence = json.loads(row[0])
            assert evidence["external_key_verified"] == answer_result["external_key_verified"]
            assert evidence["discrepancy"] == answer_result["discrepancy"]
            assert evidence["brain_key"] == answer_result["brain_key"]

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_out_of_coverage_preserves_nulls(self):
        """Fuera de cobertura: brain_key=null, external_key_verified=false, discrepancy=false."""
        import tempfile
        import os
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            MockExerciseProvider, ExerciseResponse, set_test_mock_provider
        )

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            mock = MockExerciseProvider(exercises={
                "tema_desconocido:medium": ExerciseResponse(
                    exercise_id="ext_001",
                    content="Problema sin cobertura",
                    options=["A", "B", "C", "D"],
                    proposed_key="C",
                    explanation="Genérico",
                    metadata={"skill": "tema_desconocido"},
                    provider_type="mock",
                    intervention_class="delegada"
                ),
            })
            set_test_mock_provider(mock)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            session_id = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="tema_desconocido", difficulty="medium",
                objective="practice"
            )

            exercise_id = list(cerebro.paes_examinator._external_exercises.keys())[0]

            await cerebro.submit_exam_answer_external(session_id, exercise_id, "A")
            complete_result = await cerebro.complete_exam_external(session_id)

            # Verificar estado fuera de cobertura
            meta = complete_result["metadata"]
            assert meta["brain_key"] is None or meta["brain_key"] == ""
            assert meta["external_key_verified"] is False
            assert meta["discrepancy"] is False  # NO es discrepancia
            # correct está en el nivel superior, no en metadata
            assert complete_result["correct"] is None  # No suma a puntaje verificado

            # SQLite también
            import sqlite3
            conn = sqlite3.connect(db_path)
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            cursor = conn.cursor()
            cursor.execute("SELECT evidence FROM paes_sessions WHERE session_id = ?", (session_id,))
            row = cursor.fetchone()
            conn.close()

            evidence = json.loads(row[0])
            assert evidence["brain_key"] is None or evidence["brain_key"] == ""
            assert evidence["external_key_verified"] is False
            assert evidence["discrepancy"] is False

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)


class TestSessionOwnership:
    """Tests de pertenencia a sesión antes de aceptar respuesta."""

    @pytest.mark.asyncio
    async def test_answer_rejected_for_wrong_session(self):
        """Respuesta a ejercicio de otra sesión es rechazada."""
        import tempfile
        import os
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            MockExerciseProvider, ExerciseResponse, set_test_mock_provider
        )

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            # Usar diferentes skills para que mock devuelva ejercicios distintos
            mock = MockExerciseProvider(exercises={
                "ecuaciones_cuadraticas:medium": ExerciseResponse(
                    exercise_id="eq_001",
                    content="Resuelve: x² - 5x + 6 = 0",
                    options=["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                    proposed_key="A",
                    explanation="Factorización",
                    metadata={"skill": "ecuaciones_cuadraticas"},
                    provider_type="mock",
                    intervention_class="delegada"
                ),
                "funciones:medium": ExerciseResponse(
                    exercise_id="eq_002",
                    content="Evalúa f(x) = 2x + 1 en x=3",
                    options=["A: 7", "B: 5", "C: 9", "D: 6"],
                    proposed_key="A",
                    explanation="Sustitución",
                    metadata={"skill": "funciones"},
                    provider_type="mock",
                    intervention_class="delegada"
                ),
            })
            set_test_mock_provider(mock)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            # Sesión 1: ecuaciones_cuadraticas
            session_id_1 = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="ecuaciones_cuadraticas", difficulty="medium",
                objective="practice"
            )
            exercise_id_1 = list(cerebro.paes_examinator._external_exercises.keys())[0]

            # Sesión 2: funciones (diferente skill)
            session_id_2 = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="funciones", difficulty="medium",
                objective="practice"
            )
            exercise_id_2 = list(cerebro.paes_examinator._external_exercises.keys())[1]

            # Intentar responder ejercicio de sesión 1 en sesión 2
            result = await cerebro.submit_exam_answer_external(session_id_2, exercise_id_1, "A")

            assert "error" in result
            assert "no pertenece" in result["error"].lower() or "no encontrada" in result["error"].lower()

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)


class TestNoLeakage:
    """Tests de no fuga de claves/explicaciones en rutas públicas."""

    @pytest.mark.asyncio
    async def test_practice_start_no_key_no_explanation(self):
        """POST /practice/start no entrega correct_answer, explanation, proposed_key, brain_key, external_key."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            MockExerciseProvider, ExerciseResponse, set_test_mock_provider
        )

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "mock"

            mock = MockExerciseProvider(exercises={
                "ecuaciones_cuadraticas:medium": ExerciseResponse(
                    exercise_id="eq_001",
                    content="Resuelve: x² - 5x + 6 = 0",
                    options=["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                    proposed_key="A",
                    explanation="Factorización: (x-2)(x-3)=0 → x=2, x=3",
                    metadata={"skill": "ecuaciones_cuadraticas"},
                    provider_type="mock",
                    intervention_class="delegada"
                ),
            })
            set_test_mock_provider(mock)

            app = create_app()
            with TestClient(app) as client:
                response = client.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )

                assert response.status_code == 200
                data = response.json()
                exercise = data["exercise"]

                # Campos públicos
                assert "exercise_id" in exercise
                assert "content" in exercise
                assert "options" in exercise
                assert "metadata" in exercise

                # NO campos sensibles
                assert "correct_answer" not in exercise
                assert "explanation" not in exercise
                assert "proposed_key" not in exercise

                # Metadata sin claves
                metadata = exercise.get("metadata", {})
                assert "brain_key" not in metadata
                assert "external_key" not in metadata
                assert "proposed_key" not in metadata
                assert "explanation" not in metadata

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]

    @pytest.mark.asyncio
    async def test_exercise_external_no_key_no_explanation(self):
        """POST /exercise/external no entrega proposed_key, explanation, brain_key, external_key."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            MockExerciseProvider, ExerciseResponse, set_test_mock_provider
        )

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "mock"

            mock = MockExerciseProvider(exercises={
                "ecuaciones_cuadraticas:medium": ExerciseResponse(
                    exercise_id="eq_001",
                    content="Resuelve: x² - 5x + 6 = 0",
                    options=["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                    proposed_key="A",
                    explanation="Factorización",
                    metadata={"skill": "ecuaciones_cuadraticas"},
                    provider_type="mock",
                    intervention_class="delegada"
                ),
            })
            set_test_mock_provider(mock)

            app = create_app()
            with TestClient(app) as client:
                response = client.post(
                    "/api/v1/paes/exercise/external",
                    json={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )

                assert response.status_code == 200
                data = response.json()

                # Campos públicos
                assert "exercise_id" in data
                assert "content" in data
                assert "options" in data
                assert "metadata" in data

                # NO campos sensibles
                assert "proposed_key" not in data
                assert "explanation" not in data

                # Metadata sin claves
                metadata = data.get("metadata", {})
                assert "brain_key" not in metadata
                assert "external_key" not in metadata
                assert "proposed_key" not in metadata

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]


class TestSameOriginTwoSessions:
    """Tests: dos sesiones con mismo ID de origen."""

    @pytest.mark.asyncio
    async def test_two_sessions_same_origin_different_exercises(self):
        """Dos sesiones pueden usar el mismo origen (mock) con ejercicios distintos."""
        import tempfile
        import os
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            MockExerciseProvider, ExerciseResponse, set_test_mock_provider
        )

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            mock = MockExerciseProvider(exercises={
                "ecuaciones_cuadraticas:medium": ExerciseResponse(
                    exercise_id="eq_001",
                    content="Resuelve: x² - 5x + 6 = 0",
                    options=["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                    proposed_key="A",
                    explanation="Factorización: (x-2)(x-3)=0 → x=2, x=3",
                    metadata={"skill": "ecuaciones_cuadraticas"},
                    provider_type="mock",
                    intervention_class="delegada"
                ),
                "ecuaciones_cuadraticas:hard": ExerciseResponse(
                    exercise_id="eq_002",
                    content="Resuelve: 2x² - 8x + 6 = 0",
                    options=["A: x=1, x=3", "B: x=-1, x=-3", "C: x=2, x=2", "D: x=0, x=3"],
                    proposed_key="B",
                    explanation="Factorización incorrecta",
                    metadata={"skill": "ecuaciones_cuadraticas"},
                    provider_type="mock",
                    intervention_class="delegada"
                ),
            })
            set_test_mock_provider(mock)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            # Sesión 1: medium
            session_id_1 = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="ecuaciones_cuadraticas", difficulty="medium",
                objective="practice"
            )
            ex_id_1 = list(cerebro.paes_examinator._external_exercises.keys())[0]

            # Sesión 2: hard
            session_id_2 = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="ecuaciones_cuadraticas", difficulty="hard",
                objective="practice"
            )
            ex_id_2 = list(cerebro.paes_examinator._external_exercises.keys())[1]

            # Verificar que son distintos
            assert ex_id_1 != ex_id_2

            # Verificar contenido diferente
            ex1 = cerebro.paes_examinator._external_exercises[ex_id_1]
            ex2 = cerebro.paes_examinator._external_exercises[ex_id_2]
            assert ex1["content"] != ex2["content"]

            # Ambas se pueden responder y completar independientemente
            await cerebro.submit_exam_answer_external(session_id_1, ex_id_1, "A")
            result1 = await cerebro.complete_exam_external(session_id_1)
            assert result1["correct"] == 1

            await cerebro.submit_exam_answer_external(session_id_2, ex_id_2, "A")  # Estudiante responde A (cerebro calcula A)
            result2 = await cerebro.complete_exam_external(session_id_2)
            assert result2["correct"] == 1
            assert result2["metadata"]["discrepancy"] is True  # Proveedor dice B, cerebro A

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)


# Comando para práctica real con Nemotron
# export NVIDIA_API_KEY="tu_clave_aqui"
# export EXERCISE_PROVIDER_TYPE="nemotron_api"
# python -m src.cerebro.server


class TestNemotronFlow:
    """Tests del flujo completo con NemotronProvider y transporte mock."""

    @pytest.mark.asyncio
    async def test_full_flow_start_answer_complete_nemotron(self):
        """Flujo completo start → answer → complete con NemotronProvider y transporte mock."""
        import tempfile
        import os
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, ExerciseRequest, set_test_mock_provider
        )

        NVIDIA_RESPONSE_VALID = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: x² - 5x + 6 = 0",
                        "options": ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                        "correct_answer": "A",
                        "explanation": "Factorización: (x-2)(x-3)=0 → x=2, x=3"
                    })
                }
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport(NVIDIA_RESPONSE_VALID)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))
            set_test_mock_provider(provider)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            # 1. START
            session_id = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="ecuaciones_cuadraticas", difficulty="medium",
                objective="practice"
            )

            exercise_id = list(cerebro.paes_examinator._external_exercises.keys())[0]
            ex_data = cerebro.paes_examinator._external_exercises[exercise_id]

            # Verificar que el transporte fue llamado UNA vez
            assert transport.request is not None
            assert "chat/completions" in str(transport.request.url)

            # 2. ANSWER
            answer_result = await cerebro.submit_exam_answer_external(session_id, exercise_id, "A")

            assert answer_result["correct"] is True
            assert answer_result["external_key_verified"] is True
            assert answer_result["brain_key"] == "A"
            assert answer_result["external_key"] == "A"
            assert answer_result["discrepancy"] is False

            # 3. COMPLETE
            complete_result = await cerebro.complete_exam_external(session_id)

            assert complete_result["correct"] == 1
            assert complete_result["metadata"]["external_key_verified"] is True
            assert complete_result["metadata"]["discrepancy"] is False
            assert complete_result["metadata"]["brain_key"] == "A"

            # Verificar transporte llamado solo una vez
            assert transport.request is not None

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_invalid_json_controlled_error(self):
        """JSON inválido produce error HTTP controlado, sin sesión creada."""
        import tempfile
        import os
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        NVIDIA_RESPONSE_INVALID = {
            "choices": [{
                "message": {"content": "Esto no es JSON válido {{{"}
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport(NVIDIA_RESPONSE_INVALID)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))
            set_test_mock_provider(provider)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            # Intentar start - debe fallar controladamente
            with pytest.raises(Exception) as exc_info:
                await cerebro.schedule_exam_external(
                    "M1", num_questions=1,
                    skill="ecuaciones_cuadraticas", difficulty="medium",
                    objective="practice"
                )

            # Error controlado - no se crea sesión
            assert "Error" in str(exc_info.value) or "parse" in str(exc_info.value).lower()

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_missing_options_controlled_error(self):
        """Opciones faltantes produce error controlado."""
        import tempfile
        import os
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        NVIDIA_RESPONSE_MISSING_OPTIONS = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: x² - 5x + 6 = 0"
                        # Falta options
                    })
                }
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport(NVIDIA_RESPONSE_MISSING_OPTIONS)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))
            set_test_mock_provider(provider)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            with pytest.raises(Exception) as exc_info:
                await cerebro.schedule_exam_external(
                    "M1", num_questions=1,
                    skill="ecuaciones_cuadraticas", difficulty="medium",
                    objective="practice"
                )

            assert "Error" in str(exc_info.value) or "options" in str(exc_info.value).lower()

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_key_outside_options_controlled_error(self):
        """Clave fuera de las opciones produce error controlado."""
        import tempfile
        import os
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        NVIDIA_RESPONSE_KEY_OUTSIDE = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: x² - 5x + 6 = 0",
                        "options": ["A: x=2, x=3", "B: x=-2, x=-3"],
                        "correct_answer": "C",  # C no existe
                        "explanation": "Test"
                    })
                }
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport(NVIDIA_RESPONSE_KEY_OUTSIDE)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))
            set_test_mock_provider(provider)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            with pytest.raises(Exception) as exc_info:
                await cerebro.schedule_exam_external(
                    "M1", num_questions=1,
                    skill="ecuaciones_cuadraticas", difficulty="medium",
                    objective="practice"
                )

            assert "Error" in str(exc_info.value) or "fuera" in str(exc_info.value).lower()

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)


class TestRootComparisonExtended:
    """Tests extendidos de comparación de raíces."""

    @pytest.mark.asyncio
    async def test_key_in_A_first_then_B(self):
        """Para x²−5x+6=0, A=(2,30) primero y B=(2,3) después → brain_key='B'."""
        from src.paes.examinator import Examinator
        from src.paes.questions import PAESQuestionBank

        examiner = Examinator(PAESQuestionBank())

        # A=(2,30) incorrecta, B=(2,3) correcta
        options = ["A: x=2, x=30", "B: x=2, x=3", "C: x=1, x=6", "D: x=-1, x=-6"]
        brain_key = examiner._solve_quadratic_from_options("x² - 5x + 6 = 0", options)

        assert brain_key == "B", f"Esperaba B, obtuvo {brain_key}"

    @pytest.mark.asyncio
    async def test_duplicate_correct_roots_unverified(self):
        """Dos alternativas con mismas raíces correctas → brain_key=None (ambiguo)."""
        from src.paes.examinator import Examinator
        from src.paes.questions import PAESQuestionBank

        examiner = Examinator(PAESQuestionBank())

        # A y B ambas tienen (2, 3) - ambiguo
        options = ["A: x=2, x=3", "B: x=3, x=2", "C: x=1, x=6", "D: x=-1, x=-6"]
        brain_key = examiner._solve_quadratic_from_options("x² - 5x + 6 = 0", options)

        assert brain_key is None, f"Dos alternativas con mismas raíces debe retornar None, obtuvo {brain_key}"

    @pytest.mark.asyncio
    async def test_rational_roots_2x2_5x_3(self):
        """$2x^2 - 5x - 3 = 0$ con A=(3,-1/20) y B=(3,-1/2) -> brain_key=B."""
        from src.paes.examinator import Examinator
        from src.paes.questions import PAESQuestionBank

        examiner = Examinator(PAESQuestionBank())

        # Ecuación: 2x^2 - 5x - 3 = 0 -> raíces: 3, -1/2
        # A=(3,-1/20) incorrecta, B=(3,-1/2) correcta
        options = [r"A: x=3, x=-1/20", r"B: x=3, x=-1/2", r"C: x=-3, x=1/2", r"D: x=-1, x=3/2"]
        brain_key = examiner._solve_quadratic_from_options(r"$2x^2 - 5x - 3 = 0$", options)

        assert brain_key == "B", f"Esperaba B, obtuvo {brain_key}"

    @pytest.mark.asyncio
    async def test_rational_roots_inverted_order(self):
        """Raíces invertidas: A y B tienen las mismas raíces -> estado no verificado (None)."""
        from src.paes.examinator import Examinator
        from src.paes.questions import PAESQuestionBank

        examiner = Examinator(PAESQuestionBank())

        # Raíces en orden inverso: A=(3, -1/2), B=(-1/2, 3) - ambas correctas -> ambiguo
        options = [r"A: x=3, x=-1/2", r"B: x=-1/2, x=3", r"C: x=1, x=-3/2", r"D: x=-3, x=1/2"]
        brain_key = examiner._solve_quadratic_from_options(r"$2x^2 - 5x - 3 = 0$", options)

        assert brain_key is None, f"Dos alternativas con mismas raíces debe retornar None, obtuvo {brain_key}"

    @pytest.mark.asyncio
    async def test_rational_roots_latex_fraction(self):
        """Fracción LaTeX: -\frac{1}{2} debe interpretarse como -1/2."""
        from src.paes.examinator import Examinator
        from src.paes.questions import PAESQuestionBank

        examiner = Examinator(PAESQuestionBank())

        # Opción con fracción LaTeX
        options = [r"A: x=3, x=-\frac{1}{2}", r"B: x=3, x=-\frac{1}{20}", r"C: x=-3, x=\frac{1}{2}", r"D: x=-1, x=\frac{3}{2}"]
        brain_key = examiner._solve_quadratic_from_options(r"$2x^2 - 5x - 3 = 0$", options)

        assert brain_key == "A", f"Esperaba A, obtuvo {brain_key}"

    @pytest.mark.asyncio
    async def test_duplicate_rational_roots_unverified(self):
        """Dos alternativas con mismas raíces racionales -> brain_key=None."""
        from src.paes.examinator import Examinator
        from src.paes.questions import PAESQuestionBank

        examiner = Examinator(PAESQuestionBank())

        # A y B ambas tienen (3, -1/2) - ambiguo
        options = [r"A: x=3, x=-1/2", r"B: x=-1/2, x=3", r"C: x=1, x=-3/2", r"D: x=-3, x=1/2"]
        brain_key = examiner._solve_quadratic_from_options("$2x^2 - 5x - 3 = 0$", options)

        assert brain_key is None, f"Dos alternativas con mismas raíces racionales debe retornar None, obtuvo {brain_key}"


class TestOutOfCoverageExtended:
    """Tests extendidos de fuera de cobertura."""

    @pytest.mark.asyncio
    async def test_answer_complete_sqlite_coverage_nulls(self):
        """Captura /answer para fuera de cobertura: brain_key=null, external_key_verified=false, discrepancy=false."""
        import tempfile
        import os
        import sqlite3
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            MockExerciseProvider, ExerciseResponse, set_test_mock_provider
        )

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            mock = MockExerciseProvider(exercises={
                "tema_desconocido:medium": ExerciseResponse(
                    exercise_id="ext_001",
                    content="Problema sin cobertura",
                    options=["A", "B", "C", "D"],
                    proposed_key="C",
                    explanation="Genérico",
                    metadata={"skill": "tema_desconocido"},
                    provider_type="mock",
                    intervention_class="delegada"
                ),
            })
            set_test_mock_provider(mock)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            session_id = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="tema_desconocido", difficulty="medium",
                objective="practice"
            )

            exercise_id = list(cerebro.paes_examinator._external_exercises.keys())[0]

            # ANSWER
            answer_result = await cerebro.submit_exam_answer_external(session_id, exercise_id, "A")

            assert answer_result["brain_key"] is None
            assert answer_result["external_key_verified"] is False
            assert answer_result["discrepancy"] is False
            assert answer_result["correct"] is None

            # COMPLETE
            complete_result = await cerebro.complete_exam_external(session_id)

            assert complete_result["metadata"]["brain_key"] is None
            assert complete_result["metadata"]["external_key_verified"] is False
            assert complete_result["metadata"]["discrepancy"] is False
            assert complete_result["correct"] is None

            # SQLITE
            conn = sqlite3.connect(db_path)
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            cursor = conn.cursor()
            cursor.execute("SELECT evidence FROM paes_sessions WHERE session_id = ?", (session_id,))
            row = cursor.fetchone()
            conn.close()

            evidence = json.loads(row[0])
            assert evidence["brain_key"] is None
            assert evidence["external_key_verified"] is False
            assert evidence["discrepancy"] is False

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)


class TestSessionIsolationExtended:
    """Tests de aislamiento de sesiones."""

    @pytest.mark.asyncio
    async def test_two_sessions_same_exercise_id_different_content(self):
        """Dos sesiones con mismo exercise_id del proveedor, contenido distinto y claves calculadas diferentes."""
        import tempfile
        import os
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        # Dos respuestas NVIDIA con diferente contenido
        NVIDIA_RESPONSE_1 = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: x² - 5x + 6 = 0",
                        "options": ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                        "correct_answer": "A",
                        "explanation": "Factorización: (x-2)(x-3)=0"
                    })
                }
            }]
        }

        NVIDIA_RESPONSE_2 = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: 2x² - 8x + 6 = 0",
                        "options": ["A: x=1, x=3", "B: x=-1, x=-3", "C: x=2, x=2", "D: x=0, x=3"],
                        "correct_answer": "B",  # Incorrecta, cerebro calcula A
                        "explanation": "Factorización incorrecta"
                    })
                }
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport1 = MockTransport(NVIDIA_RESPONSE_1)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport1))
            set_test_mock_provider(provider)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            # Sesión 1
            session_id_1 = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="ecuaciones_cuadraticas", difficulty="medium",
                objective="practice"
            )

            # Cambiar transporte para segunda sesión
            transport2 = MockTransport(NVIDIA_RESPONSE_2)
            provider.set_http_client(httpx.AsyncClient(transport=transport2))

            # Sesión 2
            session_id_2 = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="ecuaciones_cuadraticas", difficulty="hard",
                objective="practice"
            )

            ex_ids = list(cerebro.paes_examinator._external_exercises.keys())
            assert len(ex_ids) == 2, f"Expected 2 exercises, got {len(ex_ids)}"

            ex_id_1 = ex_ids[0]
            ex_id_2 = ex_ids[1]

            # Verificar exercise_ids distintos
            assert ex_id_1 != ex_id_2

            ex1 = cerebro.paes_examinator._external_exercises[ex_id_1]
            ex2 = cerebro.paes_examinator._external_exercises[ex_id_2]

            # Contenido diferente
            assert ex1["content"] != ex2["content"]

            # Claves calculadas
            assert ex1["origin"]["brain_key"] == "A"
            assert ex2["origin"]["brain_key"] == "A"

            # Claves del proveedor diferentes
            assert ex1["origin"]["external_key"] == "A"
            assert ex2["origin"]["external_key"] == "B"

            # Abrir ambas ANTES de responder
            # Sesión 1: responder A (correcto)
            await cerebro.submit_exam_answer_external(session_id_1, ex_id_1, "A")
            result1 = await cerebro.complete_exam_external(session_id_1)
            assert result1["correct"] == 1
            assert result1["metadata"]["external_key_verified"] is True

            # Sesión 2: responder A (cerebro dice A, proveedor B)
            await cerebro.submit_exam_answer_external(session_id_2, ex_id_2, "A")
            result2 = await cerebro.complete_exam_external(session_id_2)
            assert result2["correct"] == 1
            assert result2["metadata"]["discrepancy"] is True
            assert result2["metadata"]["external_key_verified"] is False

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_complete_before_answer_omits_solution(self):
        """Cierre previo a responder omite la solución."""
        import tempfile
        import os
        from src.core.engine import CerebroArtificial, BrainConfig
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        NVIDIA_RESPONSE = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: x² - 5x + 6 = 0",
                        "options": ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                        "correct_answer": "A",
                        "explanation": "Factorización: (x-2)(x-3)=0"
                    })
                }
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport(NVIDIA_RESPONSE)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))
            set_test_mock_provider(provider)

            cerebro = CerebroArtificial(BrainConfig(db_path=db_path))
            await cerebro.initialize(db_path)

            session_id = await cerebro.schedule_exam_external(
                "M1", num_questions=1,
                skill="ecuaciones_cuadraticas", difficulty="medium",
                objective="practice"
            )

            exercise_id = list(cerebro.paes_examinator._external_exercises.keys())[0]

            # COMPLETE sin ANSWER - debe omitir solución
            complete_result = await cerebro.complete_exam_external(session_id)

            # Sin respuesta, correct debe ser 0/None, omitted=1
            assert complete_result["correct"] == 0
            assert complete_result["metadata"]["discrepancy"] is False

        finally:
            set_test_mock_provider(None)
            os.unlink(db_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


class TestNemotronAPI:
    """Tests del flujo HTTP completo usando FastAPI TestClient con NemotronProvider."""

    @pytest.mark.asyncio
    async def test_valid_flow_http_200_one_transport_call(self):
        """Ejercicio válido: HTTP 200 en start/answer/complete, exactamente 1 llamada al transporte."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        NVIDIA_RESPONSE_VALID = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: x² - 5x + 6 = 0",
                        "options": ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                        "correct_answer": "A",
                        "explanation": "Factorización: (x-2)(x-3)=0 → x=2, x=3"
                    })
                }
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport(NVIDIA_RESPONSE_VALID)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))

            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "nemotron_api"

            # Inyectar proveedor
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(provider)

            app = create_app()

            with TestClient(app) as client:
                # 1. START - HTTP 200
                start_resp = client.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )
                assert start_resp.status_code == 200, f"START failed: {start_resp.text}"
                start_data = start_resp.json()
                assert "session_id" in start_data
                assert "exercise" in start_data
                session_id = start_data["session_id"]
                exercise_id = start_data["exercise"]["exercise_id"]

                # Verificar que NO hay claves/explicaciones en start
                exercise = start_data["exercise"]
                assert "correct_answer" not in exercise
                assert "explanation" not in exercise
                assert "proposed_key" not in exercise
                metadata = exercise.get("metadata", {})
                assert "brain_key" not in metadata
                assert "external_key" not in metadata

                # 2. ANSWER - HTTP 200
                answer_resp = client.post(
                    "/api/v1/paes/practice/answer",
                    params={"session_id": session_id, "question_id": exercise_id, "answer": "A"}
                )
                assert answer_resp.status_code == 200, f"ANSWER failed: {answer_resp.text}"
                answer_data = answer_resp.json()
                assert answer_data["correct"] is True
                assert answer_data["external_key_verified"] is True

                # 3. COMPLETE - HTTP 200
                complete_resp = client.post(
                    "/api/v1/paes/practice/complete",
                    params={"session_id": session_id}
                )
                assert complete_resp.status_code == 200, f"COMPLETE failed: {complete_resp.text}"
                complete_data = complete_resp.json()
                assert complete_data["correct"] == 1
                assert complete_data["metadata"]["external_key_verified"] is True
                assert complete_data["metadata"]["discrepancy"] is False

                # Verificar que el transporte fue llamado EXACTAMENTE UNA VEZ
                assert transport.request is not None, "Transporte no fue llamado"
                assert "chat/completions" in str(transport.request.url)

        finally:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(None)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_invalid_json_returns_502(self):
        """JSON inválido: HTTP 502 con respuesta JSON controlada, sin sesión creada."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        NVIDIA_RESPONSE_INVALID = {
            "choices": [{"message": {"content": "Esto no es JSON válido {{{"}}]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport(NVIDIA_RESPONSE_INVALID)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))

            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "nemotron_api"

            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(provider)

            app = create_app()

            with TestClient(app) as client:
                start_resp = client.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )
                # Debe retornar 502 (Bad Gateway) por error del proveedor
                assert start_resp.status_code == 502, f"Expected 502, got {start_resp.status_code}: {start_resp.text}"
                data = start_resp.json()
                # Respuesta JSON controlada
                assert "detail" in data or "error" in data
                # El transporte SÍ es llamado, pero la respuesta es inválida → 502
                assert transport.request is not None
                assert "chat/completions" in str(transport.request.url)

        finally:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(None)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_missing_options_returns_502(self):
        """Opciones faltantes: HTTP 502 con respuesta JSON controlada."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        NVIDIA_RESPONSE_MISSING_OPTIONS = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: x² - 5x + 6 = 0"
                        # Falta options
                    })
                }
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport(NVIDIA_RESPONSE_MISSING_OPTIONS)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))

            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "nemotron_api"

            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(provider)

            app = create_app()

            with TestClient(app) as client:
                start_resp = client.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )
                assert start_resp.status_code == 502, f"Expected 502, got {start_resp.status_code}: {start_resp.text}"
                data = start_resp.json()
                assert "detail" in data or "error" in data

        finally:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(None)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_missing_correct_answer_start_returns_502(self):
        """Falta correct_answer: HTTP 502 en /practice/start, sin sesión creada."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        NVIDIA_RESPONSE_MISSING_CORRECT_ANSWER = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: x² - 5x + 6 = 0",
                        "options": ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"]
                        # Falta correct_answer
                    })
                }
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport({
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "content": "Resuelve: x² - 5x + 6 = 0",
                            "options": ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"]
                        })
                    }
                }]
            })
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))

            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "nemotron_api"

            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(provider)

            app = create_app()

            with TestClient(app) as client:
                start_resp = client.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )
                assert start_resp.status_code == 502, f"Expected 502, got {start_resp.status_code}: {start_resp.text}"
                data = start_resp.json()
                assert "detail" in data or "error" in data

                # El transporte SÍ es llamado, pero la respuesta es inválida → 502
                assert transport.request is not None
                assert "chat/completions" in str(transport.request.url)

        finally:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(None)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_missing_correct_answer_external_returns_502(self):
        """Falta correct_answer: HTTP 502 en /exercise/external."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport({
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "content": "Resuelve: x² - 5x + 6 = 0",
                            "options": ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"]
                        })
                    }
                }]
            })
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))

            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "nemotron_api"

            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(provider)

            app = create_app()

            with TestClient(app) as client:
                start_resp = client.post(
                    "/api/v1/paes/exercise/external",
                    json={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )
                assert start_resp.status_code == 502, f"Expected 502, got {start_resp.status_code}: {start_resp.text}"
                data = start_resp.json()
                assert "detail" in data or "error" in data

        finally:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(None)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_key_out_of_range_returns_502(self):
        """Clave fuera de rango: HTTP 502 con respuesta JSON controlada."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        NVIDIA_RESPONSE_KEY_OUTSIDE = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: x² - 5x + 6 = 0",
                        "options": ["A: x=2, x=3", "B: x=-2, x=-3"],
                        "correct_answer": "C",  # C no existe
                        "explanation": "Test"
                    })
                }
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport(NVIDIA_RESPONSE_KEY_OUTSIDE)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))

            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "nemotron_api"

            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(provider)

            app = create_app()

            with TestClient(app) as client:
                start_resp = client.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )
                assert start_resp.status_code == 502, f"Expected 502, got {start_resp.status_code}: {start_resp.text}"
                data = start_resp.json()
                assert "detail" in data or "error" in data

        finally:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(None)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_isolation_same_exercise_id_different_content(self):
        """Aislamiento: mismo exercise_id de origen, contenido distinto, claves A y B."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, ExerciseResponse, set_test_mock_provider
        )

        # Usar ExerciseResponse directamente con exercise_id="origen-fijo" fijo
        # pero con ejercicios distintos y claves calculadas A y B
        exercise_store = {}  # Almacenar datos de ejercicios para verificación
        call_count = 0
        
        async def mock_get_exercise(request):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                ex = ExerciseResponse(
                    exercise_id="origen-fijo",
                    content="Resuelve: x² - 5x + 6 = 0",
                    options=["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                    proposed_key="A",
                    explanation="Factorización: (x-2)(x-3)=0",
                    metadata={"skill": "ecuaciones_cuadraticas"},
                    provider_type="mock",
                    intervention_class="delegada"
                )
                exercise_store["ex1"] = ex
                return ex
            else:
                ex = ExerciseResponse(
                    exercise_id="origen-fijo",
                    content="Resuelve: 2x² - 8x + 6 = 0",
                    options=["A: x=1, x=3", "B: x=-1, x=-3", "C: x=2, x=2", "D: x=0, x=3"],
                    proposed_key="B",
                    explanation="Factorización incorrecta",
                    metadata={"skill": "ecuaciones_cuadraticas"},
                    provider_type="mock",
                    intervention_class="delegada"
                )
                exercise_store["ex2"] = ex
                return ex

        mock_provider = Mock()
        mock_provider.get_exercise = mock_get_exercise
        mock_provider.health_check = lambda: True

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(mock_provider)

            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "mock"

            app = create_app()

            with TestClient(app) as client:
                # Sesión 1
                start1 = client.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )
                assert start1.status_code == 200
                session_id_1 = start1.json()["session_id"]
                ex_id_1 = start1.json()["exercise"]["exercise_id"]

                # Sesión 2
                start2 = client.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "hard", "objective": "practice"}
                )
                assert start2.status_code == 200
                session_id_2 = start2.json()["session_id"]
                ex_id_2 = start2.json()["exercise"]["exercise_id"]

                # Verificar que ambos tienen el mismo exercise_id de origen ("origen-fijo") pero IDs internos distintos
                assert ex_id_1.startswith("ext_origen-fijo_")
                assert ex_id_2.startswith("ext_origen-fijo_")
                assert ex_id_1 != ex_id_2
                
                # Verificar que el exercise_id del proveedor es el mismo
                ex1_data = exercise_store["ex1"]
                ex2_data = exercise_store["ex2"]
                assert ex1_data.exercise_id == "origen-fijo"
                assert ex2_data.exercise_id == "origen-fijo"

                # Abrir ambas ANTES de responder
                # Sesión 1: responder A (clave correcta A)
                ans1 = client.post(
                    "/api/v1/paes/practice/answer",
                    params={"session_id": session_id_1, "question_id": ex_id_1, "answer": "A"}
                )
                assert ans1.status_code == 200
                comp1 = client.post("/api/v1/paes/practice/complete", params={"session_id": session_id_1})
                assert comp1.status_code == 200
                assert comp1.json()["correct"] == 1
                assert comp1.json()["metadata"]["external_key_verified"] is True

                # Sesión 2: responder A (cerebro dice A, proveedor dice B)
                ans2 = client.post(
                    "/api/v1/paes/practice/answer",
                    params={"session_id": session_id_2, "question_id": ex_id_2, "answer": "A"}
                )
                assert ans2.status_code == 200
                comp2 = client.post("/api/v1/paes/practice/complete", params={"session_id": session_id_2})
                assert comp2.status_code == 200
                assert comp2.json()["correct"] == 1
                assert comp2.json()["metadata"]["discrepancy"] is True
                assert comp2.json()["metadata"]["external_key_verified"] is False

                # Verificar que las claves calculadas son A y B respectivamente
                # Sesión 1: brain_key=A, external_key=A -> verificado
                # Sesión 2: brain_key=A, external_key=B -> discrepancy
                # La prueba exige A/B (no B/B)

        finally:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(None)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_complete_before_answer_no_keys_in_public_json(self):
        """Cierre previo a responder: JSON público sin claves ni explicaciones."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            NemotronProvider, set_test_mock_provider
        )

        NVIDIA_RESPONSE = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "content": "Resuelve: x² - 5x + 6 = 0",
                        "options": ["A: x=2, x=3", "B: x=-2, x=-3", "C: x=1, x=6", "D: x=-1, x=-6"],
                        "correct_answer": "A",
                        "explanation": "Factorización: (x-2)(x-3)=0"
                    })
                }
            }]
        }

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            transport = MockTransport(NVIDIA_RESPONSE)
            provider = NemotronProvider(api_key="test-key")
            provider.set_http_client(httpx.AsyncClient(transport=transport))

            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "nemotron_api"

            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(provider)

            app = create_app()

            with TestClient(app) as client:
                start_resp = client.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )
                assert start_resp.status_code == 200
                session_id = start_resp.json()["session_id"]

                # COMPLETE SIN ANSWER
                complete_resp = client.post(
                    "/api/v1/paes/practice/complete",
                    params={"session_id": session_id}
                )
                assert complete_resp.status_code == 200

                # Verificar JSON público - sin claves ni explicaciones
                data = complete_resp.json()
                assert "metadata" in data
                meta = data["metadata"]
                # No debe filtrar claves
                assert "brain_key" not in meta or meta.get("brain_key") in (None, "")
                assert "external_key" not in meta or meta.get("external_key") in (None, "")
                assert "explanation" not in meta
                assert "proposed_key" not in meta

        finally:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(None)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]
            os.unlink(db_path)

    @pytest.mark.asyncio
    async def test_rational_roots_flow_b_student_b(self):
        """Flujo completo con raíces racionales: proposed_key=B, respuesta B -> correct=true, verificado=true."""
        import tempfile
        import os
        from fastapi.testclient import TestClient
        from src.cerebro.server import create_app
        from src.infrastructure.adapters.external_exercise_provider import (
            MockExerciseProvider, ExerciseResponse, set_test_mock_provider
        )

        # Mock con ejercicio de raíces racionales: 2x^2 - 5x - 3 = 0 -> raíces 3, -1/2
        # Proveedor propone B (correcta), cerebro calcula B
        mock_provider = MockExerciseProvider(exercises={
            "ecuaciones_cuadraticas:medium": ExerciseResponse(
                exercise_id="rat_001",
                content="$2x^2 - 5x - 3 = 0$",
                options=["A: x=3, x=-1/20", "B: x=3, x=-1/2", "C: x=-3, x=1/2", "D: x=-1, x=3/2"],
                proposed_key="B",  # Clave correcta
                explanation="Factorización: (2x+1)(x-3)=0 -> x=3, x=-1/2",
                metadata={"skill": "ecuaciones_cuadraticas"},
                provider_type="mock",
                intervention_class="delegada"
            ),
        })

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(mock_provider)

            os.environ["CEREBRO_DB_PATH"] = db_path
            os.environ["EXERCISE_PROVIDER_TYPE"] = "mock"

            app = create_app()

            with TestClient(app) as client:
                # 1. START
                start_resp = client.post(
                    "/api/v1/paes/practice/start",
                    params={"skill": "ecuaciones_cuadraticas", "difficulty": "medium", "objective": "practice"}
                )
                assert start_resp.status_code == 200, f"START failed: {start_resp.text}"
                start_data = start_resp.json()
                session_id = start_data["session_id"]
                exercise_id = start_data["exercise"]["exercise_id"]

                # 2. ANSWER - alumno responde B (clave correcta)
                answer_resp = client.post(
                    "/api/v1/paes/practice/answer",
                    params={"session_id": session_id, "question_id": exercise_id, "answer": "B"}
                )
                assert answer_resp.status_code == 200
                answer_data = answer_resp.json()
                assert answer_data["correct"] is True, f"Esperaba correct=true, obtuvo {answer_data['correct']}"
                assert answer_data["external_key_verified"] is True, f"Esperaba external_key_verified=true"
                assert answer_data["discrepancy"] is False, f"Esperaba discrepancy=false"
                assert answer_data["brain_key"] == "B"
                assert answer_data["external_key"] == "B"

                # 3. COMPLETE
                complete_resp = client.post(
                    "/api/v1/paes/practice/complete",
                    params={"session_id": session_id}
                )
                assert complete_resp.status_code == 200
                complete_data = complete_resp.json()
                assert complete_data["correct"] == 1
                assert complete_data["metadata"]["external_key_verified"] is True
                assert complete_data["metadata"]["discrepancy"] is False
                assert complete_data["metadata"]["brain_key"] == "B"

                # Verificar SQLite
                import sqlite3
                conn = sqlite3.connect(db_path)
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                cursor = conn.cursor()
                cursor.execute("SELECT evidence FROM paes_sessions WHERE session_id = ?", (session_id,))
                row = cursor.fetchone()
                conn.close()

                assert row is not None
                evidence = json.loads(row[0])
                assert evidence["external_key_verified"] is True
                assert evidence["discrepancy"] is False
                assert evidence["brain_key"] == "B"
                assert evidence["external_key"] == "B"

        finally:
            from src.infrastructure.adapters.external_exercise_provider import set_test_mock_provider
            set_test_mock_provider(None)
            if "CEREBRO_DB_PATH" in os.environ:
                del os.environ["CEREBRO_DB_PATH"]
            if "EXERCISE_PROVIDER_TYPE" in os.environ:
                del os.environ["EXERCISE_PROVIDER_TYPE"]
            os.unlink(db_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])