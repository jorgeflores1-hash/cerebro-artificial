#!/usr/bin/env python3
"""
Cerebro Artificial - HTTP Server para el motor principal.
Expone API REST para interactuar con el cerebro.
"""

import asyncio
import json
import logging
import os
import signal
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("cerebro.server")

# Importar el motor
sys.path.insert(0, str(Path(__file__).parent.parent))
from core.engine import CerebroArtificial, BrainConfig, BrainState
from core.battery import StructuredBattery, ProblemCategory, BatteryConfig
from paes.examinator import ExaminadorAgent
from paes.diagnosis import DiagnosticsEngine
from paes.questions import PAESQuestionBank
from interface.manager import LLMAdapterManager, AdapterConfig


class CerebroServer:
    """Servidor HTTP para Cerebro Artificial."""
    
    def __init__(self, config: BrainConfig = None):
        self.config = config or BrainConfig()
        self.brain: Optional[CerebroArtificial] = None
        self.battery: Optional[StructuredBattery] = None
        self.examiner: Optional[ExaminadorAgent] = None
        self.diagnostics: Optional[DiagnosticsEngine] = None
        self.question_bank: Optional[PAESQuestionBank] = None
        self.llm_manager: Optional[LLMAdapterManager] = None
        self._shutdown_event = asyncio.Event()
        
    async def initialize(self):
        """Inicializa el cerebro y todos los subsistemas."""
        logger.info(f"Inicializando Cerebro {self.config.brain_id}...")
        
        # Crear configuración con DB path
        brain_config = BrainConfig(
            brain_id=self.config.brain_id,
            db_path=self.config.db_path or "/data/cerebro.db",
            max_working_memory=self.config.max_working_memory,
            max_episodes=self.config.max_episodes,
            enable_llm_adapters=self.config.enable_llm_adapters,
            ollama_model=self.config.ollama_model,
            resource_limits=self.config.resource_limits,
        )
        
        # Inicializar cerebro
        self.brain = CerebroArtificial(brain_config)
        self.brain.initialize()
        
        # Inicializar battery
        self.battery = StructuredBattery(
            brain=self.brain,
            config=BatteryConfig()
        )
        
        # Inicializar PAES components
        self.question_bank = PAESQuestionBank()
        self.examiner = ExaminadorAgent(self.brain)
        self.diagnostics = DiagnosticsEngine(self.brain, self.question_bank)
        
        # Inicializar LLM Manager si habilitado
        if self.config.enable_llm_adapters:
            self.llm_manager = LLMAdapterManager()
            # Registrar adaptadores por defecto
            from interface.ollama import OllamaAdapter
            ollama = OllamaAdapter(model="qwen2.5:1.5b")
            self.llm_manager.register_adapter("ollama", ollama)
        
        logger.info(f"Cerebro {self.brain.brain_id} inicializado correctamente")
        
    async def shutdown(self):
        """Apagado graceful."""
        logger.info("Apagando servidor...")
        self._shutdown_event.set()
        if self.brain:
            self.brain.shutdown()
        logger.info("Servidor apagado")


# Modelos Pydantic para la API
class HealthResponse(BaseModel):
    status: str
    brain_id: str
    state: str
    uptime: float
    version: str

class ProblemRequest(BaseModel):
    type: str
    data: dict
    constraints: list = []

class ProblemResponse(BaseModel):
    result: dict
    reasoning_trace: list
    confidence: float
    verification_passed: bool
    resolution_class: str

class BatteryRequest(BaseModel):
    categories: list[str] = None
    num_problems: int = 10

class BatteryResponse(BaseModel):
    total: int
    passed: int
    failed: int
    accuracy: float
    autonomy_rate: float
    results: list

class ExamRequest(BaseModel):
    test_type: str
    mode: str = "simulated"
    num_questions: int = 55
    bank_type: str = "reserved_examination"

class ExamResponse(BaseModel):
    session_id: str
    test_type: str
    num_questions: int
    questions: list

class LLMRequest(BaseModel):
    prompt: str
    system_prompt: str = ""
    adapter: str = "ollama"
    resolution_class: str = "delegated"

class LLMResponse(BaseModel):
    content: str
    interaction_id: str
    adapter_used: str
    resolution_class: str


