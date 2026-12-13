#!/usr/bin/env python3
"""
Sistema de Checkpoints - Restauración
Recupera estado desde checkpoints guardados.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

PROJECT_ROOT = Path(__file__).parent.parent.resolve()
CHECKPOINTS_DIR = PROJECT_ROOT / ".checkpoints"


def run_cmd(cmd: List[str], cwd: Path = PROJECT_ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def list_checkpoints() -> List[Dict]:
    """Lista todos los checkpoints disponibles."""
    index_file = CHECKPOINTS_DIR / "metadata.json"
    if not index_file.exists():
        return []

    try:
        data = json.loads(index_file.read_text())
        return data.get("checkpoints", [])
    except Exception:
        return []


def get_latest_checkpoint() -> Optional[Dict]:
    """Obtiene el checkpoint más reciente."""
    checkpoints = list_checkpoints()
    return checkpoints[0] if checkpoints else None


def show_checkpoint_info(checkpoint_id: str) -> Optional[Dict]:
    """Muestra información detallada de un checkpoint."""
    checkpoint_dir = CHECKPOINTS_DIR / checkpoint_id
    metadata_file = checkpoint_dir / "metadata.json"

    if not metadata_file.exists():
        return None

    return json.loads(metadata_file.read_text())


def restore_files(checkpoint_id: str, dry_run: bool = False) -> Dict:
    """Restaura archivos desde un checkpoint."""
    checkpoint_dir = CHECKPOINTS_DIR / checkpoint_id
    files_dir = checkpoint_dir / "files"

    if not files_dir.exists():
        return {"error": "No hay archivos en este checkpoint"}

    restored = []
    errors = []

    for filepath in files_dir.rglob("*"):
        if filepath.is_file():
            rel_path = filepath.relative_to(files_dir)
            dst = PROJECT_ROOT / rel_path

            if dry_run:
                restored.append(f"[DRY-RUN] {rel_path}")
                continue

            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(filepath, dst)
                restored.append(str(rel_path))
            except Exception as e:
                errors.append(f"{rel_path}: {e}")

    return {"restored": restored, "errors": errors}


def apply_diff(checkpoint_id: str, dry_run: bool = False) -> Dict:
    """Aplica el diff del checkpoint (alternativa a restaurar archivos)."""
    checkpoint_dir = CHECKPOINTS_DIR / checkpoint_id
    diff_file = checkpoint_dir / "diff.patch"

    if not diff_file.exists():
        return {"error": "No hay diff.patch en este checkpoint"}

    if dry_run:
        # Verificar si se puede aplicar
        result = run_cmd(["git", "apply", "--check", str(diff_file)])
        return {"can_apply": result.returncode == 0, "stderr": result.stderr}

    # Aplicar diff
    result = run_cmd(["git", "apply", str(diff_file)])
    return {"success": result.returncode == 0, "stdout": result.stdout, "stderr": result.stderr}


def show_diff_summary(checkpoint_id: str) -> str:
    """Muestra resumen del diff."""
    checkpoint_dir = CHECKPOINTS_DIR / checkpoint_id
    diff_file = checkpoint_dir / "diff.patch"

    if not diff_file.exists():
        return "No hay diff.patch"

    diff = diff_file.read_text()
    lines = diff.split("\n")

    files = []
    current_file = None
    for line in lines:
        if line.startswith("diff --git"):
            parts = line.split(" ")
            if len(parts) >= 4:
                current_file = parts[3][2:]  # quita b/
                files.append(current_file)

    summary = f"Archivos en diff: {len(files)}\n"
    for f in files[:20]:
        summary += f"  - {f}\n"
    if len(files) > 20:
        summary += f"  ... y {len(files) - 20} más\n"

    return summary


def main():
    parser = argparse.ArgumentParser(description="Restaurar checkpoints - Cerebro Artificial")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # list
    subparsers.add_parser("list", help="Listar checkpoints disponibles")

    # info
    p_info = subparsers.add_parser("info", help="Mostrar info de un checkpoint")
    p_info.add_argument("checkpoint_id", nargs="?", help="ID del checkpoint (default: latest)")

    # restore
    p_restore = subparsers.add_parser("restore", help="Restaurar archivos desde checkpoint")
    p_restore.add_argument("checkpoint_id", nargs="?", help="ID del checkpoint (default: latest)")
    p_restore.add_argument("--dry-run", action="store_true", help="Solo mostrar qué se restauraría")

    # apply-diff
    p_diff = subparsers.add_parser("apply-diff", help="Aplicar diff del checkpoint via git apply")
    p_diff.add_argument("checkpoint_id", nargs="?", help="ID del checkpoint (default: latest)")
    p_diff.add_argument("--dry-run", action="store_true", help="Solo verificar si se puede aplicar")

    # diff-summary
    p_summary = subparsers.add_parser("diff-summary", help="Resumen del diff")
    p_summary.add_argument("checkpoint_id", nargs="?", help="ID del checkpoint (default: latest)")

    # status - muestra estado actual vs último checkpoint
    subparsers.add_parser("status", help="Estado actual vs último checkpoint")

    args = parser.parse_args()

    if args.command == "list":
        checkpoints = list_checkpoints()
        if not checkpoints:
            print("📭 No hay checkpoints guardados")
            return

        print(f"📋 Checkpoints disponibles ({len(checkpoints)}):\n")
        for cp in checkpoints:
            status_icon = {"in_progress": "🔄", "completed": "✅", "interrupted": "⚠️"}.get(cp["status"], "❓")
            print(f"  {status_icon} {cp['checkpoint_id']}")
            print(f"     Task: {cp['task_id']} | {cp['timestamp'][:19]} | Files: {cp['files_count']} | Tests: {'✅' if cp['tests_passed'] else '❌' if cp['tests_passed'] is False else '⏭️'}")
            print()

    elif args.command == "info":
        checkpoint_id = args.checkpoint_id or get_latest_checkpoint()["checkpoint_id"] if get_latest_checkpoint() else None
        if not checkpoint_id:
            print("❌ No hay checkpoints")
            return

        info = show_checkpoint_info(checkpoint_id)
        if not info:
            print(f"❌ Checkpoint no encontrado: {checkpoint_id}")
            return

        print(f"📄 Checkpoint: {checkpoint_id}")
        print(f"   Task: {info['task_id']}")
        print(f"   Timestamp: {info['timestamp']}")
        print(f"   Base commit: {info['base_commit'][:8]}")
        print(f"   Current commit: {info['current_commit'][:8]}")
        print(f"   Status: {info['status']}")
        print(f"   Step: {info.get('step', 'N/A')}")
        print(f"   Files copied: {len(info['files_copied'])}")
        print(f"   Diff stats: +{info['diff_stats']['lines_added']} -{info['diff_stats']['lines_removed']} ({info['diff_stats']['files_changed']} files)")
        if info.get("test_results"):
            tr = info["test_results"]
            print(f"   Tests: {'✅ PASSED' if tr['passed'] else '❌ FAILED'} ({tr['duration_seconds']}s)")
        if info.get("next_steps"):
            print(f"   Next steps: {', '.join(info['next_steps'])}")
        if info.get("known_issues"):
            print(f"   Known issues: {', '.join(info['known_issues'])}")

    elif args.command == "restore":
        checkpoint_id = args.checkpoint_id or get_latest_checkpoint()["checkpoint_id"] if get_latest_checkpoint() else None
        if not checkpoint_id:
            print("❌ No hay checkpoints")
            return

        print(f"🔄 Restaurando desde: {checkpoint_id}")
        result = restore_files(checkpoint_id, args.dry_run)

        if "error" in result:
            print(f"❌ {result['error']}")
            return

        if args.dry_run:
            print(f"📋 Se restaurarían {len(result['restored'])} archivos:")
            for f in result['restored'][:30]:
                print(f"   {f}")
            if len(result['restored']) > 30:
                print(f"   ... y {len(result['restored']) - 30} más")
        else:
            print(f"✅ Restaurados {len(result['restored'])} archivos")
            if result['errors']:
                print(f"⚠️  Errores: {len(result['errors'])}")
                for e in result['errors'][:5]:
                    print(f"   {e}")

    elif args.command == "apply-diff":
        checkpoint_id = args.checkpoint_id or get_latest_checkpoint()["checkpoint_id"] if get_latest_checkpoint() else None
        if not checkpoint_id:
            print("❌ No hay checkpoints")
            return

        print(f"🔄 Aplicando diff desde: {checkpoint_id}")
        result = apply_diff(checkpoint_id, args.dry_run)

        if "error" in result:
            print(f"❌ {result['error']}")
            return

        if args.dry_run:
            if result["can_apply"]:
                print("✅ El diff se puede aplicar limpiamente")
            else:
                print(f"❌ No se puede aplicar: {result['stderr']}")
        else:
            if result["success"]:
                print("✅ Diff aplicado correctamente")
            else:
                print(f"❌ Error aplicando diff: {result['stderr']}")

    elif args.command == "diff-summary":
        checkpoint_id = args.checkpoint_id or get_latest_checkpoint()["checkpoint_id"] if get_latest_checkpoint() else None
        if not checkpoint_id:
            print("❌ No hay checkpoints")
            return

        print(show_diff_summary(checkpoint_id))

    elif args.command == "status":
        # Estado actual del repo
        result = run_cmd(["git", "status", "--short"])
        current_changes = len([l for l in result.stdout.strip().split("\n") if l])

        latest = get_latest_checkpoint()
        if not latest:
            print("📭 No hay checkpoints previos")
            print(f"📝 Cambios actuales en working tree: {current_changes}")
            return

        info = show_checkpoint_info(latest["checkpoint_id"])
        checkpoint_files = len(info["files_copied"]) if info else 0

        print(f"📊 Estado actual:")
        print(f"   Último checkpoint: {latest['checkpoint_id']} ({latest['task_id']})")
        print(f"   Archivos en checkpoint: {checkpoint_files}")
        print(f"   Cambios actuales (git status): {current_changes}")

        # Verificar si hay cambios sin guardar desde último checkpoint
        if current_changes > 0:
            print(f"⚠️  Hay {current_changes} cambios sin checkpoint desde la última guarda")
        else:
            print("✅ Working tree limpio (sin cambios desde último checkpoint)")


if __name__ == "__main__":
    main()