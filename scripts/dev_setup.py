#!/usr/bin/env python3
"""
Setup automático del entorno de desarrollo.
Instala dependencias, configura pre-commit, verifica instalación.
"""

import subprocess
import sys
import os
from pathlib import Path


def run_cmd(cmd: list, cwd: Path = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def main():
    project_root = Path(__file__).parent.parent
    print(f"🔧 Configurando entorno en: {project_root}")

    # 1. Instalar en modo editable
    print("\n📦 Instalando paquete en modo editable...")
    result = run_cmd([sys.executable, "-m", "pip", "install", "-e", ".[dev]"], project_root)
    if result.returncode != 0:
        print(f"❌ Error: {result.stderr}")
        return False
    print("✅ Paquete instalado")

    # 2. Instalar pre-commit hooks
    print("\n🪝 Instalando pre-commit hooks...")
    result = run_cmd([sys.executable, "-m", "pre_commit", "install"], project_root)
    if result.returncode != 0:
        print(f"⚠️  pre-commit no instalado (opcional): {result.stderr}")
    else:
        print("✅ pre-commit hooks instalados")

    # 3. Verificar imports críticos
    print("\n🔍 Verificando imports críticos...")
    critical_imports = [
        "core.engine",
        "core.battery",
        "genetic.gene",
        "genetic.selection",
        "memory.working",
        "memory.episodic",
        "memory.semantic",
        "memory.procedural",
        "memory.metamemory",
        "immune.detector",
        "immune.quarantine",
        "immune.recovery",
        "research.hypothesis",
        "research.experiment",
        "research.dreamcoder",
        "resources.regulator",
        "resources.quotas",
        "resources.cleanup",
        "infrastructure.sqlite",
        "infrastructure.events",
        "infrastructure.sync",
        "paes.sources",
        "paes.questions",
        "paes.examinator",
        "paes.diagnosis",
        "paes.metrics",
        "agents.base",
        "agents.maestro",
        "agents.profesor_m1",
        "agents.profesor_ciencias",
        "agents.profesor_lenguaje",
        "agents.examinador",
        "agents.supervisor",
        "interface.base",
        "interface.classifier",
        "interface.ollama",
        "interface.nvidia",
        "interface.gemini",
    ]

    failed = []
    for mod in critical_imports:
        result = run_cmd([sys.executable, "-c", f"import {mod}; print(f'  ✅ {mod}')"], project_root)
        if result.returncode != 0:
            failed.append(mod)
            print(f"  ❌ {mod}: {result.stderr.strip()}")

    if failed:
        print(f"\n❌ {len(failed)} imports fallaron")
        return False

    print(f"\n✅ Todos los {len(critical_imports)} imports críticos OK")

    # 4. Ejecutar tests rápidos
    print("\n🧪 Ejecutando tests rápidos...")
    result = run_cmd([sys.executable, "-m", "pytest", "tests/test_core.py", "tests/test_genetic.py", "-q"], project_root)
    if result.returncode != 0:
        print(f"❌ Tests fallaron:\n{result.stdout}\n{result.stderr}")
        return False
    print("✅ Tests unitarios core/genetic pasan")

    result = run_cmd([sys.executable, "-m", "pytest", "tests/test_integration.py", "-q"], project_root)
    if result.returncode != 0:
        print(f"❌ Tests integración fallaron:\n{result.stdout}\n{result.stderr}")
        return False
    print("✅ Tests integración pasan")

    print("\n" + "=" * 50)
    print("🎉 ENTORNO DE DESARROLLO LISTO")
    print("=" * 50)
    print("\nComandos útiles:")
    print("  pytest tests/ -v              # Todos los tests")
    print("  pytest tests/test_integration.py -v  # Tests integración")
    print("  python scripts/checkpoint_save.py start \"mi-tarea\"  # Iniciar checkpoint")
    print("  python scripts/checkpoint_watcher.py --once  # Checkpoint automático")
    print("  ruff check src/               # Linting")
    print("  mypy src/                     # Type checking")

    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)