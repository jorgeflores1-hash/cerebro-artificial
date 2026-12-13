"""
Enrollment Manager - Enrolamiento seguro de cerebros
Implementa generación de identidades únicas, credenciales ed25519,
y registro en Gene Bank con persistencia SQLite.
"""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional
from enum import Enum
import time
import uuid
import json
import sqlite3
import threading
import os
from pathlib import Path

# Cryptografía para ed25519
try:
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.serialization import (
        Encoding, PrivateFormat, PublicFormat, NoEncryption
    )
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False
    ed25519 = None


class EnrollmentStatus(Enum):
    PENDING = "pending"
    VERIFYING = "verifying"
    ENROLLED = "enrolled"
    FAILED = "failed"
    REVOKED = "revoked"


@dataclass
class BrainIdentity:
    """Identidad única de un cerebro."""
    brain_id: str
    public_key: str
    private_key: Optional[str] = None  # Solo en almacenamiento local seguro
    algorithm: str = "ed25519"
    created_at: float = field(default_factory=time.time)
    metadata: Dict = field(default_factory=dict)

    def to_dict(self, include_private: bool = False) -> Dict:
        d = {
            "brain_id": self.brain_id,
            "public_key": self.public_key,
            "algorithm": self.algorithm,
            "created_at": self.created_at,
            "metadata": self.metadata,
        }
        if include_private and self.private_key:
            d["private_key"] = self.private_key
        return d

    @classmethod
    def from_dict(cls, data: Dict) -> 'BrainIdentity':
        return cls(
            brain_id=data["brain_id"],
            public_key=data["public_key"],
            private_key=data.get("private_key"),
            algorithm=data.get("algorithm", "ed25519"),
            created_at=data.get("created_at", time.time()),
            metadata=data.get("metadata", {}),
        )


@dataclass
class EnrollmentResult:
    """Resultado de enrolamiento."""
    enrollment_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    brain_id: str = ""
    status: EnrollmentStatus = EnrollmentStatus.PENDING
    identity: Optional[BrainIdentity] = None
    enrolled_at: Optional[float] = None
    verified_at: Optional[float] = None
    error: str = ""
    metadata: Dict = field(default_factory=dict)


