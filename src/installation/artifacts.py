"""
Artifact Manager - Gestión de artefactos verificados (Gen V1, SQLite, firmas ed25519)
Implementa empaquetado Gen V1, checksums SHA256, firmas criptográficas,
y verificación de integridad.
"""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Union, BinaryIO
from enum import Enum
import time
import uuid
import hashlib
import json
import tarfile
import io
import os
import sqlite3
import threading
from pathlib import Path

# Cryptografía para ed25519
try:
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.serialization import (
        Encoding, PrivateFormat, PublicFormat, NoEncryption
    )
    from cryptography.exceptions import InvalidSignature
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False
    ed25519 = None
    InvalidSignature = Exception
    # Dummy classes for type hints when crypto is not available
    class _Ed25519PrivateKey:
        pass
    class _Ed25519PublicKey:
        pass
    ed25519 = type('ed25519', (), {
        'Ed25519PrivateKey': _Ed25519PrivateKey,
        'Ed25519PublicKey': _Ed25519PublicKey,
    })


class ArtifactType(Enum):
    GEN_V1 = "gen_v1"
    SQLITE_DB = "sqlite_db"
    CONFIG = "config"
    CERTIFICATE = "certificate"
    MODEL = "model"


class ArtifactError(Exception):
    """Error base para artefactos."""
    pass


class ArtifactNotFoundError(ArtifactError):
    """Artefacto no encontrado."""
    pass


class ArtifactVerificationError(ArtifactError):
    """Error de verificación de artefacto."""
    pass


@dataclass
class ArtifactManifest:
    """Manifiesto de artefacto Gen V1."""
    artifact_id: str
    artifact_type: str
    version: str
    name: str
    description: str
    created_at: float
    files: List[Dict]  # Lista de archivos en el paquete
    total_size: int
    sha256: str
    signature: str = ""
    public_key: str = ""
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict) -> 'ArtifactManifest':
        return cls(**data)


@dataclass
class ArtifactMetadata:
    """Metadatos de artefacto."""
    artifact_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    artifact_type: ArtifactType = ArtifactType.GEN_V1
    version: str = "1.0"
    name: str = ""
    description: str = ""
    size_bytes: int = 0
    sha256: str = ""
    signature: str = ""
    public_key: str = ""
    created_at: float = field(default_factory=time.time)
    verified_at: Optional[float] = None
    verified_by: str = ""
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["artifact_type"] = self.artifact_type.value
        return d

    @classmethod
    def from_dict(cls, data: Dict) -> 'ArtifactMetadata':
        data = data.copy()
        if "artifact_type" in data and isinstance(data["artifact_type"], str):
            data["artifact_type"] = ArtifactType(data["artifact_type"])
        return cls(**data)


class ArtifactVerifier:
    """Verificador de integridad de artefactos."""

    @staticmethod
    def compute_sha256(data: bytes) -> str:
        """Calcula SHA256 de datos."""
        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def compute_sha256_file(filepath: str) -> str:
        """Calcula SHA256 de archivo."""
        sha256 = hashlib.sha256()
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha256.update(chunk)
        return sha256.hexdigest()

    @staticmethod
    def verify_sha256(data: bytes, expected_sha256: str) -> bool:
        """Verifica SHA256."""
        return ArtifactVerifier.compute_sha256(data) == expected_sha256

    @staticmethod
    def sign_data(data: bytes, private_key: ed25519.Ed25519PrivateKey) -> str:
        """Firma datos con clave privada ed25519."""
        if not CRYPTO_AVAILABLE:
            # Placeholder para testing
            import hmac
            return hmac.new(private_key, data, hashlib.sha256).hexdigest()
        
        signature = private_key.sign(data)
        return signature.hex()

    @staticmethod
    def verify_signature(data: bytes, signature_hex: str, public_key: ed25519.Ed25519PublicKey) -> bool:
        """Verifica firma ed25519."""
        if not CRYPTO_AVAILABLE:
            return True  # Placeholder
        
        try:
            signature = bytes.fromhex(signature_hex)
            public_key.verify(signature, data)
            return True
        except (InvalidSignature, ValueError):
            return False