def create_app() -> FastAPI:
    """Crea la aplicación FastAPI."""
    
    # Configuración desde variables de entorno
    brain_id = os.getenv("CEREBRO_BRAIN_ID", "cerebro-prod")
    db_path = os.getenv("CEREBRO_DB_PATH", "/data/cerebro.db")
    enable_llm = os.getenv("CEREBRO_ENABLE_LLM_ADAPTERS", "true").lower() == "true"
    ollama_model = os.getenv("CEREBRO_OLLAMA_MODEL", "qwen2.5:1.5b")
    
    config = BrainConfig(
        brain_id=brain_id,
        db_path=db_path,
        enable_llm_adapters=enable_llm,
        ollama_model=ollama_model,
    )
    
    server = CerebroServer(config)
    
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Startup
        await server.initialize()
        yield
        # Shutdown
        await server.shutdown()
    
    app = FastAPI(
        title="Cerebro Artificial API",
        description="API REST para Cerebro Artificial Personal Neurosimbólico Evolutivo",
        version="1.0.0-dev",
        lifespan=lifespan,
    )
    
    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Dependency para obtener el servidor
    def get_server() -> CerebroServer:
        return server
    
    # ==================== HEALTH CHECK ====================
    @app.get("/health", response_model=HealthResponse)
    async def health(srv: CerebroServer = Depends(get_server)):
        """Health check endpoint."""
        uptime = time.time() - srv.brain.created_at if srv.brain else 0
        return HealthResponse(
            status="healthy" if srv.brain and srv.brain.state != BrainState.RECOVERING else "degraded",
            brain_id=srv.config.brain_id,
            state=srv.brain.state.value if srv.brain else "unknown",
            uptime=uptime,
            version=srv.brain.version if srv.brain else "0.1.0-dev",
        )
    
    @app.get("/ready")
    async def ready(srv: CerebroServer = Depends(get_server)):
        """Readiness probe."""
        if srv.brain and srv.brain.state != BrainState.RECOVERING:
            return {"ready": True}
        raise HTTPException(status_code=503, detail="Not ready")
    
    # ==================== CORE BRAIN API ====================
    @app.get("/api/v1/brain/status")
    async def brain_status(srv: CerebroServer = Depends(get_server)):
        """Estado completo del cerebro."""
        if not srv.brain:
            raise HTTPException(status_code=503, detail="Brain not initialized")
        
        return {
            "brain_id": srv.brain.brain_id,
            "state": srv.brain.state.value,
            "version": srv.brain.version,
            "uptime": time.time() - srv.brain.created_at,
            "active_gene": srv.brain.active_gene.gene_id if srv.brain.active_gene else None,
            "memories": {
                "episodic": len(srv.brain.episodic.episodes),
                "semantic": len(srv.brain.semantic.concepts),
                "procedural": len(srv.brain.procedural.procedures),
                "working": len(srv.brain.working_memory.items),
            },
            "genetic": {
                "genes": len(srv.brain.gene_bank.genes),
                "generations": len(srv.brain.gene_bank.generations),
                "families": len(srv.brain.gene_bank.families),
            },
            "session_metrics": srv.brain.session_metrics,
        }
    
    @app.post("/api/v1/brain/solve", response_model=ProblemResponse)
    async def solve_problem(
        request: ProblemRequest,
        srv: CerebroServer = Depends(get_server)
    ):
        """Resuelve un problema usando el cerebro."""
        if not srv.brain:
            raise HTTPException(status_code=503, detail="Brain not initialized")
        
        # Convertir a formato interno
        from core.battery import Problem, ProblemCategory
        category_map = {
            "arithmetic": ProblemCategory.ARITHMETIC,
            "logic": ProblemCategory.LOGIC,
            "search": ProblemCategory.SEARCH,
            "probabilistic": ProblemCategory.PROBABILISTIC,
            "constraint": ProblemCategory.CONSTRAINT,
        }
        
        category = category_map.get(request.type, ProblemCategory.ARITHMETIC)
        problem = Problem(
            category=category,
            data=request.data,
            constraints=request.constraints,
        )
        
        # Resolver
        result = srv.brain.solve_autonomous(problem)
        
        return ProblemResponse(
            result=result.result,
            reasoning_trace=result.reasoning_trace,
            confidence=result.confidence,
            verification_passed=result.verification_passed,
            resolution_class=result.resolution_class.value,
        )
    
    @app.post("/api/v1/brain/battery", response_model=BatteryResponse)
    async def run_battery(
        request: BatteryRequest,
        srv: CerebroServer = Depends(get_server)
    ):
        """Ejecuta batería de tests."""
        if not srv.battery:
            raise HTTPException(status_code=503, detail="Battery not initialized")
        
        categories = None
        if request.categories:
            from core.battery import ProblemCategory
            category_map = {
                "arithmetic": ProblemCategory.ARITHMETIC,
                "logic": ProblemCategory.LOGIC,
                "search": ProblemCategory.SEARCH,
                "probabilistic": ProblemCategory.PROBABILISTIC,
                "constraint": ProblemCategory.CONSTRAINT,
            }
            categories = [category_map[c] for c in request.categories if c in category_map]
        
        result = srv.battery.run_battery(
            categories=categories,
            num_problems=request.num_problems,
        )
        
        return BatteryResponse(
            total=result.total,
            passed=result.passed,
            failed=result.failed,
            accuracy=result.accuracy,
            autonomy_rate=result.autonomy_rate,
            results=[{
                "problem_id": r.problem_id,
                "category": r.category.value,
                "passed": r.passed,
                "confidence": r.confidence,
                "resolution_class": r.resolution_class.value,
            } for r in result.results],
        )
    
    # ==================== PAES API ====================
    @app.post("/api/v1/paes/exam", response_model=ExamResponse)
    async def create_exam(
        request: ExamRequest,
        srv: CerebroServer = Depends(get_server)
    ):
        """Crea un examen PAES."""
        if not srv.examiner:
            raise HTTPException(status_code=503, detail="Examiner not initialized")
        
        from paes.examinator import EvaluationMode, BankType
        mode_map = {
            "bot": EvaluationMode.BOT,
            "simulated": EvaluationMode.SIMULATED,
            "real": EvaluationMode.REAL,
        }
        bank_map = {
            "training": BankType.TRAINING,
            "validation": BankType.GENETIC_VALIDATION,
            "reserved_examination": BankType.RESERVED_EXAMINATION,
        }
        
        session = srv.examiner.create_exam(
            test_type=request.test_type,
            mode=mode_map.get(request.mode, EvaluationMode.SIMULATED),
            num_questions=request.num_questions,
            bank_type=bank_map.get(request.bank_type, BankType.RESERVED_EXAMINATION),
        )
        
        return ExamResponse(
            session_id=session.session_id,
            test_type=session.test_type,
            num_questions=session.num_questions,
            questions=[q.dict() for q in session.questions],
        )
    
    @app.get("/api/v1/paes/diagnosis/{test_type}")
    async def run_diagnosis(
        test_type: str,
        num_questions: int = 30,
        srv: CerebroServer = Depends(get_server)
    ):
        """Ejecuta diagnóstico PAES."""
        if not srv.diagnostics:
            raise HTTPException(status_code=503, detail="Diagnostics not initialized")
        
        from paes.diagnosis import DiagnosticsEngine
        # El diagnostico ya está disponible en el examiner
        result = srv.examiner.run_diagnostic(test_type, num_questions)
        return result.dict()
    
    # ==================== LLM API ====================
    @app.post("/api/v1/llm/chat", response_model=LLMResponse)
    async def llm_chat(
        request: LLMRequest,
        srv: CerebroServer = Depends(get_server)
    ):
        """Chat con LLM."""
        if not srv.llm_manager:
            raise HTTPException(status_code=503, detail="LLM Manager not initialized")
        
        from interface.base import ResolutionClass
        resolution_class = ResolutionClass(request.resolution_class)
        
        result = srv.llm_manager.call(
            prompt=request.prompt,
            system_prompt=request.system_prompt,
            preferred_adapter=request.adapter,
            resolution_class=resolution_class,
        )
        
        if "error" in result:
            raise HTTPException(status_code=500, detail=result["error"])
        
        return LLMResponse(
            content=result["content"],
            interaction_id=result["interaction_id"],
            adapter_used=result["adapter_used"],
            resolution_class=result["resolution_class"],
        )
    
    @app.get("/api/v1/llm/metrics")
    async def llm_metrics(srv: CerebroServer = Depends(get_server)):
        """Métricas de adaptadores LLM."""
        if not srv.llm_manager:
            raise HTTPException(status_code=503, detail="LLM Manager not initialized")
        
        return srv.llm_manager.get_all_metrics()
    
    # ==================== METRICS ====================
    @app.get("/metrics")
    async def metrics(srv: CerebroServer = Depends(get_server)):
        """Endpoint Prometheus metrics."""
        if not srv.brain:
            raise HTTPException(status_code=503, detail="Not initialized")
        
        # Exportar métricas en formato Prometheus
        from observability.metrics import get_registry, export_metrics
        registry = get_registry()
        return JSONResponse(
            content=export_metrics(registry),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )
    
    return app


def main():
    """Entry point para el servidor."""
    import uvicorn
    
    app = create_app()
    
    host = os.getenv("CEREBRO_HOST", "0.0.0.0")
    port = int(os.getenv("CEREBRO_PORT", "8080"))
    
    uvicorn.run(
        app,
        host=host,
        port=port,
        log_level="info",
        access_log=True,
    )


if __name__ == "__main__":
    main()