"""
Tests para adaptadores LLM (Etapa 6).
"""

import pytest
import sys
import os
sys.path.insert(0, "src")

from interface import (
    LLMAdapter, ResolutionClass, LLMInteraction, StructuredInput, StructuredOutput,
    ResolutionClassifier,
    OllamaAdapter, NVIDIAAdapter, GeminiAdapter, OpenAIAdapter, AnthropicAdapter,
    LLMAdapterManager, AdapterConfig, AdapterMetrics, AdapterStatus,
    RateLimiter, CircuitBreaker, create_adapter_manager,
)


class TestResolutionClass:
    """Tests para enum ResolutionClass."""

    def test_values(self):
        assert ResolutionClass.AUTONOMOUS.value == "autonomous"
        assert ResolutionClass.LINGUISTIC_MEDIATED.value == "linguistic_mediated"
        assert ResolutionClass.ASSISTED.value == "assisted"
        assert ResolutionClass.DELEGATED.value == "delegated"
        assert ResolutionClass.UNCLASSIFIABLE.value == "unclassifiable"


class TestResolutionClassifier:
    """Tests para ResolutionClassifier."""

    def test_classify_autonomous(self):
        """Test clasificación autónoma (sin LLM)."""
        classifier = ResolutionClassifier()
        interaction = LLMInteraction(
            phases=[{"type": "reasoning", "llm_role": "none", "llm_involved": False}]
        )
        assert classifier.classify(interaction) == ResolutionClass.AUTONOMOUS

    def test_classify_delegated(self):
        """Test clasificación delegada (LLM produce solución)."""
        classifier = ResolutionClassifier()
        interaction = LLMInteraction(
            phases=[{"type": "solve", "llm_role": "solve", "llm_involved": True, "content": "La solución es 42"}]
        )
        assert classifier.classify(interaction) == ResolutionClass.DELEGATED

    def test_classify_assisted(self):
        """Test clasificación asistida (LLM da pistas)."""
        classifier = ResolutionClassifier()
        interaction = LLMInteraction(
            phases=[{"type": "hint", "llm_role": "hint", "llm_involved": True, "content": "Pista: usa el teorema de Pitágoras"}]
        )
        assert classifier.classify(interaction) == ResolutionClass.ASSISTED

    def test_classify_linguistic_mediated(self):
        """Test clasificación mediada lingüísticamente (solo formato)."""
        classifier = ResolutionClassifier()
        interaction = LLMInteraction(
            phases=[{"type": "format", "llm_role": "format", "llm_involved": True, "content": "JSON: {...}"}]
        )
        assert classifier.classify(interaction) == ResolutionClass.LINGUISTIC_MEDIATED

    def test_hierarchy(self):
        """Test jerarquía: delegada > asistida > mediada > autónoma."""
        classifier = ResolutionClassifier()
        interaction = LLMInteraction(
            phases=[
                {"type": "reasoning", "llm_role": "none", "llm_involved": False},
                {"type": "hint", "llm_role": "hint", "llm_involved": True},
                {"type": "solve", "llm_role": "solve", "llm_involved": True},
            ]
        )
        # Debe tomar la máxima: delegada
        assert classifier.classify(interaction) == ResolutionClass.DELEGATED

    def test_content_indicators(self):
        """Test indicadores de contenido como fallback."""
        classifier = ResolutionClassifier()
        interaction = LLMInteraction(
            phases=[{"type": "unknown", "llm_role": "unknown", "llm_involved": True, "content": "Aquí está la solución completa"}]
        )
        assert classifier.classify(interaction) == ResolutionClass.DELEGATED

    def test_dependency_metrics(self):
        """Test métricas de dependencia."""
        classifier = ResolutionClassifier()
        interactions = [
            LLMInteraction(phases=[{"type": "reasoning", "llm_role": "none", "llm_involved": False}]),
            LLMInteraction(phases=[{"type": "hint", "llm_role": "hint", "llm_involved": True}]),
            LLMInteraction(phases=[{"type": "solve", "llm_role": "solve", "llm_involved": True}]),
        ]
        metrics = classifier.get_dependency_metrics(interactions)
        assert metrics["dependency_score"] == 2/3  # 2 de 3 no autónomas
        assert metrics["quality_score"] > 0
        assert metrics["total_interactions"] == 3


class TestRateLimiter:
    """Tests para RateLimiter."""

    def test_acquire_within_limit(self):
        """Test adquisición dentro de límites."""
        rl = RateLimiter(rpm=10, tpm=10000)
        assert rl.acquire(100) is True
        assert rl.acquire(100) is True

    def test_acquire_exceeds_rpm(self):
        """Test límite RPM."""
        rl = RateLimiter(rpm=2, tpm=10000)
        assert rl.acquire(100) is True
        assert rl.acquire(100) is True
        assert rl.acquire(100) is False

    def test_acquire_exceeds_tpm(self):
        """Test límite TPM."""
        rl = RateLimiter(rpm=100, tpm=500)
        assert rl.acquire(200) is True
        assert rl.acquire(200) is True
        assert rl.acquire(200) is False


