"""
Investigación científica autónoma (§7, §23.8).
Hipótesis, experimentos, DreamCoder-inspired.
"""

from .hypothesis import Hypothesis, HypothesisManager
from .experiment import Experiment, ExperimentRunner
from .dreamcoder import DreamCoderInspired, AbstractionLearner

__all__ = [
    "Hypothesis", "HypothesisManager",
    "Experiment", "ExperimentRunner",
    "DreamCoderInspired", "AbstractionLearner",
]