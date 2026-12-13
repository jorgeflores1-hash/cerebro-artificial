#!/usr/bin/env python3
"""
Sistema de Checkpoints - Listado e Inspección
Herramientas para explorar checkpoints guardados.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import List, Dict, Optional

PROJECT_ROOT = Path(__file__).parent.parent.resolve()
CHECKPOINTS_DIR = PROJECT_ROOT / ".checkpoints"


def run_cmd(cmd: List[str], cwd: Path = PROJECT_ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def list_all() -> List[Dict]:
    """Lista todos los checkpoints con detalles."""
    index_file = CHECKPOINTS_DIR / "metadata.json"
    if not index_file.exists():
        return []

    try:
        data = json.loads(index_file.read_text())
        return data.get("checkpoints", [])
    except Exception:
        return []


def get_checkpoint_dir(checkpoint_id: str) -> Optional[Path]:
    """Obtiene directorio del checkpoint."""
    path = CHECKPOINTS_DIR / checkpoint_id
    return path if path.exists() else None


def load_metadata(checkpoint_id: str) -> Optional[Dict]:
    """Carga metadata de un checkpoint."""
    path = get_checkpoint_dir(checkpoint_id)
    if not path:
        return None
    meta_file = path / "metadata.json"
    if not meta_file.exists():
        return None
    try:
        return json.loads(meta_file.read_text())
    except Exception:
        return None


def load_state(checkpoint_id: str) -> Optional[Dict]:
    """Carga state.json de un checkpoint."""
    path = get_checkpoint_dir(checkpoint_id)
    if not path:
        return None
    state_file = path / "state.json"
    if not state_file.exists():
        return None
    try:
        return json.loads(state_file.read_text())
    except Exception:
        return None


def show_tree(checkpoint_id: str, max_depth: int = 3) -> str:
    """Muestra árbol de archivos del checkpoint."""
    path = get_checkpoint_dir(checkpoint_id)
    if not path:
        return "Checkpoint no encontrado"

    files_dir = path / "files"
    if not files_dir.exists():
        return "Sin archivos guardados"

    lines = []
    for root, dirs, files in os.walk(files_dir):
        level = len(root.relative_to(files_dir).parts)
        if level > max_depth:
            continue
        indent = "  " * level
        rel_root = root.relative_to(files_dir)
        if str(rel_root) != ".":
            lines.append(f"{indent}📁 {rel_root}/")
        for f in sorted(files):
            lines.append(f"{indent}  📄 {f}")

    return "\n".join(lines) if lines else "(vacío)"


def compare_checkpoints(cp1_id: str, cp2_id: str) -> Dict:
    """Compara dos checkpoints."""
    meta1 = load_metadata(cp1_id)
    meta2 = load_metadata(cp2_id)

    if not meta1 or not meta2:
        return {"error": "Uno o ambos checkpoints no encontrados"}

    files1 = set(meta1["files_copied"].keys())
    files2 = set(meta2["files_copied"].keys())

    return {
        "cp1": cp1_id,
        "cp2": cp2_id,
        "only_in_cp1": sorted(files1 - files2),
        "only_in_cp2": sorted(files2 - files1),
        "in_both": sorted(files1 & files2),
        "stats": {
            "cp1_files": len(files1),
            "cp2_files": len(files2),
            "common": len(files1 & files2),
        },
    }


def export_checkpoint_list(format: str = "json") -> str:
    """Exporta lista de checkpoints."""
    checkpoints = list_all()

    if format == "json":
        return json.dumps(checkpoints, indent=2)
    elif format == "csv":
        import csv
        import io
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["checkpoint_id", "timestamp", "task_id", "status", "files_count", "tests_passed", "base_commit"])
        for cp in checkpoints:
            writer.writerow([
                cp["checkpoint_id"],
                cp["timestamp"],
                cp["task_id"],
                cp["status"],
                cp["files_count"],
                cp["tests_passed"],
                cp["base_commit"][:8],
            ])
        return output.getvalue()
    elif format == "markdown":
        lines = ["# Checkpoints\n", "| ID | Timestamp | Task | Status | Files | Tests | Base Commit |", "|----|-----------|------|--------|-------|-------|-------------|"]
        for cp in checkpoints:
            status_icon = {"in_progress": "🔄", "completed": "✅", "interrupted": "⚠️"}.get(cp["status"], "❓")
            lines.append(f"| {cp['checkpoint_id']} | {cp['timestamp'][:19]} | {cp['task_id']} | {status_icon} {cp['status']} | {cp['files_count']} | {'✅' if cp['tests_passed'] else '❌' if cp['tests_passed'] is False else '⏭️'} | {cp['base_commit'][:8]} |")
        return "\n".join(lines)
    else:
        return "Formato no soportado"


def cleanup_old_checkpoints(keep: int = 20, dry_run: bool = True) -> Dict:
    """Limpia checkpoints antiguos, manteniendo los más recientes."""
    checkpoints = list_all()
    if len(checkpoints) <= keep:
        return {"message": f"Solo {len(checkpoints)} checkpoints, no hay que limpiar (keep={keep})"}

    to_remove = checkpoints[keep:]
    removed = []
    errors = []

    for cp in to_remove:
        cp_dir = get_checkpoint_dir(cp["checkpoint_id"])
        if cp_dir and cp_dir.exists():
            if dry_run:
                removed.append(f"[DRY-RUN] {cp['checkpoint_id']}")
            else:
                try:
                    import shutil
                    shutil.rmtree(cp_dir)
                    removed.append(cp["checkpoint_id"])
                except Exception as e:
                    errors.append(f"{cp['checkpoint_id']}: {e}")

    # Actualizar índice
    if not dry_run:
        # Reconstruir índice
        remaining = checkpoints[:keep]
        index_file = CHECKPOINTS_DIR / "metadata.json"
        index_file.write_text(json.dumps({
            "checkpoints": remaining,
            "latest": remaining[0]["checkpoint_id"] if remaining else None
        }, indent=2))

    return {
        "removed": removed,
        "errors": errors,
        "kept": len(checkpoints) - len(to_remove),
        "dry_run": dry_run,
    }


def main():
    parser = argparse.ArgumentParser(description="Listar/inspeccionar checkpoints - Cerebro Artificial")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # list
    p_list = subparsers.add_parser("list", help="Listar checkpoints")
    p_list.add_argument("--format", choices=["table", "json", "csv", "markdown"], default="table")
    p_list.add_argument("--task", help="Filtrar por task_id")

    # show
    p_show = subparsers.add_parser("show", help="Mostrar árbol de archivos de un checkpoint")
    p_show.add_argument("checkpoint_id", nargs="?", help="ID (default: latest)")
    p_show.add_argument("--depth", type=int, default=3, help="Profundidad máxima")

    # compare
    p_compare = subparsers.add_parser("compare", help="Comparar dos checkpoints")
    p_compare.add_argument("cp1", help="Primer checkpoint ID")
    p_compare.add_argument("cp2", help="Segundo checkpoint ID")

    # export
    p_export = subparsers.add_parser("export", help="Exportar lista")
    p_export.add_argument("--format", choices=["json", "csv", "markdown"], default="json")
    p_export.add_argument("--output", "-o", help="Archivo de salida (default: stdout)")

    # cleanup
    p_cleanup = subparsers.add_parser("cleanup", help="Limpiar checkpoints antiguos")
    p_cleanup.add_argument("--keep", type=int, default=20, help="Cuántos mantener")
    p_cleanup.add_argument("--execute", action="store_true", help="Ejecutar realmente (default: dry-run)")

    # size
    subparsers.add_parser("size", help="Tamaño total de checkpoints")

    args = parser.parse_args()

    if args.command == "list":
        checkpoints = list_all()
        if args.task:
            checkpoints = [cp for cp in checkpoints if cp["task_id"] == args.task]

        if not checkpoints:
            print("📭 No hay checkpoints")
            return

        if args.format == "json":
            print(json.dumps(checkpoints, indent=2))
        elif args.format == "csv":
            print(export_checkpoint_list("csv"))
        elif args.format == "markdown":
            print(export_checkpoint_list("markdown"))
        else:  # table
            print(f"📋 Checkpoints ({len(checkpoints)}):\n")
            for cp in checkpoints:
                status_icon = {"in_progress": "🔄", "completed": "✅", "interrupted": "⚠️"}.get(cp["status"], "❓")
                test_icon = "✅" if cp["tests_passed"] else "❌" if cp["tests_passed"] is False else "⏭️"
                print(f"  {status_icon} {cp['checkpoint_id']}")
                print(f"     Task: {cp['task_id']} | {cp['timestamp'][:19]} | Files: {cp['files_count']} | Tests: {test_icon} | Base: {cp['base_commit'][:8]}")
                print()

    elif args.command == "show":
        checkpoint_id = args.checkpoint_id
        if not checkpoint_id:
            latest = list_all()
            checkpoint_id = latest[0]["checkpoint_id"] if latest else None

        if not checkpoint_id:
            print("❌ No hay checkpoints")
            return

        print(f"📁 Árbol de archivos: {checkpoint_id}\n")
        print(show_tree(checkpoint_id, args.depth))

    elif args.command == "compare":
        result = compare_checkpoints(args.cp1, args.cp2)
        if "error" in result:
            print(f"❌ {result['error']}")
            return

        print(f"🔍 Comparación: {result['cp1']} vs {result['cp2']}\n")
        print(f"Estadísticas:")
        print(f"  {result['cp1']}: {result['stats']['cp1_files']} archivos")
        print(f"  {result['cp2']}: {result['stats']['cp2_files']} archivos")
        print(f"  En común: {result['stats']['common']}")
        print()

        if result["only_in_cp1"]:
            print(f"Solo en {result['cp1']} ({len(result['only_in_cp1'])}):")
            for f in result["only_in_cp1"][:15]:
                print(f"  - {f}")
            if len(result["only_in_cp1"]) > 15:
                print(f"  ... y {len(result['only_in_cp1']) - 15} más")
            print()

        if result["only_in_cp2"]:
            print(f"Solo en {result['cp2']} ({len(result['only_in_cp2'])}):")
            for f in result["only_in_cp2"][:15]:
                print(f"  - {f}")
            if len(result["only_in_cp2"]) > 15:
                print(f"  ... y {len(result['only_in_cp2']) - 15} más")

    elif args.command == "export":
        content = export_checkpoint_list(args.format)
        if args.output:
            Path(args.output).write_text(content)
            print(f"✅ Exportado a {args.output}")
        else:
            print(content)

    elif args.command == "cleanup":
        result = cleanup_old_checkpoints(args.keep, dry_run=not args.execute)
        if "message" in result:
            print(f"ℹ️  {result['message']}")
            return

        mode = "DRY-RUN" if result["dry_run"] else "EJECUTADO"
        print(f"🧹 Limpieza {mode}: keep={args.keep}")
        print(f"  Mantenidos: {result['kept']}")
        print(f"  Eliminados: {len(result['removed'])}")
        for r in result["removed"][:10]:
            print(f"    - {r}")
        if len(result["removed"]) > 10:
            print(f"    ... y {len(result['removed']) - 10} más")
        if result["errors"]:
            print(f"  Errores: {len(result['errors'])}")
            for e in result["errors"]:
                print(f"    ❌ {e}")

    elif args.command == "size":
        total_size = 0
        count = 0
        for cp_dir in CHECKPOINTS_DIR.iterdir():
            if cp_dir.is_dir() and cp_dir.name != "metadata.json":
                for f in cp_dir.rglob("*"):
                    if f.is_file():
                        total_size += f.stat().st_size
                        count += 1

        print(f"📦 Tamaño total checkpoints:")
        print(f"  Archivos: {count}")
        print(f"  Tamaño: {total_size / (1024*1024):.2f} MB ({total_size / (1024*1024*1024):.3f} GB)")


if __name__ == "__main__":
    main()