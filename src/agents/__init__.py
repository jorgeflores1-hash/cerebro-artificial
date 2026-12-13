"""
6 agentes especializados (§3, §19).
"""

from .base import BaseAgent, AgentRole
from .maestro import MaestroAgent
from .profesor_m1 import ProfesorM1Agent
from .profesor_ciencias import ProfesorCienciasAgent
from .profesor_lenguaje import ProfesorLenguajeAgent
from .examinador import ExaminadorAgent
from .supervisor import SupervisorAgent

__all__ = [
    "BaseAgent", "AgentRole",
    "MaestroAgent", "ProfesorM1Agent", "ProfesorCienciasAgent",
    "ProfesorLenguajeAgent", "ExaminadorAgent", "SupervisorAgent",
]