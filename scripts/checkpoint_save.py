#!/usr/bin/env python3
"""
Sistema de Checkpoints Local Determinista — Cerebro Artificial
Guarda estado del desarrollo cada ~5 min y al finalizar subtareas.
Independiente de cualquier LLM. No usa commits automáticos en rama estable.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set

# Configuración
PROJECT_ROOT = Path(__file__).parent.parent.resolve()
CHECKPOINTS_DIR = PROJECT_ROOT / ".checkpoints"
EXCLUDE_PATTERNS = [
    ".git",
    "__pycache__",
    "*.pyc",
    ".pytest_cache",
    ".coverage",
    "*.log",
    "node_modules",
    "dist",
    "build",
    "*.db",
    "*.sqlite",
    "*.sqlite-wal",
    "*.sqlite-shm",
    ".env",
    "*.key",
    "*.pem",
    "secrets/",
    "credentials/",
    ".checkpoints",
    "*.egg-info",
    ".mypy_cache",
    ".ruff_cache",
]
MAX_FILE_SIZE_MB = 10  # Archivos mayores se excluyen


def run_cmd(cmd: List[str], cwd: Path = PROJECT_ROOT) -> subprocess.CompletedProcess:
    """Ejecuta comando y retorna resultado."""
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def get_git_status() -> Dict:
    """Obtiene estado de git: archivos modificados, nuevos, eliminados."""
    result = run_cmd(["git", "status", "--porcelain"])
    files = {"modified": [], "added": [], "deleted": [], "untracked": []}

    for line in result.stdout.strip().split("\n"):
        if not line:
            continue
        status = line[:2]
        filepath = line[3:]
        if status.startswith("M") or status.startswith(" T"):
            files["modified"].append(filepath)
        elif status.startswith("A"):
            files["added"].append(filepath)
        elif status.startswith("D"):
            files["deleted"].append(filepath)
        elif status.startswith("?"):
            files["untracked"].append(filepath)

    return files


def get_git_diff(base_commit: str) -> str:
    """Obtiene diff contra commit base."""
    result = run_cmd(["git", "diff", base_commit])
    return result.stdout


def get_current_commit() -> str:
    """Obtiene hash del commit actual (HEAD)."""
    result = run_cmd(["git", "rev-parse", "HEAD"])
    return result.stdout.strip()


def should_exclude(filepath: str) -> bool:
    """Verifica si archivo debe excluirse del checkpoint."""
    # Patrones de exclusión
    for pattern in EXCLUDE_PATTERNS:
        if pattern.endswith("/"):
            if filepath.startswith(pattern) or f"/{pattern}" in filepath:
                return True
        elif "*" in pattern:
            import fnmatch
            if fnmatch.fnmatch(filepath, pattern) or fnmatch.fnmatch(os.path.basename(filepath), pattern):
                return True
        else:
            if filepath == pattern or filepath.endswith(f"/{pattern}"):
                return True

    # Archivos muy grandes
    full_path = PROJECT_ROOT / filepath
    if full_path.exists() and full_path.is_file():
        size_mb = full_path.stat().st_size / (1024 * 1024)
        if size_mb > MAX_FILE_SIZE_MB:
            return True

    return False


def copy_files_to_checkpoint(files: List[str], checkpoint_dir: Path) -> Dict[str, str]:
    """Copia archivos al directorio del checkpoint, retorna mapeo original->checkpoint."""
    copied = {}
    for filepath in files:
        if should_exclude(filepath):
            continue

        src = PROJECT_ROOT / filepath
        if not src.exists():
            continue

        dst = checkpoint_dir / "files" / filepath
        dst.parent.mkdir(parents=True, exist_ok=True)

        try:
            if src.is_file():
                shutil.copy2(src, dst)
                copied[filepath] = str(dst.relative_to(checkpoint_dir))
            elif src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*[p.rstrip("/") for p in EXCLUDE_PATTERNS if not p.startswith("*")]))
                copied[filepath] = str(dst.relative_to(checkpoint_dir))
        except Exception as e:
            print(f"⚠️  Error copiando {filepath}: {e}", file=sys.stderr)

    return copied


def run_tests(test_cmd: str) -> Dict:
    """Ejecuta pruebas y retorna resultados."""
    start = time.time()
    result = run_cmd(test_cmd.split())
    duration = time.time() - start

    return {
        "command": test_cmd,
        "returncode": result.returncode,
        "stdout": result.stdout[-5000:] if result.stdout else "",  # Últimos 5000 chars
        "stderr": result.stderr[-5000:] if result.stderr else "",
        "duration_seconds": round(duration, 2),
        "passed": result.returncode == 0,
    }


def save_checkpoint(
    task_id: str,
    base_commit: Optional[str] = None,
    test_cmd: str = "python -m pytest -q",
    status: str = "in_progress",
    step: str = "",
    next_steps: List[str] = None,
    known_issues: List[str] = None,
) -> Path:
    """Guarda un checkpoint completo."""

    if base_commit is None:
        base_commit = get_current_commit()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]  # microsegundos (3 dígitos)
    checkpoint_name = f"{timestamp}_{task_id}"
    checkpoint_dir = CHECKPOINTS_DIR / checkpoint_name
    checkpoint_dir.mkdir(parents=True, exist_ok=True)

    # 1. Estado de git
    git_status = get_git_status()
    all_changed = git_status["modified"] + git_status["added"] + git_status["untracked"]

    # 2. Diff contra base
    diff = get_git_diff(base_commit)

    # 3. Copiar archivos cambiados
    copied_files = copy_files_to_checkpoint(all_changed, checkpoint_dir)

    # 4. Ejecutar pruebas si se solicita
    test_results = None
    if test_cmd and status == "completed":
        test_results = run_tests(test_cmd)

    # 5. Metadatos del checkpoint
    metadata = {
        "checkpoint_id": checkpoint_name,
        "timestamp": datetime.now().isoformat(),
        "task_id": task_id,
        "base_commit": base_commit,
        "current_commit": get_current_commit(),
        "git_status": git_status,
        "files_copied": copied_files,
        "diff_stats": {
            "lines_added": diff.count("\n+") - diff.count("\n+++"),
            "lines_removed": diff.count("\n-") - diff.count("\n---"),
            "files_changed": len([l for l in diff.split("\n") if l.startswith("diff --git")]),
        },
        "test_results": test_results,
        "status": status,  # in_progress, completed, interrupted
        "step": step,
        "next_steps": next_steps or [],
        "known_issues": known_issues or [],
    }

    # 6. Guardar metadata.json
    (checkpoint_dir / "metadata.json").write_text(json.dumps(metadata, indent=2))

    # 7. Guardar diff.patch
    (checkpoint_dir / "diff.patch").write_text(diff)

    # 8. Guardar state.json (estado técnico para restauración)
    state = {
        "task_id": task_id,
        "checkpoint_id": checkpoint_name,
        "base_commit": base_commit,
        "step": step,
        "next_steps": next_steps or [],
        "known_issues": known_issues or [],
        "files_modified": list(copied_files.keys()),
        "tests_run": test_results is not None,
        "tests_passed": test_results["passed"] if test_results else None,
    }
    (checkpoint_dir / "state.json").write_text(json.dumps(state, indent=2))

    # 9. Actualizar índice global
    update_index(checkpoint_name, metadata)

    print(f"✅ Checkpoint guardado: {checkpoint_name}")
    print(f"   Task: {task_id} | Status: {status} | Files: {len(copied_files)} | Tests: {'passed' if test_results and test_results['passed'] else 'failed/skipped'}")
    return checkpoint_dir


def update_index(checkpoint_name: str, metadata: Dict):
    """Actualiza el índice global de checkpoints."""
    index_file = CHECKPOINTS_DIR / "metadata.json"
    index = {"checkpoints": [], "latest": None}

    if index_file.exists():
        try:
            index = json.loads(index_file.read_text())
        except Exception:
            pass

    # Añadir/actualizar entrada
    entry = {
        "checkpoint_id": checkpoint_name,
        "timestamp": metadata["timestamp"],
        "task_id": metadata["task_id"],
        "base_commit": metadata["base_commit"],
        "status": metadata["status"],
        "files_count": len(metadata["files_copied"]),
        "tests_passed": metadata["test_results"]["passed"] if metadata["test_results"] else None,
    }

    # Reemplazar si existe, sino añadir
    index["checkpoints"] = [c for c in index["checkpoints"] if c["checkpoint_id"] != checkpoint_name]
    index["checkpoints"].insert(0, entry)  # Más reciente primero
    index["latest"] = checkpoint_name

    # Mantener solo últimos 50
    index["checkpoints"] = index["checkpoints"][:50]

    index_file.write_text(json.dumps(index, indent=2))


def start_task(task_id: str, base_commit: Optional[str] = None) -> Path:
    """Inicia una nueva tarea: guarda checkpoint inicial."""
    if base_commit is None:
        base_commit = get_current_commit()

    print(f"🚀 Iniciando tarea: {task_id}")
    print(f"   Base commit: {base_commit[:8]}")

    return save_checkpoint(
        task_id=task_id,
        base_commit=base_commit,
        status="in_progress",
        step="started",
        next_steps=["Implementar funcionalidad", "Ejecutar pruebas", "Verificar criterios de aceptación"],
    )


def complete_task(
    task_id: str,
    base_commit: Optional[str] = None,
    test_cmd: str = "python -m pytest -q",
    step: str = "completed",
    next_steps: List[str] = None,
    known_issues: List[str] = None,
) -> Path:
    """Completa una tarea: guarda checkpoint final con pruebas."""
    if base_commit is None:
        base_commit = get_current_commit()

    print(f"✅ Completando tarea: {task_id}")

    return save_checkpoint(
        task_id=task_id,
        base_commit=base_commit,
        test_cmd=test_cmd,
        status="completed",
        step=step,
        next_steps=next_steps or [],
        known_issues=known_issues or [],
    )


def interrupt_task(task_id: str, base_commit: Optional[str] = None) -> Path:
    """Marca tarea como interrumpida (para recuperación posterior)."""
    if base_commit is None:
        base_commit = get_current_commit()

    print(f"⚠️  Interrumpiendo tarea: {task_id}")

    return save_checkpoint(
        task_id=task_id,
        base_commit=base_commit,
        status="interrupted",
        step="interrupted",
        next_steps=["Revisar estado", "Ejecutar pruebas", "Continuar desde último paso verificable"],
    )


def main():
    parser = argparse.ArgumentParser(description="Sistema de Checkpoints - Cerebro Artificial")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # start
    p_start = subparsers.add_parser("start", help="Iniciar nueva tarea")
    p_start.add_argument("task_id", help="ID de la tarea (ej: 0.3-checkpoint-system)")
    p_start.add_argument("--base-commit", help="Commit base (default: HEAD)")

    # complete
    p_complete = subparsers.add_parser("complete", help="Completar tarea con pruebas")
    p_complete.add_argument("task_id", help="ID de la tarea")
    p_complete.add_argument("--base-commit", help="Commit base")
    p_complete.add_argument("--test-cmd", default="python -m pytest -q", help="Comando de pruebas")
    p_complete.add_argument("--step", default="completed", help="Paso actual")
    p_complete.add_argument("--next-steps", nargs="*", default=[], help="Próximos pasos")
    p_complete.add_argument("--known-issues", nargs="*", default=[], help="Issues conocidos")

    # interrupt
    p_interrupt = subparsers.add_parser("interrupt", help="Marcar tarea como interrumpida")
    p_interrupt.add_argument("task_id", help="ID de la tarea")
    p_interrupt.add_argument("--base-commit", help="Commit base")

    # save (genérico)
    p_save = subparsers.add_parser("save", help="Guardar checkpoint manual")
    p_save.add_argument("task_id", help="ID de la tarea")
    p_save.add_argument("--base-commit", help="Commit base")
    p_save.add_argument("--status", choices=["in_progress", "completed", "interrupted"], default="in_progress")
    p_save.add_argument("--step", default="")
    p_save.add_argument("--test-cmd", default="", help="Comando de pruebas (vacío = no ejecutar)")

    args = parser.parse_args()

    if args.command == "start":
        start_task(args.task_id, args.base_commit)
    elif args.command == "complete":
        complete_task(args.task_id, args.base_commit, args.test_cmd, args.step, args.next_steps, args.known_issues)
    elif args.command == "interrupt":
        interrupt_task(args.task_id, args.base_commit)
    elif args.command == "save":
        save_checkpoint(args.task_id, args.base_commit, args.test_cmd if args.test_cmd else None, args.status, args.step)


if __name__ == "__main__":
    main()