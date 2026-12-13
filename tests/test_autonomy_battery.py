"""
Test de Batería de Autonomía Estricta (§17, §23.9).
Ejecuta batería estructurada con TODOS los LLM desactivados.
Mide autonomía estricta A = N_autónomas / N_totales.
"""

import sys
import pytest
sys.path.insert(0, "src")

from cerebro import CerebroArtificial, BrainConfig
from interface.base import ResolutionClass
from interface.classifier import ResolutionClassifier
from interface.ollama import OllamaAdapter
from interface.gemini import GeminiAdapter
from interface.nvidia import NVIDIAAdapter


class TestAutonomyBattery:
    """Tests para batería de autonomía estricta (sin LLM)."""

    @pytest.fixture
    def cerebro_no_llm(self):
        """Crea cerebro con LLM desactivados."""
        config = BrainConfig(
            db_path="/tmp/test_autonomy.db",
            enable_llm_adapters=False  # Clave: desactivar LLM
        )
        cerebro = CerebroArtificial(config)
        cerebro.initialize()
        return cerebro

    @pytest.fixture
    def classifier(self):
        from interface.classifier import ResolutionClassifier
        return ResolutionClassifier()

    def test_autonomous_arithmetic(self, cerebro_no_llm):
        """Test resolución aritmética autónoma."""
        problem = {"type": "arithmetic", "expression": "2 + 3 * 4"}
        result = cerebro_no_llm.solve_autonomous(problem)
        
        assert result.success is True
        assert result.conclusion == 14
        assert result.method.value == "deduction"
        assert result.confidence == 1.0

    def test_autonomous_logic(self, cerebro_no_llm):
        """Test deducción lógica autónoma."""
        # Usar regla callable para modus ponens
        def modus_ponens(facts):
            new_facts = set()
            if "A → B" in facts and "A" in facts:
                new_facts.add("B")
            return new_facts
        
        problem = {
            "type": "logic",
            "premises": ["A → B", "A"],
            "rules": [modus_ponens]
        }
        result = cerebro_no_llm.solve_autonomous(problem)
        
        assert result.success is True
        assert "B" in result.conclusion

    def test_autonomous_search(self, cerebro_no_llm):
        """Test búsqueda A* autónoma."""
        problem = {
            "type": "search",
            "start": "A",
            "goal": "D",
            "neighbors_fn": lambda n: {"A": ["B", "C"], "B": ["D"], "C": ["D"]}.get(n, []),
            "heuristic_fn": lambda n, g: 0
        }
        result = cerebro_no_llm.solve_autonomous(problem)
        
        assert result.success is True
        assert "D" in str(result.conclusion)

    def test_autonomous_probabilistic(self, cerebro_no_llm):
        """Test inferencia bayesiana autónoma."""
        problem = {
            "type": "probabilistic",
            "prior": 0.01,
            "likelihood": 0.9,
            "evidence": 0.05
        }
        result = cerebro_no_llm.solve_autonomous(problem)
        
        assert result.success is True
        assert 0 < result.conclusion < 1

    def test_autonomous_constraint(self, cerebro_no_llm):
        """Test verificación de restricciones autónoma."""
        # Skip if z3 not installed
        try:
            import z3
        except ImportError:
            pytest.skip("z3-solver no instalado")
            
        problem = {
            "type": "constraint",
            "constraints": ["x > 0", "x < 10", "x % 2 == 0"],
            "variables": {"x": 4}
        }
        result = cerebro_no_llm.solve_autonomous(problem)
        
        assert result.success is True

    def test_autonomy_rate_calculation(self, cerebro_no_llm):
        """Verifica cálculo de tasa de autonomía A = N_autónomas / N_totales."""
        # Ejecutar varios problemas autónomos
        def modus_ponens(facts):
            new_facts = set()
            if "A → B" in facts and "A" in facts:
                new_facts.add("B")
            return new_facts
        
        def disjunctive_syllogism(facts):
            new_facts = set()
            if "A ∨ B" in facts and "¬A" in facts:
                new_facts.add("B")
            return new_facts
        
        problems = [
            {"type": "arithmetic", "expression": "2 + 2"},
            {"type": "arithmetic", "expression": "10 / 2"},
            {"type": "logic", "premises": ["A → B", "A"], "rules": [modus_ponens]},
            {"type": "search", "start": "S", "goal": "G", "neighbors_fn": lambda n: {"S": ["G"]}.get(n, [])},
        ]
        
        for p in problems:
            cerebro_no_llm.solve_autonomous(p)
        
        # Verificar métricas
        assert cerebro_no_llm.session_metrics["total_attempts"] == 4
        assert cerebro_no_llm.session_metrics["autonomous_count"] == 4
        assert cerebro_no_llm.session_metrics["mediated_count"] == 0
        assert cerebro_no_llm.session_metrics["assisted_count"] == 0
        assert cerebro_no_llm.session_metrics["delegated_count"] == 0
        
        autonomy_rate = cerebro_no_llm.get_autonomy_rate()
        assert autonomy_rate == 1.0  # 100% autonomía

    def test_resolution_distribution(self, cerebro_no_llm):
        """Verifica distribución de las 4 clases de resolución."""
        # Ejecutar los mismos problemas que test_autonomy_rate_calculation
        problems = [
            {"type": "arithmetic", "expression": "2 + 2"},
            {"type": "arithmetic", "expression": "10 / 2"},
            {"type": "logic", "premises": ["A → B", "A"], "rules": [lambda f: {"B"} if "A → B" in f and "A" in f else set()]},
            {"type": "search", "start": "S", "goal": "G", "neighbors_fn": lambda n: {"S": ["G"]}.get(n, [])},
        ]
        
        for p in problems:
            cerebro_no_llm.solve_autonomous(p)
        
        dist = cerebro_no_llm.get_resolution_distribution()
        
        assert dist["autonomous"] == 4
        assert dist["linguistic_mediated"] == 0
        assert dist["assisted"] == 0
        assert dist["delegated"] == 0
        assert dist["unclassifiable"] == 0
        assert dist["total"] == 4


