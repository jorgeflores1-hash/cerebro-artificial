"""
Lifecycle Manager - Gestión del ciclo de vida de la instalación
Implementa install/update/rollback/uninstall/status/health con snapshots y persistencia.
"""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Callable
from enum import Enum
import time
import uuid
import shutil
import json
import os
import sqlite3
import threading
import subprocess
import tarfile
import tempfile
from pathlib import Path


class LifecycleStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    CANCELLED = "cancelled"


class LifecycleAction(Enum):
    INSTALL = "install"
    UPDATE = "update"
    ROLLBACK = "rollback"
    UNINSTALL = "uninstall"
    STATUS = "status"
    HEALTH = "health"


@dataclass
class LifecycleOperation:
    operation_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    action: LifecycleAction = LifecycleAction.INSTALL
    status: LifecycleStatus = LifecycleStatus.PENDING
    target_version: str = ""
    current_version: str = ""
    started_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    error: str = ""
    metadata: Dict = field(default_factory=dict)
    snapshot_id: str = ""

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["action"] = self.action.value
        d["status"] = self.status.value
        return d

    @classmethod
    def from_dict(cls, data: Dict) -> 'LifecycleOperation':
        data = data.copy()
        data["action"] = LifecycleAction(data["action"])
        data["status"] = LifecycleStatus(data["status"])
        return cls(**data)


@dataclass
class InstallationConfig:
    version: str = "1.0.0"
    install_path: str = "/opt/cerebro"
    data_path: str = "/var/lib/cerebro"
    config_path: str = "/etc/cerebro"
    auto_start: bool = True
    enable_netbird: bool = True
    enable_k3s: bool = False


@dataclass
class Snapshot:
    """Snapshot del sistema para rollback."""
    snapshot_id: str
    created_at: float
    version: str
    files: List[str]  # Archivos respaldados
    db_paths: List[str]
    config_backup: str
    size_bytes: int


