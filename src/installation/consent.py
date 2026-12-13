"""
Consent Manager - Gestión de consentimiento informado (GDPR/privacidad)
Implementación completa para Etapa 4.2
"""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Set
from enum import Enum
import time
import uuid
import json
import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager


class ConsentStatus(Enum):
    PENDING = "pending"
    GRANTED = "granted"
    DENIED = "denied"
    REVOKED = "revoked"
    EXPIRED = "expired"


class ConsentAction(Enum):
    REQUESTED = "requested"
    GRANTED = "granted"
    DENIED = "denied"
    REVOKED = "revoked"
    EXPIRED = "expired"
    UPDATED = "updated"


@dataclass
class ConsentRecord:
    """Registro de consentimiento con trazabilidad completa."""
    record_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    user_id: str = ""
    version: str = "1.0"
    status: ConsentStatus = ConsentStatus.PENDING
    granted_at: Optional[float] = None
    revoked_at: Optional[float] = None
    denied_at: Optional[float] = None
    expires_at: Optional[float] = None
    permissions: List[str] = field(default_factory=list)
    denied_permissions: List[str] = field(default_factory=list)
    metadata: Dict = field(default_factory=dict)
    ip_address: str = ""
    user_agent: str = ""
    
    # Auditoría
    audit_trail: List[Dict] = field(default_factory=list)
    record_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])

    def __post_init__(self):
        if not self.record_id:
            self.record_id = str(uuid.uuid4())[:12]
        self._add_audit_entry(ConsentAction.REQUESTED, "Consent record created")

    def is_valid(self) -> bool:
        """Verifica si el consentimiento es válido y vigente."""
        if self.status != ConsentStatus.GRANTED:
            return False
        if self.expires_at and time.time() > self.expires_at:
            self.status = ConsentStatus.EXPIRED
            self._add_audit_entry(ConsentAction.EXPIRED, "Consent expired")
            return False
        return True

    def grant(self, ip_address: str = "", user_agent: str = "") -> bool:
        """Concede el consentimiento."""
        if self.status == ConsentStatus.GRANTED:
            return True  # Ya concedido
        
        self.status = ConsentStatus.GRANTED
        self.granted_at = time.time()
        self.ip_address = ip_address
        self.user_agent = user_agent
        self._add_audit_entry(ConsentAction.GRANTED, "Consent granted by user")
        return True

    def deny(self, reason: str = "") -> bool:
        """Deniega el consentimiento."""
        self.status = ConsentStatus.DENIED
        self.denied_at = time.time()
        self.metadata["denial_reason"] = reason
        self._add_audit_entry(ConsentAction.DENIED, f"Consent denied: {reason}")
        return True

    def revoke(self, reason: str = "") -> bool:
        """Revoca el consentimiento."""
        if self.status == ConsentStatus.REVOKED:
            return True  # Ya revocado
        
        previous_status = self.status
        self.status = ConsentStatus.REVOKED
        self.revoked_at = time.time()
        self.metadata["revocation_reason"] = reason
        self.metadata["previous_status"] = previous_status.value
        self._add_audit_entry(ConsentAction.REVOKED, f"Consent revoked: {reason}")
        return True

    def update_permissions(self, new_permissions: List[str], 
                          removed_permissions: List[str] = None) -> bool:
        """Actualiza los permisos del consentimiento."""
        old_permissions = set(self.permissions)
        new_perms_set = set(new_permissions)
        
        added = new_perms_set - old_permissions
        removed = old_permissions - new_perms_set
        
        self.permissions = list(new_perms_set)
        if removed_permissions:
            self.denied_permissions.extend(removed_permissions)
        
        self._add_audit_entry(
            ConsentAction.UPDATED, 
            f"Permissions updated. Added: {added}, Removed: {removed}"
        )
        return True

    def extend_expiry(self, additional_days: int) -> bool:
        """Extiende la expiración del consentimiento."""
        if self.expires_at:
            self.expires_at += additional_days * 86400
        else:
            self.expires_at = time.time() + additional_days * 86400
        self._add_audit_entry(ConsentAction.UPDATED, f"Expiry extended by {additional_days} days")
        return True

    def is_expired(self) -> bool:
        if not self.expires_at:
            return False
        return time.time() > self.expires_at

    def has_permission(self, permission: str) -> bool:
        """Verifica si el consentimiento incluye un permiso específico."""
        return permission in self.permissions and self.is_valid()

    def _add_audit_entry(self, action: ConsentAction, description: str):
        """Añade entrada al audit trail."""
        self.audit_trail.append({
            "action": action.value,
            "timestamp": time.time(),
            "description": description,
            "status": self.status.value,
        })

    def to_dict(self) -> Dict:
        return {
            "record_id": self.record_id,
            "user_id": self.user_id,
            "version": self.version,
            "status": self.status.value,
            "granted_at": self.granted_at,
            "revoked_at": self.revoked_at,
            "denied_at": self.denied_at,
            "expires_at": self.expires_at,
            "permissions": self.permissions,
            "denied_permissions": self.denied_permissions,
            "metadata": self.metadata,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "audit_trail": self.audit_trail,
            "is_valid": self.is_valid(),
        }

    @classmethod
    def from_dict(cls, data: Dict) -> 'ConsentRecord':
        record = cls(
            record_id=data.get("record_id", str(uuid.uuid4())[:12]),
            user_id=data.get("user_id", ""),
            version=data.get("version", "1.0"),
            status=ConsentStatus(data.get("status", "pending")),
            granted_at=data.get("granted_at"),
            revoked_at=data.get("revoked_at"),
            denied_at=data.get("denied_at"),
            expires_at=data.get("expires_at"),
            permissions=data.get("permissions", []),
            denied_permissions=data.get("denied_permissions", []),
            metadata=data.get("metadata", {}),
            ip_address=data.get("ip_address", ""),
            user_agent=data.get("user_agent", ""),
        )
        # Restaurar audit trail
        record.audit_trail = data.get("audit_trail", [])
        record.record_id = data.get("record_id", str(uuid.uuid4())[:12])
        return record


