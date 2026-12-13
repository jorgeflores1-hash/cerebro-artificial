"""Tests para Artifact Manager."""

import pytest
import sys
import tempfile
import os
import json
import time
import hashlib
from pathlib import Path
sys.path.insert(0, "src")

from installation.artifacts import (
    ArtifactManager, ArtifactMetadata, ArtifactManifest,
    ArtifactType, ArtifactVerifier, ArtifactError,
    ArtifactNotFoundError, ArtifactVerificationError,
    create_artifact_manager
)


@pytest.fixture
def temp_dirs():
    """Directorios temporales."""
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = os.path.join(tmpdir, "artifacts")
        db = os.path.join(tmpdir, "artifacts.db")
        yield storage, db


class TestArtifactVerifier:
    """Tests para ArtifactVerifier."""

    def test_compute_sha256(self):
        """Test cálculo SHA256."""
        data = b"test data"
        sha256 = ArtifactVerifier.compute_sha256(data)
        
        assert len(sha256) == 64
        assert sha256 == hashlib.sha256(data).hexdigest()

    def test_verify_sha256_match(self):
        """Test verificación SHA256 correcta."""
        data = b"test data"
        sha256 = ArtifactVerifier.compute_sha256(data)
        
        result = ArtifactVerifier.verify_sha256(data, sha256)
        assert result is True

    def test_verify_sha256_mismatch(self):
        """Test verificación SHA256 incorrecta."""
        data = b"test data"
        wrong_sha256 = "0" * 64
        
        result = ArtifactVerifier.verify_sha256(data, wrong_sha256)
        assert result is False

    def test_compute_sha256_file(self):
        """Test cálculo SHA256 de archivo."""
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"file content")
            path = f.name
        
        try:
            sha256 = ArtifactVerifier.compute_sha256_file(path)
            assert len(sha256) == 64
        finally:
            os.unlink(path)


class TestArtifactManifest:
    """Tests para ArtifactManifest."""

    def test_manifest_creation(self):
        """Test creación de manifiesto."""
        manifest = ArtifactManifest(
            artifact_id="art-123",
            artifact_type="gen_v1",
            version="1.0",
            name="test",
            description="Test artifact",
            created_at=time.time(),
            files=[{"name": "test.json", "size": 100, "sha256": "abc"}],
            total_size=1000,
            sha256="def",
        )
        
        assert manifest.artifact_id == "art-123"
        assert manifest.artifact_type == "gen_v1"

    def test_manifest_serialization(self):
        """Test serialización/deserialización."""
        manifest = ArtifactManifest(
            artifact_id="art-123",
            artifact_type="gen_v1",
            version="1.0",
            name="test",
            description="Test artifact",
            created_at=time.time(),
            files=[{"name": "test.json", "size": 100, "sha256": "abc"}],
            total_size=1000,
            sha256="def",
            signature="sig",
            public_key="pub",
            metadata={"key": "value"},
        )
        
        data = manifest.to_dict()
        restored = ArtifactManifest.from_dict(data)
        
        assert restored.artifact_id == "art-123"
        assert restored.signature == "sig"
        assert restored.metadata == {"key": "value"}


class TestArtifactMetadata:
    """Tests para ArtifactMetadata."""

    def test_metadata_creation(self):
        """Test creación de metadatos."""
        metadata = ArtifactMetadata(
            artifact_id="art-123",
            artifact_type=ArtifactType.GEN_V1,
            name="test",
            sha256="abc123",
        )
        
        assert metadata.artifact_type == ArtifactType.GEN_V1

    def test_metadata_serialization(self):
        """Test serialización."""
        metadata = ArtifactMetadata(
            artifact_id="art-123",
            artifact_type=ArtifactType.GEN_V1,
            name="test",
            sha256="abc123",
            metadata={"custom": "data"},
        )
        
        data = metadata.to_dict()
        assert data["artifact_type"] == "gen_v1"
        assert data["metadata"]["custom"] == "data"
        
        restored = ArtifactMetadata.from_dict(data)
        assert restored.artifact_type == ArtifactType.GEN_V1
        assert restored.metadata["custom"] == "data"


