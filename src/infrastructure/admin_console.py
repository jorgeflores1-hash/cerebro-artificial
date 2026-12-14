"""
Admin Console - Consola de administración web para Cerebro
Basado en §25 (Etapa 5) - Admin Console
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Callable, Set
from enum import Enum
import time
import uuid
import threading
import json
import os
from pathlib import Path
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import ssl
import json


class UserRole(Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class Permission(Enum):
    # Cluster management
    CLUSTER_VIEW = "cluster:view"
    CLUSTER_MANAGE = "cluster:manage"
    CLUSTER_UPGRADE = "cluster:upgrade"
    
    # Node management
    NODE_VIEW = "node:view"
    NODE_MANAGE = "node:manage"
    NODE_DRAIN = "node:drain"
    NODE_CORDON = "node:cordon"
    
    # Cerebro management
    CEREBRO_VIEW = "cerebro:view"
    CEREBRO_DEPLOY = "cerebro:deploy"
    CEREBRO_SCALE = "cerebro:scale"
    CEREBRO_ROLLBACK = "cerebro:rollback"
    CEREBRO_LOGS = "cerebro:logs"
    
    # PAES
    PAES_VIEW = "paes:view"
    PAES_MANAGE = "paes:manage"
    PAES_EXAM = "paes:exam"
    
    # Observability
    METRICS_VIEW = "metrics:view"
    LOGS_VIEW = "logs:view"
    TRACES_VIEW = "traces:view"
    ALERTS_VIEW = "alerts:view"
    ALERTS_MANAGE = "alerts:manage"
    
    # Alerting/Runbooks
    RUNBOOK_VIEW = "runbook:view"
    RUNBOOK_EXECUTE = "runbook:execute"
    INCIDENT_VIEW = "incident:view"
    INCIDENT_MANAGE = "incident:manage"
    
    # NetBird
    NETBIRD_VIEW = "netbird:view"
    NETBIRD_MANAGE = "netbird:manage"
    
    # Admin
    USER_MANAGE = "user:manage"
    ROLE_MANAGE = "role:manage"
    AUDIT_VIEW = "audit:view"
    SETTINGS_MANAGE = "settings:manage"


ROLE_PERMISSIONS = {
    UserRole.ADMIN: [p for p in Permission],
    UserRole.OPERATOR: [
        Permission.CLUSTER_VIEW,
        Permission.NODE_VIEW,
        Permission.NODE_MANAGE,
        Permission.CEREBRO_VIEW,
        Permission.CEREBRO_DEPLOY,
        Permission.CEREBRO_SCALE,
        Permission.CEREBRO_LOGS,
        Permission.PAES_VIEW,
        Permission.METRICS_VIEW,
        Permission.LOGS_VIEW,
        Permission.TRACES_VIEW,
        Permission.ALERTS_VIEW,
        Permission.ALERTS_MANAGE,
        Permission.RUNBOOK_VIEW,
        Permission.RUNBOOK_EXECUTE,
        Permission.INCIDENT_VIEW,
        Permission.INCIDENT_MANAGE,
        Permission.NETBIRD_VIEW,
        Permission.NETBIRD_MANAGE,
        Permission.AUDIT_VIEW,
    ],
    UserRole.VIEWER: [
        Permission.CLUSTER_VIEW,
        Permission.NODE_VIEW,
        Permission.CEREBRO_VIEW,
        Permission.PAES_VIEW,
        Permission.METRICS_VIEW,
        Permission.LOGS_VIEW,
        Permission.TRACES_VIEW,
        Permission.ALERTS_VIEW,
        Permission.RUNBOOK_VIEW,
        Permission.INCIDENT_VIEW,
        Permission.NETBIRD_VIEW,
        Permission.AUDIT_VIEW,
    ],
}


@dataclass
class User:
    """Usuario del sistema."""
    user_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    username: str = ""
    email: str = ""
    role: UserRole = UserRole.VIEWER
    permissions: Set[Permission] = field(default_factory=set)
    created_at: float = field(default_factory=time.time)
    last_login: float = 0
    active: bool = True
    metadata: Dict = field(default_factory=dict)
    password_hash: str = ""  # bcrypt hash
    
    def has_permission(self, permission: Permission) -> bool:
        return permission in self.permissions
    
    def has_role(self, role: UserRole) -> bool:
        return self.role == role
    
    def to_dict(self, include_private: bool = False) -> Dict:
        d = {
            "user_id": self.user_id,
            "username": self.username,
            "email": self.email,
            "role": self.role.value,
            "permissions": [p.value for p in self.permissions],
            "created_at": self.created_at,
            "last_login": self.last_login,
            "active": self.active,
            "metadata": self.metadata,
        }
        if include_private:
            d["password_hash"] = self.password_hash
        return d


@dataclass
class Session:
    """Sesión de usuario."""
    session_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    user_id: str = ""
    token: str = ""
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0
    ip_address: str = ""
    user_agent: str = ""
    active: bool = True
    
    def is_expired(self) -> bool:
        return time.time() > self.expires_at
    
    def to_dict(self) -> Dict:
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "active": self.active,
        }


@dataclass
class AuditLog:
    """Log de auditoría."""
    log_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: float = field(default_factory=time.time)
    user_id: str = ""
    action: str = ""
    resource_type: str = ""
    resource_id: str = ""
    details: Dict = field(default_factory=dict)
    ip_address: str = ""
    user_agent: str = ""
    success: bool = True
    error_message: str = ""
    
    def to_dict(self) -> Dict:
        return {
            "log_id": self.log_id,
            "timestamp": self.timestamp,
            "user_id": self.user_id,
            "action": self.action,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "details": self.details,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "success": self.success,
            "error_message": self.error_message,
        }


class AdminConsole:
    """
    Consola de administración web para Cerebro.
    
    Funcionalidades:
    - Autenticación JWT + sesiones
    - RBAC con roles (admin, operator, viewer)
    - Dashboard de clúster y cerebros
    - Gestión de usuarios/roles
    - Logs de auditoría
    - API REST + WebSocket para real-time
    """
    
    def __init__(self, host: str = "0.0.0.0", port: int = 8443,
                 cert_file: str = "", key_file: str = "",
                 secret_key: str = ""):
        self.host = host
        self.port = port
        self.cert_file = cert_file
        self.key_file = key_file
        self.secret_key = secret_key or os.urandom(32).hex()
        
        self.users: Dict[str, User] = {}
        self.sessions: Dict[str, Session] = {}
        self.audit_logs: List[AuditLog] = []
        self._lock = threading.Lock()
        
        # HTTP server
        self.server: Optional[HTTPServer] = None
        self._server_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        
        # Rate limiting
        self.rate_limits: Dict[str, List[float]] = {}
        self._rate_lock = threading.Lock()
        
        # Default admin user
        self._create_default_admin()
    
    def _create_default_admin(self):
        """Crea usuario admin por defecto."""
        admin = User(
            username="admin",
            email="admin@cerebro.local",
            role=UserRole.ADMIN,
            permissions=set(Permission),
            password_hash=self._hash_password("admin123"),
        )
        self._save_user(admin)
    
    def _hash_password(self, password: str) -> str:
        import hashlib
        import secrets
        salt = secrets.token_hex(16)
        hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        return f"{salt}${hash_obj.hex()}"
    
    def _verify_password(self, password: str, hash_str: str) -> bool:
        try:
            salt, hash_val = hash_str.split("$", 1)
            hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
            return hash_obj.hex() == hash_val
        except:
            return False
    
    def _save_user(self, user: User):
        # En implementación real: guardar en DB
        pass
    
    def _get_user(self, username: str) -> Optional[User]:
        # En implementación real: buscar en DB
        return None
    
    # ===== AUTH =====
    
    def authenticate(self, username: str, password: str) -> Optional[Session]:
        """Autentica usuario y crea sesión."""
        # En implementación real: buscar en DB
        user = self._get_user(username)
        if not user or not user.active:
            return None
        
        if not self._verify_password(password, user.password_hash):
            self._log_audit(None, "login_failed", "user", username, 
                           {"reason": "invalid_password"}, success=False)
            return None
        
        # Crear sesión
        session = Session(
            user_id=user.user_id,
            token=secrets.token_urlsafe(32),
            expires_at=time.time() + 86400,  # 24h
        )
        
        self.sessions[session.session_id] = session
        user.last_login = time.time()
        
        self._log_audit(user.user_id, "login", "user", user.username, 
                       {"ip": "unknown"}, success=True)
        
        return session
    
    def validate_session(self, token: str) -> Optional[Session]:
        """Valida token de sesión."""
        for session in self.sessions.values():
            if session.token == token and session.active and not session.is_expired():
                return session
        return None
    
    def logout(self, token: str) -> bool:
        """Cierra sesión."""
        if token in self.sessions:
            session = self.sessions.pop(token)
            self._log_audit(session.user_id, "logout", "session", session.session_id, 
                           {}, success=True)
            return True
        return False
    
    def _log_audit(self, user_id: str, action: str, resource_type: str, 
                   resource_id: str, details: Dict, success: bool = True, 
                   error_message: str = "", ip: str = "", user_agent: str = ""):
        """Registra entrada en audit log."""
        log = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=ip,
            user_agent=user_agent,
            success=success,
            error_message=error_message,
        )
        self.audit_logs.append(log)
        # En implementación real: persistir en DB
    
    # ===== USER MANAGEMENT =====
    
    def create_user(self, username: str, email: str, role: UserRole, 
                    password: str, permissions: List[Permission] = None) -> User:
        """Crea nuevo usuario."""
        if self._get_user(username):
            raise ValueError("Usuario ya existe")
        
        user = User(
            username=username,
            email=email,
            role=role,
            permissions=set(permissions) if permissions else set(ROLE_PERMISSIONS.get(role, [])),
            password_hash=self._hash_password(password),
        )
        
        # Guardar
        self._save_user(user)
        self._log_audit("system", "user_created", "user", user.username, 
                       {"email": email, "role": role.value}, success=True)
        return user
    
    def update_user(self, username: str, updates: Dict) -> bool:
        """Actualiza usuario."""
        # En implementación real: actualizar en DB
        self._log_audit("system", "user_updated", "user", username, updates, success=True)
        return True
    
    def delete_user(self, username: str) -> bool:
        """Elimina usuario."""
        self._log_audit("system", "user_deleted", "user", username, {}, success=True)
        return True
    
    def list_users(self) -> List[Dict]:
        """Lista usuarios."""
        # En implementación real: query DB
        return [u.to_dict() for u in self.users.values()]
    
    # ===== ROLE MANAGEMENT =====
    
    def create_role(self, name: str, permissions: List[Permission]) -> bool:
        """Crea rol personalizado."""
        # En implementación real: guardar en DB
        return True
    
    def assign_role(self, username: str, role: UserRole) -> bool:
        """Asigna rol a usuario."""
        user = self._get_user(username)
        if not user:
            return False
        user.role = role
        user.permissions = set(ROLE_PERMISSIONS.get(role, []))
        self._save_user(user)
        self._log_audit("system", "role_assigned", "user", username, 
                       {"role": role.value}, success=True)
        return True
    
    # ===== AUDIT LOG =====
    
    def get_audit_logs(self, user_id: str = None, action: str = None,
                       resource_type: str = None, limit: int = 100) -> List[Dict]:
        """Obtiene logs de auditoría con filtros."""
        logs = self.audit_logs
        
        if user_id:
            logs = [l for l in logs if l.user_id == user_id]
        if action:
            logs = [l for l in logs if l.action == action]
        if resource_type:
            logs = [l for l in logs if l.resource_type == resource_type]
        
        # Ordenar por timestamp descendente y limitar
        logs = sorted(logs, key=lambda x: x.timestamp, reverse=True)[:limit]
        return [l.to_dict() for l in logs]
    
    # ===== CLUSTER/HEALTH API =====
    
    def get_cluster_status(self) -> Dict:
        """Estado del clúster."""
        # En implementación real: consultar K3s cluster
        return {
            "cluster_name": "cerebro-cluster",
            "status": "healthy",
            "nodes": 3,
            "version": "v1.28.5+k3s1",
            "uptime": "5d 4h",
        }
    
    def get_cerebros(self) -> List[Dict]:
        """Lista cerebros desplegados."""
        return [
            {"brain_id": "brain-1", "status": "running", "version": "1.0.0"},
        ]
    
    def get_alerts(self, severity: str = None) -> List[Dict]:
        """Obtiene alertas activas."""
        return []
    
    # ===== HTTP SERVER =====
    
    def start_server(self):
        """Inicia servidor HTTP/HTTPS."""
        if self.server:
            return
        
        class AdminHandler(BaseHTTPRequestHandler):
            def __init__(self, *args, console_ref=None, **kwargs):
                self.console_ref = console_ref
                super().__init__(*args, **kwargs)
            
            def do_GET(self):
                self._handle_request("GET")
            
            def do_POST(self):
                self._handle_request("POST")
            
            def do_PUT(self):
                self._handle_request("PUT")
            
            def do_DELETE(self):
                self._handle_request("DELETE")
            
            def _handle_request(self, method):
                # Rate limiting
                client_ip = self.client_address[0]
                if not self._check_rate_limit(client_ip):
                    self.send_response(429)
                    self.end_headers()
                    self.wfile.write(b"Rate limit exceeded")
                    return
                
                # Auth
                auth_header = self.headers.get("Authorization", "")
                session = None
                if auth_header.startswith("Bearer "):
                    token = auth_header[7:]
                    console = self.console_ref
                    session = console.validate_session(token)
                    if not session:
                        self._send_json(401, {"error": "Invalid token"})
                        return
                
                # Route
                path = self.path
                
                # Serve Admin UI at /admin/
                if path == "/admin/" or path == "/admin":
                    if method == "GET":
                        self.send_response(200)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.end_headers()
                        self.wfile.write(self.console_ref.ADMIN_UI_HTML.encode('utf-8'))
                        return
                
                try:
                    if path == "/api/health" and method == "GET":
                        self._send_json(200, {"status": "ok"})
                    
                    elif path == "/api/auth/login" and method == "POST":
                        content_length = int(self.headers.get('Content-Length', 0))
                        body = self.rfile.read(content_length).decode()
                        data = json.loads(body)
                        session = self.console_ref.authenticate(
                            data.get("username"), data.get("password")
                        )
                        if session:
                            self._send_json(200, {"session": session.to_dict()})
                        else:
                            self._send_json(401, {"error": "Invalid credentials"})
                    
                    elif path == "/api/auth/logout" and method == "POST":
                        auth_header = self.headers.get("Authorization", "")
                        if auth_header.startswith("Bearer "):
                            token = auth_header[7:]
                            self.console_ref.logout(token)
                            self._send_json(200, {"success": True})
                    
                    elif path == "/api/status" and method == "GET":
                        session = self._get_session()
                        if not session:
                            self._send_json(401, {"error": "Unauthorized"})
                            return
                        self._send_json(200, self.console_ref.get_cluster_status())
                    
                    elif path == "/api/cerebros" and method == "GET":
                        session = self._get_session()
                        if not session:
                            self._send_json(401, {"error": "Unauthorized"})
                            return
                        self._send_json(200, {"cerebros": self.console_ref.get_cerebros()})
                    
                    elif path == "/api/alerts" and method == "GET":
                        session = self._get_session()
                        if not session:
                            self._send_json(401, {"error": "Unauthorized"})
                            return
                        severity = self.path.split("?")[1].split("=")[1] if "?" in self.path else None
                        self._send_json(200, {"alerts": self.console_ref.get_alerts(severity)})
                    
                    elif path == "/api/users" and method == "GET":
                        session = self._get_session()
                        if not session or not self._get_user(session.user_id).has_permission(Permission.USER_MANAGE):
                            self._send_json(403, {"error": "Forbidden"})
                            return
                        self._send_json(200, {"users": self.list_users()})
                    
                    elif path == "/api/users" and method == "POST":
                        session = self._get_session()
                        if not session or not self._get_user(session.user_id).has_permission(Permission.USER_MANAGE):
                            self._send_json(403, {"error": "Forbidden"})
                            return
                        content_length = int(self.headers.get('Content-Length', 0))
                        body = self.rfile.read(content_length).decode()
                        data = json.loads(body)
                        user = self.console_ref.create_user(
                            data["username"], data["email"], 
                            UserRole(data["role"]), data["password"]
                        )
                        self._send_json(201, user.to_dict())
                    
                    elif path.startswith("/api/users/") and method == "DELETE":
                        session = self._get_session()
                        if not session or not self._get_user(session.user_id).has_permission(Permission.USER_MANAGE):
                            self._send_json(403, {"error": "Forbidden"})
                            return
                        username = self.path.split("/")[-1]
                        if self.delete_user(username):
                            self._send_json(200, {"success": True})
                        else:
                            self._send_json(404, {"error": "Not found"})
                    
                    elif path == "/api/audit" and method == "GET":
                        session = self._get_session()
                        if not session or not self._get_user(session.user_id).has_permission(Permission.AUDIT_VIEW):
                            self._send_json(403, {"error": "Forbidden"})
                            return
                        limit = int(self.path.split("limit=")[1].split("&")[0]) if "limit=" in self.path else 100
                        user_id = self.path.split("user_id=")[1].split("&")[0] if "user_id=" in self.path else None
                        action = self.path.split("action=")[1].split("&")[0] if "action=" in self.path else None
                        self._send_json(200, {"logs": self.console_ref.get_audit_logs(user_id, action, limit=limit)})
                    
                    elif path == "/api/audit" and method == "GET":
                        pass  # handled above
                    
                    else:
                        self._send_json(404, {"error": "Not found"})
                
                except Exception as e:
                    self._send_json(500, {"error": str(e)})
            
            def _get_session(self):
                auth_header = self.headers.get("Authorization", "")
                if auth_header.startswith("Bearer "):
                    token = auth_header[7:]
                    return self.console_ref.validate_session(token)
                return None
            
            def _send_json(self, status: int, data: Dict):
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())
            
            def _check_rate_limit(self, ip: str) -> bool:
                with self.console_ref._rate_lock:
                    now = time.time()
                    if ip not in self.console_ref.rate_limits:
                        self.console_ref.rate_limits[ip] = []
                    # Limpiar entradas antiguas (> 1 min)
                    self.console_ref.rate_limits[ip] = [t for t in self.console_ref.rate_limits[ip] if now - t < 60]
                    if len(self.console_ref.rate_limits[ip]) >= 100:  # 100 req/min
                        return False
                    self.console_ref.rate_limits[ip].append(now)
                    return True
            
            def log_message(self, format, *args):
                pass  # Silenciar logs por defecto
        
        # Crear handler con referencia a console
        handler_class = type('AdminHandler', (AdminHandler,), {'console_ref': self})
        
        if self.cert_file and self.key_file and os.path.exists(self.cert_file) and os.path.exists(self.key_file):
            self.server = HTTPServer((self.host, self.port), handler_class)
            self.server.socket = ssl.wrap_socket(
                self.server.socket, 
                certfile=self.cert_file, 
                keyfile=self.key_file, 
                server_side=True
            )
        else:
            self.server = HTTPServer((self.host, self.port), handler_class)
        
        self._server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._server_thread.start()
        print(f"Admin console started on {'https' if self.cert_file else 'http'}://{self.host}:{self.port}")
    
    def stop_server(self):
        if self.server:
            self.server.shutdown()
            self._server_thread.join(timeout=5)
            self.server = None
    
    def _get_user(self, username: str) -> Optional[User]:
        # En implementación real: query DB
        return None
    
    def _get_user(self, user_id: str) -> Optional[User]:
        # En implementación real: buscar en DB
        return None


# ===== FACTORY =====

def create_admin_console(host: str = "0.0.0.0", port: int = 8443,
                         cert_file: str = "", key_file: str = "",
                         secret_key: str = "") -> AdminConsole:
    """Factory para crear AdminConsole."""
    return AdminConsole(host, port, cert_file, key_file, secret_key)


# ===== WEB UI (HTML/JS) =====

ADMIN_UI_HTML = """
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Cerebro Admin Console</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f5; }
        .header { background: #1a1a2e; color: white; padding: 1rem 2rem; display: flex; justify-content: space-between; align-items: center; }
        .header h1 { font-size: 1.5rem; }
        .header .user-info { display: flex; align-items: center; gap: 1rem; }
        .sidebar { width: 250px; background: #16213e; color: white; height: calc(100vh - 60px); position: fixed; top: 60px; overflow-y: auto; }
        .sidebar nav { padding: 1rem; }
        .sidebar nav a { display: block; color: #a0a0a0; text-decoration: none; padding: 0.75rem 1rem; border-radius: 4px; margin-bottom: 0.5rem; transition: background 0.2s; }
        .sidebar nav a:hover, .sidebar nav a.active { background: #0f3460; color: white; }
        .main { margin-left: 250px; padding: 2rem; height: calc(100vh - 60px); overflow-y: auto; }
        .card { background: white; border-radius: 8px; padding: 1.5rem; margin-bottom: 1rem; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .card h2 { margin-bottom: 1rem; color: #1a1a2e; }
        .stat-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; margin-bottom: 1rem; }
        .stat-card { background: #f8f9fa; border-radius: 8px; padding: 1.5rem; text-align: center; }
        .stat-value { font-size: 2rem; font-weight: bold; color: #1a1a2e; }
        .stat-label { color: #666; font-size: 0.9rem; margin-top: 0.5rem; }
        .table { width: 100%; border-collapse: collapse; }
        .table th, .table td { padding: 0.75rem; text-align: left; border-bottom: 1px solid #eee; }
        .table th { background: #f8f9fa; font-weight: 600; }
        .badge { display: inline-block; padding: 0.25rem 0.75rem; border-radius: 9999px; font-size: 0.75rem; font-weight: 600; }
        .badge-success { background: #d4edda; color: #155724; }
        .badge-warning { background: #fff3cd; color: #856404; }
        .badge-danger { background: #f8d7da; color: #721c24; }
        .badge-info { background: #d1ecf1; color: #0c5460; }
        .btn { padding: 0.5rem 1rem; border: none; border-radius: 4px; cursor: pointer; font-weight: 500; }
        .btn-primary { background: #007bff; color: white; }
        .btn-secondary { background: #6c757d; color: white; }
        .btn-danger { background: #dc3545; color: white; }
        .form-group { margin-bottom: 1rem; }
        .form-label { display: block; margin-bottom: 0.5rem; font-weight: 500; }
        .form-control { width: 100%; padding: 0.5rem; border: 1px solid #ddd; border-radius: 4px; }
        .modal { display: none; position: fixed; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.5); z-index: 1000; justify-content: center; align-items: center; }
        .modal.show { display: flex; }
        .modal-content { background: white; border-radius: 8px; padding: 2rem; max-width: 500px; width: 90%; max-height: 90vh; overflow-y: auto; }
        .alert { padding: 1rem; border-radius: 4px; margin-bottom: 1rem; }
        .alert-success { background: #d4edda; color: #155724; border: 1px solid #c3e6cb; }
        .alert-danger { background: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; }
        .alert-warning { background: #fff3cd; color: #856404; border: 1px solid #ffeeba; }
        .loading { text-align: center; padding: 2rem; color: #666; }
        @media (max-width: 768px) { .sidebar { transform: translateX(-100%); } .sidebar.open { transform: translateX(0); } .main { margin-left: 0; } }
    </style>
</head>
<body>
    <div class="header">
        <h1>🧠 Cerebro Admin Console</h1>
        <div class="user-info">
            <span id="user-name">Admin</span>
            <span class="badge badge-info" id="user-role">admin</span>
            <button class="btn btn-secondary" onclick="logout()">Logout</button>
        </div>
    </div>
    <div class="sidebar" id="sidebar">
        <nav>
            <a href="#" class="active" data-page="dashboard">📊 Dashboard</a>
            <a href="#" data-page="cerebros">🧠 Cerebros</a>
            <a href="#" data-page="alerts">🚨 Alertas</a>
            <a href="#" data-page="metrics">📊 Métricas</a>
            <a href="#" data-page="logs">📋 Logs</a>
            <a href="#" data-page="runbooks">📖 Runbooks</a>
            <a href="#" data-page="incidents">🚨 Incidentes</a>
            <hr style="margin: 1rem 0; border-color: #333;">
            <a href="#" data-page="users">👥 Usuarios</a>
            <a href="#" data-page="audit">📋 Auditoría</a>
            <a href="#" data-page="settings">⚙️ Configuración</a>
        </nav>
    </div>
    <main class="main" id="main-content">
        <div class="loading">Cargando...</div>
    </main>
    <script>
        const API_BASE = '/api';
        let currentUser = null;
        let authToken = localStorage.getItem('authToken');
        
        async function apiRequest(path, options = {}) {
            const headers = { 'Content-Type': 'application/json' };
            if (authToken) headers['Authorization'] = `Bearer ${authToken}`;
            const res = await fetch(API_BASE + path, { ...options, headers });
            if (res.status === 401) { logout(); return null; }
            return res.json();
        }
        
        async function login(username, password) {
            const res = await fetch('/api/auth/login', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({username, password})
            });
            const data = await res.json();
            if (res.ok) {
                authToken = data.session.token;
                localStorage.setItem('authToken', authToken);
                currentUser = data.session.user;
                renderUI();
                showPage('dashboard');
            } else {
                showAlert('Credenciales inválidas', 'danger');
            }
        }
        
        function logout() {
            if (authToken) fetch('/api/auth/logout', {method: 'POST', headers: {'Authorization': `Bearer ${authToken}`}});
            authToken = null;
            localStorage.removeItem('authToken');
            currentUser = null;
            renderUI();
        }
        
        function renderUI() {
            if (!authToken) {
                document.getElementById('sidebar').style.display = 'none';
                document.getElementById('main-content').innerHTML = `
                    <div style="max-width: 400px; margin: 4rem auto; padding: 2rem; background: white; border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.1);">
                        <h2 style="text-align: center; margin-bottom: 1.5rem;">🧠 Cerebro Admin</h2>
                        <form onsubmit="login(event)">
                            <div style="margin-bottom: 1rem">
                                <label style="display:block; margin-bottom: 0.5rem;">Usuario</label>
                                <input name="username" type="text" required style="width:100%; padding:0.75rem; border:1px solid #ddd; border-radius:4px;">
                            </div>
                            <div style="margin-bottom: 1rem">
                                <label style="display:block; margin-bottom: 0.5rem;">Contraseña</label>
                                <input name="password" type="password" required style="width:100%; padding:0.75rem; border:1px solid #ddd; border-radius:4px;">
                            </div>
                            <button type="submit" style="width:100%; padding:0.75rem; background:#007bff; color:white; border:none; border-radius:4px; font-size:1rem;">Iniciar Sesión</button>
                        </form>
                    </div>
                `;
                return;
            }
            document.getElementById('sidebar').style.display = 'block';
            renderPage(currentPage || 'dashboard');
        }
        
        function showPage(page) {
            currentPage = page;
            document.querySelectorAll('.sidebar nav a').forEach(a => a.classList.toggle('active', a.dataset.page === page));
            const content = document.getElementById('main-content');
            content.innerHTML = '<div class="loading">Cargando...</div>';
            
            switch(page) {
                case 'dashboard': renderDashboard(); break;
                case 'cerebros': renderCerebros(); break;
                case 'alerts': renderAlerts(); break;
                case 'metrics': renderMetrics(); break;
                case 'logs': renderLogs(); break;
                case 'runbooks': renderRunbooks(); break;
                case 'incidents': renderIncidents(); break;
                case 'users': renderUsers(); break;
                case 'audit': renderAudit(); break;
                case 'settings': renderSettings(); break;
                default: renderDashboard();
            }
        }
        
        async function renderDashboard() {
            const status = await apiRequest('/status');
            const cerebros = await apiRequest('/cerebros');
            const alerts = await apiRequest('/alerts');
            
            document.getElementById('main-content').innerHTML = `
                <div class="stat-grid">
                    <div class="stat-card"><div class="stat-value">${status.nodes || 3}</div><div class="stat-label">Nodos</div></div>
                    <div class="stat-card"><div class="stat-value">${status.cerebros || 0}</div><div class="stat-label">Cerebros</div></div>
                    <div class="stat-card"><div class="stat-value">${alerts.filter(a => a.severity==='critical').length}</div><div class="stat-label">Alertas Críticas</div></div>
                    <div class="stat-card"><div class="stat-value">${status.uptime || 'N/A'}</div><div class="stat-label">Uptime</div></div>
                </div>
                <div class="card">
                    <h2>Cerebros Recientes</h2>
                    <table class="table">
                        <thead><tr><th>ID</th><th>Nombre</th><th>Estado</th><th>Versión</th></tr></thead>
                        <tbody>${cerebros.map(c => `<tr><td>${c.brain_id}</td><td>${c.name}</td><td><span class="badge badge-${c.status==='running'?'success':'danger'}">${c.status}</span></td><td>${c.version}</td></tr>`).join('')}</tbody>
                    </table>
                </div>
                <div class="card">
                    <h2>Alertas Recientes</h2>
                    <table class="table">
                        <thead><tr><th>Severidad</th><th>Mensaje</th><th>Cerebro</th><th>Tiempo</th></thead>
                        <tbody>${alerts.slice(0,5).map(a => `<tr><td><span class="badge badge-${a.severity}">${a.severity}</span></td><td>${a.message}</td><td>${a.brain_id}</td><td>${new Date(a.timestamp*1000).toLocaleString()}</td></tr>`).join('')}</tbody>
                    </table>
                </div>
            `;
        }
        
        function renderCerebros() {
            // Similar structure for cerebros page
            document.getElementById('main-content').innerHTML = '<div class="loading">Cargando cerebros...</div>';
            // Implementation...
        }
        
        function renderAlerts() {
            document.getElementById('main-content').innerHTML = '<div class="loading">Cargando alertas...</div>';
            // Implementation...
        }
        
        function renderMetrics() {
            document.getElementById('main-content').innerHTML = '<div class="loading">Cargando métricas...</div>';
            // Implementation...
        }
        
        function renderLogs() {
            document.getElementById('main-content').innerHTML = '<div class="loading">Cargando logs...</div>';
            // Implementation...
        }
        
        function renderRunbooks() {
            document.getElementById('main-content').innerHTML = '<div class="loading">Cargando runbooks...</div>';
            // Implementation...
        }
        
        function renderIncidents() {
            document.getElementById('main-content').innerHTML = '<div class="loading">Cargando incidentes...</div>';
            // Implementation...
        }
        
        function renderUsers() {
            document.getElementById('main-content').innerHTML = '<div class="loading">Cargando usuarios...</div>';
            // Implementation...
        }
        
        function renderAudit() {
            document.getElementById('main-content').innerHTML = '<div class="loading">Cargando auditoría...</div>';
            // Implementation...
        }
        
        function renderSettings() {
            document.getElementById('main-content').innerHTML = '<div class="loading">Cargando configuración...</div>';
            // Implementation...
        }
        
        function showAlert(msg, type='info') {
            const alert = document.createElement('div');
            alert.className = `alert alert-${type}`;
            alert.textContent = msg;
            document.body.prepend(alert);
            setTimeout(() => alert.remove(), 5000);
        }
        
        // Initialize
        document.addEventListener('DOMContentLoaded', () => {
            // Check for existing token
            authToken = localStorage.getItem('authToken');
            if (authToken) {
                currentUser = JSON.parse(localStorage.getItem('currentUser') || 'null');
                renderUI();
            } else {
                renderUI();
            }
            
            // Navigation
            document.querySelectorAll('.sidebar nav a').forEach(a => {
                a.addEventListener('click', e => {
                    e.preventDefault();
                    showPage(a.dataset.page);
                });
            });
        });
    </script>
</body>
</html>
"""


# ===== FACTORY =====

def create_admin_console(host: str = "0.0.0.0", port: int = 8443,
                         cert_file: str = "", key_file: str = "",
                         secret_key: str = "") -> AdminConsole:
    """Factory para crear AdminConsole."""
    return AdminConsole(host, port, cert_file, key_file, secret_key)


def main():
    """Entry point para el Admin Console."""
    import argparse
    import tempfile
    import subprocess
    
    parser = argparse.ArgumentParser(description="Cerebro Admin Console")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind")
    parser.add_argument("--port", type=int, default=8443, help="Port to bind")
    parser.add_argument("--cert-file", default="", help="SSL certificate file")
    parser.add_argument("--key-file", default="", help="SSL key file")
    parser.add_argument("--secret-key", default="", help="JWT secret key")
    parser.add_argument("--generate-certs", action="store_true", help="Generate self-signed certs")
    
    args = parser.parse_args()
    
    cert_file = args.cert_file
    key_file = args.key_file
    
    if args.generate_certs or (not cert_file and not key_file):
        # Generate self-signed certs
        with tempfile.TemporaryDirectory() as tmpdir:
            cert = os.path.join(tmpdir, "cert.pem")
            key = os.path.join(tmpdir, "key.pem")
            
            subprocess.run([
                "openssl", "req", "-x509", "-newkey", "rsa:2048",
                "-keyout", key, "-out", cert, "-days", "365", "-nodes",
                "-subj", "/CN=localhost"
            ], capture_output=True, check=True)
            
            cert_file = cert
            key_file = key
            print(f"Generated self-signed certificates: {cert}, {key}")
    
    secret_key = args.secret_key or os.getenv("ADMIN_CONSOLE_SECRET_KEY", "change-me-in-production")
    
    console = create_admin_console(
        host=args.host,
        port=args.port,
        cert_file=cert_file,
        key_file=key_file,
        secret_key=secret_key
    )
    
    print(f"Admin Console starting on {'https' if cert_file else 'http'}://{args.host}:{args.port}")
    print("Admin UI available at /admin/")
    print("Default credentials: admin / admin123")
    
    try:
        console.start_server()
        # Keep running
        import signal
        signal.signal(signal.SIGINT, lambda s, f: console.stop_server())
        signal.signal(signal.SIGTERM, lambda s, f: console.stop_server())
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        console.stop_server()
        print("\nAdmin Console stopped")


if __name__ == "__main__":
    main()