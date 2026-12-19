"""
Proveedores externos de ejercicios PAES - solo lectura, inyectados.
El cerebro decide qué ejercicio necesita; el proveedor lo genera.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum
import uuid
import time
import os
import httpx
import json


class ProviderError(Exception):
    """Excepción para errores del proveedor externo."""
    pass


class ExerciseProviderType(Enum):
    NEMOTRON_API = "nemotron_api"
    GEMINI_MCP = "gemini_mcp"
    MOCK = "mock"


@dataclass
class ExerciseRequest:
    """Solicitud al proveedor externo - solo lo necesario."""
    skill: str                      # "ecuaciones_cuadraticas"
    difficulty: str                 # "easy" | "medium" | "hard"
    objective: str                  # "diagnostic" | "practice" | "evaluation"
    format: str = "multiple_choice"


@dataclass
class ExerciseResponse:
    """Respuesta del proveedor externo."""
    exercise_id: str                # UUID del proveedor
    content: str                    # Enunciado (LaTeX/Markdown)
    options: List[str]              # Para multiple_choice
    proposed_key: str               # Clave propuesta por el proveedor
    explanation: str
    provider_type: str              # "nemotron" | "gemini" | "mock"
    intervention_class: str = "delegada"
    metadata: Dict[str, Any] = field(default_factory=dict)


class ExternalExerciseProvider(ABC):
    """Interfaz para proveedores externos de ejercicios."""

    @abstractmethod
    async def get_exercise(self, request: ExerciseRequest) -> ExerciseResponse:
        """Obtiene un ejercicio del proveedor externo."""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Verifica disponibilidad del proveedor."""
        pass


class MockExerciseProvider:
    """Solo para tests - nunca en producción."""

    def __init__(self, exercises: Dict[str, Dict] = None):
        self.exercises = exercises or {}
        self.call_log = []

    async def get_exercise(self, request: 'ExerciseRequest') -> 'ExerciseResponse':
        self.call_log.append(request)
        key = f"{request.skill}:{request.difficulty}"
        if key in self.exercises:
            ex = self.exercises[key]
            if isinstance(ex, dict):
                return ExerciseResponse(**ex)
            return ex
        # Default mock
        return ExerciseResponse(
            exercise_id=f"mock_{uuid.uuid4().hex[:8]}",
            content=f"Ejercicio mock para {request.skill} ({request.difficulty})",
            options=["A", "B", "C", "D"],
            proposed_key="A",
            explanation="Explicación mock",
            metadata={"mock": True},
            provider_type="mock",
            intervention_class="delegada"
        )

    async def health_check(self) -> bool:
        return True


class NemotronProvider:
    """Proveedor Nemotron vía API HTTP."""

    def __init__(self, api_key: str, base_url: str = "https://integrate.api.nvidia.com/v1", http_client: httpx.AsyncClient = None):
        self.api_key = api_key
        self.base_url = base_url
        self._http_client = http_client

    async def get_exercise(self, request: 'ExerciseRequest') -> ExerciseResponse:
        prompt = self._build_prompt(request)

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "nvidia/nemotron-3-ultra-550b-a55b",
            "messages": [
                {"role": "system", "content": "Eres un generador de ejercicios PAES. Responde SOLO con JSON válido."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
            "max_tokens": 1000,
            "stream": False
        }

        # Usar cliente inyectado o crear uno temporal
        client = self._http_client
        owns_client = False
        if client is None:
            client = httpx.AsyncClient(timeout=30.0)
            owns_client = True

        try:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload
            )
            response.raise_for_status()
            data = response.json()

            content = data["choices"][0]["message"]["content"]
            try:
                parsed = json.loads(content)

                # Validar campos requeridos
                if "content" not in parsed or "options" not in parsed:
                    raise ValueError("Campos requeridos faltantes: content, options")

                options = parsed.get("options", [])
                if not isinstance(options, list) or len(options) == 0:
                    raise ValueError("Options debe ser una lista no vacía")

                # Exigir correct_answer explícito (sin default)
                if "correct_answer" not in parsed:
                    raise ValueError("Campo requerido faltante: correct_answer")
                proposed_key = parsed["correct_answer"]
                if proposed_key not in [chr(ord('A') + i) for i in range(len(options))]:
                    raise ValueError(f"Clave propuesta '{proposed_key}' fuera de opciones disponibles")

                return ExerciseResponse(
                    exercise_id=f"nemotron_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}",
                    content=parsed.get("content", ""),
                    options=options,
                    proposed_key=proposed_key,
                    explanation=parsed.get("explanation", ""),
                    metadata={"model": "nvidia/nemotron-3-ultra-550b-a55b", "skill": request.skill},
                    provider_type="nemotron_api",
                    intervention_class="delegada"
                )
            except (json.JSONDecodeError, ValueError) as e:
                # Error controlado - lanza excepción para que la capa HTTP la maneje
                raise ProviderError(f"Error en proveedor Nemotron: {str(e)}") from e
        finally:
            if owns_client:
                await client.aclose()

    def set_http_client(self, client: httpx.AsyncClient):
        """Inyecta cliente HTTP para testing."""
        self._http_client = client

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self.base_url}/models")
                return resp.status_code == 200
        except:
            return False

    def _build_prompt(self, request: 'ExerciseRequest') -> str:
        difficulty_map = {"easy": "básica", "medium": "intermedia", "hard": "avanzada"}
        diff_text = difficulty_map.get(request.difficulty, request.difficulty)

        # Constraints for verifiable quadratic equations
        if request.skill == "ecuaciones_cuadraticas":
            skill_constraints = """
RESTRICCIONES PARA ECUACIONES CUADRÁTICAS (OBLIGATORIAS):
- La ecuación debe ser de la forma: a·x² + b·x + c = 0
- a, b, c deben ser ENTEROS EXPLÍCITOS (a > 0)
- El discriminante Δ = b² - 4ac debe ser un CUADRADO PERFECTO > 0
- Esto garantiza DOS RAÍCES RACIONALES DISTINTAS
- Las opciones deben ser EXACTAMENTE 4 con formato: "A: x=r1, x=r2" (r1, r2 como fracciones o enteros)
- Solo UNA alternativa correcta
- NO usar parámetros simbólicos (como k) - todos los coeficientes NUMÉRICOS
"""
        else:
            skill_constraints = ""

        return f"""Genera UN ejercicio PAES de {request.skill} con dificultad {diff_text}.

OBJETIVO: {request.objective}
FORMATO: {request.format}
{skill_constraints}

Responde SOLO con JSON válido con esta estructura exacta:
{{
  "content": "Enunciado del ejercicio (LaTeX/Markdown)",
  "options": ["A: x=r1, x=r2", "B: x=r1, x=r2", "C: x=r1, x=r2", "D: x=r1, x=r2"],
  "correct_answer": "A",
  "explanation": "Explicación paso a paso de la solución"
}}

HABILIDAD: {request.skill}
DIFICULTAD: {diff_text}
OBJETIVO: {request.objective}"""