class TestResolutionClassifier:
    """Tests para el clasificador de resoluciones."""

    @pytest.fixture
    def classifier(self):
        from interface.classifier import ResolutionClassifier
        return ResolutionClassifier()

    def test_classify_autonomous_phase(self, classifier):
        from interface.base import LLMInteraction
        interaction = LLMInteraction(
            phases=[{"type": "reasoning", "llm_role": "none", "llm_involved": False}]
        )
        assert classifier.classify(interaction) == ResolutionClass.AUTONOMOUS

    def test_classify_delegated_phase(self, classifier):
        from interface.base import LLMInteraction
        interaction = LLMInteraction(
            phases=[{"type": "solve", "llm_role": "solve", "llm_involved": True}]
        )
        assert classifier.classify(interaction) == ResolutionClass.DELEGATED

    def test_classify_assisted_phase(self, classifier):
        from interface.base import LLMInteraction
        interaction = LLMInteraction(
            phases=[{"type": "hint", "llm_role": "hint", "llm_involved": True}]
        )
        assert classifier.classify(interaction) == ResolutionClass.ASSISTED

    def test_classify_linguistic_mediated_phase(self, classifier):
        from interface.base import LLMInteraction
        interaction = LLMInteraction(
            phases=[{"type": "format", "llm_role": "format", "llm_involved": True}]
        )
        assert classifier.classify(interaction) == ResolutionClass.LINGUISTIC_MEDIATED

    def test_classify_by_content_indicators(self, classifier):
        from interface.base import LLMInteraction
        interaction = LLMInteraction(
            phases=[{"type": "solve", "content": "aquí está la solución: 42", "llm_involved": True}]
        )
        assert classifier.classify(interaction) == ResolutionClass.DELEGATED

    def test_dependency_metrics(self, classifier):
        from interface.base import LLMInteraction
        
        interactions = [
            LLMInteraction(phases=[{"type": "reasoning", "llm_role": "none", "llm_involved": False}]),
            LLMInteraction(phases=[{"type": "solve", "llm_role": "solve", "llm_involved": True}]),
            LLMInteraction(phases=[{"type": "hint", "llm_role": "hint", "llm_involved": True}]),
            LLMInteraction(phases=[{"type": "format", "llm_role": "format", "llm_involved": True}]),
        ]
        
        metrics = classifier.get_dependency_metrics(interactions)
        
        assert metrics["total_interactions"] == 4
        assert metrics["distribution"]["autonomous"] == 1
        assert metrics["distribution"]["delegated"] == 1
        assert metrics["distribution"]["assisted"] == 1
        assert metrics["dependency_score"] == 0.75  # 3/4 no autónomas
        assert metrics["quality_score"] == 0.7  # (1*1 + 1*0.4 + 1*0.6 + 1*0.8) / 4


