"""
Adaptadores LLM: Gemini, NVIDIA, Ollama, OpenAI, Anthropic, clasificación de resoluciones, gestor unificado (§17, §23.10).
"""

from .base import LLMAdapter, ResolutionClass, LLMInteraction, StructuredInput, StructuredOutput
from .classifier import ResolutionClassifier
from .ollama import OllamaAdapter
from .nvidia import NVIDIAAdapter
from .gemini import GeminiAdapter
from .openai import OpenAIAdapter
from .anthropic import AnthropicAdapter
from .manager import LLMAdapterManager, AdapterConfig, AdapterMetrics, AdapterStatus, RateLimiter, CircuitBreaker, create_adapter_manager

__all__ = [
    "LLMAdapter", "ResolutionClass", "LLMInteraction", "StructuredInput", "StructuredOutput",
    "ResolutionClassifier",
    "OllamaAdapter", "NVIDIAAdapter", "GeminiAdapter", "OpenAIAdapter", "AnthropicAdapter",
    "LLMAdapterManager", "AdapterConfig", "AdapterMetrics", "AdapterStatus", "RateLimiter", "CircuitBreaker", "create_adapter_manager",
]