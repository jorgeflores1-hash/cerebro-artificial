#!/usr/bin/env python3
"""
Test de interrupción simulada para validar sistema de checkpoints.
Simula: trabajo en progreso -> interrupción (kill) -> restauración -> verificación.
"""

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent


def run_cmd(cmd: list, cwd: Path = PROJECT_ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def main():
    print("=" * 60)
    print("TEST DE INTERRUPCIÓN SIMULADA - Tarea 0.4")
    print("=" * 60)

    # 1. Crear un archivo de prueba (simula trabajo en progreso)
    test_file = PROJECT_ROOT / "src" / "test_module.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("""# Módulo de prueba para test de interrupción
def funcion_prueba():
    return "checkpoint test"

class ClasePrueba:
    def __init__(self, valor):
        self.valor = valor

    def obtener(self):
        return self.valor
""")
    print("✅ 1. Archivo de prueba creado: src/test_module.py")

    # 2. Guardar checkpoint (simula trabajo guardado)
    result = run_cmd([
        sys.executable, "scripts/checkpoint_save.py", "start",
        "0.4-interruption-test", "--base-commit", "HEAD"
    ])
    if result.returncode != 0:
        print(f"❌ Error iniciando checkpoint: {result.stderr}")
        return False
    print("✅ 2. Checkpoint inicial guardado")

    # 3. Modificar archivo (simula más trabajo)
    test_file.write_text("""# Módulo de prueba para test de interrupción - V2
def funcion_prueba():
    return "checkpoint test v2"

def nueva_funcion():
    return "nueva funcionalidad"

class ClasePrueba:
    def __init__(self, valor):
        self.valor = valor

    def obtener(self):
        return self.valor

    def duplicar(self):
        return self.valor * 2
""")
    print("✅ 3. Archivo modificado (simula trabajo adicional)")

    # 4. Guardar checkpoint intermedio
    result = run_cmd([
        sys.executable, "scripts/checkpoint_save.py", "save",
        "0.4-interruption-test", "--base-commit", "HEAD",
        "--status", "in_progress", "--step", "mid-work"
    ])
    if result.returncode != 0:
        print(f"❌ Error en checkpoint intermedio: {result.stderr}")
        return False
    print("✅ 4. Checkpoint intermedio guardado")

    # 5. SIMULAR INTERRUPCIÓN: matar proceso, borrar archivo de trabajo
    print("\n💥 SIMULANDO INTERRUPCIÓN (kill + pérdida de trabajo no guardado)...")
    test_file.unlink()  # Borra el archivo como si se perdió
    print("   → Archivo de trabajo borrado (simula pérdida)")

    # 6. Verificar que el archivo se perdió
    if not test_file.exists():
        print("✅ 5. Confirmado: archivo perdido tras interrupción")
    else:
        print("❌ Archivo no se borró correctamente")
        return False

    # 7. RECUPERACIÓN: Restaurar desde último checkpoint
    print("\n🔄 INICIANDO RECUPERACIÓN...")
    result = run_cmd([
        sys.executable, "scripts/checkpoint_restore.py", "restore",
        "--dry-run"  # Primero dry-run
    ])
    print(f"   Dry-run: {result.stdout.strip()}")

    result = run_cmd([
        sys.executable, "scripts/checkpoint_restore.py", "restore"
    ])
    if result.returncode != 0:
        print(f"❌ Error restaurando: {result.stderr}")
        return False
    print("✅ 6. Archivos restaurados desde checkpoint")

    # 7. Verificar recuperación
    if test_file.exists():
        content = test_file.read_text()
        if "nueva_funcion" in content and "duplicar" in content:
            print("✅ 7. Recuperación EXITOSA: archivo restaurado con cambios intermedios")
            print(f"   Contenido verificado: {len(content)} chars")
        else:
            print("❌ Archivo restaurado pero contenido incorrecto")
            print(f"   Contenido: {content[:200]}")
            return False
    else:
        print("❌ Archivo NO restaurado")
        return False

    # 8. Verificar que el sistema de checkpoints sigue funcionando
    result = run_cmd([
        sys.executable, "scripts/checkpoint_save.py", "complete",
        "0.4-interruption-test", "--base-commit", "HEAD",
        "--test-cmd", "echo 'recovery verified'",
        "--step", "recovery-complete",
        "--next-steps", "continuar-desarrollo"
    ])
    if result.returncode != 0:
        print(f"❌ Error completando tarea tras recuperación: {result.stderr}")
        return False
    print("✅ 8. Checkpoint post-recuperación guardado")

    print("\n" + "=" * 60)
    print("🎉 TEST DE INTERRUPCIÓN SUPERADO")
    print("=" * 60)
    print("✅ Checkpoint inicial guardado")
    print("✅ Trabajo intermedio guardado")
    print("✅ Interrupción simulada (archivo borrado)")
    print("✅ Recuperación exitosa desde checkpoint")
    print("✅ Sistema funcional post-recuperación")
    print("=" * 60)

    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)