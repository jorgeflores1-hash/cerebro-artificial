"""
Gestor unificado de adaptadores LLM con fallback, rate limiting y circuit breaker.
Basado en §17, §23.10 - Adaptadores auxiliares y métricas.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import threading
import json
import logging
from collections import deque
from pathlib import Path

from .base import LLMAdapter, LLMInteraction, ResolutionClass, StructuredInput, StructuredOutput
from .classifier import ResolutionClassifier

logger = logging.getLogger(__name__)


class AdapterStatus(Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    CIRCUIT_OPEN = "circuit_open"


@dataclass
class AdapterConfig:
    """Configuración de un adaptador individual."""
    name: str
    adapter_type: str  # ollama, nvidia, gemini, openai, anthropic
    model: str
    enabled: bool = True
    priority: int = 100  # Menor = mayor prioridad
    api_key: str = ""
    base_url: str = ""
    extra_params: Dict = field(default_factory=dict)
    rate_limit_rpm: int = 60  # Requests per minute
    rate_limit_tpm: int = 100000  # Tokens per minute
    circuit_breaker_threshold: int = 5  # Errores consecutivos para abrir circuito
    circuit_breaker_timeout: int = 60  # Segundos antes de reintentar
    timeout_seconds: int = 60
    max_retries: int = 3


@dataclass
class AdapterMetrics:
    """Métricas agregadas de un adaptador."""
    adapter_name: str
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    consecutive_errors: int = 0
    total_latency_ms: int = 0
    total_tokens: int = 0
    total_cost: float = 0.0
    last_call_time: float = 0
    last_error: str = ""
    status: AdapterStatus = AdapterStatus.HEALTHY
    circuit_open_time: float = 0

    @property
    def success_rate(self) -> float:
        if self.total_calls == 0:
            return 1.0
        return self.successful_calls / self.total_calls

    @property
    def avg_latency_ms(self) -> float:
        if self.successful_calls == 0:
            return 0.0
        return self.total_latency_ms / self.successful_calls

    @property
    def avg_cost(self) -> float:
        if self.successful_calls == 0:
            return 0.0
        return self.total_cost / self.successful_calls


class RateLimiter:
    """Rate limiter token bucket por adaptador."""

    def __init__(self, rpm: int, tpm: int):
        self.rpm = rpm
        self.tpm = tpm
        self.request_times: deque = deque()
        self.token_usage: deque = deque()
        self._lock = threading.Lock()

    def acquire(self, estimated_tokens: int = 1000) -> bool:
        """Intenta adquirir permiso para una request."""
        with self._lock:
            now = time.time()
            minute_ago = now - 60

            # Limpiar requests antiguas
            while self.request_times and self.request_times[0] < minute_ago:
                self.request_times.popleft()
            while self.token_usage and self.token_usage[0][0] < minute_ago:
                self.token_usage.popleft()

            # Verificar límites
            if len(self.request_times) >= self.rpm:
                return False

            current_tokens = sum(t[1] for t in self.token_usage)
            if current_tokens + estimated_tokens > self.tpm:
                return False

            # Registrar request
            self.request_times.append(now)
            self.token_usage.append((now, estimated_tokens))
            return True

    def wait_for_slot(self, estimated_tokens: int = 1000, max_wait: int = 60) -> bool:
        """Espera hasta que haya espacio disponible."""
        start = time.time()
        while time.time() - start < max_wait:
            if self.acquire(estimated_tokens):
                return True
            time.sleep(0.5)
        return False


class CircuitBreaker:
    """Circuit breaker para adaptadores."""

    def __init__(self, threshold: int = 5, timeout: int = 60):
        self.threshold = threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time = 0
        self.state = AdapterStatus.HEALTHY
        self._lock = threading.Lock()

    def record_success(self):
        with self._lock:
            self.failure_count = 0
            self.state = AdapterStatus.HEALTHY

    def record_failure(self):
        with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()
            if self.failure_count >= self.threshold:
                self.state = AdapterStatus.CIRCUIT_OPEN

    def can_execute(self) -> bool:
        with self._lock:
            if self.state == AdapterStatus.CIRCUIT_OPEN:
                if time.time() - self.last_failure_time > self.timeout:
                    # Half-open: permitir un intento
                    self.state = AdapterStatus.DEGRADED
                    return True
                return False
            return True

    def reset(self):
        with self._lock:
            self.failure_count = 0
            self.state = AdapterStatus.HEALTHY


class LLMAdapterManager:
    """
    Gestor unificado de adaptadores LLM con:
    - Fallback automático por prioridad
    - Rate limiting (RPM/TPM)
    - Circuit breaker
    - Clasificación de resoluciones
    - Métricas agregadas por adaptador y clase
    - Configuración desde YAML/JSON
    """

    def __init__(self, config_file: str = None):
        self.adapters: Dict[str, LLMAdapter] = {}
        self.configs: Dict[str, AdapterConfig] = {}
        self.metrics: Dict[str, AdapterMetrics] = {}
        self.rate_limiters: Dict[str, RateLimiter] = {}
        self.circuit_breakers: Dict[str, CircuitBreaker] = {}
        self.classifier = ResolutionClassifier()
        self._lock = threading.Lock()

        # Cargar configuración si existe
        if config_file and Path(config_file).exists():
            self.load_config(config_file)

        # Registrar adaptadores por defecto (si no hay config)
        if not self.adapters:
            self._register_default_adapters()

    def _register_default_adapters(self):
        """Registra adaptadores por defecto desde variables de entorno."""
        # Ollama (local, sin API key)
        self.register_adapter(AdapterConfig(
            name="ollama",
            adapter_type="ollama",
            model="qwen2.5:1.5b",
            priority=10,
            base_url="http://localhost:11434",
            rate_limit_rpm=1000,  # Local, sin límite real
            rate_limit_tpm=1000000,
        ))

        # NVIDIA
        self.register_adapter(AdapterConfig(
            name="nvidia",
            adapter_type="nvidia",
            model="nemotron-3-ultra",
            priority=20,
            api_key="",
            base_url="https://integrate.api.nvidia.com/v1",
        ))

        # Gemini
        self.register_adapter(AdapterConfig(
            name="gemini",
            adapter_type="gemini",
            model="gemini-1.5-flash",
            priority=30,
            api_key="",
        ))

        # OpenAI
        self.register_adapter(AdapterConfig(
            name="openai",
            adapter_type="openai",
            model="gpt-4o-mini",
            priority=40,
            api_key="",
        ))

        # Anthropic
        self.register_adapter(AdapterConfig(
            name="anthropic",
            adapter_type="anthropic",
            model="claude-3-5-sonnet-20241022",
            priority=50,
            api_key="",
        ))

    def load_config(self, config_file: str):
        """Carga configuración desde YAML/JSON."""
        path = Path(config_file)
        with open(path) as f:
            if path.suffix in [".yaml", ".yml"]:
                import yaml
                data = yaml.safe_load(f)
            else:
                data = json.load(f)

        for adapter_data in data.get("adapters", []):
            config = AdapterConfig(**adapter_data)
            self.configs[config.name] = config
            self._create_adapter(config)

    def save_config(self, config_file: str):
        """Guarda configuración actual a YAML/JSON."""
        data = {"adapters": [self._config_to_dict(c) for c in self.configs.values()]}
        path = Path(config_file)
        with open(path, "w") as f:
            if path.suffix in [".yaml", ".yml"]:
                import yaml
                yaml.dump(data, f)
            else:
                json.dump(data, f, indent=2)

    def _config_to_dict(self, config: AdapterConfig) -> Dict:
        return {
            "name": config.name,
            "adapter_type": config.adapter_type,
            "model": config.model,
            "enabled": config.enabled,
            "priority": config.priority,
            "api_key": config.api_key,
            "base_url": config.base_url,
            "extra_params": config.extra_params,
            "rate_limit_rpm": config.rate_limit_rpm,
            "rate_limit_tpm": config.rate_limit_tpm,
            "circuit_breaker_threshold": config.circuit_breaker_threshold,
            "circuit_breaker_timeout": config.circuit_breaker_timeout,
            "timeout_seconds": config.timeout_seconds,
            "max_retries": config.max_retries,
        }

    def register_adapter(self, config: AdapterConfig) -> bool:
        """Registra un nuevo adaptador."""
        self.configs[config.name] = config
        return self._create_adapter(config)

    def _create_adapter(self, config: AdapterConfig) -> bool:
        """Crea instancia del adaptador según tipo."""
        try:
            if config.adapter_type == "ollama":
                from .ollama import OllamaAdapter
                adapter = OllamaAdapter(config.model, config.base_url)
            elif config.adapter_type == "nvidia":
                from .nvidia import NVIDIAAdapter
                adapter = NVIDIAAdapter(config.model, config.api_key, config.base_url)
            elif config.adapter_type == "gemini":
                from .gemini import GeminiAdapter
                adapter = GeminiAdapter(config.model, config.api_key,
                                        config.extra_params.get("use_vertex", False),
                                        config.extra_params.get("project"),
                                        config.extra_params.get("location", "us-central1"))
            elif config.adapter_type == "openai":
                from .openai import OpenAIAdapter
                adapter = OpenAIAdapter(config.model, config.api_key, config.base_url,
                                        config.extra_params.get("organization"))
            elif config.adapter_type == "anthropic":
                from .anthropic import AnthropicAdapter
                adapter = AnthropicAdapter(config.model, config.api_key, config.base_url)
            else:
                logger.warning(f"Tipo de adaptador desconocido: {config.adapter_type}")
                return False

            self.adapters[config.name] = adapter
            self.metrics[config.name] = AdapterMetrics(adapter_name=config.name)
            self.rate_limiters[config.name] = RateLimiter(config.rate_limit_rpm, config.rate_limit_tpm)
            self.circuit_breakers[config.name] = CircuitBreaker(
                config.circuit_breaker_threshold, config.circuit_breaker_timeout)
            return True
        except Exception as e:
            logger.error(f"Error creando adaptador {config.name}: {e}")
            return False

    def unregister_adapter(self, name: str) -> bool:
        """Elimina un adaptador."""
        with self._lock:
            if name in self.adapters:
                del self.adapters[name]
                del self.metrics[name]
                del self.rate_limiters[name]
                del self.circuit_breakers[name]
                del self.configs[name]
                return True
            return False

    def get_sorted_adapters(self) -> List[str]:
        """Retorna nombres de adaptadores ordenados por prioridad."""
        enabled = [(name, self.configs[name].priority)
                   for name in self.adapters if self.configs[name].enabled]
        enabled.sort(key=lambda x: x[1])
        return [name for name, _ in enabled]

    def call(self, prompt: str, system_prompt: str = "",
             preferred_adapter: str = None,
             fallback: bool = True,
             resolution_class: ResolutionClass = None,
             **kwargs) -> Dict:
        """
        Llama a un adaptador con fallback automático.
        Args:
            prompt: Prompt a enviar
            system_prompt: System prompt opcional
            preferred_adapter: Nombre del adaptador preferido (omitir para auto)
            fallback: Si True, intenta adaptadores siguientes en caso de error
            resolution_class: Clase de resolución esperada (para métricas)
        Returns:
            Dict con content, interaction_id, adapter_used, resolution_class
        """
        adapters_to_try = self.get_sorted_adapters()

        if preferred_adapter and preferred_adapter in adapters_to_try:
            # Mover preferred al principio
            adapters_to_try.remove(preferred_adapter)
            adapters_to_try.insert(0, preferred_adapter)

        last_error = ""
        for adapter_name in adapters_to_try:
            if not self.configs[adapter_name].enabled:
                continue

            # Verificar circuit breaker
            cb = self.circuit_breakers[adapter_name]
            if not cb.can_execute():
                logger.debug(f"Circuit breaker abierto para {adapter_name}")
                continue

            # Rate limiting
            rl = self.rate_limiters[adapter_name]
            config = self.configs[adapter_name]
            if not rl.wait_for_slot(max_wait=config.timeout_seconds):
                logger.warning(f"Rate limit excedido para {adapter_name}")
                continue

            adapter = self.adapters[adapter_name]
            if not adapter.is_available():
                logger.debug(f"Adaptador {adapter_name} no disponible")
                continue

            try:
                result = adapter.call(prompt, system_prompt, **kwargs)
                if "error" in result:
                    raise Exception(result["error"])

                # Clasificar resolución
                interaction_id = result.get("interaction_id", "")
                interaction = next((i for i in adapter.interactions if i.interaction_id == interaction_id), None)

                if interaction and resolution_class:
                    interaction.resolution_class = resolution_class
                elif interaction:
                    # Auto-clasificar
                    interaction.resolution_class = self.classifier.classify(interaction)

                # Métricas
                self._record_success(adapter_name, interaction)

                return {
                    "content": result["content"],
                    "interaction_id": interaction_id,
                    "adapter_used": adapter_name,
                    "resolution_class": interaction.resolution_class.value if interaction else "unknown",
                }

            except Exception as e:
                last_error = str(e)
                self._record_failure(adapter_name, str(e))
                logger.warning(f"Error en {adapter_name}: {e}")

                if not fallback:
                    break

        return {"error": f"Todos los adaptadores fallaron. Último error: {last_error}"}

    def structured_call(self, structured_input: StructuredInput,
                        schema: Dict,
                        preferred_adapter: str = None,
                        fallback: bool = True) -> StructuredOutput:
        """Llamada estructurada con fallback."""
        adapters_to_try = self.get_sorted_adapters()

        if preferred_adapter and preferred_adapter in adapters_to_try:
            adapters_to_try.remove(preferred_adapter)
            adapters_to_try.insert(0, preferred_adapter)

        for adapter_name in adapters_to_try:
            if not self.configs[adapter_name].enabled:
                continue

            cb = self.circuit_breakers[adapter_name]
            if not cb.can_execute():
                continue

            rl = self.rate_limiters[adapter_name]
            config = self.configs[adapter_name]
            if not rl.wait_for_slot(max_wait=config.timeout_seconds):
                continue

            adapter = self.adapters[adapter_name]
            if not adapter.is_available():
                continue

            try:
                result = adapter.structured_call(structured_input, schema)
                self._record_success(adapter_name, None)
                return result
            except Exception as e:
                self._record_failure(adapter_name, str(e))
                if not fallback:
                    break

        return StructuredOutput(verification_passed=False)

    def _record_success(self, adapter_name: str, interaction: Optional[LLMInteraction]):
        with self._lock:
            m = self.metrics[adapter_name]
            m.total_calls += 1
            m.successful_calls += 1
            m.consecutive_errors = 0
            m.last_call_time = time.time()
            if interaction:
                m.total_latency_ms += interaction.latency_ms
                m.total_tokens += interaction.tokens_used
                m.total_cost += interaction.cost
            cb = self.circuit_breakers[adapter_name]
            cb.record_success()
            if cb.state == AdapterStatus.CIRCUIT_OPEN:
                cb.state = AdapterStatus.HEALTHY

    def _record_failure(self, adapter_name: str, error: str):
        with self._lock:
            m = self.metrics[adapter_name]
            m.total_calls += 1
            m.failed_calls += 1
            m.consecutive_errors += 1
            m.last_error = error
            m.last_call_time = time.time()
            cb = self.circuit_breakers[adapter_name]
            cb.record_failure()
            if cb.state == AdapterStatus.CIRCUIT_OPEN:
                m.status = AdapterStatus.CIRCUIT_OPEN
            elif m.consecutive_errors > 2:
                m.status = AdapterStatus.DEGRADED

    def get_adapter_metrics(self, adapter_name: str) -> Optional[Dict]:
        """Obtiene métricas combinadas del adaptador (propias + manager)."""
        if adapter_name not in self.adapters:
            return None

        adapter = self.adapters[adapter_name]
        manager_metrics = self.metrics[adapter_name]

        # Métricas del adaptador por clase
        adapter_metrics = adapter.get_metrics_by_class() if hasattr(adapter, "get_metrics_by_class") else {}

        return {
            "adapter": adapter_name,
            "model": adapter.model,
            "manager": {
                "total_calls": manager_metrics.total_calls,
                "successful_calls": manager_metrics.successful_calls,
                "failed_calls": manager_metrics.failed_calls,
                "success_rate": manager_metrics.success_rate,
                "avg_latency_ms": manager_metrics.avg_latency_ms,
                "avg_cost": manager_metrics.avg_cost,
                "status": manager_metrics.status.value,
                "last_error": manager_metrics.last_error,
            },
            "by_class": adapter_metrics,
            "dependency_score": adapter.get_dependency_score() if hasattr(adapter, "get_dependency_score") else 0,
            "quality_score": adapter.get_quality_score() if hasattr(adapter, "get_quality_score") else 0,
        }

    def get_all_metrics(self) -> Dict:
        """Obtiene métricas de todos los adaptadores."""
        return {name: self.get_adapter_metrics(name) for name in self.adapters}

    def get_best_adapter(self, criteria: str = "quality") -> Optional[str]:
        """
        Selecciona el mejor adaptador según criterio.
        criteria: quality, cost, latency, dependency
        """
        sorted_adapters = self.get_sorted_adapters()
        if not sorted_adapters:
            return None

        best = None
        best_score = -1

        for name in sorted_adapters:
            if not self.configs[name].enabled:
                continue
            metrics = self.get_adapter_metrics(name)
            if not metrics:
                continue

            if criteria == "quality":
                score = metrics.get("quality_score", 0)
            elif criteria == "cost":
                score = 1.0 / (metrics.get("manager", {}).get("avg_cost", 1) + 0.001)
            elif criteria == "latency":
                score = 1.0 / (metrics.get("manager", {}).get("avg_latency_ms", 1000) + 1)
            elif criteria == "dependency":
                score = 1.0 - metrics.get("dependency_score", 1)
            else:
                score = metrics.get("quality_score", 0)

            if score > best_score:
                best_score = score
                best = name

        return best

    def set_adapter_enabled(self, name: str, enabled: bool):
        """Habilita/deshabilita un adaptador."""
        if name in self.configs:
            self.configs[name].enabled = enabled
            if name in self.adapters:
                if enabled:
                    self.adapters[name].enable()
                else:
                    self.adapters[name].disable()

    def reset_circuit_breaker(self, name: str):
        """Resetea el circuit breaker de un adaptador."""
        if name in self.circuit_breakers:
            self.circuit_breakers[name].reset()
            if name in self.metrics:
                self.metrics[name].status = AdapterStatus.HEALTHY

    def get_class_distribution(self) -> Dict[str, int]:
        """Distribución global de clases de resolución."""
        all_interactions = []
        for adapter in self.adapters.values():
            all_interactions.extend(adapter.interactions)
        return self.classifier.get_class_distribution(all_interactions)

    def get_global_dependency_metrics(self) -> Dict:
        """Métricas globales de dependencia."""
        all_interactions = []
        for adapter in self.adapters.values():
            all_interactions.extend(adapter.interactions)
        return self.classifier.get_dependency_metrics(all_interactions)


def create_adapter_manager(config_file: str = None) -> LLMAdapterManager:
    """Factory para crear LLMAdapterManager."""
    return LLMAdapterManager(config_file)


if __name__ == "__main__":
    # Demo básico
    manager = create_adapter_manager()
    print("Adaptadores registrados:", list(manager.adapters.keys()))
    print("Orden por prioridad:", manager.get_sorted_adapters())

    # Test call (fallará sin API keys, pero prueba el flujo)
    result = manager.call("Di hola", fallback=True)
    print("Resultado:", result)