class TestCircuitBreaker:
    """Tests para CircuitBreaker."""

    def test_success_resets(self):
        """Test éxito resetea contador."""
        cb = CircuitBreaker(threshold=3, timeout=60)
        cb.record_failure()
        cb.record_failure()
        cb.record_success()
        assert cb.failure_count == 0
        assert cb.state == AdapterStatus.HEALTHY

    def test_opens_after_threshold(self):
        """Test abre después de umbral."""
        cb = CircuitBreaker(threshold=3, timeout=60)
        cb.record_failure()
        cb.record_failure()
        cb.record_failure()
        assert cb.state == AdapterStatus.CIRCUIT_OPEN
        assert cb.can_execute() is False

    def test_half_open_after_timeout(self):
        """Test half-open después de timeout."""
        cb = CircuitBreaker(threshold=2, timeout=0)  # timeout 0 para test
        cb.record_failure()
        cb.record_failure()
        assert cb.state == AdapterStatus.CIRCUIT_OPEN
        # Esperar un poco
        import time
        time.sleep(0.1)
        assert cb.can_execute() is True  # Half-open
        assert cb.state == AdapterStatus.DEGRADED


class TestLLMAdapterManager:
    """Tests para LLMAdapterManager."""

    def test_creation(self):
        """Test creación del manager."""
        manager = create_adapter_manager()
        assert manager is not None
        assert len(manager.adapters) >= 5  # ollama, nvidia, gemini, openai, anthropic

    def test_sorted_adapters(self):
        """Test ordenamiento por prioridad."""
        manager = create_adapter_manager()
        sorted_names = manager.get_sorted_adapters()
        # ollama debería ser primero (prioridad 10)
        assert sorted_names[0] == "ollama"

    def test_register_adapter(self):
        """Test registro de nuevo adaptador."""
        manager = create_adapter_manager()
        config = AdapterConfig(
            name="test_adapter",
            adapter_type="ollama",
            model="test-model",
            priority=5,
        )
        assert manager.register_adapter(config) is True
        assert "test_adapter" in manager.adapters
        # Debe ser primero por prioridad
        assert manager.get_sorted_adapters()[0] == "test_adapter"

    def test_set_adapter_enabled(self):
        """Test habilitar/deshabilitar adaptador."""
        manager = create_adapter_manager()
        manager.set_adapter_enabled("ollama", False)
        assert "ollama" not in manager.get_sorted_adapters()
        manager.set_adapter_enabled("ollama", True)
        assert "ollama" in manager.get_sorted_adapters()

    def test_get_best_adapter(self):
        """Test selección del mejor adaptador."""
        manager = create_adapter_manager()
        best = manager.get_best_adapter("quality")
        assert best is not None
        assert best in manager.adapters

    def test_reset_circuit_breaker(self):
        """Test reset de circuit breaker."""
        manager = create_adapter_manager()
        manager.reset_circuit_breaker("ollama")
        # No debe lanzar error
        assert True

    def test_get_all_metrics(self):
        """Test métricas de todos los adaptadores."""
        manager = create_adapter_manager()
        metrics = manager.get_all_metrics()
        assert isinstance(metrics, dict)
        assert len(metrics) > 0


class TestAdapterConfigs:
    """Tests para configuraciones de adaptadores."""

    def test_adapter_config_creation(self):
        """Test creación de AdapterConfig."""
        config = AdapterConfig(
            name="test",
            adapter_type="ollama",
            model="test-model",
            priority=10,
            rate_limit_rpm=60,
            rate_limit_tpm=10000,
        )
        assert config.name == "test"
        assert config.priority == 10

    def test_adapter_metrics_properties(self):
        """Test propiedades calculadas de AdapterMetrics."""
        metrics = AdapterMetrics(
            adapter_name="test",
            total_calls=10,
            successful_calls=8,
            total_latency_ms=8000,
            total_cost=0.5,
        )
        assert metrics.success_rate == 0.8
        assert metrics.avg_latency_ms == 1000
        assert metrics.avg_cost == 0.0625


class TestStructuredIO:
    """Tests para entrada/salida estructurada."""

    def test_structured_input(self):
        """Test StructuredInput."""
        inp = StructuredInput(
            problem_type="arithmetic",
            data={"a": 5, "b": 3},
            constraints=["positive integers"],
            expected_output_schema={"type": "object", "required": ["result"]}
        )
        assert inp.problem_type == "arithmetic"
        assert inp.data["a"] == 5

    def test_structured_output(self):
        """Test StructuredOutput."""
        out = StructuredOutput(
            result={"result": 8},
            reasoning_trace=[{"step": "add", "a": 5, "b": 3}],
            confidence=0.95,
            verification_passed=True
        )
        assert out.result["result"] == 8
        assert out.verification_passed is True


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])