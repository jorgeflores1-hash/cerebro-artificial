#!/usr/bin/env python3
"""
Watcher de Checkpoints - Guarda automáticamente cada N minutos si hay cambios.
Diseñado para ejecutarse como proceso en background (launchd, systemd, cron).
Independiente de cualquier LLM.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).parent.parent.resolve()
CHECKPOINTS_DIR = PROJECT_ROOT / ".checkpoints"
STATE_FILE = CHECKPOINTS_DIR / "watcher_state.json"


class CheckpointWatcher:
    def __init__(self, interval_minutes: int = 5, task_id: str = "watcher-auto"):
        self.interval_seconds = interval_minutes * 60
        self.task_id = task_id
        self.running = False
        self.last_checkpoint_time = 0
        self.base_commit = None
        self._load_state()

    def _load_state(self):
        """Carga estado persistente del watcher."""
        if STATE_FILE.exists():
            try:
                state = json.loads(STATE_FILE.read_text())
                self.last_checkpoint_time = state.get("last_checkpoint_time", 0)
                self.base_commit = state.get("base_commit")
            except Exception:
                pass

    def _save_state(self):
        """Guarda estado persistente."""
        CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)
        state = {
            "last_checkpoint_time": self.last_checkpoint_time,
            "base_commit": self.base_commit,
            "task_id": self.task_id,
        }
        STATE_FILE.write_text(json.dumps(state))

    def _run_cmd(self, cmd: list) -> subprocess.CompletedProcess:
        return subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True)

    def _has_changes(self) -> bool:
        """Verifica si hay cambios en working tree."""
        result = self._run_cmd(["git", "status", "--porcelain"])
        return bool(result.stdout.strip())

    def _get_current_commit(self) -> str:
        result = self._run_cmd(["git", "rev-parse", "HEAD"])
        return result.stdout.strip()

    def _save_checkpoint(self) -> bool:
        """Guarda checkpoint usando checkpoint_save.py."""
        if not self.base_commit:
            self.base_commit = self._get_current_commit()

        result = self._run_cmd([
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "checkpoint_save.py"),
            "save",
            self.task_id,
            "--base-commit", self.base_commit,
            "--status", "in_progress",
            "--step", f"auto-save-{int(time.time())}",
        ])

        if result.returncode == 0:
            self.last_checkpoint_time = time.time()
            self._save_state()
            print(f"[{time.strftime('%H:%M:%S')}] 💾 Auto-checkpoint guardado")
            return True
        else:
            print(f"[{time.strftime('%H:%M:%S')}] ❌ Error en auto-checkpoint: {result.stderr}")
            return False

    def _signal_handler(self, signum, frame):
        print(f"\n[{time.strftime('%H:%M:%S')}] 🛑 Señal {signum} recibida, guardando checkpoint final...")
        self.running = False
        if self._has_changes():
            self._save_checkpoint()
        sys.exit(0)

    def run(self):
        """Ejecuta el watcher en loop."""
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

        print(f"👁️  Watcher iniciado - Interval: {self.interval_seconds//60} min - Task: {self.task_id}")
        print(f"   Directorio: {PROJECT_ROOT}")
        print(f"   Presiona Ctrl+C para detener\n")

        self.running = True

        # Checkpoint inicial si hay cambios
        if self._has_changes():
            print(f"[{time.strftime('%H:%M:%S')}] 📝 Cambios detectados al inicio, guardando...")
            self._save_checkpoint()

        while self.running:
            time.sleep(min(30, self.interval_seconds))  # Check cada 30s máximo

            if not self.running:
                break

            # Verificar si pasó el intervalo
            if time.time() - self.last_checkpoint_time >= self.interval_seconds:
                if self._has_changes():
                    self._save_checkpoint()
                else:
                    print(f"[{time.strftime('%H:%M:%S')}] ⏭️  Sin cambios, saltando checkpoint")
                    self.last_checkpoint_time = time.time()
                    self._save_state()

        print(f"[{time.strftime('%H:%M:%S')}] 👋 Watcher detenido")


def install_launchd(interval_minutes: int = 5, task_id: str = "watcher-auto") -> bool:
    """Instala el watcher como servicio launchd (macOS)."""
    plist_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.cerebro.checkpoint-watcher</string>
    <key>ProgramArguments</key>
    <array>
        <string>{sys.executable}</string>
        <string>{PROJECT_ROOT / "scripts" / "checkpoint_watcher.py"}</string>
        <string>--interval</string>
        <string>{interval_minutes}</string>
        <string>--task-id</string>
        <string>{task_id}</string>
    </array>
    <key>WorkingDirectory</key>
    <string>{PROJECT_ROOT}</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>{PROJECT_ROOT / ".checkpoints" / "watcher.log"}</string>
    <key>StandardErrorPath</key>
    <string>{PROJECT_ROOT / ".checkpoints" / "watcher.err"}</string>
    <key>ThrottleInterval</key>
    <integer>10</integer>
</dict>
</plist>"""

    plist_path = Path.home() / "Library" / "LaunchAgents" / "com.cerebro.checkpoint-watcher.plist"
    plist_path.parent.mkdir(parents=True, exist_ok=True)
    plist_path.write_text(plist_content)

    # Cargar servicio
    result = subprocess.run(["launchctl", "load", str(plist_path)], capture_output=True, text=True)
    if result.returncode == 0:
        print(f"✅ Servicio launchd instalado: {plist_path}")
        print(f"   Para iniciar: launchctl start com.cerebro.checkpoint-watcher")
        print(f"   Para detener: launchctl stop com.cerebro.checkpoint-watcher")
        print(f"   Para desinstalar: launchctl unload {plist_path} && rm {plist_path}")
        return True
    else:
        print(f"❌ Error instalando launchd: {result.stderr}")
        return False


def uninstall_launchd() -> bool:
    """Desinstala el servicio launchd."""
    plist_path = Path.home() / "Library" / "LaunchAgents" / "com.cerebro.checkpoint-watcher.plist"
    if plist_path.exists():
        subprocess.run(["launchctl", "unload", str(plist_path)], capture_output=True)
        plist_path.unlink()
        print(f"✅ Servicio launchd desinstalado")
        return True
    else:
        print(f"ℹ️  No hay servicio launchd instalado")
        return False


def main():
    parser = argparse.ArgumentParser(description="Watcher de Checkpoints - Cerebro Artificial")
    parser.add_argument("--interval", type=int, default=5, help="Intervalo en minutos (default: 5)")
    parser.add_argument("--task-id", default="watcher-auto", help="ID de tarea para checkpoints automáticos")
    parser.add_argument("--install-launchd", action="store_true", help="Instalar como servicio launchd (macOS)")
    parser.add_argument("--uninstall-launchd", action="store_true", help="Desinstalar servicio launchd")
    parser.add_argument("--once", action="store_true", help="Ejecutar una sola verificación y salir")

    args = parser.parse_args()

    if args.install_launchd:
        install_launchd(args.interval, args.task_id)
        return

    if args.uninstall_launchd:
        uninstall_launchd()
        return

    watcher = CheckpointWatcher(args.interval, args.task_id)

    if args.once:
        if watcher._has_changes():
            watcher._save_checkpoint()
            print("✅ Checkpoint guardado")
        else:
            print("⏭️  Sin cambios")
    else:
        watcher.run()


if __name__ == "__main__":
    main()