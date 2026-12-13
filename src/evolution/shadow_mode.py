"""
Shadow Mode - Ejecución paralela sin afectar estado real
Basado en §23.6 (Selección) y §25 (Etapa 3)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Dict
from enum import Enum
import time
import uuid
import threading
from contextlib import contextmanager


class ShadowModeStatus(Enum):
    INACTIVE = "inactive"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ShadowModeConfig:
    """Configuración del modo sombra."""
    participation_rate: float = 0.0           # % de tráfico real (0.0-1.0)
    max_duration_seconds: float = 3600        # Duración máxima
    capture_metrics: bool = True              # Capturar métricas técnicas
    capture_decisions: bool = True            # Capturar decisiones
    compare_with_active: bool = True          # Comparar con gen activo
    isolation_level: str = "full"             # full, partial, none
    auto_terminate_on_error: bool = True      # Terminar si hay error crítico
    error_threshold: float = 0.05             # Umbral tasa error para abortar


@dataclass
class ShadowModeResult:
    """Resultado de ejecución en modo sombra."""
    run_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    candidate_id: str = ""
    status: str = "pending"
    
    start_time: float = 0
    end_time: float = 0
    duration_seconds: float = 0
    
    # Métricas técnicas
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    error_rate: float = 0.0
    
    latency_p50: float = 0.0
    latency_p95: float = 0.0
    latency_p99: float = 0.0
    
    memory_peak_mb: float = 0.0
    cpu_avg_percent: float = 0.0
    
    # Comparación con activo
    latency_diff_pct: float = 0.0
    accuracy_diff: float = 0.0
    cost_diff_pct: float = 0.0
    
    # Decisiones
    decisions_made: int = 0
    decisions_compared: int = 0
    agreement_rate: float = 0.0
    disagreement_details: List[Dict] = field(default_factory=list)
    
    # Estado
    started_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    error: Optional[str] = None
    
    # Config usada
    config: Dict = field(default_factory=dict)


class ShadowModeRunner:
    """
    Ejecutor de modo sombra para validación técnica de candidatos.
    Ejecuta en paralelo sin afectar estado real del sistema.
    """
    
    def __init__(self, config: ShadowModeConfig = None):
        self.config = config or ShadowModeConfig()
        self.current_run: Optional[ShadowModeResult] = None
        self.run_history: List[ShadowModeResult] = []
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        
        # Callbacks para integración
        self.decision_fn: Optional[Callable] = None  # fn(input) -> decision
        self.active_decision_fn: Optional[Callable] = None  # fn(input) -> active_decision
        self.metrics_collector: Optional[Callable] = None  # fn() -> metrics
        
        # Estado interno
        self._running = False
        self._thread: Optional[threading.Thread] = None
    
    def set_decision_functions(self, 
                               candidate_fn: Callable,
                               active_fn: Callable = None,
                               metrics_fn: Callable = None):
        """Registra funciones de decisión para candidato y activo."""
        self.decision_fn = candidate_fn
        self.active_decision_fn = active_fn or candidate_fn
        self.metrics_collector = metrics_fn
    
    def start_shadow_run(self, candidate_id: str, 
                         test_inputs: List[Any],
                         config: ShadowModeConfig = None) -> ShadowModeResult:
        """
        Inicia ejecución en modo sombra.
        
        Args:
            candidate_id: ID del candidato a evaluar
            test_inputs: Lista de entradas de prueba
            config: Configuración (usa self.config por defecto)
        
        Returns:
            ShadowModeResult con resultados
        """
        with self._lock:
            if self._running:
                raise RuntimeError("Ya hay una ejecución en progreso")
            
            self._stop_event.clear()
            self._running = True
            
            run_config = config or self.config
            run = ShadowModeResult(
                candidate_id=candidate_id,
                status="running",
                start_time=time.time(),
                config={
                    "participation_rate": run_config.participation_rate,
                    "max_duration": run_config.max_duration_seconds,
                    "isolation_level": run_config.isolation_level,
                }
            )
            self.current_run = run
            
            # Ejecutar en thread separado
            self._thread = threading.Thread(
                target=self._run_shadow,
                args=(test_inputs, run_config),
                daemon=True
            )
            self._thread.start()
            
            return run
    
    def _run_shadow(self, test_inputs: List[Any], config: ShadowModeConfig):
        """Ejecución interna en thread separado."""
        run = self.current_run
        latencies = []
        decisions = []
        active_decisions = []
        
        try:
            start_time = time.time()
            max_end = start_time + config.max_duration_seconds
            
            for i, test_input in enumerate(test_inputs):
                if self._stop_event.is_set():
                    break
                
                if time.time() > max_end:
                    break
                
                # Control de tasa de participación
                if config.participation_rate < 1.0:
                    if hash(str(test_input)) % 10000 / 10000 > config.participation_rate:
                        continue
                
                req_start = time.time()
                
                # Pequeña pausa para permitir verificar estado "running"
                time.sleep(0.01)
                
                try:
                    # Decisión del candidato (en aislamiento)
                    if self.decision_fn:
                        cand_decision = self.decision_fn(test_input)
                        decisions.append(cand_decision)
                    else:
                        cand_decision = {"action": "default", "confidence": 0.5}
                    
                    # Decisión del activo (para comparación)
                    if config.compare_with_active and self.active_decision_fn:
                        active_decision = self.active_decision_fn(test_input)
                        active_decisions.append(active_decision)
                    else:
                        active_decision = cand_decision
                    
                    # Métricas técnicas
                    latency = time.time() - req_start
                    run.total_requests += 1
                    run.successful_requests += 1
                    
                    latencies.append(latency)
                    decisions.append(cand_decision)
                    if config.compare_with_active:
                        run.decisions_compared += 1
                        # Comparar decisiones: considerar iguales si la clave "decision" coincide
                        cand_action = cand_decision.get("decision") if isinstance(cand_decision, dict) else str(cand_decision)
                        active_action = active_decision.get("decision") if isinstance(active_decision, dict) else str(active_decision)
                        if cand_action == active_action:
                            run.agreement_rate = (run.agreement_rate * (run.decisions_compared - 1) + 1) / run.decisions_compared
                        else:
                            run.agreement_rate = (run.agreement_rate * (run.decisions_compared - 1)) / run.decisions_compared
                            run.disagreement_details.append({
                                "input": str(test_input)[:100],
                                "candidate": cand_decision,
                                "active": active_decision,
                            })
                    
                except Exception as e:
                    run.failed_requests += 1
                    run.total_requests += 1
                    if config.auto_terminate_on_error:
                        # Calcular error rate antes de lanzar excepción
                        run.error_rate = run.failed_requests / max(1, run.total_requests)
                        error_rate = run.error_rate
                        if error_rate > config.error_threshold:
                            raise RuntimeError(f"Error rate exceeded: {error_rate}")
            
            # Calcular métricas finales
            run.end_time = time.time()
            run.duration_seconds = run.end_time - run.start_time
            run.completed_at = run.end_time
            run.status = "completed"
            
            if latencies:
                latencies.sort()
                run.latency_p50 = latencies[len(latencies)//2]
                run.latency_p95 = latencies[int(len(latencies)*0.95)]
                run.latency_p99 = latencies[int(len(latencies)*0.99)]
            
            run.error_rate = run.failed_requests / max(1, run.total_requests)
            
            # Comparar con activo si hay decisiones del activo
            if active_decisions and len(active_decisions) == len(decisions):
                agreements = 0
                for c, a in zip(decisions, active_decisions):
                    c_action = c.get("decision") if isinstance(c, dict) else str(c)
                    a_action = a.get("decision") if isinstance(a, dict) else str(a)
                    if c_action == a_action:
                        agreements += 1
                run.agreement_rate = agreements / len(decisions) if decisions else 0
                run.decisions_made = len(decisions)
                run.decisions_compared = len(active_decisions)
            
            # Recopilar métricas del sistema si hay collector
            if self.metrics_collector:
                metrics = self.metrics_collector()
                run.memory_peak_mb = metrics.get("memory_mb", 0)
                run.cpu_avg_percent = metrics.get("cpu_percent", 0)
            
        except Exception as e:
            run.status = "failed"
            run.error = str(e)
            run.completed_at = time.time()
            run.duration_seconds = time.time() - run.start_time
        
        finally:
            with self._lock:
                self._running = False
                self.current_run = None
                self.run_history.append(run)
                self._stop_event.clear()
    
    def wait_for_completion(self, timeout: float = None) -> Optional[ShadowModeResult]:
        """Espera a que termine la ejecución actual."""
        if self._thread:
            self._thread.join(timeout=timeout)
            return self.run_history[-1] if self.run_history else None
        return self.current_run
    
    def stop(self, reason: str = "Manual stop"):
        """Detiene ejecución actual."""
        self._stop_event.set()
        if self.current_run:
            self.current_run.status = "stopped"
            self.current_run.error = reason
            self.current_run.completed_at = time.time()
            self.current_run.duration_seconds = time.time() - self.current_run.start_time
    
    def pause(self):
        """Pausa ejecución (no implementado completamente)."""
        # En implementación completa: pausar recolección
        pass
    
    def resume(self):
        """Reanuda ejecución."""
        pass
    
    def get_current_status(self) -> Optional[Dict]:
        """Estado actual de ejecución."""
        if not self.current_run:
            return None
        
        return {
            "run_id": self.current_run.run_id,
            "candidate_id": self.current_run.candidate_id,
            "status": self.current_run.status,
            "progress": self.current_run.total_requests,
            "duration": time.time() - self.current_run.start_time,
            "success_rate": (self.current_run.successful_requests / max(1, self.current_run.total_requests)),
            "error_rate": self.current_run.error_rate,
        }
    
    def get_history(self, limit: int = 10) -> List[ShadowModeResult]:
        return self.run_history[-limit:]
    
    def compare_with_active(self, run: ShadowModeResult) -> Dict[str, float]:
        """Compara resultados con gen activo (requiere datos de referencia)."""
        # En implementación real: comparar con métricas del gen activo guardadas
        return {
            "latency_diff_pct": run.latency_diff_pct,
            "accuracy_diff": run.accuracy_diff,
            "cost_diff_pct": run.cost_diff_pct,
        }
    
    @contextmanager
    def shadow_context(self, candidate_id: str, test_inputs: List[Any]):
        """Context manager para ejecución automática."""
        run = self.start_shadow_run(candidate_id, test_inputs)
        try:
            yield run
            self.wait_for_completion()
        finally:
            if run.status == "running":
                self.stop("Context exit")
    
    def is_running(self) -> bool:
        return self._running
    
    def get_stats(self) -> Dict:
        return {
            "total_runs": len(self.run_history),
            "successful_runs": sum(1 for r in self.run_history if r.status == "completed"),
            "failed_runs": sum(1 for r in self.run_history if r.status == "failed"),
            "avg_duration": sum(r.duration_seconds for r in self.run_history) / max(1, len(self.run_history)),
            "total_requests": sum(r.total_requests for r in self.run_history),
        }