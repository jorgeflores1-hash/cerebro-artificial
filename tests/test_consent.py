"""Tests para Consent Manager - GDPR Compliance."""

import pytest
import sys
import tempfile
import os
import time
import json
import sqlite3
sys.path.insert(0, "src")

from installation.consent import (
    ConsentManager, ConsentRecord, ConsentStatus, ConsentAction,
    create_consent_manager, ConsentAction
)


class TestConsentRecord:
    """Tests para ConsentRecord."""

    def test_create_consent_record(self):
        """Test creación básica de registro."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation", "telemetry"],
        )
        
        assert record.user_id == "user_123"
        assert record.permissions == ["installation", "telemetry"]
        assert record.status == ConsentStatus.PENDING
        assert record.record_id is not None
        assert len(record.record_id) == 12

    def test_grant_consent(self):
        """Test conceder consentimiento."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation"],
        )
        
        assert record.status == ConsentStatus.PENDING
        result = record.grant("192.168.1.1", "TestAgent/1.0")
        
        assert result is True
        assert record.status == ConsentStatus.GRANTED
        assert record.granted_at is not None
        assert record.ip_address == "192.168.1.1"
        assert record.user_agent == "TestAgent/1.0"

    def test_revoke_consent(self):
        """Test revocar consentimiento."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation"],
        )
        record.grant()
        
        assert record.status == ConsentStatus.GRANTED
        result = record.revoke("User requested deletion")
        
        assert result is True
        assert record.status == ConsentStatus.REVOKED
        assert record.revoked_at is not None
        assert record.metadata["revocation_reason"] == "User requested deletion"

    def test_revoke_already_revoked(self):
        """Test revocar consentimiento ya revocado."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation"],
        )
        record.grant()
        record.revoke("First revocation")
        
        # Segundo intento debe ser idempotente
        result = record.revoke("Second attempt")
        assert result is True
        assert record.status == ConsentStatus.REVOKED

    def test_deny_consent(self):
        """Test denegar consentimiento."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["telemetry"],
        )
        
        result = record.deny("User declined")
        
        assert result is True
        assert record.status == ConsentStatus.DENIED
        assert record.denied_at is not None
        assert record.metadata["denial_reason"] == "User declined"

    def test_is_valid(self):
        """Test validación de consentimiento."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation"],
        )
        
        # Pending no es válido
        assert record.is_valid() is False
        
        # Concedido es válido
        record.grant()
        assert record.is_valid() is True
        
        # Revocado no es válido
        record.revoke()
        assert record.is_valid() is False

    def test_is_expired(self):
        """Test expiración."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation"],
            expires_at=time.time() - 3600,  # Expirado hace 1 hora
        )
        
        assert record.is_expired() is True
        
        # Sin expiración
        record2 = ConsentRecord(user_id="user_123")
        assert record2.is_expired() is False

    def test_has_permission(self):
        """Test verificación de permiso específico."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation", "telemetry", "netbird_networking"],
        )
        record.grant()
        
        assert record.has_permission("installation") is True
        assert record.has_permission("telemetry") is True
        assert record.has_permission("updates") is False
        assert record.has_permission("invalid") is False

    def test_update_permissions(self):
        """Test actualización de permisos."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation"],
        )
        record.grant()
        
        # Agregar permisos
        record.update_permissions(["installation", "telemetry", "updates"])
        
        assert "installation" in record.permissions
        assert "telemetry" in record.permissions
        assert "updates" in record.permissions
        
        # Verificar audit trail
        audit = record.audit_trail
        assert any(entry["action"] == "updated" for entry in record.audit_trail)

    def test_extend_expiry(self):
        """Test extensión de expiración."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation"],
            expires_at=time.time() + 86400,  # 1 día
        )
        record.grant()
        
        original_expiry = record.expires_at
        record.extend_expiry(30)  # 30 días más
        
        assert record.expires_at > original_expiry
        assert record.expires_at - original_expiry >= 30 * 86400 - 1  # ~30 días

    def test_audit_trail(self):
        """Test audit trail completo."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation"],
        )
        
        # Verificar entrada inicial
        assert len(record.audit_trail) >= 1
        assert record.audit_trail[0]["action"] == "requested"
        
        # Grant
        record.grant()
        grant_entries = [e for e in record.audit_trail if e["action"] == "granted"]
        assert len(grant_entries) == 1
        
        # Revoke
        record.revoke("User request")
        revoke_entries = [e for e in record.audit_trail if e["action"] == "revoked"]
        assert len(revoke_entries) == 1
        assert record.audit_trail[-1]["description"] == "Consent revoked: User request"

    def test_to_dict_from_dict(self):
        """Test serialización/deserialización."""
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation", "telemetry"],
        )
        record.grant()
        
        # Serializar
        data = record.to_dict()
        assert data["user_id"] == "user_123"
        assert data["status"] == "granted"
        assert "installation" in data["permissions"]
        
        # Deserializar
        restored = ConsentRecord.from_dict(data)
        assert restored.user_id == "user_123"
        assert restored.status == ConsentStatus.GRANTED
        assert "installation" in restored.permissions
        assert restored.granted_at is not None


class TestConsentManager:
    """Tests para ConsentManager."""

    @pytest.fixture
    def temp_db(self):
        """Base de datos temporal para tests."""
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        yield path
        try:
            if os.path.exists(path):
                os.unlink(path)
        except OSError:
            pass

    @pytest.fixture
    def manager(self, temp_db):
        """Manager con BD temporal."""
        manager = ConsentManager(temp_db)
        yield manager

    def test_init_db(self, manager):
        """Test inicialización de BD."""
        # Verificar que tablas existen
        conn = sqlite3.connect(manager.db_path)
        cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        conn.close()
        
        assert "consent_records" in tables
        assert "consent_audit_log" in tables

    def test_request_consent(self, manager):
        """Test solicitud de consentimiento."""
        record = manager.request_consent(
            user_id="user_123",
            permissions=["installation", "telemetry"],
            expires_in_days=30,
            ip_address="192.168.1.1",
            user_agent="TestAgent/1.0",
        )
        
        assert record.user_id == "user_123"
        assert record.permissions == ["installation", "telemetry"]
        assert record.status == ConsentStatus.PENDING
        assert record.expires_at is not None
        assert record.ip_address == "192.168.1.1"
        
        # Verificar que se guardó en BD
        conn = sqlite3.connect(manager.db_path)
        cursor = conn.execute("SELECT * FROM consent_records WHERE user_id = ?", ("user_123",))
        row = cursor.fetchone()
        conn.close()
        assert row is not None

    def test_grant_consent(self, manager):
        """Test conceder consentimiento."""
        record = manager.request_consent(
            user_id="user_123",
            permissions=["installation"],
        )
        
        result = manager.grant_consent(record.record_id, "192.168.1.1", "TestAgent")
        
        assert result is True
        record = manager.get_consent(record.record_id)
        assert record.status == ConsentStatus.GRANTED
        assert record.granted_at is not None
        assert record.ip_address == "192.168.1.1"

    def test_grant_nonexistent(self, manager):
        """Test conceder consentimiento inexistente."""
        result = manager.grant_consent("nonexistent_id")
        assert result is False

    def test_revoke_consent(self, manager):
        """Test revocar consentimiento."""
        record = manager.request_consent("user_123", ["installation"])
        manager.grant_consent(record.record_id)
        
        # Revocar
        result = manager.revoke_consent(record.record_id, "User requested")
        
        assert result is True
        
        # Verificar en BD
        record = manager.get_consent(record.record_id)
        assert record.status == ConsentStatus.REVOKED
        assert record.revoked_at is not None
        assert record.metadata["revocation_reason"] == "User requested"

    def test_revoke_nonexistent(self, manager):
        """Test revocar consentimiento inexistente."""
        result = manager.revoke_consent("nonexistent_id")
        assert result is False

    def test_revoke_user_consents(self, manager):
        """Test revocación masiva de usuario."""
        # Crear varios consentimientos
        for perm in ["installation", "telemetry", "updates"]:
            record = manager.request_consent("user_123", [perm])
            manager.grant_consent(record.record_id)
        
        # Revocar todos
        count = manager.revoke_user_consents("user_123", "Account deletion")
        
        assert count == 3
        
        # Verificar que todos revocados
        consents = manager.get_user_consents("user_123")
        for c in consents:
            assert c.status == ConsentStatus.REVOKED

    def test_expire_old_consents(self, manager):
        """Test expiración de consentimientos antiguos."""
        # Crear consentimiento expirado
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation"],
            expires_at=time.time() - 3600,  # Expirado hace 1 hora
        )
        record.grant()
        
        # Guardar directamente en manager
        manager._save_record(record)
        manager.consents[record.record_id] = record
        
        # Expirar
        count = manager.expire_old_consents()
        
        assert count >= 1
        
        # Verificar estado
        consents = manager.get_user_consents("user_123")
        for c in consents:
            if c.expires_at and c.expires_at < time.time():
                assert c.status == ConsentStatus.EXPIRED

    def test_is_permitted(self, manager):
        """Test verificación de permiso."""
        record = manager.request_consent("user_123", ["installation", "telemetry"])
        manager.grant_consent(record.record_id)
        
        assert manager.is_permitted("user_123", "installation") is True
        assert manager.is_permitted("user_123", "telemetry") is True
        assert manager.is_permitted("user_123", "updates") is False

    def test_get_user_permissions(self, manager):
        """Test obtener permisos de usuario."""
        record1 = manager.request_consent("user_123", ["installation"])
        manager.grant_consent(record1.record_id)
        
        record2 = manager.request_consent("user_123", ["telemetry"])
        manager.grant_consent(record2.record_id)
        
        perms = manager.get_user_permissions("user_123")
        assert "installation" in perms
        assert "telemetry" in perms
        assert len(perms) == 2

    def test_revoke_user_consents(self, manager):
        """Test revocación masiva."""
        for perm in ["installation", "telemetry", "updates"]:
            record = manager.request_consent("user_123", [perm])
            manager.grant_consent(record.record_id)
        
        count = manager.revoke_user_consents("user_123", "Account deletion")
        
        assert count == 3
        
        # Verificar que todos revocados
        consents = manager.get_user_consents("user_123")
        for c in consents:
            assert c.status == ConsentStatus.REVOKED

    def test_expire_old_consents(self, manager):
        """Test expirar consentimientos antiguos."""
        # Crear consentimiento expirado
        record = ConsentRecord(
            user_id="user_123",
            permissions=["installation"],
            expires_at=time.time() - 3600,  # Expirado hace 1 hora
        )
        record.grant()
        manager._save_record(record)
        manager.consents[record.record_id] = record
        
        count = manager.expire_old_consents()
        
        assert count >= 1
        
        # Verificar
        record = manager.get_consent(record.record_id)
        assert record.status == ConsentStatus.EXPIRED

    def test_get_audit_trail(self, manager):
        """Test obtención de audit trail."""
        record = manager.request_consent("user_123", ["installation"])
        manager.grant_consent(record.record_id)
        manager.revoke_consent(record.record_id, "Test revoke")
        
        trail = manager.get_audit_trail(record.record_id)
        
        assert len(trail) >= 3  # requested, granted, revoked
        actions = [e["action"] for e in trail]
        assert "requested" in actions
        assert "granted" in actions
        assert "revoked" in actions

    def test_export_user_data(self, manager):
        """Test exportación de datos (GDPR Art. 20)."""
        record = manager.request_consent("user_123", ["installation"])
        manager.grant_consent(record.record_id)
        
        export = manager.export_user_data("user_123")
        
        assert export["user_id"] == "user_123"
        assert "consents" in export
        assert len(export["consents"]) == 1
        assert export["consents"][0]["permissions"] == ["installation"]
        assert export["version"] == "1.0"

    def test_delete_user_data(self, manager):
        """Test eliminación de datos (GDPR Art. 17)."""
        record = manager.request_consent("user_123", ["installation"])
        manager.grant_consent(record.record_id)
        
        count = manager.delete_user_data("user_123", confirm=True)
        
        assert count == 1
        
        # Verificar que se eliminó
        consents = manager.get_user_consents("user_123")
        assert len(consents) == 0
        
        # Verificar BD limpia
        conn = sqlite3.connect(manager.db_path)
        cursor = conn.execute("SELECT COUNT(*) FROM consent_records WHERE user_id = ?", ("user_123",))
        count = cursor.fetchone()[0]
        assert count == 0

    def test_delete_user_data_without_confirm(self, manager):
        """Test que falla sin confirmación."""
        with pytest.raises(ValueError):
            manager.delete_user_data("user_123", confirm=False)

    def test_convenience_methods(self, manager):
        """Test métodos de conveniencia para instalación."""
        # Consentimiento instalación
        record = manager.request_installation_consent(
            user_id="user_123",
            ip_address="192.168.1.1",
            user_agent="TestAgent/1.0"
        )
        
        assert "installation" in record.permissions
        assert "telemetry" in record.permissions
        assert "updates" in record.permissions
        assert "netbird_networking" in record.permissions

        # Consentimiento telemetría
        record2 = manager.request_telemetry_consent("user_123")
        assert "telemetry" in record2.permissions
        assert "analytics" in record2.permissions

        # Consentimiento NetBird
        record3 = manager.request_netbird_consent("user_123")
        assert "netbird_networking" in record3.permissions
        assert "secure_tunneling" in record3.permissions


class TestConsentIntegration:
    """Tests de integración con base de datos real."""

    def test_full_lifecycle(self):
        """Test ciclo completo: request -> grant -> revoke."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        
        try:
            manager = ConsentManager(path)
            
            # 1. Solicitar
            record = manager.request_consent("user_1", ["installation", "telemetry"])
            assert record.status == ConsentStatus.PENDING
            
            # 2. Conceder
            manager.grant_consent(record.record_id)
            record = manager.get_consent(record.record_id)
            assert record.status == ConsentStatus.GRANTED
            
            # 2. Revocar
            manager.revoke_consent(record.record_id, "User request")
            
            # 3. Verificar estado final
            record = manager.get_consent(record.record_id)
            assert record.status == ConsentStatus.REVOKED
            assert record.revoked_at is not None
            
        finally:
            os.unlink(path)

    def test_concurrent_consents(self):
        """Test múltiples consentimientos concurrentes."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        
        try:
            manager = ConsentManager(path)
            
            # Crear múltiples consentimientos para el mismo usuario
            for perm in ["installation", "telemetry", "updates", "netbird"]:
                record = manager.request_consent("user_1", [perm])
                manager.grant_consent(record.record_id)
            
            perms = manager.get_user_permissions("user_1")
            assert len(perms) == 4
            
        finally:
            os.unlink(path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])