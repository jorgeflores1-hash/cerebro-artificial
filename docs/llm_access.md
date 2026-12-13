# Verificación de Acceso a LLMs — Etapa 0, Tarea 0.2

**Fecha**: 2026-12-11
**Estado**: Completado

---

## Resumen Ejecutivo

| Proveedor | Disponible | Modelo(s) | RAM aproximada | Latencia | Costo | Estado |
|-----------|------------|-----------|----------------|----------|-------|--------|
| **Ollama (local)** | ✅ Sí | qwen2.5:1.5b, deepseek-r1:1.5b/8b/14b | ~1.2 GB (1.5b) | ~2-3s | $0 | **Listo para usar** |
| **NVIDIA API** | ❌ No | — | — | — | — | Sin credenciales |
| **Gemini API** | ❌ No | — | — | — | — | Sin credenciales |

**Decisión**: El núcleo **funcionará sin LLM externo** (Etapas 0-3). Ollama local disponible como adaptador opcional para Etapa 6+.

---

## 1. Ollama (Local) — VERIFICADO ✅

### 1.1 Instalación
- **Versión**: 0.40.19
- **Ruta**: `/usr/local/bin/ollama` (app en `/Applications/Ollama.app`)
- **Servidor**: Corriendo en background (pid 1111, ~26 MB RAM base)

### 1.2 Modelos Disponibles

| Modelo | Tamaño | RAM estimada | Caso de uso |
|--------|--------|--------------|-------------|
| `qwen2.5:1.5b` | 986 MB | ~1.2 GB | Rápido, tareas ligeras, clasificación |
| `deepseek-r1:1.5b` | 1.1 GB | ~1.3 GB | Razonamiento, cadenas de pensamiento |
| `deepseek-r1:8b` | 5.2 GB | ~6 GB | Razonamiento complejo (⚠️ alto uso RAM) |
| `deepseek-r1:14b` | 9.0 GB | ~10 GB | Máxima calidad (⚠️ muy alto uso RAM) |

### 1.3 Pruebas Realizadas

```bash
# CLI
ollama run qwen2.5:1.5b "Responde solo: OK"
# → OK (en ~2-3s)

# Python API
import ollama
ollama.chat(model='qwen2.5:1.5b', messages=[{'role': 'user', 'content': 'Responde solo: OK'}])
# → OK
```

### 1.4 Uso de Recursos (qwen2.5:1.5b activo)
- **RAM modelo**: ~1.2 GB (llama-server)
- **RAM base servidor**: ~26 MB
- **CPU**: ~0.4% idle, picos breves durante inferencia
- **Contexto**: 4096 tokens (configurado en `--context-shift --keep 4`)

### 1.5 Compatibilidad con Límites del Proyecto
| Límite | Valor | Compatibilidad |
|--------|-------|----------------|
| RAM contenedores ≤ 4 GB | 1.2 GB modelo + overhead | ✅ Cabe holgado |
| CPU ≤ 2 vCPU | Inferencia en CPU (M2) | ✅ Nativo ARM64 |
| Presupuesto $0 | Local, sin API | ✅ |
| Sin GPU NVIDIA requerida | Metal/CPU en M2 | ✅ |

---

## 2. NVIDIA API / NIM — NO CONFIGURADO ❌

- **Credenciales**: No encontradas en environment variables
- **Archivos config**: No encontrados (`.env`, `~/.config/nvidia/`, etc.)
- **Acceso web**: No verificado (requiere cuenta NVIDIA NGC)

**Nota**: Según especificación maestra (§9, §17), NVIDIA es "adaptador auxiliar opcional". El núcleo racional **no lo requiere**. Si se necesita en futuro:
1. Crear cuenta en https://ngc.nvidia.com
2. Generar API key
3. Verificar cuota gratuita (NIM tiene tier gratuito limitado)
4. Configurar como adaptador en `src/interface/nvidia.py`

---

## 3. Gemini API — NO CONFIGURADO ❌

- **Credenciales**: No encontradas
- **Google AI Studio**: No verificado
- **Vertex AI**: No verificado (requiere proyecto GCP + facturación)

**Nota**: Según especificación (§17), Gemini normal = asistencia manual; Gemini API = adaptador opcional. **Verificar**:
- Plan gratuito: 60 req/min, 1500 req/día (gemini-1.5-flash)
- Tratamiento de datos: ¿entrena con tus datos? (revisar TOS)
- Modo sin cobros: Confirmar que no activa facturación automática

---

## 4. Python `ollama` Package — INSTALADO ✅

```bash
pip install ollama  # v0.4.x
```

- Importa correctamente
- Cliente sincrónico funcional
- Compatible con `asyncio` via `ollama.AsyncClient`

---

## 5. Recomendaciones para Etapas Futuras

### Etapa 1-3 (Núcleo, PAES, Ciencia/Evolución)
- **No usar LLM externo**: El núcleo debe pasar batería estructurada sin LLM (§23.9)
- Ollama disponible para testing de adaptadores, pero **no activar en producción**

### Etapa 6 (Adaptadores)
- Implementar `src/interface/ollama.py` con:
  - Health check (modelo cargado, servidor respondiendo)
  - Clasificación de resolución (§17): delegada/asistida/mediada/autónoma
  - Métricas: latencia, tokens, RAM, costo=$0
  - Fallback graceful si servidor caído

### Modelo Recomendado por Defecto
- **`qwen2.5:1.5b`**: Mejor balance velocidad/calidad/RAM para tareas auxiliares
- **`deepseek-r1:1.5b`**: Solo si se necesita cadena de pensamiento visible

### Límites de Uso (Auto-impuestos)
- Máximo 1 modelo cargado simultáneamente
- Timeout 30s por request
- Máximo 10 requests/minuto para no saturar
- Monitorear RAM: si > 3 GB total Ollama → alertar

---

## 6. Conclusión Tarea 0.2

✅ **Completado**: Inventario de LLMs verificado
- Ollama local: **Operativo** (qwen2.5:1.5b recomendado)
- NVIDIA API: **No configurado** (opcional, sin credenciales)
- Gemini API: **No configurado** (opcional, sin credenciales)

**Próximo**: Tarea 0.3 — Sistema de checkpoints local determinista.