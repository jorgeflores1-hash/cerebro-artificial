# 📋 Instrucciones para ChatGPT / Agente IA: Crear Repo GitHub y Configurar Cerebro Artificial

## 🎯 Objetivo
Crear repositorio `cerebro-artificial` en GitHub, subir todo el código, y dejar listo el instalador universal cross-platform para que cualquiera pueda instalar con un solo comando.

---

## 📂 Ubicación del proyecto local
```
/Users/Apple/cerebro artificial/
```

---

## ✅ CHECKLIST DE TAREAS (ejecutar en orden)

### 1. CREAR REPOSITORIO EN GITHUB (Manual - tú lo haces)
- [ ] Ir a: https://github.com/new
- [ ] Repository name: `cerebro-artificial`
- [ ] Description: `Cerebro Artificial - Motor neurosimbólico evolutivo con instalador universal`
- [ ] Público o Privado (según prefieras)
- [ ] **NO** marcar: Add README, .gitignore, License
- [ ] Click **Create repository**
- [ ] Copiar la URL: `https://github.com/TU_USUARIO/cerebro-artificial.git`

### 2. EJECUTAR COMANDOS EN TERMINAL (ChatGPT ejecuta)

```bash
# ============================================================
# PASO 1: Ir al directorio del proyecto
# ============================================================
cd "/Users/Apple/cerebro artificial"

# ============================================================
# PASO 2: Verificar estado actual
# ============================================================
ls -la
# Debe mostrar: install.py, install.sh, install.bat, docker-compose.prod.yml, .env.example, etc.

# ============================================================
# PASO 3: Inicializar Git y configurar usuario
# ============================================================
git init
git config user.name "TU_NOMBRE_GITHUB"
git config user.email "TU_EMAIL_GITHUB"

# ============================================================
# PASO 4: Crear .gitignore si no existe
# ============================================================
cat > .gitignore << 'EOF'
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
venv/
env/
ENV/

# IDE
.vscode/
.idea/
*.swp
*.swo

# OS
.DS_Store
Thumbs.db

# Project specific
*.db
*.sqlite
*.sqlite3
data/
certs/tls.crt
certs/tls.key
.env
*.log
.pytest_cache/
.coverage
htmlcov/

# Docker
docker-compose.override.yml

# Checkpoints
.checkpoints/
EOF

# ============================================================
# PASO 5: Agregar todo y primer commit
# ============================================================
git add .
git commit -m "🧠 Cerebro Artificial v1.0.0 - Producción Ready

- Core: Motor neurosimbólico, 6 memorias, motor genético, sistema inmune
- Etapa 4: Instalador 'Casi en un Clic' (7 pasos, 21 preflight checks, GDPR, NetBird, ed25519, Helm)
- Etapa 5: K3s Cluster, NetBird Mesh, Helm Admin, Node Affinity, Local Bootstrap, Admin Console
- Etapa 6: LLM Adapters (Ollama, NVIDIA, Gemini, OpenAI, Anthropic) + Manager con fallback/rate-limit/circuit-breaker
- Etapa 7: Evolución Champion-Challenger, Shadow Mode, Promoción/Rollback, Baseline Comparison
- Persistencia completa: episódica/semántica/procedimental/genética + Scheduler biweekly
- Observabilidad: Prometheus, Grafana, Loki, Tempo, Alertmanager, SLOs, Runbooks
- Instalador universal cross-platform (install.py / install.sh / install.bat)
- 824 tests pasando
"

# ============================================================
# PASO 6: Conectar con GitHub (REEMPLAZA TU_USUARIO)
# ============================================================
git remote add origin https://github.com/TU_USUARIO/cerebro-artificial.git
git branch -M main
git push -u origin main

# ============================================================
# PASO 6b: Verificar que subió todo
# ============================================================
git ls-files | wc -l
# Debe mostrar 100+ archivos

git ls-files install.py install.sh install.bat .env.example docker-compose.prod.yml
# Debe mostrar estos 5 archivos
```

### 3. ACTUALIZAR URLs EN INSTALADORES (Obligatorio)

Después de crear el repo, edita estos 3 archivos y reemplaza `TU_USUARIO` por tu usuario real de GitHub:

```bash
# 1. install.py (línea ~15)
sed -i '' 's|REPO_URL = "https://github.com/tu-usuario/cerebro-artificial"|REPO_URL = "https://github.com/TU_USUARIO_REAL/cerebro-artificial"|g' install.py

# 2. install.sh (línea ~15)
sed -i '' 's|REPO="tu-usuario/cerebro-artificial"|REPO="TU_USUARIO_REAL/cerebro-artificial"|g' install.sh

# 3. install.bat (línea ~25)
sed -i '' 's|tu-usuario/cerebro-artificial|TU_USUARIO_REAL/cerebro-artificial|g' install.bat

# Verificar cambios
grep -n "TU_USUARIO_REAL" install.py install.sh install.bat
```

### 4. COMMIT DE LOS CAMBIOS DE URLs

```bash
git add install.py install.sh install.bat
git commit -m "🔗 Actualizar URLs de instaladores a repo real"
git push
```

