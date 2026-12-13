"""
Memoria episódica: experiencias, ejercicios, respuestas, errores, tiempos, resultados.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from enum import Enum
import time
import uuid


class EpisodeType(Enum):
    EXERCISE = "exercise"
    ANSWER = "answer"
    ERROR = "error"
    REVIEW = "review"
    EVALUATION = "evaluation"
    SESSION = "session"


@dataclass
class Episode:
    """Episodio individual en memoria episódica."""
    episode_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    episode_type: EpisodeType = EpisodeType.EXERCISE
    timestamp: float = field(default_factory=time.time)
    subject: str = ""           # M1, Ciencias, Lenguaje
    topic: str = ""             # Subtema específico
    content: Dict = field(default_factory=dict)  # Pregunta, respuesta, etc.
    outcome: str = ""           # correct, incorrect, partial, timeout
    duration_ms: int = 0
    help_level: int = 0         # 0=autónomo, 1=pista, 2=asistido, 3=delegado
    metadata: Dict = field(default_factory=dict)

    # Para retención y repaso
    retention_score: float = 1.0
    last_reviewed: float = 0
    review_count: int = 0


class EpisodicMemory:
    """
    Memoria episódica: almacenamiento de experiencias con índices temporales
    y por materia/tema para recuperación eficiente.
    """

    def __init__(self, max_episodes: int = 10000):
        self.max_episodes = max_episodes
        self.episodes: Dict[str, Episode] = {}
        self.by_subject: Dict[str, List[str]] = {}
        self.by_topic: Dict[str, List[str]] = {}
        self.by_type: Dict[str, List[str]] = {}
        self.timeline: List[str] = []  # IDs ordenados cronológicamente

    def add(self, episode: Episode) -> str:
        """Añade episodio."""
        if len(self.episodes) >= self.max_episodes:
            self._evict_oldest()

        self.episodes[episode.episode_id] = episode
        self.timeline.append(episode.episode_id)

        # Índices
        self.by_subject.setdefault(episode.subject, []).append(episode.episode_id)
        self.by_topic.setdefault(episode.topic, []).append(episode.episode_id)
        self.by_type.setdefault(episode.episode_type.value, []).append(episode.episode_id)

        return episode.episode_id

    def get(self, episode_id: str) -> Optional[Episode]:
        return self.episodes.get(episode_id)

    def get_by_subject(self, subject: str, limit: int = 100) -> List[Episode]:
        ids = self.by_subject.get(subject, [])[-limit:]
        return [self.episodes[eid] for eid in ids if eid in self.episodes]

    def get_by_topic(self, topic: str, limit: int = 100) -> List[Episode]:
        ids = self.by_topic.get(topic, [])[-limit:]
        return [self.episodes[eid] for eid in ids if eid in self.episodes]

    def get_recent(self, limit: int = 50) -> List[Episode]:
        ids = self.timeline[-limit:]
        return [self.episodes[eid] for eid in ids if eid in self.episodes]

    def get_errors(self, subject: str = None, limit: int = 100) -> List[Episode]:
        ids = self.by_type.get(EpisodeType.ERROR.value, [])
        if subject:
            ids = [eid for eid in ids if self.episodes[eid].subject == subject]
        return [self.episodes[eid] for eid in ids[-limit:] if eid in self.episodes]

    def update_retention(self, episode_id: str, score: float):
        if episode_id in self.episodes:
            ep = self.episodes[episode_id]
            ep.retention_score = score
            ep.last_reviewed = time.time()
            ep.review_count += 1

    def _evict_oldest(self):
        """Evict episodios más antiguos (FIFO) manteniendo diversidad."""
        if not self.timeline:
            return
        # Eliminar el 10% más antiguo
        n_remove = max(1, len(self.timeline) // 10)
        for eid in self.timeline[:n_remove]:
            self._remove_from_indices(eid)
            del self.episodes[eid]
        self.timeline = self.timeline[n_remove:]

    def _remove_from_indices(self, eid: str):
        ep = self.episodes.get(eid)
        if not ep:
            return
        for idx_dict in [self.by_subject, self.by_topic, self.by_type]:
            key = ep.subject if idx_dict is self.by_subject else \
                  ep.topic if idx_dict is self.by_topic else \
                  ep.episode_type.value
            if key in idx_dict and eid in idx_dict[key]:
                idx_dict[key].remove(eid)

    def stats(self) -> Dict:
        return {
            "total": len(self.episodes),
            "by_subject": {k: len(v) for k, v in self.by_subject.items()},
            "by_type": {k: len(v) for k, v in self.by_type.items()},
            "avg_retention": sum(e.retention_score for e in self.episodes.values()) / max(1, len(self.episodes)),
        }