# Inventario Técnico Verificado — Etapa 0

**Fecha**: 2026-12-11
**Entorno**: MacBook Air M2 (Mac14,2), macOS, ARM64
**Proyecto**: Cerebro Artificial Personal Neurosimbólico Evolutivo

---

## 1. Hardware

| Componente | Especificación | Verificado |
|------------|----------------|------------|
| **Modelo** | MacBook Air (Mac14,2) | ✅ `system_profiler` |
| **Chip** | Apple M2 (8 núcleos: 4 Performance + 4 Efficiency) | ✅ |
| **Arquitectura** | ARM64 (aarch64) | ✅ |
| **RAM total** | 16 GB unificada | ✅ |
| **RAM objetivo libre** | ~4 GB para macOS + apps usuario | 🎯 Meta |
| **Disco** | 460 GB (APFS), 125 GB libres (10% usado) | ✅ `df -h /` |
| **Virtualización** | Apple Virtualization Framework (nativo ARM64) | ✅ Disponible |
| **Rosetta 2** | Traducción x86_64 → ARM64 | ✅ Instalado |

---

## 2. Software Base

| Herramienta | Versión | Ruta | Verificado |
|-------------|---------|------|------------|
| **Python** | 3.14.6 | `/opt/anaconda3/bin/python3` | ✅ |
| **Git** | 2.55.0 | `/opt/homebrew/bin/git` | ✅ |
| **Node.js** | 26.8.2 | `/opt/homebrew/bin/node` | ✅ |
| **npm** | 11.19.1 | `/opt/homebrew/bin/npm` | ✅ |
| **Docker** | No instalado | — | ❌ |
| **kubectl** | No instalado | — | ❌ |
| **helm** | No instalado | — | ❌ |
| **k3d** | No instalado | — | ❌ |
| **NetBird CLI** | No instalado | — | ❌ |

---

## 3. Paquetes Python (Entorno Anaconda)

| Paquete | Versión | Propósito | Estado |
|---------|---------|-----------|--------|
| **numpy** | 2.4.6 | Cálculo numérico, vectores | ✅ |
| **networkx** | 3.6.1 | Grafos cognitivos, relaciones | ✅ |
| **pydantic** | 2.13.4 | Esquemas, validación, settings | ✅ |
| **scipy** | 1.18.0 | Estadística, optimización | ✅ |
| **pytest** | 9.0.3 | Pruebas unitarias/integración | ✅ |
| **torch** | No instalado | Neuronal (solo si necesidad demostrada) | ❌ |
| **python-dotenv** | No instalado | Variables de entorno | ❌ |
| **typing_extensions** | Verificar | Tipos avanzados | ❓ |

---

## 4. APIs y Servicios Externos (Por Verificar)

| Servicio | Credenciales | Cuota | Modelos | Costo | Estado |
|----------|--------------|-------|---------|-------|--------|
| **NVIDIA API / NIM** | ❓ Pendiente | ❓ | ❓ | ❓ | 🔍 Por verificar |
| **Gemini API** | ❓ Pendiente | ❓ | ❓ | ❓ | 🔍 Por verificar |
| **Ollama (local)** | N/A | Hardware | ❓ | $0 | 🔍 Por verificar |
| **NetBird** | ❓ Pendiente | Gratis ≤100 dispositivos | N/A | $0 | 🔍 Por verificar |
| **Supabase/PostgreSQL** | No requerido Etapa 0-3 | — | — | — | ⏸️ Futuro |

---

## 5. Recursos y Límites Operativos (Configuración Inicial)

| Recurso | Límite Propuesto | Justificación |
|---------|------------------|---------------|
| **RAM contenedores desarrollo** | ≤ 4 GB total | Dejar ~4 GB para macOS + usuario (16 - 4 - 4 = 8 GB buffer) |
| **CPU contenedores** | ≤ 2 vCPU | 2 de 8 núcleos; 6 para SO + usuario |
| **Almacenamiento checkpoints** | ≤ 1 GB | Retención finita, compresión |
| **Almacenamiento BD SQLite** | ≤ 500 MB por cerebro | Estimación inicial |
| **Llamadas API/día** | 0 (Etapa 0-3 sin LLM) | Núcleo funciona sin LLM externo |
| **Presupuesto monetario** | $0 CLP | Estricto |

