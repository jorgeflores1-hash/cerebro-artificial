"""
Sistema de 6 memorias + metamemoria (§5, §23.7).
"""

from .working import WorkingMemory
from .episodic import EpisodicMemory
from .semantic import SemanticMemory
from .procedural import ProceduralMemory
from .genetic import GeneticMemory
from .metamemory import Metamemory

__all__ = [
    "WorkingMemory", "EpisodicMemory", "SemanticMemory",
    "ProceduralMemory", "GeneticMemory", "Metamemory",
]