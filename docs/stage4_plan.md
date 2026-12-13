# PLAN ETAPA 4 — INSTALACIÓN Y DESPLIEGUE

## Resumen de la Etapa

**Objetivo**: Flujo Docker/OCI "casi en un clic" por plataforma comprobada con:
- Preflight checks
- Consentimiento y permisos
- Autenticación NetBird apropiada
- Enrolamiento seguro con identidad individual
- Artefactos verificados (Gen V1, SQLite local)
- Health checks
- Reinstalación, actualización, rollback y revocación probados

**Criterio de aceptación (§25)**: Flujo Docker/OCI casi en un clic por plataforma comprobada con todos los componentes verificados.

---

## Componentes Requeridos

### 1. Preflight Checks (`src/installation/preflight.py`)
- Verificación de hardware (CPU, RAM, disco)
- Verificación de OS y arquitectura (Linux/ARM64, Linux/AMD64, macOS/ARM64)
- Verificación de Docker/containerd instalado y funcionando
- Verificación de puertos disponibles
- Verificación de conectividad a Internet
- Verificación de permisos (root/sudo cuando necesario)

### 2. Consentimiento y Permisos (`src/installation/consent.py`)
- Gestión de consentimiento informado (GDPR/privacidad)
- Solicitud de permisos del sistema (red, archivos, etc.)
- Registro de consentimiento con timestamp y versión
- Capacidad de revocar consentimiento

### 3. Autenticación NetBird (`src/installation/netbird_auth.py`)
- Integración con NetBird API
- Setup keys para máquinas de servicio
- Autenticación interactiva para dispositivos de usuario
- Gestión de claves de instalación (setup keys)
- Políticas de acceso y grupos

### 4. Enrolamiento Seguro (`src/installation/enrollment.py`)
- Identidad individual única por cerebro
- Generación de credenciales seguras
- Registro en Gene Bank local
- Verificación de integridad de artefactos (checksums/firmas)

### 5. Artefactos Verificados (`src/installation/artifacts.py`)
- Gen V1 empaquetado y firmado
- SQLite local inicializado con esquema
- Health checks iniciales
- Verificación de integridad (checksums SHA256, firmas GPG)

### 6. Health Checks (`src/installation/health.py`)
- Verificación de componentes críticos (SQLite, Gene Bank, NetBird)
- Verificación de conectividad
- Verificación de recursos (CPU, RAM, disco)
- Endpoint `/health` para monitoreo

### 7. Gestión de Ciclo de Vida (`src/installation/lifecycle.py`)
- Instalación inicial
- Reinstalación (preservando datos)
- Actualización (rolling update con health checks)
- Rollback automático en fallo
- Revocación completa (limpieza completa)

### 7. CLI de Instalación (`src/installation/cli.py`)
- Comando `cerebro install`
- Comando `cerebro update`
- Comando `cerebro rollback`
- Comando `cerebro uninstall`
- Comando `cerebro status`

---

## Arquitectura de Componentes

```
src/
├── installation/
│   ├── __init__.py
│   ├── preflight.py          # Preflight checks
│   ├── consent.py            # Consentimiento y permisos
│   ├── netbird_auth.py       # Autenticación NetBird
│   ├── enrollment.py         # Enrolamiento seguro
│   ├── artifacts.py          # Artefactos verificados
│   ├── health.py             # Health checks
│   ├── lifecycle.py          # Ciclo de vida (install/update/rollback/uninstall)
│   ├── cli.py                # CLI de instalación
│   └── config.py             # Configuración de instalación
└── docker/
    ├── Dockerfile
    ├── docker-compose.yml
    ├── docker-compose.prod.yml
    └── helm/
        └── cerebro/
            ├── Chart.yaml
            ├── values.yaml
            └── templates/
```

---

## Plan de Tareas Detallado