---

## 6. Matriz de Compatibilidad Preliminar

| Componente | macOS ARM64 (Host) | Linux ARM64 (VM/Worker) | Linux AMD64 (Worker) |
|------------|-------------------|------------------------|---------------------|
| **Python 3.14 + librerías** | ✅ Nativo | ✅ Nativo | ✅ Nativo |
| **Docker Desktop** | ✅ (VM Linux interna) | ✅ Nativo | ✅ Nativo |
| **k3d (K3s en Docker)** | ✅ | ✅ | ✅ |
| **K3s plano control** | ❌ (requiere Linux) | ✅ | ✅ |
| **K3s worker** | ❌ (no soportado) | ✅ | ✅ |
| **NetBird** | ✅ | ✅ | ✅ |
| **Ollama** | ✅ (ARM64) | ✅ | ✅ |

**Conclusión**: El Mac **no puede ser worker K3s**. Solo admin + cerebro local. Workers = equipos Linux de confianza (Etapa 5+).

---

## 7. Riesgos Identificados y Mitigaciones

| ID | Riesgo | Prob. | Impacto | Mitigación Gratuita |
|----|--------|-------|---------|---------------------|
| R01 | Python 3.14 inestable con pydantic/numpy | Media | Alto | `pyenv install 3.11.9` + `pyenv local` en proyecto |
| R02 | Docker Desktop consume mucha RAM | Media | Medio | Usar `k3d` (ligero) o `UTM` (VM Linux) solo cuando necesario |
| R03 | NVIDIA API sin cuota gratuita usable | Media | Bajo | Núcleo **no requiere LLM**; adaptador = opcional |
| R04 | No hay workers Linux de confianza | Alta | Alto (Etapa 5) | Etapas 1-4 **solo local**; workers = requisito futuro |
| R05 | 16 GB RAM insuficiente para todo | Media | Alto | Límites estrictos; Kubernetes solo con workers externos |
| R06 | NetBird auth interactiva en dispositivos personales | Baja | Medio | Setup keys para máquinas de servicio; auth para usuarios |
| R07 | Pérdida trabajo sin checkpoints probados | Baja | Crítico | Tarea 0.3-0.4: checkpoint + test interrupción simulada |

---

## 8. Estado de Tareas Etapa 0

| Tarea | Descripción | Estado |
|-------|-------------|--------|
| 0.1 | Inventario hardware/software completo | ✅ **COMPLETADA** (este documento) |
| 0.2 | Verificar acceso y cuotas NVIDIA/Gemini/Ollama | ⏳ **PENDIENTE** |
| 0.3 | Diseñar y crear sistema de checkpoints | ⏳ **PENDIENTE** |
| 0.4 | Probar checkpoint bajo interrupción simulada | ⏳ **PENDIENTE** |
| 0.5 | Crear estructura inicial del repositorio | ⏳ **PENDIENTE** |
| 0.6 | Configurar entorno de desarrollo aislado | ⏳ **PENDIENTE** |
| 0.7 | Definir STATE.json y TASKS.json iniciales | ⏳ **PENDIENTE** |
| 0.8 | Documentar decisiones y riesgos (DECISIONS.md) | ⏳ **PENDIENTE** |
| 0.9 | Validar compatibilidad librerías críticas | ⏳ **PENDIENTE** |
| 0.10 | Consolidar y presentar resumen Etapa 0 | ⏳ **PENDIENTE** |

---

## 9. Próximos Pasos Inmediatos

1. **Tarea 0.2**: Verificar credenciales NVIDIA/Gemini (si el usuario las tiene) y probar Ollama local
2. **Tarea 0.3**: Implementar `scripts/checkpoint_save.py`, `checkpoint_restore.py`, `checkpoint_list.py`, watcher
3. **Tarea 0.4**: Test de interrupción simulada (kill + restore)
4. **Tarea 0.5**: Estructura `src/`, `tests/`, `scripts/`, `docs/`, `docker/`, `pyproject.toml`

---

*Documento generado automáticamente como parte de la Tarea 0.1. Actualizar conforme se verifiquen más datos.*