class ConsentManager:
    """Gestor de consentimientos con persistencia SQLite y cumplimiento GDPR."""

    def __init__(self, db_path: str = "data/consents.db"):
        self.db_path = db_path
        self.consents: Dict[str, ConsentRecord] = {}
        self.current_version = "1.0"
        self._init_db()
        self._load_all()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Inicializa la base de datos con esquema completo."""
        conn = self._get_conn()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS consent_records (
                record_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                version TEXT NOT NULL,
                status TEXT NOT NULL,
                granted_at REAL,
                revoked_at REAL,
                denied_at REAL,
                expires_at REAL,
                permissions TEXT,  -- JSON array
                denied_permissions TEXT,  -- JSON array
                metadata TEXT,  -- JSON
                ip_address TEXT,
                user_agent TEXT,
                audit_trail TEXT,  -- JSON array
                created_at REAL DEFAULT (strftime('%s', 'now')),
                updated_at REAL DEFAULT (strftime('%s', 'now'))
            );
            
            CREATE INDEX IF NOT EXISTS idx_consent_user ON consent_records(user_id);
            CREATE INDEX IF NOT EXISTS idx_consent_status ON consent_records(status);
            CREATE INDEX IF NOT EXISTS idx_consent_expires ON consent_records(expires_at);
            
            -- Tabla de auditoría separada para consultas eficientes
            CREATE TABLE IF NOT EXISTS consent_audit_log (
                log_id TEXT PRIMARY KEY,
                record_id TEXT NOT NULL,
                action TEXT NOT NULL,
                timestamp REAL NOT NULL,
                description TEXT,
                old_status TEXT,
                new_status TEXT,
                details TEXT,  -- JSON
                FOREIGN KEY (record_id) REFERENCES consent_records(record_id)
            );
            
            CREATE INDEX IF NOT EXISTS idx_audit_record ON consent_audit_log(record_id);
            CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON consent_audit_log(timestamp);
        """)
        conn.commit()
        conn.close()

    def _load_all(self):
        """Carga todos los consentimientos desde la base de datos."""
        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("SELECT * FROM consent_records")
        for row in cursor.fetchall():
            record = self._row_to_record(row)
            self.consents[record.record_id] = record
        conn.close()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _row_to_record(self, row: sqlite3.Row) -> 'ConsentRecord':
        record = ConsentRecord(
            record_id=row["record_id"],
            user_id=row["user_id"],
            version=row["version"],
            status=ConsentStatus(row["status"]),
            granted_at=row["granted_at"] if row["granted_at"] else None,
            revoked_at=row["revoked_at"] if row["revoked_at"] else None,
            denied_at=row["denied_at"] if row["denied_at"] else None,
            expires_at=row["expires_at"] if row["expires_at"] else None,
            permissions=json.loads(row["permissions"]) if row["permissions"] else [],
            denied_permissions=json.loads(row["denied_permissions"]) if row["denied_permissions"] else [],
            metadata=json.loads(row["metadata"]) if row["metadata"] else {},
            ip_address=row["ip_address"] or "",
            user_agent=row["user_agent"] or "",
        )
        # Cargar audit trail
        conn = self._get_conn()
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(
            "SELECT * FROM consent_audit_log WHERE record_id = ? ORDER BY timestamp",
            (record.record_id,)
        )
        for row in cursor.fetchall():
            record.audit_trail.append({
                "action": row["action"],
                "timestamp": row["timestamp"],
                "description": row["description"],
                "old_status": row["old_status"],
                "new_status": row["new_status"],
                "details": json.loads(row["details"]) if row["details"] else {},
            })
        conn.close()
        return record

    def _save_record(self, record: ConsentRecord):
        """Guarda o actualiza un registro de consentimiento."""
        conn = self._get_conn()
        conn.execute("""
            INSERT OR REPLACE INTO consent_records (
                record_id, user_id, version, status, granted_at, revoked_at,
                denied_at, expires_at, permissions, denied_permissions,
                metadata, ip_address, user_agent, audit_trail, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            record.record_id,
            record.user_id,
            record.version,
            record.status.value,
            record.granted_at,
            record.revoked_at,
            record.denied_at,
            record.expires_at,
            json.dumps(record.permissions),
            json.dumps(record.denied_permissions),
            json.dumps(record.metadata),
            record.ip_address,
            record.user_agent,
            json.dumps(record.audit_trail),
            record.created_at if hasattr(record, 'created_at') and record.created_at else time.time(),
            time.time(),
        ))
        conn.commit()
        conn.close()

    def _save_audit_entry(self, record_id: str, action: ConsentAction, 
                          description: str, old_status: str = "", 
                          new_status: str = "", details: Dict = None):
        """Guarda entrada en el audit trail."""
        conn = self._get_conn()
        conn.execute("""
            INSERT INTO consent_audit_log 
            (log_id, record_id, action, timestamp, description, old_status, new_status, details)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(uuid.uuid4())[:12],
            action.value,
            time.time(),
            description,
            old_status,
            details and json.dumps(details) or "{}",
        ))
        conn.commit()
        conn.close()

    def request_consent(self, user_id: str, permissions: List[str],
                       version: str = None, expires_in_days: int = 365,
                       ip_address: str = "", user_agent: str = "") -> ConsentRecord:
        """Solicita consentimiento para permisos específicos."""
        record = ConsentRecord(
            user_id=user_id,
            version=version or self.current_version,
            status=ConsentStatus.PENDING,
            permissions=permissions,
            expires_at=time.time() + (expires_in_days * 86400) if expires_in_days > 0 else None,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        record._add_audit_entry(ConsentAction.REQUESTED, "Consent requested")
        self._save_record(record)
        self.consents[record.record_id] = record
        return record

    def grant_consent(self, record_id: str, ip_address: str = "", user_agent: str = "") -> bool:
        """Concede consentimiento."""
        if record_id not in self.consents:
            # Intentar cargar desde DB
            self._load_record(record_id)
            if record_id not in self.consents:
                return False
        
        record = self.consents[record_id]
        if record.grant(ip_address, user_agent):
            self._save_record(record)
            return True
        return False

    def deny_consent(self, record_id: str, reason: str = "") -> bool:
        """Deniega el consentimiento."""
        if record_id not in self.consents:
            self._load_record(record_id)
            if record_id not in self.consents:
                return False
        
        record = self.consents[record_id]
        record.deny()
        self._save_record(record)
        return True

    def revoke_consent(self, record_id: str, reason: str = "") -> bool:
        """Revoca consentimiento."""
        if record_id not in self.consents:
            self._load_record(record_id)
            if record_id not in self.consents:
                return False
        
        record = self.consents[record_id]
        if record.revoke(reason):
            self._save_record(record)
            return True
        return False

    def get_consent(self, record_id: str) -> Optional[ConsentRecord]:
        if record_id in self.consents:
            return self.consents[record_id]
        return self._load_record(record_id)

    def _load_record(self, record_id: str) -> Optional[ConsentRecord]:
        """Carga un registro desde la base de datos."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("SELECT * FROM consent_records WHERE record_id = ?", (record_id,))
        row = cursor.fetchone()
        conn.close()
        if row:
            record = self._row_to_record(row)
            self.consents[record.record_id] = record
            return record
        return None

    def get_user_consents(self, user_id: str, include_invalid: bool = False) -> List[ConsentRecord]:
        """Obtiene todos los consentimientos de un usuario."""
        # Cargar desde DB si no están en memoria
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(
            "SELECT * FROM consent_records WHERE user_id = ?", (user_id,)
        )
        for row in cursor.fetchall():
            record = self._row_to_record(row)
            self.consents[record.record_id] = record
        conn.close()
        
        consents = [c for c in self.consents.values() if c.user_id == user_id]
        if not include_invalid:
            consents = [c for c in consents if c.is_valid()]
        return consents

    def is_permitted(self, user_id: str, permission: str) -> bool:
        """Verifica si usuario tiene permiso concedido y válido."""
        for consent in self.get_user_consents(user_id):
            if consent.has_permission(permission):
                return True
        return False

    def get_user_permissions(self, user_id: str) -> Set[str]:
        """Obtiene todos los permisos efectivos de un usuario."""
        permissions = set()
        for consent in self.get_user_consents(user_id):
            permissions.update(consent.permissions)
        return permissions

    def revoke_user_consents(self, user_id: str, reason: str = "Bulk revocation") -> int:
        """Revoca todos los consentimientos de un usuario."""
        count = 0
        for consent in self.get_user_consents(user_id, include_invalid=True):
            if consent.status == ConsentStatus.GRANTED:
                consent.revoke(reason)
                self._save_record(consent)
                count += 1
        return count

    def expire_old_consents(self) -> int:
        """Marca como expirados los consentimientos vencidos."""
        count = 0
        for record in self.consents.values():
            if record.status == ConsentStatus.GRANTED and record.is_expired():
                record.status = ConsentStatus.EXPIRED
                record._add_audit_entry(ConsentAction.EXPIRED, "Consent expired")
                self._save_record(record)
                count += 1
        return count

    def get_audit_trail(self, record_id: str) -> List[Dict]:
        """Obtiene el audit trail completo de un consentimiento."""
        if record_id in self.consents:
            return self.consents[record_id].audit_trail
        
        # Cargar desde DB
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(
            "SELECT * FROM consent_audit_log WHERE record_id = ? ORDER BY timestamp",
            (record_id,)
        )
        trail = []
        for row in cursor.fetchall():
            trail.append({
                "action": row["action"],
                "timestamp": row["timestamp"],
                "description": row["description"],
                "old_status": row["old_status"],
                "new_status": row["new_status"],
                "details": json.loads(row["details"]) if row["details"] else {},
            })
        conn.close()
        return trail

    def export_user_data(self, user_id: str) -> Dict:
        """Exporta todos los datos de un usuario (GDPR Art. 20 - Right to data portability)."""
        consents = self.get_user_consents(user_id, include_invalid=True)
        return {
            "user_id": user_id,
            "exported_at": time.time(),
            "version": "1.0",
            "consents": [c.to_dict() for c in consents],
        }

    def delete_user_data(self, user_id: str, confirm: bool = False) -> int:
        """Elimina todos los datos de un usuario (GDPR Art. 17 - Right to erasure)."""
        if not confirm:
            raise ValueError("Confirmation required for data deletion")
        
        count = 0
        conn = sqlite3.connect(self.db_path)
        
        # Eliminar audit trail primero
        conn.execute("DELETE FROM consent_audit_log WHERE record_id IN (SELECT record_id FROM consent_records WHERE user_id = ?)", (user_id,))
        
        # Eliminar consent records
        cursor = conn.execute("DELETE FROM consent_records WHERE user_id = ?", (user_id,))
        count = cursor.rowcount
        
        conn.commit()
        conn.close()
        
        # Limpiar memoria
        to_remove = [rid for rid, r in self.consents.items() if r.user_id == user_id]
        for rid in to_remove:
            del self.consents[rid]
        
        return count

    # Funciones de conveniencia para instalación
    def request_installation_consent(self, user_id: str, ip_address: str = "", 
                                     user_agent: str = "") -> ConsentRecord:
        """Solicita consentimiento para instalación completa."""
        return self.request_consent(
            user_id=user_id,
            permissions=[
                "installation",
                "data_processing",
                "telemetry",
                "updates",
                "netbird_networking",
            ],
            expires_in_days=365 * 2,  # 2 años
            ip_address=ip_address,
            user_agent=user_agent,
        )

    def request_telemetry_consent(self, user_id: str, ip_address: str = "",
                                   user_agent: str = "") -> ConsentRecord:
        """Solicita consentimiento específico para telemetría."""
        return self.request_consent(
            user_id=user_id,
            permissions=["telemetry", "analytics", "crash_reporting"],
            expires_in_days=365,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    def request_netbird_consent(self, user_id: str, ip_address: str = "",
                                 user_agent: str = "") -> ConsentRecord:
        """Solicita consentimiento para red NetBird."""
        return self.request_consent(
            user_id=user_id,
            permissions=["netbird_networking", "device_discovery", "secure_tunneling"],
            expires_in_days=365,
            ip_address=ip_address,
            user_agent=user_agent,
        )


# Función de conveniencia para inicialización rápida
def create_consent_manager(db_path: str = "data/consents.db") -> ConsentManager:
    """Factory para crear gestor de consentimientos."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    return ConsentManager(db_path)