class TestArtifactManager:
    """Tests para ArtifactManager."""

    @pytest.fixture
    def manager(self, temp_dirs):
        """Instancia de ArtifactManager."""
        storage, db = temp_dirs
        return ArtifactManager(storage, db)

    def test_register_artifact(self, manager):
        """Test registro de artefacto."""
        data = b"test artifact content"
        artifact = manager.register_artifact(
            artifact_type=ArtifactType.CONFIG,
            name="test-config",
            data=data,
            version="1.0",
            description="Test config",
        )
        
        assert artifact.artifact_id is not None
        assert artifact.name == "test-config"
        assert artifact.artifact_type == ArtifactType.CONFIG
        assert artifact.size_bytes == len(data)
        assert artifact.sha256 == ArtifactVerifier.compute_sha256(data)
        assert artifact.signature == ""  # Sin firma sin clave privada

    def test_register_artifact_with_metadata(self, manager):
        """Test registro con metadatos."""
        data = b"test"
        artifact = manager.register_artifact(
            artifact_type=ArtifactType.CONFIG,
            name="test",
            data=data,
            metadata={"author": "test", "env": "dev"},
        )
        
        assert artifact.metadata["author"] == "test"
        assert artifact.metadata["env"] == "dev"

    def test_get_artifact(self, manager):
        """Test obtención de artefacto."""
        data = b"test"
        artifact = manager.register_artifact(
            artifact_type=ArtifactType.CONFIG,
            name="test",
            data=data,
        )
        
        retrieved = manager.get_artifact(artifact.artifact_id)
        
        assert retrieved is not None
        assert retrieved.artifact_id == artifact.artifact_id
        assert retrieved.sha256 == artifact.sha256

    def test_get_artifact_not_found(self, manager):
        """Test obtención de artefacto inexistente."""
        retrieved = manager.get_artifact("nonexistent")
        assert retrieved is None

    def test_list_artifacts(self, manager):
        """Test listado de artefactos."""
        manager.register_artifact(ArtifactType.CONFIG, "config1", b"data1")
        manager.register_artifact(ArtifactType.GEN_V1, "gen1", b"data2")
        manager.register_artifact(ArtifactType.MODEL, "model1", b"data3")
        
        all_artifacts = manager.list_artifacts()
        assert len(all_artifacts) == 3
        
        gen_v1 = manager.list_artifacts(ArtifactType.GEN_V1)
        assert len(gen_v1) == 1
        assert gen_v1[0].name == "gen1"

    def test_verify_artifact_success(self, manager):
        """Test verificación exitosa."""
        data = b"test artifact content"
        artifact = manager.register_artifact(
            artifact_type=ArtifactType.CONFIG,
            name="test",
            data=data,
        )
        
        result = manager.verify_artifact(artifact.artifact_id, data)
        assert result is True

    def test_verify_artifact_mismatch(self, manager):
        """Test verificación con datos incorrectos."""
        data = b"test artifact content"
        artifact = manager.register_artifact(
            artifact_type=ArtifactType.CONFIG,
            name="test",
            data=data,
        )
        
        with pytest.raises(ArtifactVerificationError):
            manager.verify_artifact(artifact.artifact_id, b"wrong data")

    def test_verify_artifact_not_found(self, manager):
        """Test verificación de artefacto inexistente."""
        with pytest.raises(ArtifactNotFoundError):
            manager.verify_artifact("nonexistent", b"data")

    def test_verify_artifact_from_disk(self, manager):
        """Test verificación leyendo de disco."""
        data = b"test artifact content"
        artifact = manager.register_artifact(
            artifact_type=ArtifactType.CONFIG,
            name="test",
            data=data,
        )
        
        result = manager.verify_artifact_by_id(artifact.artifact_id)
        assert result is True

    def test_delete_artifact(self, manager):
        """Test eliminación de artefacto."""
        data = b"test"
        artifact = manager.register_artifact(
            artifact_type=ArtifactType.CONFIG,
            name="test",
            data=data,
        )
        
        result = manager.delete_artifact(artifact.artifact_id)
        assert result is True
        
        retrieved = manager.get_artifact(artifact.artifact_id)
        assert retrieved is None
        
        # Verificar que el archivo se eliminó
        storage_path = Path(artifact.metadata.get("storage_path", ""))
        assert not storage_path.exists()

    def test_delete_nonexistent_artifact(self, manager):
        """Test eliminación de artefacto inexistente."""
        result = manager.delete_artifact("nonexistent")
        assert result is False


