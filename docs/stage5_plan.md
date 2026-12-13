# PLAN ETAPA 5 — OPERACIONES DE PRODUCCIÓN Y MONITOREO

## Resumen de la Etapa

**Objetivo**: Operaciones de producción robustas con observabilidad completa, alerting inteligente, log aggregation, SLOs/SLIs, y capacidad de respuesta a incidentes.

**Criterio de aceptación**: Sistema observable en producción con alertas accionables, dashboards operativos, SLOs definidos y runbooks de incidentes.

---

## Componentes Requeridos

### 1. Métricas y Observabilidad (`src/observability/metrics.py`)
- Exportador Prometheus nativo (`/metrics`)
- Métricas RED (Rate, Errors, Duration) por endpoint
- Métricas USE (Utilization, Saturation, Errors) por recurso
- Métricas de negocio PAES (exámenes, estudiantes, precisión)
- Cardinalidad controlada (label limits)

### 2. Logging Estructurado (`src/observability/logging.py`)
- JSON structured logging
- Correlation IDs (trace_id, span_id)
- Log levels configurables por componente
- Output a stdout/stderr (12-factor) + file rotation
- Sampling para alta volumetría

### 3. Trazabilidad Distribuida (`src/observability/tracing.py`)
- OpenTelemetry integration
- Context propagation (W3C TraceContext)
- Spans automáticos para DB, HTTP, NetBird
- Sampling adaptativo (head/tail)
- Export a Jaeger/Zipkin/OTLP

### 4. Alerting Inteligente (`src/observability/alerting.py`)
- Alertas basadas en SLOs (error budget burn rate)
- Multi-window, multi-burn-rate alerts
- Ruteo por severidad (P1/P2/P3) a Slack/PagerDuty/email
- Silenciamiento y agrupación (alertmanager-style)
- Runbooks enlazados en cada alerta

### 5. SLOs/SLIs Framework (`src/observability/slo.py`)
- Definición declarativa de SLOs (YAML)
- SLIs: latencia (p50, p95, p99), disponibilidad, throughput, calidad
- Error budget tracking y reporting
- Burn rate alerting (2%/5%/10% windows)

### 6. Health Checks Avanzados (`src/observability/health.py`)
- Liveness/Readiness/Startup probes (K8s)
- Dependency checks (DB, NetBird, Gene Bank, Artifacts)
- Degraded mode detection
- `/health`, `/ready`, `/live` endpoints

### 7. Dashboard y Visualización (`src/observability/dashboard.py`)
- Grafana dashboards como código (JSONNet/Python)
- Paneles: RED metrics, SLOs, error budgets, PAES business metrics
- Auto-provisioning via ConfigMaps
- Links a runbooks y traces

### 8. Log Aggregation (`src/observability/logagg.py`)
- Loki-compatible log shipper
- Structured query (LogQL)
- Retention policies
- Alerting desde logs (error patterns)

### 9. Runbooks y Incident Response (`docs/runbooks/`)
- Runbooks accionables por alerta
- Escalation policies
- Postmortem templates
- Chaos engineering game days

---

## Arquitectura de Componentes

```
src/
├── observability/
│   ├── __init__.py
│   ├── metrics.py           # Prometheus exporter, RED/USE metrics
│   ├── logging.py           # Structured JSON logging
│   ├── tracing.py           # OpenTelemetry integration
│   ├── alerting.py          # SLO-based alerting, routing
│   ├── slo.py               # SLO/SLI definitions, error budgets
│   ├── health.py            # Advanced health checks
│   ├── dashboard.py         # Grafana dashboards as code
│   ├── logagg.py            # Log aggregation (Loki)
│   └── config.py            # Observability config
├── installation/
│   └── cli.py               # Extended with observability commands
└── docker/
    ├── prometheus/
    │   └── prometheus.yml
    ├── grafana/
    │   ├── dashboards/
    │   └── datasources/
    ├── loki/
    │   └── loki-config.yml
    └── alertmanager/
        └── alertmanager.yml
```

---

## Plan de Tareas Detallado