class GeminiMCPProvider:
    """Proveedor Gemini vía servidor MCP autorizado."""

    def __init__(self, mcp_endpoint: str, auth_token: str):
        self.mcp_endpoint = mcp_endpoint
        self.auth_token = auth_token

    async def get_exercise(self, request: 'ExerciseRequest') -> dict:
        import httpx
        import json

        prompt = self._build_prompt(request)

        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = {
                "Authorization": f"Bearer {self.auth_token}",
                "Content-Type": "application/json"
            }
            payload = {
                "method": "generate_exercise",
                "params": {
                    "skill": request.skill,
                    "difficulty": request.difficulty,
                    "objective": request.objective,
                    "format": request.format
                }
            }

            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.mcp_endpoint,
                    headers={"Authorization": f"Bearer {self.auth_token}", "Content-Type": "application/json"},
                    json=payload
                )
                response.raise_for_status()
                data = response.json()

                return {
                    "exercise_id": f"gemini_{uuid.uuid4().hex[:8]}",
                    "content": data.get("content", ""),
                    "options": data.get("options", []),
                    "proposed_key": data.get("correct_answer", "A"),
                    "explanation": data.get("explanation", ""),
                    "metadata": {"model": "gemini-1.5-flash", "skill": request.skill},
                    "provider_type": "gemini_mcp",
                    "intervention_class": "delegada"
                }

    async def health_check(self) -> bool:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self.mcp_endpoint}/health", timeout=5.0)
                return resp.status_code == 200
        except:
            return False

    def _build_prompt(self, request: 'ExerciseRequest') -> str:
        return f"Genera ejercicio PAES: {request.skill}, dificultad {request.difficulty}, objetivo {request.objective}"


class ExerciseProviderFactory:
    """Factory para crear proveedores según configuración."""

    _registry = {}

    @classmethod
    def register(cls, provider_type: str, provider_class):
        cls._registry[provider_type] = provider_class

    @classmethod
    def create(cls, provider_type: str, **kwargs):
        if provider_type not in cls._registry:
            # Default a mock para desarrollo
            return MockExerciseProvider()
        return cls._registry[provider_type](**kwargs)

    @classmethod
    def create_from_env(cls) -> 'ExternalExerciseProvider':
        """Crea proveedor desde variables de entorno."""
        # Permitir inyección de mock para tests
        test_mock = get_test_mock_provider()
        if test_mock is not None:
            return test_mock

        provider_type = os.getenv("EXERCISE_PROVIDER_TYPE", "mock")

        if provider_type == "nemotron_api":
            api_key = os.getenv("NVIDIA_API_KEY")
            if not api_key:
                raise ValueError("NVIDIA_API_KEY requerido para nemotron_api")
            return NemotronProvider(api_key=api_key)

        elif provider_type == "gemini_mcp":
            endpoint = os.getenv("GEMINI_MCP_ENDPOINT")
            token = os.getenv("GEMINI_MCP_TOKEN")
            if not endpoint or not token:
                raise ValueError("GEMINI_MCP_ENDPOINT y GEMINI_MCP_TOKEN requeridos")
            return GeminiMCPProvider(mcp_endpoint=endpoint, auth_token=token)

        # Default: mock
        return MockExerciseProvider()


# Registrar proveedores
ExerciseProviderFactory.register("mock", MockExerciseProvider)
ExerciseProviderFactory.register("nemotron_api", NemotronProvider)
ExerciseProviderFactory.register("gemini_mcp", GeminiMCPProvider)

# Para tipado
from typing import TYPE_CHECKING
if __import__("sys").modules[__name__]:
    from src.infrastructure.adapters.external_exercise_provider import ExerciseRequest, ExerciseResponse

# Variable global para inyectar mock en tests
_test_mock_provider = None


def set_test_mock_provider(provider):
    """Inyecta un proveedor mock para tests."""
    global _test_mock_provider
    _test_mock_provider = provider


def get_test_mock_provider():
    """Obtiene el proveedor mock inyectado para tests."""
    return _test_mock_provider