### 5. VERIFICACIÓN FINAL

```bash
# Verificar que todo subió
git ls-files | wc -l
# Debe mostrar 100+

# Verificar instaladores
git ls-files install.py install.sh install.bat .env.example docker-compose.prod.yml

# Probar instalador localmente (en directorio limpio)
cd /tmp
rm -rf test-cerebro
mkdir test-cerebro && cd test-cerebro
curl -fsSL https://raw.githubusercontent.com/TU_USUARIO/cerebro-artificial/main/install.py -o install.py
python3 install.py --help  # Debe mostrar ayuda sin errores
```

---

## 📋 RESUMEN DE ARCHIVOS CLAVE A VERIFICAR

| Archivo | Debe existir | Qué verificar |
|---------|--------------|---------------|
| `install.py` | ✅ | URLs actualizadas a tu repo |
| `install.sh` | ✅ | REPO variable correcta |
| `install.bat` | ✅ | URL de descarga correcta |
| `.env.example` | ✅ | Existe en root |
| `docker-compose.prod.yml` | ✅ | Existe en root |
| `docker-compose.yml` | ❌ | NO debe existir (usamos .prod.yml) |
| `.gitignore` | ✅ | Existe y cubre .env, data/, certs/ |
| `docker-compose.prod.yml` | ✅ | 15 servicios definidos |
| `monitoring/prometheus.yml` | ✅ | En monitoring/ |
| `monitoring/alertmanager.yml` | ✅ | En monitoring/ |
| `sql/init.sql` | ✅ | Schema completo |
| `scripts/quickstart.sh` | ✅ | Script de desarrollo |
| `scripts/deploy_cluster.sh` | ✅ | Despliegue producción |

---

## 🧪 PRUEBA DE INSTALACIÓN (en máquina limpia)

```bash
# En directorio temporal completamente nuevo
cd /tmp
rm -rf cerebro-test
mkdir cerebro-test && cd cerebro-test

# Opción 1: Python universal
curl -fsSL https://raw.githubusercontent.com/TU_USUARIO/cerebro-artificial/main/install.py -o install.py
python3 install.py --help

# Opción 2: Script bash (Linux/macOS)
curl -fsSL https://raw.githubusercontent.com/TU_USUARIO/cerebro-artificial/main/install.sh | bash

# Debe mostrar ayuda y detectar Docker sin errores
```

---

## 🔗 ENLACES FINALES A COMPARTIR

Una vez listo, comparte estos comandos con tus amigos:

### 🐍 **Opción 1: Python Universal (Todos los SO)**
```bash
curl -fsSL https://raw.githubusercontent.com/TU_USUARIO/cerebro-artificial/main/install.py -o install.py && python3 install.py
```

### 🐧 **Opción 2: Linux/macOS - Un comando**
```bash
curl -fsSL https://raw.githubusercontent.com/TU_USUARIO/cerebro-artificial/main/install.sh | bash
```

### 🪟 **Opción 3: Windows (Doble clic)**
1. Descargar: `https://raw.githubusercontent.com/TU_USUARIO/cerebro-artificial/main/install.bat`
2. Doble clic en `install.bat`

### 🐳 **Opción 4: Docker Compose (Dev)**
```bash
git clone https://github.com/TU_USUARIO/cerebro-artificial.git
cd cerebro-artificial
./scripts/quickstart.sh
```

---

## 🔐 SI EL REPO ES PRIVADO

Tus amigos necesitan un **Personal Access Token (PAT)**:

```bash
# Opción A: Token en URL
curl -fsSL https://TOKEN@raw.githubusercontent.com/TU_USUARIO/cerebro-artificial/main/install.sh | bash

# Opción B: GitHub CLI (recomendado)
gh auth login
gh repo clone TU_USUARIO/cerebro-artificial
cd cerebro-artificial
./scripts/quickstart.sh
```

---

## ✅ CHECKLIST FINAL ANTES DE COMPARTIR

- [ ] Repo creado en GitHub: `https://github.com/TU_USUARIO/cerebro-artificial`
- [ ] Código pushado: `git push -u origin main`
- [ ] URLs actualizadas en: `install.py`, `install.sh`, `install.bat`
- [ ] Push final: `git push`
- [ ] Probado `python install.py --help` desde URL raw
- [ ] Probado `curl ... install.sh | bash` en máquina limpia
- [ ] Verificado que abre Admin Console en `https://localhost:8443/admin/`
- [ ] README.md creado (opcional)

---

## 📞 COMANDOS DE EMERGENCIA

```bash
# Si algo falla, resetear y reintentar
git reset --hard HEAD
git clean -fd
git push -f origin main

# Ver logs de push
git push -v

# Ver estado remoto
git ls-remote origin
```

---

## 📞 CONTACTO / ESCALAMIENTO

Si algo falla en la automatización:
1. Revisar logs de `git push -v`
2. Verificar que el repo existe en GitHub
- Verificar permisos del token/PAT
- Verificar que el nombre del repo coincide exactamente: `cerebro-artificial`

---

**¡Listo! Con esto cualquier persona puede instalar Cerebro Artificial con un solo comando en Windows, macOS o Linux.** 🚀