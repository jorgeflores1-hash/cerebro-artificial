"""
Módulo de Instalación - Cerebro Artificial
Etapa 4: Instalación y Despliegue
"""

from .preflight import PreflightChecker, PreflightResult, CheckStatus
from .consent import ConsentManager, ConsentRecord, ConsentStatus
from .netbird_auth import NetBirdAuth, NetBirdConfig, AuthMethod
from .enrollment import EnrollmentManager, EnrollmentResult, EnrollmentStatus
from .artifacts import ArtifactManager, ArtifactVerifier, ArtifactType
from .health import HealthChecker, HealthStatus, ComponentHealth
from .lifecycle import LifecycleManager, LifecycleAction, LifecycleStatus
from .cli import InstallationCLI

__all__ = [
    # Preflight
    "PreflightChecker", "PreflightResult", "CheckStatus",
    # Consent
    "ConsentManager", "ConsentRecord", "ConsentStatus",
    # NetBird
    "NetBirdAuth", "NetBirdConfig", "AuthMethod",
    # Enrollment
    "EnrollmentManager", "EnrollmentResult", "EnrollmentStatus",
    # Artifacts
    "ArtifactManager", "ArtifactVerifier", "ArtifactType",
    # Health
    "HealthChecker", "HealthStatus", "ComponentHealth",
    # Lifecycle
    "LifecycleManager", "LifecycleAction", "LifecycleStatus",
    # CLI
    "InstallationCLI",
]