| ID | Tarea | Descripción | Dependencias | Estimación |
|----|-------|-------------|--------------|------------|
| 5.1 | Métricas Prometheus | Exporter nativo, RED/USE metrics, PAES business metrics | 4.8 | 2-3 sesiones |
| 5.2 | Logging Estructurado | JSON logging, correlation IDs, rotation, sampling | 5.1 | 1-2 sesiones |
| 5.3 | Trazabilidad OpenTelemetry | Context propagation, spans, OTLP export | 5.2 | 2-3 sesiones |
| 5.4 | Alerting SLO-based | Multi-window burn rate, routing, silencing | 5.1, 5.3 | 2-3 sesiones |
| 5.5 | SLOs/SLIs Framework | Declarative SLOs, error budgets, reporting | 5.4 | 2-3 sesiones |
| 5.6 | Health Checks Avanzados | Liveness/readiness/startup, dependency checks | 5.5 | 1-2 sesiones |
| 5.7 | Dashboards Grafana | Dashboards as code, auto-provisioning | 5.1, 5.5 | 2-3 sesiones |
| 5.8 | Log Aggregation | Loki integration, LogQL, retention | 5.2, 5.7 | 1-2 sesiones |
| 5.9 | Runbooks y Incident Response | Runbooks, escalation, postmortems, chaos days | 5.4, 5.8 | 2-3 sesiones |
| 5.10 | Integración CLI/Installation | Comandos observabilidad en CLI unificada | 5.6, 5.8 | 1-2 sesiones |
| 5.11 | Docker/Helm Observability Stack | Prometheus, Grafana, Loki, Alertmanager | 5.9 | 2-3 sesiones |
| 5.12 | Tests E2E Observabilidad | Tests de métricas, alertas, traces, logs | 5.11 | 1-2 sesiones |
| 5.13 | Validación Final Etapa 5 | Checkpoint, STATE.json, CHANGELOG | 5.12 | 1 sesión |

**Total estimado**: 20-28 sesiones

---

## Criterios de Aceptación Técnicos

### Métricas
- [ ] `/metrics` endpoint expone métricas Prometheus válidas
- [ ] RED metrics por endpoint HTTP/gRPC
- [ ] USE metrics por recurso (CPU, RAM, disco, red)
- [ ] Métricas PAES: exámenes creados, estudiantes activos, precisión modelo
- [ ] Cardinalidad < 1000 series por métrica

### Logging
- [ ] JSON structured logs en stdout
- [ ] Correlation IDs propagados (trace_id, span_id)
- [ ] Log levels configurables sin restart
- [ ] Rotación y retención configurables
- [ ] Sampling para alta volumetría (>10k req/s)

### Trazabilidad
- [ ] OpenTelemetry SDK integrado
- [ ] Spans automáticos: DB, HTTP client, NetBird
- [ ] Context propagation W3C TraceContext
- [ ] Export OTLP a collector
- [ ] Sampling head (10%) + tail (errors 100%)

### Alerting
- [ ] Alertas basadas en SLOs (no en umbrales estáticos)
- [ ] Multi-window burn rate (1h/6h/24h)
- [ ] Ruteo P1→PagerDuty, P2→Slack, P3→email
- [ ] Silenciamiento y agrupación (alertmanager)
- [ ] Runbook URL en cada alerta

### SLOs
- [ ] SLOs definidos en YAML (latencia p99 < 500ms, disponibilidad 99.9%, throughput > 100 req/s)
- [ ] Error budget tracking visible en dashboard
- [ ] Burn rate alerts: 2% (1h), 5% (6h), 10% (24h)
- [ ] Error budget remaining report semanal

### Health Checks
- [ ] `/live` - liveness (proceso vivo)
- [ ] `/ready` - readiness (dependencias OK)
- [ ] `/health` - health detallado (componentes, SLOs)
- [ ] Degraded mode detection

### Dashboards
- [ ] Dashboard RED metrics (auto-provisioned)
- [ ] Dashboard SLOs y error budgets
- [ ] Dashboard PAES business metrics
- [ ] Links a traces y runbooks

### Runbooks
- [ ] Runbook por cada alerta P1/P2
- [ ] Escalation policy documentada
- [ ] Postmortem template (blameless)
- [ ] Game day schedule trimestral

---

## Riesgos y Mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|--------|--------------|---------|------------|
| Cardinalidad explosión métricas | Media | Alto | Label limits, relabeling, drop unused labels |
| OpenTelemetry overhead | Media | Medio | Sampling adaptativo, batch export |
| Alert fatigue | Alta | Alto | SLO-based alerts, agrupación, runbooks |
| Loki costos almacenamiento | Media | Medio | Retention policies, compression |
| Dashboard drift | Media | Medio | Dashboards as code, CI validation |

---

## Próximos Pasos Inmediatos

1. **Crear estructura** `src/observability/`
2. **Implementar Métricas Prometheus** (base para alerting/SLOs)
3. **Implementar Logging Estructurado**
4. **Integrar OpenTelemetry**
5. **Implementar Alerting SLO-based**
6. **Definir SLOs/SLIs**
7. **Health Checks Avanzados**
8. **Dashboards Grafana as Code**
9. **Log Aggregation Loki**
10. **Runbooks y Chaos Days**

---

## ¿Autorizas iniciar Tarea 5.1: Métricas Prometheus?