class LifecycleManager:
    """
    Gestor del ciclo de vida de la instalación.
    
    Responsabilidades:
    - Instalación completa con preflight checks
    - Actualizaciones con snapshot automático y rollback
    - Rollback manual a snapshots previos
    - Desinstalación con opción de preservar datos
    - Estado y health checks integrados
    - Persistencia de operaciones en SQLite
    """

    def __init__(self, 
                 config: InstallationConfig = None,
                 db_path: str = "data/lifecycle.db",
                 preflight_checker=None,
                 health_checker=None,
                 enrollment_manager=None,
                 artifact_manager=None,
                 netbird_auth=None):
        self.config = config or InstallationConfig()
        self.db_path = db_path
        self.preflight_checker = preflight_checker
        self.health_checker = health_checker
        self.enrollment_manager = enrollment_manager
        self.artifact_manager = artifact_manager
        self.netbird_auth = netbird_auth
        self.current_version = "0.0.0"
        self.installation_path = self.config.install_path
        self.data_path = self.config.data_path
        self.backup_path = Path(self.config.data_path) / "backups"
        self.snapshots_path = self.backup_path / "snapshots"
        self._lock = threading.Lock()
        
        # Crear directorios
        self.backup_path.mkdir(parents=True, exist_ok=True)
        self.snapshots_path.mkdir(parents=True, exist_ok=True)
        
        self._init_db()
        self._load_current_version()

    def _init_db(self):
        """Inicializa base de datos SQLite."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS operations (
                    operation_id TEXT PRIMARY KEY,
                    action TEXT NOT NULL,
                    status TEXT NOT NULL,
                    target_version TEXT,
                    current_version TEXT,
                    started_at REAL NOT NULL,
                    completed_at REAL,
                    error TEXT,
                    metadata_json TEXT,
                    snapshot_id TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    version TEXT NOT NULL,
                    files_json TEXT,
                    db_paths_json TEXT,
                    config_backup TEXT,
                    size_bytes INTEGER
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS installation_info (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            conn.commit()

    def _save_operation(self, op: LifecycleOperation):
        """Guarda operación en BD."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO operations
                (operation_id, action, status, target_version, current_version,
                 started_at, completed_at, error, metadata_json, snapshot_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                op.operation_id,
                op.action.value,
                op.status.value,
                op.target_version,
                op.current_version,
                op.started_at,
                op.completed_at,
                op.error,
                json.dumps(op.metadata),
                op.snapshot_id,
            ))
            conn.commit()

    def _load_operation(self, operation_id: str) -> Optional[LifecycleOperation]:
        """Carga operación de BD."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM operations WHERE operation_id = ?", 
                (operation_id,)
            ).fetchone()
            
            if not row:
                return None
            
            return LifecycleOperation.from_dict({
                "operation_id": row["operation_id"],
                "action": row["action"],
                "status": row["status"],
                "target_version": row["target_version"] or "",
                "current_version": row["current_version"] or "",
                "started_at": row["started_at"],
                "completed_at": row["completed_at"],
                "error": row["error"] or "",
                "metadata": json.loads(row["metadata_json"] or "{}"),
                "snapshot_id": row["snapshot_id"] or "",
            })

    def _load_operations(self) -> List[LifecycleOperation]:
        """Carga todas las operaciones."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT operation_id FROM operations ORDER BY started_at DESC"
            ).fetchall()
            
            return [self._load_operation(row["operation_id"]) for row in rows]

    def _load_current_version(self):
        """Carga versión actual de BD."""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT value FROM installation_info WHERE key = 'current_version'"
            ).fetchone()
            if row:
                self.current_version = row[0]

    def _save_current_version(self, version: str):
        """Guarda versión actual en BD."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO installation_info (key, value) VALUES (?, ?)
            """, ("current_version", version))
            conn.commit()
        self.current_version = version

    # ===== OPERACIONES PRINCIPALES =====

    def install(self, config: InstallationConfig = None) -> LifecycleOperation:
        """
        Instalación completa del sistema.
        
        Args:
            config: Configuración de instalación (opcional)
            
        Returns:
            LifecycleOperation con resultado
        """
        config = config or self.config
        op = self._create_operation(LifecycleAction.INSTALL, config)
        
        try:
            self._execute_install(op, config)
            op.status = LifecycleStatus.COMPLETED
            op.completed_at = time.time()
            self._save_current_version(config.version)
        except Exception as e:
            op.status = LifecycleStatus.FAILED
            op.error = str(e)
            op.completed_at = time.time()
            raise
        finally:
            self._save_operation(op)
        
        return op

    def update(self, target_version: str = None, config: InstallationConfig = None) -> LifecycleOperation:
        """
        Actualización a nueva versión con snapshot automático.
        
        Args:
            target_version: Versión objetivo (opcional, usa config.version)
            config: Configuración (opcional)
            
        Returns:
            LifecycleOperation con resultado
        """
        config = config or self.config
        target = target_version or config.version
        op = self._create_operation(LifecycleAction.UPDATE, config)
        op.current_version = self.current_version
        op.target_version = target
        
        try:
            # Snapshot pre-actualización
            snapshot_id = self._create_snapshot()
            op.snapshot_id = snapshot_id
            
            # Ejecutar actualización
            self._execute_update(op, config, target)
            
            op.status = LifecycleStatus.COMPLETED
            op.completed_at = time.time()
            self._save_current_version(target)
        except Exception as e:
            op.status = LifecycleStatus.FAILED
            op.error = str(e)
            op.completed_at = time.time()
            # Rollback automático si hay snapshot
            if op.snapshot_id:
                try:
                    self._execute_rollback_to_snapshot(op.snapshot_id)
                    op.status = LifecycleStatus.ROLLED_BACK
                except Exception as rb_e:
                    op.metadata["rollback_error"] = str(rb_e)
            raise
        finally:
            self._save_operation(op)
        
        return op

    def rollback(self, reason: str = "", snapshot_id: str = None) -> LifecycleOperation:
        """
        Rollback a snapshot previo.
        
        Args:
            reason: Motivo del rollback
            snapshot_id: ID del snapshot (usa el más reciente si no se especifica)
            
        Returns:
            LifecycleOperation con resultado
        """
        op = self._create_operation(LifecycleAction.ROLLBACK, self.config)
        op.metadata["reason"] = reason
        op.target_version = "previous"
        
        try:
            if snapshot_id is None:
                # Usar snapshot más reciente
                snapshots = self.list_snapshots()
                if not snapshots:
                    raise RuntimeError("No hay snapshots disponibles para rollback")
                snapshot_id = snapshots[0].snapshot_id
            
            op.snapshot_id = snapshot_id
            self._execute_rollback_to_snapshot(snapshot_id)
            
            # Obtener versión del snapshot
            snapshot = self.get_snapshot(snapshot_id)
            if snapshot:
                self._save_current_version(snapshot.version)
            
            op.status = LifecycleStatus.COMPLETED
            op.completed_at = time.time()
        except Exception as e:
            op.status = LifecycleStatus.FAILED
            op.error = str(e)
            op.completed_at = time.time()
            raise RuntimeError(f"Rollback falló: {e}")
        finally:
            self._save_operation(op)
        
        return op

    def uninstall(self, preserve_data: bool = False) -> LifecycleOperation:
        """
        Desinstalación completa.
        
        Args:
            preserve_data: Si True, preserva directorio de datos
            
        Returns:
            LifecycleOperation con resultado
        """
        op = self._create_operation(LifecycleAction.UNINSTALL, self.config)
        op.metadata["preserve_data"] = preserve_data
        
        try:
            self._execute_uninstall(preserve_data)
            op.status = LifecycleStatus.COMPLETED
            op.completed_at = time.time()
            self._save_current_version("0.0.0")
        except Exception as e:
            op.status = LifecycleStatus.FAILED
            op.error = str(e)
            op.completed_at = time.time()
            raise
        finally:
            self._save_operation(op)
        
        return op

    def status(self) -> Dict:
        """Estado actual de la instalación."""
        last_op = self.get_last_operation()
        
        return {
            "current_version": self.current_version,
            "installation_path": self.installation_path,
            "data_path": self.data_path,
            "last_operation": last_op.to_dict() if last_op else None,
            "snapshots_count": len(self.list_snapshots()),
            "config": {
                "version": self.config.version,
                "auto_start": self.config.auto_start,
                "enable_netbird": self.config.enable_netbird,
                "enable_k3s": self.config.enable_k3s,
            },
        }

    def health_check(self) -> Dict:
        """Health check del sistema instalado."""
        if self.health_checker:
            health = self.health_checker.check_all()
            return health.to_dict()
        
        # Fallback básico
        return {
            "status": "unknown",
            "version": self.current_version,
            "uptime": 0,
            "components": {},
        }

    def get_operation(self, operation_id: str) -> Optional[LifecycleOperation]:
        """Obtiene operación por ID."""
        return self._load_operation(operation_id)

    def get_last_operation(self) -> Optional[LifecycleOperation]:
        """Obtiene la última operación."""
        operations = self._load_operations()
        return operations[0] if operations else None

    def list_operations(self, action: LifecycleAction = None, 
                       status: LifecycleStatus = None) -> List[LifecycleOperation]:
        """Lista operaciones, opcionalmente filtradas."""
        operations = self._load_operations()
        
        if action:
            operations = [o for o in operations if o.action == action]
        if status:
            operations = [o for o in operations if o.status == status]
        
        return operations

    # ===== SNAPSHOTS =====

    def _create_snapshot(self) -> str:
        """Crea snapshot del estado actual."""
        snapshot_id = f"snapshot_{int(time.time())}_{uuid.uuid4().hex[:8]}"
        snapshot_path = self.snapshots_path / snapshot_id
        snapshot_path.mkdir(parents=True, exist_ok=True)
        
        files = []
        db_paths = []
        total_size = 0
        
        # Backup directorio de instalación
        if os.path.exists(self.installation_path):
            for root, dirs, filenames in os.walk(self.installation_path):
                for f in filenames:
                    src = os.path.join(root, f)
                    rel = os.path.relpath(src, self.installation_path)
                    dst = snapshot_path / "installation" / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                    files.append(rel)
                    total_size += os.path.getsize(src)
        
        # Backup bases de datos
        for db_file in ["cerebro.db", "enrollment.db", "artifacts.db", "lifecycle.db", "consent.db", "netbird_tokens.json"]:
            db_path = Path(self.data_path) / db_file
            if db_path.exists():
                dst = snapshot_path / "databases" / db_file
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(db_path, dst)
                db_paths.append(str(db_path))
                total_size += os.path.getsize(db_path)
        
        # Backup config
        config_backup = ""
        config_dir = Path(self.config.config_path)
        if config_dir.exists():
            config_backup = str(snapshot_path / "config")
            config_backup_path = Path(config_backup)
            config_backup_path.mkdir(parents=True, exist_ok=True)
            for f in config_dir.iterdir():
                if f.is_file():
                    shutil.copy2(f, config_backup_path / f.name)
        
        # Guardar metadata del snapshot
        snapshot = Snapshot(
            snapshot_id=snapshot_id,
            created_at=time.time(),
            version=self.current_version,
            files=files,
            db_paths=db_paths,
            config_backup=config_backup,
            size_bytes=total_size,
        )
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO snapshots
                (snapshot_id, created_at, version, files_json, db_paths_json, config_backup, size_bytes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                snapshot.snapshot_id,
                snapshot.created_at,
                snapshot.version,
                json.dumps(snapshot.files),
                json.dumps(snapshot.db_paths),
                snapshot.config_backup,
                snapshot.size_bytes,
            ))
            conn.commit()
        
        return snapshot_id

    def get_snapshot(self, snapshot_id: str) -> Optional[Snapshot]:
        """Obtiene información de un snapshot."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM snapshots WHERE snapshot_id = ?", 
                (snapshot_id,)
            ).fetchone()
            
            if not row:
                return None
            
            return Snapshot(
                snapshot_id=row["snapshot_id"],
                created_at=row["created_at"],
                version=row["version"],
                files=json.loads(row["files_json"]),
                db_paths=json.loads(row["db_paths_json"]),
                config_backup=row["config_backup"],
                size_bytes=row["size_bytes"],
            )

    def list_snapshots(self) -> List[Snapshot]:
        """Lista todos los snapshots."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT snapshot_id FROM snapshots ORDER BY created_at DESC"
            ).fetchall()
            
            return [self.get_snapshot(row["snapshot_id"]) for row in rows]

    def _execute_rollback_to_snapshot(self, snapshot_id: str):
        """Ejecuta rollback a un snapshot específico."""
        snapshot = self.get_snapshot(snapshot_id)
        if not snapshot:
            raise RuntimeError(f"Snapshot {snapshot_id} no encontrado")
        
        snapshot_path = self.snapshots_path / snapshot_id
        if not snapshot_path.exists():
            raise RuntimeError(f"Archivos de snapshot no encontrados")
        
        # Restaurar instalación
        install_backup = snapshot_path / "installation"
        if install_backup.exists():
            if os.path.exists(self.installation_path):
                shutil.rmtree(self.installation_path)
            shutil.copytree(install_backup, self.installation_path)
        
        # Restaurar bases de datos
        db_backup = snapshot_path / "databases"
        if db_backup.exists():
            for db_file in db_backup.iterdir():
                if db_file.is_file():
                    dst = Path(self.data_path) / db_file.name
                    shutil.copy2(db_file, dst)
        
        # Restaurar config
        if snapshot.config_backup and os.path.exists(snapshot.config_backup):
            config_dst = Path(self.config.config_path)
            if config_dst.exists():
                shutil.rmtree(config_dst)
            shutil.copytree(snapshot.config_backup, config_dst)

    # ===== EJECUCIÓN DE OPERACIONES =====

    def _create_operation(self, action: LifecycleAction, config: InstallationConfig) -> LifecycleOperation:
        op = LifecycleOperation(
            operation_id=str(uuid.uuid4())[:12],
            action=action,
            target_version=config.version,
            current_version=self.current_version,
        )
        self._save_operation(op)
        return op

    def _execute_install(self, op: LifecycleOperation, config: InstallationConfig):
        """Ejecuta instalación completa."""
        # 1. Preflight checks
        if self.preflight_checker:
            result = self.preflight_checker.check_all()
            if result.overall_status.value == "fail":
                raise RuntimeError(f"Preflight checks fallidos: {result.summary}")
        
        # 2. Crear directorios
        self._create_directories(config)
        
        # 3. Instalar artefactos (binarios, configs)
        self._install_artifacts(config)
        
        # 4. Inicializar SQLite
        self._init_sqlite()
        
        # 5. Configurar NetBird si habilitado
        if config.enable_netbird and self.netbird_auth:
            self._setup_netbird()
        
        # 6. Configurar servicio (systemd, launchd)
        if config.auto_start:
            self._setup_service(config)

    def _execute_update(self, op: LifecycleOperation, config: InstallationConfig, target_version: str):
        """Ejecuta actualización."""
        # 1. Backup pre-update (además del snapshot)
        self._backup_current()
        
        # 2. Descargar nueva versión (simulado)
        self._download_version(target_version)
        
        # 3. Instalar nuevos artefactos
        self._install_artifacts(config)
        
        # 4. Aplicar migraciones de BD
        self._apply_migrations()
        
        # 5. Health check post-update
        self._post_update_health_check()

    def _execute_uninstall(self, preserve_data: bool):
        """Ejecuta desinstalación."""
        # 1. Detener servicios
        self._stop_services()
        
        # 2. Eliminar binarios e instalación
        if os.path.exists(self.installation_path):
            shutil.rmtree(self.installation_path)
        
        # 3. Limpiar datos si no se preservan
        if not preserve_data and os.path.exists(self.data_path):
            shutil.rmtree(self.data_path)
        
        # 4. Limpiar config
        config_path = Path(self.config.config_path)
        if config_path.exists():
            shutil.rmtree(config_path)

    def _run_preflight(self):
        """Ejecuta preflight checks."""
        if self.preflight_checker:
            result = self.preflight_checker.check_all()
            if result.overall_status.value == "fail":
                raise RuntimeError(f"Preflight checks fallidos: {result.summary}")

    def _create_directories(self, config: InstallationConfig):
        """Crea directorios necesarios."""
        dirs = [
            config.install_path,
            config.data_path,
            config.config_path,
            self.backup_path,
            self.snapshots_path,
        ]
        for d in dirs:
            Path(d).mkdir(parents=True, exist_ok=True)

    def _install_artifacts(self, config: InstallationConfig):
        """Instala artefactos (binarios, configs)."""
        # En implementación real: descargar y extraer artefactos
        # Por ahora, crear archivos de marcador
        install_dir = Path(config.install_path)
        install_dir.mkdir(parents=True, exist_ok=True)
        
        # Crear versión
        (install_dir / "VERSION").write_text(config.version)
        
        # Crear config básica
        config_dir = Path(config.config_path)
        config_dir.mkdir(parents=True, exist_ok=True)
        (config_dir / "config.yaml").write_text(f"""
version: {config.version}
install_path: {config.install_path}
data_path: {config.data_path}
auto_start: {config.auto_start}
enable_netbird: {config.enable_netbird}
enable_k3s: {config.enable_k3s}
""")

    def _init_sqlite(self):
        """Inicializa bases de datos SQLite."""
        # Las BD se inicializan automáticamente al usar los managers
        pass

    def _setup_netbird(self):
        """Configura NetBird."""
        if self.netbird_auth:
            # Configurar NetBird con setup key si existe
            pass

    def _setup_service(self, config: InstallationConfig):
        """Configura servicio del sistema (systemd/launchd)."""
        # En implementación real: crear archivos de servicio
        pass

    def _stop_services(self):
        """Detiene servicios."""
        pass

    def _backup_current(self):
        """Backup rápido pre-update."""
        pass

    def _download_version(self, version: str):
        """Descarga versión (simulado)."""
        # En implementación real: descargar desde registry
        pass

    def _apply_migrations(self):
        """Aplica migraciones de BD."""
        pass

    def _post_update_health_check(self):
        """Health check post-actualización."""
        if self.health_checker:
            health = self.health_checker.check_all()
            if health.overall_status == LifecycleStatus.FAILED:
                raise RuntimeError("Health check post-update falló")