class ArtifactManager:
    """
    Gestor de artefactos verificados.
    
    Responsabilidades:
    - Crear artefactos Gen V1 (tarball con manifiesto)
    - Calcular y verificar checksums SHA256
    - Firmar y verificar firmas ed25519
    - Persistencia en SQLite
    - Almacenamiento en sistema de archivos
    """

    def __init__(self, storage_path: str = "data/artifacts", db_path: str = "data/artifacts.db"):
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self.verifier = ArtifactVerifier()
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self):
        """Inicializa base de datos SQLite."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS artifacts (
                    artifact_id TEXT PRIMARY KEY,
                    artifact_type TEXT NOT NULL,
                    version TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT,
                    size_bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    signature TEXT,
                    public_key TEXT,
                    created_at REAL NOT NULL,
                    verified_at REAL,
                    verified_by TEXT,
                    metadata_json TEXT,
                    storage_path TEXT
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_artifacts_type 
                ON artifacts(artifact_type)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_artifacts_name 
                ON artifacts(name)
            """)
            conn.commit()

    def _save_metadata(self, metadata: ArtifactMetadata):
        """Guarda metadatos en BD."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO artifacts
                (artifact_id, artifact_type, version, name, description, size_bytes,
                 sha256, signature, public_key, created_at, verified_at, verified_by,
                 metadata_json, storage_path)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                metadata.artifact_id,
                metadata.artifact_type.value,
                metadata.version,
                metadata.name,
                metadata.description,
                metadata.size_bytes,
                metadata.sha256,
                metadata.signature,
                metadata.public_key,
                metadata.created_at,
                metadata.verified_at,
                metadata.verified_by,
                json.dumps(metadata.metadata),
                str(metadata.metadata.get("storage_path", "")),
            ))
            conn.commit()

    def _load_metadata(self, artifact_id: str) -> Optional[ArtifactMetadata]:
        """Carga metadatos de BD."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM artifacts WHERE artifact_id = ?", 
                (artifact_id,)
            ).fetchone()
            
            if not row:
                return None
            
            return ArtifactMetadata(
                artifact_id=row["artifact_id"],
                artifact_type=ArtifactType(row["artifact_type"]),
                version=row["version"],
                name=row["name"],
                description=row["description"] or "",
                size_bytes=row["size_bytes"],
                sha256=row["sha256"],
                signature=row["signature"] or "",
                public_key=row["public_key"] or "",
                created_at=row["created_at"],
                verified_at=row["verified_at"],
                verified_by=row["verified_by"] or "",
                metadata=json.loads(row["metadata_json"] or "{}"),
            )

    def _load_all_metadata(self, artifact_type: ArtifactType = None) -> List[ArtifactMetadata]:
        """Carga todos los metadatos."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            if artifact_type:
                rows = conn.execute(
                    "SELECT artifact_id FROM artifacts WHERE artifact_type = ? ORDER BY created_at DESC",
                    (artifact_type.value,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT artifact_id FROM artifacts ORDER BY created_at DESC"
                ).fetchall()
            
            return [self._load_metadata(row["artifact_id"]) for row in rows]

    # ===== GENERACIÓN DE ARTEFACTOS GEN V1 =====

    def create_gen_v1_artifact(self, 
                               gene_bank_data: bytes,
                               name: str = "gene_bank",
                               version: str = "1.0",
                               description: str = "Gene Bank artifact",
                               metadata: Dict = None) -> tuple:
        """
        Crea artefacto Gen V1 empaquetado.
        
        Returns:
            tuple: (artifact_data: bytes, manifest: ArtifactManifest)
        """
        # Crear tarball con gene bank data
        buffer = io.BytesIO()
        artifact_id = str(uuid.uuid4())[:12]
        created_at = time.time()
        
        # Calcular SHA256 del gene_bank.json
        gene_bank_sha256 = self.verifier.compute_sha256(gene_bank_data)
        
        # Preparar lista de archivos (incluyendo manifest.json)
        files_list = [
            {"name": "gene_bank.json", "size": len(gene_bank_data), "sha256": gene_bank_sha256}
        ]
        
        with tarfile.open(fileobj=buffer, mode='w:gz') as tar:
            # Agregar gene_bank.json
            info = tarfile.TarInfo(name="gene_bank.json")
            info.size = len(gene_bank_data)
            tar.addfile(info, io.BytesIO(gene_bank_data))
            
            # Agregar manifest.json inicial (sin firma)
            initial_manifest = {
                "artifact_id": artifact_id,
                "artifact_type": "gen_v1",
                "version": version,
                "name": name,
                "description": description,
                "created_at": created_at,
                "files": files_list,
                "total_size": len(gene_bank_data),  # Temporal, se actualiza después
                "sha256": "",  # Se calculará después
                "signature": "",
                "public_key": "",
                "metadata": metadata or {},
            }
            
            manifest_data = json.dumps(initial_manifest, indent=2).encode('utf-8')
            manifest_sha256 = self.verifier.compute_sha256(manifest_data)
            
            # Agregar manifest.json a la lista de archivos
            files_list.append({"name": "manifest.json", "size": len(manifest_data), "sha256": manifest_sha256})
            
            info = tarfile.TarInfo(name="manifest.json")
            info.size = len(manifest_data)
            tar.addfile(info, io.BytesIO(manifest_data))
        
        artifact_data = buffer.getvalue()
        
        # Calcular SHA256 del artefacto completo
        sha256 = self.verifier.compute_sha256(artifact_data)
        
        # Crear manifiesto final con lista completa de archivos
        manifest = ArtifactManifest(
            artifact_id=artifact_id,
            artifact_type="gen_v1",
            version=version,
            name=name,
            description=description,
            created_at=created_at,
            files=files_list,
            total_size=len(artifact_data),
            sha256=sha256,
            metadata=metadata or {},
        )
        
        return artifact_data, manifest

    def create_artifact_from_files(self,
                                   files: Dict[str, bytes],
                                   artifact_type: ArtifactType,
                                   name: str,
                                   version: str = "1.0",
                                   description: str = "",
                                   metadata: Dict = None) -> tuple:
        """
        Crea artefacto a partir de diccionario de archivos.
        
        Args:
            files: Dict {filename: content_bytes}
            artifact_type: Tipo de artefacto
            name: Nombre del artefacto
            version: Versión
            description: Descripción
            metadata: Metadatos adicionales
            
        Returns:
            tuple: (artifact_data: bytes, manifest: ArtifactManifest)
        """
        buffer = io.BytesIO()
        file_list = []
        total_size = 0
        
        with tarfile.open(fileobj=buffer, mode='w:gz') as tar:
            for filename, content in files.items():
                file_sha256 = self.verifier.compute_sha256(content)
                file_list.append({
                    "name": filename,
                    "size": len(content),
                    "sha256": file_sha256
                })
                total_size += len(content)
                
                info = tarfile.TarInfo(name=filename)
                info.size = len(content)
                tar.addfile(info, io.BytesIO(content))
        
        artifact_data = buffer.getvalue()
        sha256 = self.verifier.compute_sha256(artifact_data)
        
        manifest = ArtifactManifest(
            artifact_id=str(uuid.uuid4())[:12],
            artifact_type=artifact_type.value,
            version=version,
            name=name,
            description=description,
            created_at=time.time(),
            files=file_list,
            total_size=len(artifact_data),
            sha256=sha256,
            metadata=metadata or {},
        )
        
        return artifact_data, manifest

    # ===== REGISTRO Y ALMACENAMIENTO =====

    def register_artifact(self,
                          artifact_type: ArtifactType,
                          name: str,
                          data: bytes,
                          version: str = "1.0",
                          description: str = "",
                          metadata: Dict = None,
                          private_key: Optional[ed25519.Ed25519PrivateKey] = None) -> ArtifactMetadata:
        """
        Registra un nuevo artefacto con verificación y firma opcional.
        """
        # Calcular SHA256
        sha256 = self.verifier.compute_sha256(data)
        
        # Firmar si se proporciona clave privada
        signature = ""
        public_key_hex = ""
        if private_key and CRYPTO_AVAILABLE:
            signature = self.verifier.sign_data(data, private_key)
            public_key = private_key.public_key()
            public_key_hex = public_key.public_bytes(
                encoding=Encoding.Raw,
                format=PublicFormat.Raw
            ).hex()
        
        # Crear metadatos
        artifact = ArtifactMetadata(
            artifact_type=artifact_type,
            version=version,
            name=name,
            description=description,
            size_bytes=len(data),
            sha256=sha256,
            signature=signature,
            public_key=public_key_hex,
            metadata=metadata or {},
        )
        
        # Guardar en sistema de archivos
        storage_file = self.storage_path / f"{artifact.artifact_id}.bin"
        with open(storage_file, 'wb') as f:
            f.write(data)
        
        artifact.metadata["storage_path"] = str(storage_file)
        
        # Guardar en BD
        with self._lock:
            self._save_metadata(artifact)
        
        return artifact

    def register_gen_v1(self,
                        gene_bank_data: bytes,
                        name: str = "gene_bank",
                        version: str = "1.0",
                        description: str = "Gene Bank artifact",
                        metadata: Dict = None,
                        private_key: Optional[ed25519.Ed25519PrivateKey] = None) -> ArtifactMetadata:
        """
        Registra artefacto Gen V1 completo.
        """
        artifact_data, manifest = self.create_gen_v1_artifact(
            gene_bank_data, name, version, description, metadata
        )
        
        # Firmar el manifiesto si hay clave privada
        if private_key and CRYPTO_AVAILABLE:
            manifest_json = json.dumps(manifest.to_dict(), sort_keys=True).encode('utf-8')
            manifest.signature = self.verifier.sign_data(manifest_json, private_key)
            public_key = private_key.public_key()
            manifest.public_key = public_key.public_bytes(
                encoding=Encoding.Raw,
                format=PublicFormat.Raw
            ).hex()
        
        # Actualizar metadatos con info del manifiesto
        artifact = ArtifactMetadata(
            artifact_id=manifest.artifact_id,
            artifact_type=ArtifactType.GEN_V1,
            version=manifest.version,
            name=manifest.name,
            description=manifest.description,
            size_bytes=manifest.total_size,
            sha256=manifest.sha256,
            signature=manifest.signature,
            public_key=manifest.public_key,
            created_at=manifest.created_at,
            metadata={
                **(metadata or {}),
                "manifest": manifest.to_dict(),
                "storage_path": "",
            },
        )
        
        # Guardar artefacto
        storage_file = self.storage_path / f"{artifact.artifact_id}.tar.gz"
        with open(storage_file, 'wb') as f:
            f.write(artifact_data)
        
        artifact.metadata["storage_path"] = str(storage_file)
        
        with self._lock:
            self._save_metadata(artifact)
        
        return artifact

    # ===== VERIFICACIÓN =====

    def verify_artifact(self, artifact_id: str, data: bytes = None) -> bool:
        """
        Verifica integridad de artefacto.
        
        Args:
            artifact_id: ID del artefacto
            data: Datos opcionales para verificar (se lee de disco si no se proporciona)
            
        Returns:
            True si verificación exitosa
        """
        metadata = self._load_metadata(artifact_id)
        if not metadata:
            raise ArtifactNotFoundError(f"Artefacto {artifact_id} no encontrado")
        
        if data is None:
            # Leer de disco
            storage_path = metadata.metadata.get("storage_path")
            if not storage_path or not os.path.exists(storage_path):
                raise ArtifactNotFoundError(f"Archivo de artefacto no encontrado en disco")
            with open(storage_path, 'rb') as f:
                data = f.read()
        
        # Verificar SHA256
        if not self.verifier.verify_sha256(data, metadata.sha256):
            raise ArtifactVerificationError(f"SHA256 mismatch para {artifact_id}")
        
        # Verificar firma si existe
        if metadata.signature and metadata.public_key and CRYPTO_AVAILABLE:
            try:
                public_key = ed25519.Ed25519PublicKey.from_public_bytes(
                    bytes.fromhex(metadata.public_key)
                )
                if not self.verifier.verify_signature(data, metadata.signature, public_key):
                    raise ArtifactVerificationError(f"Firma inválida para {artifact_id}")
            except Exception as e:
                raise ArtifactVerificationError(f"Error verificando firma: {e}")
        
        return True

    def verify_artifact_by_id(self, artifact_id: str) -> bool:
        """Verifica artefacto leyendo de disco."""
        return self.verify_artifact(artifact_id)

    def verify_signature(self, artifact_id: str, public_key: Optional[ed25519.Ed25519PublicKey] = None) -> bool:
        """Verifica firma de artefacto."""
        metadata = self._load_metadata(artifact_id)
        if not metadata:
            raise ArtifactNotFoundError(f"Artefacto {artifact_id} no encontrado")
        
        if not metadata.signature or not metadata.public_key:
            return False  # No hay firma para verificar
        
        # Leer datos
        storage_path = metadata.metadata.get("storage_path")
        if not storage_path or not os.path.exists(storage_path):
            raise ArtifactNotFoundError(f"Archivo de artefacto no encontrado")
        
        with open(storage_path, 'rb') as f:
            data = f.read()
        
        if public_key is None and CRYPTO_AVAILABLE:
            try:
                public_key = ed25519.Ed25519PublicKey.from_public_bytes(
                    bytes.fromhex(metadata.public_key)
                )
            except Exception:
                return False
        
        if public_key is None:
            return False
        
        return self.verifier.verify_signature(data, metadata.signature, public_key)

    # ===== EXTRACCIÓN =====

    def extract_artifact(self, artifact_id: str, extract_path: str = None) -> Dict[str, bytes]:
        """
        Extrae archivos de un artefacto Gen V1.
        
        Returns:
            Dict {filename: content_bytes}
        """
        metadata = self._load_metadata(artifact_id)
        if not metadata:
            raise ArtifactNotFoundError(f"Artefacto {artifact_id} no encontrado")
        
        storage_path = metadata.metadata.get("storage_path")
        if not storage_path or not os.path.exists(storage_path):
            raise ArtifactNotFoundError(f"Archivo de artefacto no encontrado")
        
        files = {}
        with tarfile.open(storage_path, 'r:gz') as tar:
            for member in tar.getmembers():
                if member.isfile():
                    f = tar.extractfile(member)
                    if f:
                        files[member.name] = f.read()
        
        # Si se proporciona extract_path, guardar archivos
        if extract_path:
            extract_dir = Path(extract_path)
            extract_dir.mkdir(parents=True, exist_ok=True)
            for filename, content in files.items():
                (extract_dir / filename).write_bytes(content)
        
        return files

    def get_manifest(self, artifact_id: str) -> Optional[ArtifactManifest]:
        """Obtiene manifiesto de artefacto Gen V1."""
        metadata = self._load_metadata(artifact_id)
        if not metadata:
            return None
        
        manifest_data = metadata.metadata.get("manifest")
        if manifest_data:
            return ArtifactManifest.from_dict(manifest_data)
        return None

    # ===== CONSULTAS =====

    def get_artifact(self, artifact_id: str) -> Optional[ArtifactMetadata]:
        """Obtiene metadatos de artefacto."""
        return self._load_metadata(artifact_id)

    def list_artifacts(self, artifact_type: ArtifactType = None) -> List[ArtifactMetadata]:
        """Lista artefactos, opcionalmente filtrados por tipo."""
        return self._load_all_metadata(artifact_type)

    def delete_artifact(self, artifact_id: str) -> bool:
        """Elimina artefacto (metadatos y archivo)."""
        metadata = self._load_metadata(artifact_id)
        if not metadata:
            return False
        
        # Eliminar archivo
        storage_path = metadata.metadata.get("storage_path")
        if storage_path and os.path.exists(storage_path):
            os.unlink(storage_path)
        
        # Eliminar de BD
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM artifacts WHERE artifact_id = ?", (artifact_id,))
            conn.commit()
        
        return True

    # ===== GENERACIÓN DE CLAVES =====

    @staticmethod
    def generate_keypair() -> tuple:
        """Genera par de claves ed25519."""
        if not CRYPTO_AVAILABLE:
            import secrets
            private = secrets.token_bytes(32)
            public = secrets.token_bytes(32)
            return private, public
        
        private_key = ed25519.Ed25519PrivateKey.generate()
        public_key = private_key.public_key()
        return private_key, public_key

    @staticmethod
    def private_key_to_bytes(private_key: ed25519.Ed25519PrivateKey) -> bytes:
        """Convierte clave privada a bytes."""
        if not CRYPTO_AVAILABLE:
            return b""
        return private_key.private_bytes(
            encoding=Encoding.Raw,
            format=PrivateFormat.Raw,
            encryption_algorithm=NoEncryption()
        )

    @staticmethod
    def public_key_to_bytes(public_key: ed25519.Ed25519PublicKey) -> bytes:
        """Convierte clave pública a bytes."""
        if not CRYPTO_AVAILABLE:
            return b""
        return public_key.public_bytes(
            encoding=Encoding.Raw,
            format=PublicFormat.Raw
        )

    @staticmethod
    def load_private_key(key_bytes: bytes) -> ed25519.Ed25519PrivateKey:
        """Carga clave privada desde bytes."""
        if not CRYPTO_AVAILABLE:
            return None
        return ed25519.Ed25519PrivateKey.from_private_bytes(key_bytes)

    @staticmethod
    def load_public_key(key_bytes: bytes) -> ed25519.Ed25519PublicKey:
        """Carga clave pública desde bytes."""
        if not CRYPTO_AVAILABLE:
            return None
        return ed25519.Ed25519PublicKey.from_public_bytes(key_bytes)


def create_artifact_manager(storage_path: str = "data/artifacts", db_path: str = "data/artifacts.db") -> ArtifactManager:
    """Factory para crear ArtifactManager."""
    return ArtifactManager(storage_path, db_path)


if __name__ == "__main__":
    # Demo básico
    import tempfile
    
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = os.path.join(tmpdir, "artifacts")
        db = os.path.join(tmpdir, "artifacts.db")
        
        manager = ArtifactManager(storage, db)
        
        # Generar claves
        private_key, public_key = ArtifactManager.generate_keypair()
        print(f"Claves generadas: private={len(ArtifactManager.private_key_to_bytes(private_key))} bytes, public={len(ArtifactManager.public_key_to_bytes(public_key))} bytes")
        
        # Crear artefacto Gen V1
        gene_bank_data = json.dumps({"genes": ["g1", "g2"], "version": 1}).encode('utf-8')
        artifact = manager.register_gen_v1(
            gene_bank_data=gene_bank_data,
            name="test-gene-bank",
            version="1.0",
            private_key=private_key
        )
        print(f"Artefacto Gen V1 creado: {artifact.artifact_id}")
        print(f"  SHA256: {artifact.sha256[:32]}...")
        print(f"  Firmado: {bool(artifact.signature)}")
        
        # Verificar
        if manager.verify_artifact_by_id(artifact.artifact_id):
            print("Verificación exitosa")
        
        # Extraer
        files = manager.extract_artifact(artifact.artifact_id)
        print(f"Archivos extraídos: {list(files.keys())}")
        for name, content in files.items():
            print(f"  {name}: {len(content)} bytes")
        
        # Listar
        artifacts = manager.list_artifacts()
        print(f"Total artefactos: {len(artifacts)}")