class TestGenV1Artifacts:
    """Tests específicos para artefactos Gen V1."""

    @pytest.fixture
    def manager(self, temp_dirs):
        storage, db = temp_dirs
        return ArtifactManager(storage, db)

    def test_create_gen_v1_artifact(self, manager):
        """Test creación de artefacto Gen V1."""
        gene_bank_data = json.dumps({"genes": ["g1", "g2"], "version": 1}).encode('utf-8')
        
        artifact_data, manifest = manager.create_gen_v1_artifact(
            gene_bank_data=gene_bank_data,
            name="test-gene-bank",
            version="1.0",
        )
        
        assert len(artifact_data) > 0
        assert manifest.artifact_type == "gen_v1"
        assert manifest.name == "test-gene-bank"
        assert len(manifest.files) == 2  # gene_bank.json + manifest.json
        assert manifest.total_size == len(artifact_data)
        assert len(manifest.sha256) == 64

    def test_register_gen_v1(self, manager):
        """Test registro de artefacto Gen V1."""
        gene_bank_data = json.dumps({"genes": ["g1", "g2"]}).encode('utf-8')
        
        artifact = manager.register_gen_v1(
            gene_bank_data=gene_bank_data,
            name="test-gene-bank",
        )
        
        assert artifact.artifact_type == ArtifactType.GEN_V1
        assert artifact.name == "test-gene-bank"
        assert "manifest" in artifact.metadata
        
        manifest = artifact.metadata["manifest"]
        assert manifest["artifact_type"] == "gen_v1"
        assert manifest["name"] == "test-gene-bank"

    def test_extract_gen_v1_artifact(self, manager):
        """Test extracción de artefacto Gen V1."""
        gene_bank_data = json.dumps({"genes": ["g1", "g2"]}).encode('utf-8')
        
        artifact = manager.register_gen_v1(
            gene_bank_data=gene_bank_data,
            name="test-gene-bank",
        )
        
        files = manager.extract_artifact(artifact.artifact_id)
        
        assert "gene_bank.json" in files
        assert "manifest.json" in files
        
        # Verificar contenido
        extracted_gb = json.loads(files["gene_bank.json"].decode('utf-8'))
        assert extracted_gb["genes"] == ["g1", "g2"]
        
        manifest = json.loads(files["manifest.json"].decode('utf-8'))
        assert manifest["name"] == "test-gene-bank"

    def test_extract_to_path(self, manager):
        """Test extracción a directorio."""
        gene_bank_data = json.dumps({"genes": ["g1"]}).encode('utf-8')
        
        artifact = manager.register_gen_v1(
            gene_bank_data=gene_bank_data,
            name="test",
        )
        
        with tempfile.TemporaryDirectory() as tmpdir:
            extract_path = os.path.join(tmpdir, "extracted")
            files = manager.extract_artifact(artifact.artifact_id, extract_path)
            
            assert os.path.exists(os.path.join(extract_path, "gene_bank.json"))
            assert os.path.exists(os.path.join(extract_path, "manifest.json"))

    def test_get_manifest(self, manager):
        """Test obtención de manifiesto."""
        gene_bank_data = json.dumps({"genes": ["g1"]}).encode('utf-8')
        
        artifact = manager.register_gen_v1(
            gene_bank_data=gene_bank_data,
            name="test",
        )
        
        manifest = manager.get_manifest(artifact.artifact_id)
        
        assert manifest is not None
        assert manifest.name == "test"
        assert manifest.artifact_type == "gen_v1"