def create_lifecycle_manager(config: InstallationConfig = None, **kwargs) -> LifecycleManager:
    """Factory para crear LifecycleManager."""
    return LifecycleManager(config, **kwargs)


if __name__ == "__main__":
    # Demo básico
    import tempfile
    
    with tempfile.TemporaryDirectory() as tmpdir:
        config = InstallationConfig(
            version="1.0.0",
            install_path=os.path.join(tmpdir, "install"),
            data_path=os.path.join(tmpdir, "data"),
            config_path=os.path.join(tmpdir, "config"),
        )
        
        manager = LifecycleManager(config=config, db_path=os.path.join(tmpdir, "lifecycle.db"))
        
        print("=== Instalación ===")
        op = manager.install()
        print(f"Operación: {op.operation_id}")
        print(f"Estado: {op.status.value}")
        
        print("\n=== Estado ===")
        print(json.dumps(manager.status(), indent=2))
        
        print("\n=== Health Check ===")
        print(json.dumps(manager.health_check(), indent=2))
        
        print("\n=== Actualización ===")
        op2 = manager.update(target_version="1.1.0")
        print(f"Operación: {op2.operation_id}")
        print(f"Estado: {op2.status.value}")
        print(f"Versión: {manager.current_version}")
        
        print("\n=== Snapshots ===")
        for snap in manager.list_snapshots():
            print(f"  {snap.snapshot_id}: v{snap.version} ({snap.size_bytes} bytes)")
        
        print("\n=== Rollback ===")
        op3 = manager.rollback()
        print(f"Operación: {op3.operation_id}")
        print(f"Estado: {op3.status.value}")
        print(f"Versión: {manager.current_version}")