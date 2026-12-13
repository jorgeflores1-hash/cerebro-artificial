"""
Gestión de fuentes académicas PAES (jerarquía F0-F6, §12, §20).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from enum import Enum
import time
import uuid


class SourceTier(Enum):
    """Jerarquía de fuentes PAES (§12)."""
    F0_OFFICIAL = "F0"      # Pruebas oficiales liberadas
    F1_SYLLABUS = "F1"      # Temarios oficiales
    F2_KEYS = "F2"          # Clavijeros y resoluciones oficiales
    F3_VERIFIED = "F3"      # Textos/material educativo verificado
    F4_EXTERNAL = "F4"      # Ensayos externos verificados
    F5_GENERATED = "F5"     # Preguntas generadas y verificadas
    F6_HYPOTHETICAL = "F6"  # Hipótesis experimentales


class TestType(Enum):
    M1 = "M1"
    CIENCIAS = "Ciencias"
    LENGUAJE = "Lenguaje"


@dataclass
class PAESSource:
    """Fuente académica con trazabilidad."""
    source_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    tier: SourceTier = SourceTier.F5_GENERATED
    test_type: TestType = TestType.M1
    title: str = ""
    url: str = ""
    document_date: str = ""
    version: str = ""
    quality_score: float = 0.5
    coverage: List[str] = field(default_factory=list)  # Ejes/subtemas cubiertos
    metadata: Dict = field(default_factory=dict)
    verified: bool = False
    verified_at: Optional[float] = None
    verified_by: str = ""


@dataclass
class SyllabusTopic:
    """Tema del temario oficial."""
    topic_id: str
    test_type: TestType
    axis: str
    subtopic: str
    description: str
    prerequisites: List[str] = field(default_factory=list)
    weight_estimate: float = 0.0  # Frecuencia histórica
    source_ref: str = ""


class PAESSourceManager:
    """
    Gestor de fuentes PAES: DEMRE, temarios, clasificación, frecuencias históricas.
    """

    def __init__(self):
        self.sources: Dict[str, PAESSource] = {}
        self.syllabus: Dict[str, SyllabusTopic] = {}
        self.frequency_history: Dict[str, Dict] = {}  # topic -> {year: count}

    def add_source(self, source: PAESSource) -> str:
        self.sources[source.source_id] = source
        return source.source_id

    def get_sources(self, tier: SourceTier = None, test_type: TestType = None) -> List[PAESSource]:
        sources = list(self.sources.values())
        if tier:
            sources = [s for s in sources if s.tier == tier]
        if test_type:
            sources = [s for s in sources if s.test_type == test_type]
        return sources

    def verify_source(self, source_id: str, verified_by: str):
        if source_id in self.sources:
            self.sources[source_id].verified = True
            self.sources[source_id].verified_at = time.time()
            self.sources[source_id].verified_by = verified_by

    def add_syllabus_topic(self, topic: SyllabusTopic):
        self.syllabus[topic.topic_id] = topic

    def get_syllabus(self, test_type: TestType) -> List[SyllabusTopic]:
        return [t for t in self.syllabus.values() if t.test_type == test_type]

    def record_frequency(self, topic_id: str, year: int, count: int):
        if topic_id not in self.frequency_history:
            self.frequency_history[topic_id] = {}
        self.frequency_history[topic_id][year] = count

    def get_historical_frequency(self, topic_id: str) -> Dict[int, int]:
        return self.frequency_history.get(topic_id, {})

    def get_coverage_report(self, test_type: TestType) -> Dict:
        """Reporte de cobertura de temario vs fuentes disponibles."""
        syllabus = self.get_syllabus(test_type)
        covered = set()
        for src in self.get_sources(test_type=test_type):
            covered.update(src.coverage)

        total = len(syllabus)
        covered_count = len([t for t in syllabus if t.topic_id in covered])

        return {
            "test_type": test_type.value,
            "total_topics": total,
            "covered_topics": covered_count,
            "coverage_pct": covered_count / total if total > 0 else 0,
            "missing_topics": [t.topic_id for t in syllabus if t.topic_id not in covered],
            "sources_by_tier": {
                tier.value: len(self.get_sources(tier, test_type))
                for tier in SourceTier
            },
        }