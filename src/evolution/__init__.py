"""
Módulo de Evolución - Experiment Framework y Motor Genético
Fase 3: Ciencia y Evolución (§25, §23.6, §23.9)
"""

from .experiment import (
    Experiment, ExperimentProtocol, ExperimentResult, ExperimentStatus,
    ExperimentRunner, create_experiment
)
from .competition import (
    ChampionChallengerEvolution, EvolutionCompetitor, EvolutionResult,
    run_evolution_cycle
)
from .shadow_mode import ShadowModeRunner, ShadowModeConfig, ShadowModeResult
from .validation import ReservedBankValidator, ValidationResult, ValidationConfig
from .promotion import (
    PromotionManager, PromotionDecision, PromotionConfig, RollbackManager,
    RollbackAction, RollbackReason, create_promotion_config
)
from .baseline import BaselineComparator, ComparisonResult, ComparisonConfig
from .metrics import EvolutionMetrics, EvolutionSnapshot, MetricVector

__all__ = [
    # Experiment
    "Experiment", "ExperimentProtocol", "ExperimentResult", "ExperimentStatus",
    "ExperimentRunner", "create_experiment",
    # Competition
    "ChampionChallengerEvolution", "EvolutionCompetitor", "EvolutionResult",
    "run_evolution_cycle",
    # Shadow Mode
    "ShadowModeRunner", "ShadowModeConfig", "ShadowModeResult",
    # Validation
    "ReservedBankValidator", "ValidationResult", "ValidationConfig",
    # Promotion
    "PromotionManager", "PromotionDecision", "PromotionConfig", "RollbackManager",
    "RollbackAction", "RollbackReason", "create_promotion_config",
    # Baseline
    "BaselineComparator", "ComparisonResult", "ComparisonConfig",
    # Metrics
    "EvolutionMetrics", "EvolutionSnapshot", "MetricVector",
]