class TestArtifactSigning:
    """Tests para firma de artefactos."""

    @pytest.fixture
    def manager(self, temp_dirs):
        storage, db = temp_dirs
        return ArtifactManager(storage, db)

    def test_register_with_signing(self, manager):
        """Test registro con firma."""
        data = b"signed artifact"
        private_key, public_key = ArtifactManager.generate_keypair()
        
        artifact = manager.register_artifact(
            artifact_type=ArtifactType.CERTIFICATE,
            name="signed-cert",
            data=data,
            private_key=private_key,
        )
        
        assert artifact.signature != ""
        assert artifact.public_key != ""
        assert len(artifact.public_key) == 64  # 32 bytes hex

    def test_verify_signature(self, manager):
        """Test verificación de firma."""
        data = b"signed artifact"
        private_key, public_key = ArtifactManager.generate_keypair()
        
        artifact = manager.register_artifact(
            artifact_type=ArtifactType.CERTIFICATE,
            name="signed-cert",
            data=data,
            private_key=private_key,
        )
        
        # Verificar con clave pública correcta
        result = manager.verify_signature(artifact.artifact_id, public_key)
        assert result is True

    def test_verify_signature_wrong_key(self, manager):
        """Test verificación con clave incorrecta."""
        data = b"signed artifact"
        private_key, public_key = ArtifactManager.generate_keypair()
        _, wrong_public_key = ArtifactManager.generate_keypair()
        
        artifact = manager.register_artifact(
            artifact_type=ArtifactType.CERTIFICATE,
            name="signed-cert",
            data=data,
            private_key=private_key,
        )
        
        result = manager.verify_signature(artifact.artifact_id, wrong_public_key)
        assert result is False

    def test_gen_v1_with_signing(self, manager):
        """Test Gen V1 con firma."""
        gene_bank_data = json.dumps({"genes": ["g1"]}).encode('utf-8')
        private_key, public_key = ArtifactManager.generate_keypair()
        
        artifact = manager.register_gen_v1(
            gene_bank_data=gene_bank_data,
            name="signed-gen-v1",
            private_key=private_key,
        )
        
        assert artifact.signature != ""
        assert artifact.public_key != ""
        
        # Verificar firma del manifiesto
        manifest = manager.get_manifest(artifact.artifact_id)
        assert manifest.signature != ""
        assert manifest.public_key != ""


class TestKeyGeneration:
    """Tests para generación de claves."""

    def test_generate_keypair(self):
        """Test generación de par de claves."""
        private_key, public_key = ArtifactManager.generate_keypair()
        
        assert private_key is not None
        assert public_key is not None

    def test_key_serialization(self):
        """Test serialización de claves."""
        private_key, public_key = ArtifactManager.generate_keypair()
        
        private_bytes = ArtifactManager.private_key_to_bytes(private_key)
        public_bytes = ArtifactManager.public_key_to_bytes(public_key)
        
        assert len(private_bytes) == 32
        assert len(public_bytes) == 32

    def test_load_keys(self):
        """Test carga de claves."""
        private_key, public_key = ArtifactManager.generate_keypair()
        
        private_bytes = ArtifactManager.private_key_to_bytes(private_key)
        public_bytes = ArtifactManager.public_key_to_bytes(public_key)
        
        loaded_private = ArtifactManager.load_private_key(private_bytes)
        loaded_public = ArtifactManager.load_public_key(public_bytes)
        
        assert loaded_private is not None
        assert loaded_public is not None


class TestArtifactFromFiles:
    """Tests para creación de artefactos desde archivos."""

    @pytest.fixture
    def manager(self, temp_dirs):
        storage, db = temp_dirs
        return ArtifactManager(storage, db)

    def test_create_artifact_from_files(self, manager):
        """Test creación desde diccionario de archivos."""
        files = {
            "config.json": json.dumps({"key": "value"}).encode('utf-8'),
            "data.txt": b"some data",
        }
        
        artifact_data, manifest = manager.create_artifact_from_files(
            files=files,
            artifact_type=ArtifactType.CONFIG,
            name="multi-file-config",
        )
        
        assert len(artifact_data) > 0
        assert manifest.artifact_type == "config"
        assert manifest.name == "multi-file-config"
        assert len(manifest.files) == 2
        
        # Verificar que los archivos están en el manifiesto
        file_names = [f["name"] for f in manifest.files]
        assert "config.json" in file_names
        assert "data.txt" in file_names


class TestFactory:
    """Tests para factory function."""

    def test_create_artifact_manager(self):
        """Test factory function."""
        with tempfile.TemporaryDirectory() as tmpdir:
            storage = os.path.join(tmpdir, "artifacts")
            db = os.path.join(tmpdir, "artifacts.db")
            manager = create_artifact_manager(storage, db)
            assert isinstance(manager, ArtifactManager)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])