class TestAdaptersMetrics:
    """Tests para métricas de adaptadores LLM."""

    def test_ollama_adapter_metrics(self):
        """Test métricas por clase de resolución en OllamaAdapter."""
        adapter = OllamaAdapter(model="qwen2.5:1.5b")
        
        # Verificar estructura de métricas
        metrics = adapter.get_metrics_by_class()
        for cls in ["autonomous", "linguistic_mediated", "assisted", "delegated", "unclassifiable"]:
            assert cls in metrics
            assert "count" in metrics[cls]
            assert "accuracy" in metrics[cls]
            assert "avg_latency_ms" in metrics[cls]
            assert "avg_tokens" in metrics[cls]
            assert "avg_cost" in metrics[cls]

    def test_ollama_dependency_score(self):
        """Test score de dependencia (debe ser 0 para adaptador sin uso)."""
        adapter = OllamaAdapter(model="qwen2.5:1.5b")
        assert adapter.get_dependency_score() == 0.0

    def test_ollama_quality_score(self):
        """Test score de calidad (debe ser 0 para adaptador sin uso)."""
        adapter = OllamaAdapter(model="qwen2.5:1.5b")
        assert adapter.get_quality_score() == 0.0

    def test_gemini_adapter_metrics(self):
        """Test métricas por clase en GeminiAdapter."""
        adapter = GeminiAdapter(model="gemini-1.5-flash")
        metrics = adapter.get_metrics_by_class()
        for cls in ["autonomous", "linguistic_mediated", "assisted", "delegated", "unclassifiable"]:
            assert cls in metrics

    def test_nvidia_adapter_metrics(self):
        """Test métricas por clase en NVIDIAAdapter."""
        adapter = NVIDIAAdapter(model="nemotron-3-ultra")
        metrics = adapter.get_metrics_by_class()
        for cls in ["autonomous", "linguistic_mediated", "assisted", "delegated", "unclassifiable"]:
            assert cls in metrics


class TestAutonomyBatteryIntegration:
    """Test de integración completa de la batería de autonomía."""

    def test_full_autonomy_battery(self):
        """Ejecuta batería completa de autonomía estricta."""
        config = BrainConfig(
            db_path="/tmp/test_autonomy_battery.db",
            enable_llm_adapters=False
        )
        cerebro = CerebroArtificial(config)
        cerebro.initialize()
        
        # Ejecutar batería completa
        problems = [
            # Aritmética
            {"type": "arithmetic", "expression": "1 + 1"},
            {"type": "arithmetic", "expression": "2 * 3"},
            {"type": "arithmetic", "expression": "10 / 2"},
            # Lógica
            {"type": "logic", "premises": ["A → B", "A"], "rules": [lambda f: {"B"} if "A → B" in f and "A" in f else set()]},
            {"type": "logic", "premises": ["A ∨ B", "¬A"], "rules": [lambda f: {"B"} if "A ∨ B" in f and "¬A" in f else set()]},
            # Búsqueda
            {"type": "search", "start": "A", "goal": "C", "neighbors_fn": lambda n: {"A": ["B"], "B": ["C"]}.get(n, [])},
            # Probabilístico
            {"type": "probabilistic", "prior": 0.5, "likelihood": 0.8, "evidence": 0.4},
            # Restricciones (solo si z3 está disponible)
            {"type": "constraint", "constraints": ["x > 0", "x < 10"], "variables": {"x": 5}} if "z3" in sys.modules else None,
        ]
        
        # Filtrar None (tests que requieren z3 no instalado)
        problems = [p for p in problems if p is not None]
        
        for p in problems:
            result = cerebro.solve_autonomous(p)
            assert result.success, f"Falló: {p}"
        
        # Verificar métricas finales (7 porque constraint se salta si no hay z3)
        assert cerebro.session_metrics["total_attempts"] == 7
        assert cerebro.session_metrics["autonomous_count"] == 7
        assert cerebro.session_metrics["mediated_count"] == 0
        assert cerebro.session_metrics["assisted_count"] == 0
        assert cerebro.session_metrics["delegated_count"] == 0
        
        autonomy_rate = cerebro.get_autonomy_rate()
        assert autonomy_rate == 1.0
        
        dist = cerebro.get_resolution_distribution()
        assert dist["autonomous"] == 7
        assert dist["total"] == 7
        
        cerebro.save_state()
        print("✅ Batería de autonomía estricta completada: A = 1.0")


class TestLLMEnabledComparison:
    """Tests comparativos con LLM habilitado vs deshabilitado."""

    def test_autonomy_rate_with_llm_disabled(self):
        """Verifica autonomía 100% con LLM deshabilitado."""
        config = BrainConfig(db_path="/tmp/test_no_llm.db", enable_llm_adapters=False)
        cerebro = CerebroArtificial(config)
        cerebro.initialize()
        
        cerebro.solve_autonomous({"type": "arithmetic", "expression": "2 + 2"})
        assert cerebro.get_autonomy_rate() == 1.0

    def test_autonomy_metrics_structure(self):
        """Verifica estructura de métricas de autonomía."""
        config = BrainConfig(db_path="/tmp/test_metrics.db", enable_llm_adapters=False)
        cerebro = CerebroArtificial(config)
        cerebro.initialize()
        
        cerebro.solve_autonomous({"type": "arithmetic", "expression": "1 + 1"})
        
        dist = cerebro.get_resolution_distribution()
        assert "autonomous" in dist
        assert "linguistic_mediated" in dist
        assert "assisted" in dist
        assert "delegated" in dist
        assert "unclassifiable" in dist
        assert "total" in dist
        
        autonomy_rate = cerebro.get_autonomy_rate()
        assert isinstance(autonomy_rate, float)
        assert 0.0 <= autonomy_rate <= 1.0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
