# PLAN ETAPA 3 — CIENCIA Y EVOLUCIÓN

## Resumen de la Etapa

**Objetivo**: Implementar el motor de evolución genética con experimentación controlada, competencia de 3 competidores (gen vigente + 2 candidatos), modo sombra, validación en banco reservado, promoción automática con rollback, y demostración de mejora frente a línea base.

**Criterio de aceptación (§25)**: Experimentos, tres competidores, gen estable, sombra, validación reservada, promoción y rollback; demostrar mejora frente a línea base.

---

## Análisis de Componentes Requeridos

### 1. Motor de Experimentos (Experiment Framework)
- Diseño de experimentos controlados
- Ejecución y recolección de métricas
- Análisis estadístico de resultados
- Comparación con línea base

### 2. Competencia Genética (Champion-Challenger)
- Gen vigente (Champion) + 2 Candidatos (Challengers)
- Evaluación con métricas vectoriales F(G) = (R, A, T, S, -C, -M)
- Selección multiobjetivo (Pareto/NSGA-II adaptado)
- Modo sombra para validación técnica

### 3. Modo Sombra (Shadow Mode)
- Ejecución en paralelo sin afectar aprendizaje real
- Verificación técnica (latencia, memoria, errores)
- No afecta métricas académicas reales

### 4. Validación en Banco Reservado
- Evaluación en banco de preguntas reservado (F0-F2)
- Prevención de sobreajuste (holdout protection)
- Métricas de autonomía estricta (A = N_autónomas/N_totales)

### 5. Promoción y Rollback
- Promoción automática si candidato supera al activo con evidencia suficiente
- Snapshot previo a promoción
- Rollback automático si hay regresión crítica
- Recuperación R1-R4 según severidad

### 6. Línea Base y Mejora Demostrable
- Métricas comparativas: corrección, autonomía, transferencia, estabilidad, costo, almacenamiento
- Prueba estadística de mejora significativa
- Evidencia nivel E3+ (comparación controlada)

---

## Arquitectura de Componentes

```
src/
├── evolution/
│   ├── __init__.py
│   ├── experiment.py          # Experiment framework
│   ├── competition.py         # Champion-Challenger logic
│   ├── shadow_mode.py         # Shadow mode execution
│   ├── validation.py          # Reserved bank validation
│   ├── promotion.py           # Promotion/rollback logic
│   ├── baseline.py            # Baseline comparison
│   └── metrics.py             # Evolution metrics
├── genetic/
│   ├── gene.py                # Existing - Gene, Generation, GeneBank
│   ├── selection.py           # Existing - ChampionChallenger, NSGAIISelector
│   └── evolution.py           # NEW - Evolution engine integration
└── paes/
    ├── validation.py          # NEW - PAES-specific validation
    └── metrics.py             # NEW - Evolution metrics for PAES
```

---

## Plan de Tareas Detallado

| ID | Tarea | Descripción | Dependencias | Estimación |
|----|-------|-------------|--------------|------------|
| 3.1 | Experiment Framework | Diseño, ejecución, análisis de experimentos | 2.8 | 2-3 sesiones |
| 3.2 | Champion-Challenger Engine | Motor de competencia 3 competidores | 3.1 | 2-3 sesiones |
| 3.3 | Shadow Mode | Ejecución paralela sin afectar aprendizaje | 3.2 | 1-2 sesiones |
| 3.4 | Reserved Bank Validation | Validación en banco F0-F2 | 3.2 | 2-3 sesiones |
| 3.5 | Promotion/Rollback System | Promoción automática + rollback R1-R4 | 3.3, 3.4 | 2-3 sesiones |
| 3.6 | Baseline Comparison | Métricas comparativas y prueba de mejora | 3.5 | 1-2 sesiones |
| 3.7 | Integration Testing | Tests de integración completos | 3.6 | 1-2 sesiones |
| 3.8 | Stage 3 Validation | Validación final y checkpoint | 3.7 | 1 sesión |

**Total estimado**: 12-18 sesiones de build mode

---

## Criterios de Aceptación Técnicos

### Experiment Framework
- [ ] Diseño de experimento con protocolo previo registrado
- [ ] Ejecución controlada con grupos control/tratamiento
- [ ] Análisis estadístico (t-test, effect size, p-value)
- [ ] Reporte reproducible con trazabilidad completa

### Champion-Challenger
- [ ] 3 competidores: 1 activo + 2 candidatos
- [ ] Evaluación con métricas vectoriales F(G) = (R, A, T, S, -C, -M)
- [ ] Selección Pareto/NSGA-II adaptado
- [ ] Modo sombra funcional

### Shadow Mode
- [ ] Ejecución paralela sin afectar estado real
- [ ] Métricas técnicas: latencia, memoria, errores
- [ ] No contaminación de métricas académicas

### Reserved Validation
- [ ] Evaluación en banco reservado (F0-F2)
- [ ] Métricas de autonomía estricta (A = N_autónomas/N_totales)
- [ ] Protección holdout (no sobreajuste)

### Promotion/Rollback
- [ ] Promoción automática si candidato supera activo + evidencia E3+
- [ ] Snapshot previo a promoción
- [ ] Rollback R1-R4 según severidad
- [ ] Recuperación verificable

### Baseline Comparison
- [ ] Métricas: corrección, autonomía, transferencia, estabilidad, costo, almacenamiento
- [ ] Prueba estadística de mejora (p < 0.05, effect size > 0.2)
- [ ] Evidencia nivel E3+ (comparación controlada)
- [ ] Reporte de mejora demostrable

---

## Próximos Pasos Inmediatos

1. **Crear estructura de directorios** `src/evolution/`
2. **Implementar Experiment Framework** (base para todo)
3. **Integrar con ChampionChallenger existente** (ya existe en `src/genetic/selection.py`)
4. **Desarrollar Shadow Mode** (usa infraestructura existente)
5. **Implementar Reserved Validation** (usa `PAESQuestionBank` banco reservado)
6. **Promotion/Rollback** (integra con `RecoveryManager` existente)
8. **Baseline Comparison** (usa `PAESMetricsEngine` existente)

---

## Riesgos y Mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|--------|--------------|---------|------------|
| Complejidad integración genética | Alta | Alto | Usar componentes existentes (ChampionChallenger, NSGAIISelector) |
| Sobreajuste en validación | Media | Alto | Holdout protection, rotación bancos |
| Regresión en promoción | Media | Crítico | Snapshots obligatorios, rollback R1-R4 |
| Tiempo ejecución experimentos | Alta | Medio | Paralelización, timeouts configurables |
| Métricas no comparables | Media | Alto | Estandarización métricas vectoriales F(G) |

---

## Próximo Paso

**Autorizar inicio de Tarea 3.1: Experiment Framework** - Base para toda la infraestructura de evolución.