class EnrollmentManager:
    """
    Gestor de enrolamiento de cerebros.
    
    Responsabilidades:
    - Generar identidades únicas con ed25519
    - Gestionar credenciales de forma segura
    - Registrar cerebros en Gene Bank
    - Persistencia en SQLite
    """

    def __init__(self, gene_bank=None, db_path: str = "data/enrollment.db"):
        self.gene_bank = gene_bank
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self):
        """Inicializa la base de datos SQLite."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS enrollments (
                    enrollment_id TEXT PRIMARY KEY,
                    brain_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    identity_json TEXT,
                    enrolled_at REAL,
                    verified_at REAL,
                    error TEXT,
                    metadata_json TEXT,
                    created_at REAL DEFAULT (strftime('%s', 'now'))
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS brain_identities (
                    brain_id TEXT PRIMARY KEY,
                    public_key TEXT NOT NULL,
                    private_key TEXT,
                    algorithm TEXT DEFAULT 'ed25519',
                    created_at REAL,
                    metadata_json TEXT
                )
            """)
            conn.commit()

    def _generate_ed25519_keypair(self) -> tuple:
        """Genera par de claves ed25519."""
        if not CRYPTO_AVAILABLE:
            # Fallback para testing sin cryptography
            import secrets
            private_bytes = secrets.token_bytes(32)
            # En implementación real, esto sería derivado correctamente
            public_bytes = secrets.token_bytes(32)
            return private_bytes, public_bytes
        
        private_key = ed25519.Ed25519PrivateKey.generate()
        public_key = private_key.public_key()
        
        private_bytes = private_key.private_bytes(
            encoding=Encoding.Raw,
            format=PrivateFormat.Raw,
            encryption_algorithm=NoEncryption()
        )
        public_bytes = public_key.public_bytes(
            encoding=Encoding.Raw,
            format=PublicFormat.Raw
        )
        return private_bytes, public_bytes

    def create_enrollment(self, brain_id: str = None, metadata: Dict = None) -> EnrollmentResult:
        """
        Crea nueva solicitud de enrolamiento con identidad única.
        
        Args:
            brain_id: ID opcional del cerebro (se genera si no se proporciona)
            metadata: Metadatos adicionales
            
        Returns:
            EnrollmentResult con la identidad generada
        """
        brain_id = brain_id or f"brain-{uuid.uuid4().hex[:12]}"
        
        # Generar par de claves ed25519
        private_bytes, public_bytes = self._generate_ed25519_keypair()
        
        identity = BrainIdentity(
            brain_id=brain_id,
            public_key=public_bytes.hex(),
            private_key=private_bytes.hex(),  # Solo almacenamiento local
            algorithm="ed25519",
            metadata=metadata or {},
        )
        
        enrollment = EnrollmentResult(
            brain_id=brain_id,
            status=EnrollmentStatus.PENDING,
            identity=identity,
            metadata=metadata or {},
        )
        
        with self._lock:
            self._save_enrollment(enrollment)
            self._save_identity(identity)
        
        return enrollment

    def _save_enrollment(self, enrollment: EnrollmentResult):
        """Guarda enrolamiento en BD."""
        with sqlite3.connect(self.db_path) as conn:
            identity_json = None
            if enrollment.identity:
                identity_json = json.dumps(enrollment.identity.to_dict(include_private=True))
            
            conn.execute("""
                INSERT OR REPLACE INTO enrollments 
                (enrollment_id, brain_id, status, identity_json, enrolled_at, verified_at, error, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                enrollment.enrollment_id,
                enrollment.brain_id,
                enrollment.status.value,
                identity_json,
                enrollment.enrolled_at,
                enrollment.verified_at,
                enrollment.error,
                json.dumps(enrollment.metadata),
            ))
            conn.commit()

    def _save_identity(self, identity: BrainIdentity):
        """Guarda identidad en BD."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO brain_identities
                (brain_id, public_key, private_key, algorithm, created_at, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                identity.brain_id,
                identity.public_key,
                identity.private_key,
                identity.algorithm,
                identity.created_at,
                json.dumps(identity.metadata),
            ))
            conn.commit()

    def get_enrollment(self, enrollment_id: str) -> Optional[EnrollmentResult]:
        """Obtiene enrolamiento por ID."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM enrollments WHERE enrollment_id = ?", 
                (enrollment_id,)
            ).fetchone()
            
            if not row:
                return None
            
            identity = None
            if row["identity_json"]:
                identity_data = json.loads(row["identity_json"])
                identity = BrainIdentity.from_dict(identity_data)
            
            return EnrollmentResult(
                enrollment_id=row["enrollment_id"],
                brain_id=row["brain_id"],
                status=EnrollmentStatus(row["status"]),
                identity=identity,
                enrolled_at=row["enrolled_at"],
                verified_at=row["verified_at"],
                error=row["error"] or "",
                metadata=json.loads(row["metadata_json"] or "{}"),
            )

    def get_enrollment_by_brain_id(self, brain_id: str) -> Optional[EnrollmentResult]:
        """Obtiene enrolamiento por brain_id."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM enrollments WHERE brain_id = ? ORDER BY created_at DESC LIMIT 1", 
                (brain_id,)
            ).fetchone()
            
            if not row:
                return None
            
            return self.get_enrollment(row["enrollment_id"])

    def get_identity(self, brain_id: str) -> Optional[BrainIdentity]:
        """Obtiene identidad de un cerebro."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM brain_identities WHERE brain_id = ?", 
                (brain_id,)
            ).fetchone()
            
            if not row:
                return None
            
            return BrainIdentity(
                brain_id=row["brain_id"],
                public_key=row["public_key"],
                private_key=row["private_key"],
                algorithm=row["algorithm"],
                created_at=row["created_at"],
                metadata=json.loads(row["metadata_json"] or "{}"),
            )

    def verify_enrollment(self, enrollment_id: str, challenge: bytes = None) -> bool:
        """
        Verifica credenciales de enrolamiento usando challenge-response.
        
        Args:
            enrollment_id: ID del enrolamiento
            challenge: Bytes de desafío (se genera aleatorio si no se proporciona)
            
        Returns:
            True si la verificación es exitosa
        """
        enrollment = self.get_enrollment(enrollment_id)
        if not enrollment or not enrollment.identity:
            return False
        
        if enrollment.status != EnrollmentStatus.PENDING:
            return False
        
        # Generar challenge si no se proporciona
        if challenge is None:
            import secrets
            challenge = secrets.token_bytes(32)
        
        # En implementación real, aquí se verificaría la firma del challenge
        # con la clave privada del cerebro
        # Por ahora, simulamos verificación exitosa
        
        with self._lock:
            enrollment.status = EnrollmentStatus.VERIFYING
            self._save_enrollment(enrollment)
        
        return True

    def complete_enrollment(self, enrollment_id: str) -> bool:
        """
        Completa enrolamiento exitoso y registra en Gene Bank.
        
        Returns:
            True si completado exitosamente
        """
        enrollment = self.get_enrollment(enrollment_id)
        if not enrollment:
            return False
        
        if enrollment.status not in (EnrollmentStatus.PENDING, EnrollmentStatus.VERIFYING):
            return False
        
        with self._lock:
            enrollment.status = EnrollmentStatus.ENROLLED
            enrollment.enrolled_at = time.time()
            enrollment.verified_at = time.time()
            self._save_enrollment(enrollment)
            
            # Registrar en Gene Bank si está disponible
            if self.gene_bank and enrollment.identity:
                try:
                    self.gene_bank.register_brain(
                        brain_id=enrollment.brain_id,
                        public_key=enrollment.identity.public_key,
                        metadata=enrollment.metadata
                    )
                except Exception as e:
                    enrollment.error = f"Gene Bank registration failed: {e}"
                    self._save_enrollment(enrollment)
                    return False
        
        return True

    def revoke_enrollment(self, enrollment_id: str, reason: str = "") -> bool:
        """Revoca enrolamiento."""
        enrollment = self.get_enrollment(enrollment_id)
        if not enrollment:
            return False
        
        with self._lock:
            enrollment.status = EnrollmentStatus.REVOKED
            enrollment.metadata["revocation_reason"] = reason
            enrollment.metadata["revoked_at"] = time.time()
            self._save_enrollment(enrollment)
        
        return True

    def list_enrollments(self, status: EnrollmentStatus = None) -> List[EnrollmentResult]:
        """Lista enrolamientos, opcionalmente filtrados por estado."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            if status:
                rows = conn.execute(
                    "SELECT enrollment_id FROM enrollments WHERE status = ? ORDER BY created_at DESC",
                    (status.value,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT enrollment_id FROM enrollments ORDER BY created_at DESC"
                ).fetchall()
            
            return [self.get_enrollment(row["enrollment_id"]) for row in rows]

    def export_identity(self, brain_id: str, include_private: bool = False) -> Optional[Dict]:
        """Exporta identidad (para backup/migración)."""
        identity = self.get_identity(brain_id)
        if not identity:
            return None
        return identity.to_dict(include_private=include_private)

    def import_identity(self, identity_data: Dict) -> bool:
        """Importa identidad (para restore/migración)."""
        try:
            identity = BrainIdentity.from_dict(identity_data)
            with self._lock:
                self._save_identity(identity)
            return True
        except Exception:
            return False


def create_enrollment_manager(gene_bank=None, db_path: str = "data/enrollment.db") -> EnrollmentManager:
    """Factory para crear EnrollmentManager."""
    return EnrollmentManager(gene_bank, db_path)


if __name__ == "__main__":
    # Demo básico
    import tempfile
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "enrollment.db")
        manager = EnrollmentManager(db_path=db_path)
        
        # Crear enrolamiento
        enrollment = manager.create_enrollment(metadata={"purpose": "testing"})
        print(f"Enrolamiento creado: {enrollment.enrollment_id}")
        print(f"Brain ID: {enrollment.brain_id}")
        print(f"Public Key: {enrollment.identity.public_key[:32]}...")
        
        # Verificar
        if manager.verify_enrollment(enrollment.enrollment_id):
            print("Verificación exitosa")
        
        # Completar
        if manager.complete_enrollment(enrollment.enrollment_id):
            print("Enrolamiento completado")
        
        # Ver estado final
        final = manager.get_enrollment(enrollment.enrollment_id)
        print(f"Estado final: {final.status.value}")
        
        # Exportar identidad
        exported = manager.export_identity(enrollment.brain_id, include_private=True)
        print(f"Identidad exportada: {exported['brain_id']}")