| ID | Tarea | Descripción | Dependencias | Estimación |
|----|-------|-------------|--------------|------------|
| 4.1 | Preflight Checks | Verificaciones de hardware, OS, Docker, puertos, conectividad | 3.8 | 2-3 sesiones |
| 4.2 | Consentimiento y Permisos | GDPR/privacidad, permisos sistema, revocación | 4.1 | 1-2 sesiones |
| 4.3 | Autenticación NetBird | Setup keys, auth interactiva, políticas | 4.1 | 2-3 sesiones |
| 4.4 | Enrolamiento Seguro | Identidad única, credenciales, registro Gene Bank | 4.2, 4.3 | 2-3 sesiones |
| 4.5 | Artefactos Verificados | Gen V1, SQLite, health checks, firmas | 4.4 | 2-3 sesiones |
| 4.6 | Health Checks | Verificación componentes, conectividad, recursos | 4.5 | 1-2 sesiones |
| 4.7 | Ciclo de Vida | Install/update/rollback/uninstall | 4.6 | 2-3 sesiones |
| 4.8 | CLI de Instalación | Comando unificado install/update/rollback/uninstall/status | 4.7 | 1-2 sesiones |
| 4.9 | Docker/Helm Packaging | Dockerfile multi-arch, Helm chart, docker-compose | 4.8 | 2-3 sesiones |
| 4.10 | Tests de Integración | Tests E2E de instalación completa | 4.9 | 1-2 sesiones |
| 4.11 | Validación Final Etapa 4 | Checkpoint, STATE.json, CHANGELOG | 4.10 | 1 sesión |

**Total estimado**: 17-25 sesiones

---

## Criterios de Aceptación Técnicos

### Preflight
- [ ] Detecta OS/arquitectura correctamente
- [ ] Verifica Docker/containerd v20.10+
- [ ] Verifica puertos 80, 443, 51820 (WireGuard), 6443 (K3s)
- [ ] Verifica 4GB+ RAM, 10GB+ disco libre
- [ ] Verifica conectividad a registry Docker y NetBird API

### Consentimiento
- [ ] Muestra términos claros antes de instalar
- [ ] Registra consentimiento con timestamp/versión
- [ ] Permite revocar en cualquier momento

### NetBird
- [ ] Setup keys para máquinas de servicio
- [ ] Auth interactiva para usuarios (OAuth/device code)
- [ ] Políticas de acceso por grupos

### Enrolamiento
- [ ] Identidad única (UUID v4)
- [ ] Credenciales seguras (ed25519)
- [ ] Registro en Gene Bank local verificado

### Artefactos
- [ ] Gen V1 empaquetado (tar.gz + SHA256 + firma)
- [ ] SQLite con esquema completo inicializado
- [ ] Health checks pasan antes de completar

### Ciclo de Vida
- [ ] `cerebro install` → instalación completa
- [ ] `cerebro update` → rolling update con health checks
- [ ] `cerebro rollback` → rollback automático a versión anterior
- [ ] `cerebro uninstall` → limpieza completa (opcional preservar datos)
- [ ] `cerebro status` → estado de salud completo

### Docker/Helm
- [ ] Dockerfile multi-arch (linux/amd64, linux/arm64)
- [ ] Helm chart con values.yaml configurable
- [ ] docker-compose para desarrollo local

---

## Próximos Pasos Inmediatos

1. **Crear estructura de directorios** `src/installation/`
2. **Implementar Preflight Checks** (base para todo)
3. **Implementar Consentimiento y Permisos**
4. **Implementar Autenticación NetBird**
5. **Implementar Enrolamiento Seguro**
6. **Implementar Artefactos Verificados**
7. **Implementar Health Checks**
8. **Implementar Ciclo de Vida**
9. **Implementar CLI Unificado**
10. **Docker/Helm Packaging**
11. **Tests E2E**
12. **Validación Final**

---

## Riesgos y Mitigaciones

| Riesgo | Probabilidad | Impacto | Mitigación |
|--------|--------------|---------|------------|
| NetBird API changes | Media | Alto | Wrapper con versionado, fallback a config manual |
| Docker no instalado | Alta | Crítico | Preflight detecta e instala automáticamente (si permisos) |
| Permisos insuficientes | Alta | Crítico | Preflight detecta, instrucciones claras para sudo |
| Conflictos de puertos | Media | Alto | Preflight detecta, sugerencia de puertos alternativos |
| Falta de conectividad | Media | Alto | Modo offline degradado, reintento automático |
| Rollback falla | Baja | Crítico | Snapshots obligatorios pre-promoción, testing exhaustivo |

---

## Próximos Pasos Inmediatos

1. **Crear estructura de directorios** `src/installation/`
2. **Implementar Preflight Checks** (base para todo)
3. **Implementar Consentimiento y Permisos**
4. **Implementar Autenticación NetBird**
4. **Implementar Enrolamiento Seguro**
5. **Implementar Artefactos Verificados**
6. **Implementar Health Checks**
7. **Implementar Ciclo de Vida**
8. **Implementar CLI Unificado**
9. **Docker/Helm Packaging**
10. **Tests E2E**
11. **Validación Final**

---

**¿Autorizas iniciar Tarea 4.1: Preflight Checks?**