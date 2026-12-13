"""
NetBird Mesh Networking - Gestión de red mesh NetBird sobre K3s
Basado en §25 (Etapa 5) y §10 (Infraestructura híbrida)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Callable
from enum import Enum
import time
import uuid
import requests
import threading
import json
import os
from pathlib import Path


class NetBirdStatus(Enum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    ERROR = "error"


class NetBirdError(Exception):
    """Excepción base para errores de NetBird."""
    pass


class NetBirdAuthError(NetBirdError):
    """Error de autenticación."""
    pass


class NetBirdAPIError(NetBirdError):
    """Error de API."""
    def __init__(self, message: str, status_code: int = 0, response: Dict = None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response or {}


@dataclass
class NetBirdConfig:
    """Configuración de NetBird."""
    api_url: str = "https://api.netbird.io"
    client_id: str = ""
    client_secret: str = ""
    setup_key: str = ""
    auth_method: str = "interactive"  # interactive, setup_key, device_code
    device_name: str = ""
    groups: List[str] = field(default_factory=list)
    token_storage_path: str = "data/netbird_tokens.json"
    management_url: str = "https://api.netbird.io"
    setup_key_auto_generate: bool = True
    setup_key_reusable: bool = True
    setup_key_expires_days: int = 365
    netbird_network: str = "cerebro-mesh"


@dataclass
class NetBirdTokens:
    """Tokens de autenticación NetBird."""
    access_token: str = ""
    refresh_token: str = ""
    expires_at: float = 0
    token_type: str = "Bearer"
    scope: str = ""
    
    def is_expired(self) -> bool:
        return time.time() >= self.expires_at - 60  # 60s buffer
    
    def to_dict(self) -> Dict:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
            "token_type": self.token_type,
            "scope": self.scope,
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'NetBirdTokens':
        return cls(
            access_token=data.get("access_token", ""),
            refresh_token=data.get("refresh_token", ""),
            expires_at=data.get("expires_at", 0),
            token_type=data.get("token_type", "Bearer"),
            scope=data.get("scope", ""),
        )


@dataclass
class NetBirdDevice:
    """Dispositivo NetBird."""
    device_id: str = ""
    name: str = ""
    ip: str = ""
    groups: List[str] = field(default_factory=list)
    status: str = "unknown"
    last_seen: float = 0
    setup_key_used: str = ""
    created_at: float = field(default_factory=time.time)
    metadata: Dict = field(default_factory=dict)
    
    def is_online(self, threshold_seconds: int = 300) -> bool:
        """Verifica si el dispositivo está online (visto hace menos de threshold)."""
        return (time.time() - self.last_seen) < threshold_seconds


@dataclass
class NetBirdGroup:
    """Grupo NetBird."""
    group_id: str = ""
    name: str = ""
    description: str = ""
    peers: List[str] = field(default_factory=list)  # device_ids
    created_at: float = field(default_factory=time.time)
    metadata: Dict = field(default_factory=dict)


@dataclass
class NetBirdSetupKey:
    """Setup Key de NetBird."""
    key_id: str = ""
    key: str = ""
    name: str = ""
    reusable: bool = True
    expires_in_days: int = 365
    groups: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0
    used_count: int = 0
    revoked: bool = False


class NetBirdMeshManager:
    """
    Gestor de red mesh NetBird sobre K3s.
    
    Responsabilidades:
    - Autenticación con NetBird (OAuth2 Device Code Flow, Setup Keys)
    - Gestión de tokens con refresh automático
    - Gestión de dispositivos (peers) y grupos
    - Setup Keys para máquinas de servicio
    - Integración con K3s (DaemonSet NetBird)
    - Políticas de red y ACLs
    """
    
    def __init__(self, config: NetBirdConfig = None):
        self.config = config or NetBirdConfig()
        self.tokens: Optional[NetBirdTokens] = None
        self._device_id: Optional[str] = None
        self._device_name: str = self.config.device_name or f"cerebro-{uuid.uuid4().hex[:8]}"
        self._groups: List[str] = self.config.groups
        self._setup_key: str = self.config.setup_key
        self._token_lock = threading.Lock()
        self._token_refresh_thread: Optional[threading.Thread] = None
        self._stop_refresh = threading.Event()
        
        # Callbacks para integración
        self.decision_fn: Optional[Callable] = None
        self.active_decision_fn: Optional[Callable] = None
        self.metrics_collector: Optional[Callable] = None
        
        # Estado interno
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        
        # Cargar tokens persistidos
        self._load_tokens()
    
    def _get_token_file(self) -> Path:
        """Ruta del archivo de tokens."""
        path = Path(self.config.token_storage_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    
    def _load_tokens(self):
        """Carga tokens desde almacenamiento persistente."""
        token_file = self._get_token_file()
        if token_file.exists():
            try:
                with open(token_file, 'r') as f:
                    data = json.load(f)
                    self.tokens = NetBirdTokens.from_dict(data)
            except Exception:
                self.tokens = None
    
    def _save_tokens(self):
        """Guarda tokens en almacenamiento persistente."""
        if self.tokens:
            token_file = self._get_token_file()
            with open(token_file, 'w') as f:
                json.dump(self.tokens.to_dict(), f)
    
    # ===== AUTENTICACIÓN =====
    
    def _request_device_code(self) -> Optional[Dict]:
        """Solicita device code a NetBird API."""
        url = f"{self.config.api_url}/api/oauth2/device/code"
        headers = {"Content-Type": "application/json"}
        data = {
            "client_id": self.config.client_id,
            "scope": "openid profile email netbird:devices netbird:groups",
        }
        
        try:
            response = requests.post(url, headers=headers, json=data, timeout=30)
            if response.status_code == 200:
                return response.json()
            else:
                raise NetBirdAPIError(
                    f"Error solicitando device code: {response.status_code}",
                    response.status_code,
                    response.json() if response.content else {}
                )
        except requests.RequestException as e:
            raise NetBirdAPIError(f"Error de red: {e}")
    
    def _poll_for_token(self, device_code: str, interval: int) -> Optional[Dict]:
        """Polling para obtener access token."""
        url = f"{self.config.api_url}/api/oauth2/token"
        headers = {"Content-Type": "application/json"}
        data = {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "device_code": device_code,
            "client_id": self.config.client_id,
        }
        
        try:
            response = requests.post(url, headers=headers, json=data, timeout=10)
            if response.status_code == 200:
                return response.json()
            elif response.status_code == 400:
                error = response.json().get("error", "")
                if error == "authorization_pending":
                    return None  # Todavía pendiente
                elif error == "slow_down":
                    time.sleep(5)
                    return None
                elif error == "expired_token":
                    raise NetBirdAuthError("Device code expirado")
                elif error == "access_denied":
                    raise NetBirdAuthError("Acceso denegado por el usuario")
                else:
                    raise NetBirdAuthError(f"Error en polling: {error}")
            else:
                raise NetBirdAPIError(
                    f"Error en polling: {response.status_code}",
                    response.status_code,
                    response.json() if response.content else {}
                )
        except requests.RequestException as e:
            raise NetBirdAPIError(f"Error de red en polling: {e}")
    
    def _handle_token_response(self, token_response: Dict):
        """Procesa respuesta de token."""
        self.tokens = NetBirdTokens(
            access_token=token_response.get("access_token", ""),
            refresh_token=token_response.get("refresh_token", ""),
            expires_at=time.time() + token_response.get("expires_in", 3600),
            token_type=token_response.get("token_type", "Bearer"),
            scope=token_response.get("scope", ""),
        )
    
    def authenticate_interactive(self, device_name: str = None, 
                                  groups: List[str] = None) -> bool:
        """
        Autenticación interactiva usando Device Code Flow (OAuth2).
        
        Returns:
            bool: True si autenticación exitosa
        """
        self._device_name = device_name or self._device_name
        if groups:
            self._groups = groups
        
        # 1. Solicitar device code
        device_code_response = self._request_device_code()
        if not device_code_response:
            return False
        
        device_code = device_code_response.get("device_code")
        user_code = device_code_response.get("user_code")
        verification_uri = device_code_response.get("verification_uri")
        verification_uri_complete = device_code_response.get("verification_uri_complete")
        interval = device_code_response.get("interval", 5)
        expires_in = device_code_response.get("expires_in", 1800)
        
        print(f"\n=== Autenticación NetBird ===")
        print(f"Visita: {verification_uri_complete or verification_uri}")
        print(f"Código: {user_code}")
        print(f"Expira en: {expires_in} segundos")
        print(f"Esperando autorización...")
        
        # 2. Polling para token
        start_time = time.time()
        while time.time() - start_time < expires_in:
            if self._stop_refresh.is_set():
                return False
            
            token_response = self._poll_for_token(device_code, interval)
            if token_response:
                self._handle_token_response(token_response)
                self._save_tokens()
                self._start_token_refresh()
                return True
            
            time.sleep(interval)
        
        raise NetBirdAuthError("Tiempo de espera agotado para autorización")
    
    def _request_device_code(self) -> Optional[Dict]:
        """Solicita device code a NetBird API."""
        url = f"{self.config.api_url}/api/oauth2/device/code"
        headers = {"Content-Type": "application/json"}
        data = {
            "client_id": self.config.client_id,
            "scope": "openid profile email netbird:devices netbird:groups",
        }
        
        try:
            response = requests.post(url, headers=headers, json=data, timeout=30)
            if response.status_code == 200:
                return response.json()
            else:
                raise NetBirdAPIError(
                    f"Error solicitando device code: {response.status_code}",
                    response.status_code,
                    response.json() if response.content else {}
                )
        except requests.RequestException as e:
            raise NetBirdAPIError(f"Error de red: {e}")
    
    def _handle_token_response(self, token_response: Dict):
        """Procesa respuesta de token."""
        self.tokens = NetBirdTokens(
            access_token=token_response.get("access_token", ""),
            refresh_token=token_response.get("refresh_token", ""),
            expires_at=time.time() + token_response.get("expires_in", 3600),
            token_type=token_response.get("token_type", "Bearer"),
            scope=token_response.get("scope", ""),
        )
    
    def authenticate_with_setup_key(self, setup_key: str = None) -> bool:
        """
        Autenticación con Setup Key (para máquinas de servicio).
        
        Args:
            setup_key: Setup key de NetBird (opcional, usa config si no se proporciona)
            
        Returns:
            bool: True si autenticación exitosa
        """
        setup_key = setup_key or self._setup_key
        if not setup_key:
            raise NetBirdAuthError("Setup key requerido para autenticación de servicio")
        
        url = f"{self.config.api_url}/api/setup-key/verify"
        headers = {"Authorization": f"Bearer {setup_key}"}
        
        try:
            response = requests.post(
                f"{self.config.api_url}/api/oauth2/token",
                headers={"Authorization": f"Bearer {setup_key}"},
                json={"grant_type": "setup_key"},
                timeout=30
            )
            
            if response.status_code == 200:
                self._handle_token_response(response.json())
                self._save_tokens()
                self._start_token_refresh()
                self._setup_key = setup_key
                return True
            else:
                raise NetBirdAuthError(
                    f"Setup key inválido: {response.status_code}",
                    response.status_code,
                    response.json() if response.content else {}
                )
        except requests.RequestException as e:
            raise NetBirdAPIError(f"Error de red autenticando con setup key: {e}")
    
    def _refresh_token(self) -> bool:
        """Refresca access token usando refresh token."""
        if not self.tokens or not self.tokens.refresh_token:
            return False
        
        with self._token_lock:
            url = f"{self.config.api_url}/api/oauth2/token"
            headers = {"Content-Type": "application/json"}
            data = {
                "grant_type": "refresh_token",
                "refresh_token": self.tokens.refresh_token,
                "client_id": self.config.client_id,
            }
            
            try:
                response = requests.post(url, headers={"Content-Type": "application/json"}, 
                                        json=data, timeout=30)
                if response.status_code == 200:
                    self._handle_token_response(response.json())
                    self._save_tokens()
                    return True
                else:
                    return False
            except requests.RequestException:
                return False
    
    def _start_token_refresh(self):
        """Inicia hilo de refresh automático de tokens."""
        self._stop_refresh.clear()
        self._token_refresh_thread = threading.Thread(target=self._refresh_loop, daemon=True)
        self._token_refresh_thread.start()
    
    def _refresh_loop(self):
        """Loop de refresh automático de tokens."""
        while not self._stop_refresh.is_set():
            if self.tokens and self.tokens.is_expired():
                if not self._refresh_token():
                    break
            # Dormir hasta próximo refresh (5 min antes de expiración)
            if self.tokens:
                sleep_time = max(60, self.tokens.expires_at - time.time() - 300)
                self._stop_refresh.wait(timeout=min(sleep_time, 300))
            else:
                self._stop_refresh.wait(300)
    
    def stop_token_refresh(self):
        """Detiene el refresh automático."""
        self._stop_refresh.set()
        if self._token_refresh_thread:
            self._token_refresh_thread.join(timeout=5)
    
    def ensure_valid_token(self) -> bool:
        """Asegura que hay un token válido, refrescando si necesario."""
        if not self.tokens or self.tokens.is_expired():
            return self._refresh_token()
        return True
    
    def get_headers(self) -> Dict[str, str]:
        """Obtiene headers de autorización para API calls."""
        if not self.ensure_valid_token():
            raise NetBirdAuthError("No se pudo obtener token válido")
        return {
            "Authorization": f"{self.tokens.token_type} {self.tokens.access_token}",
            "Content-Type": "application/json",
        }
    
    # ===== GESTIÓN DE DISPOSITIVOS =====
    
    def register_device(self, device_name: str = None, 
                       groups: List[str] = None) -> NetBirdDevice:
        """
        Registra dispositivo en NetBird.
        
        Returns:
            NetBirdDevice: Dispositivo registrado
        """
        if not self.ensure_valid_token():
            raise NetBirdAuthError("Token inválido")
        
        url = f"{self.config.api_url}/api/peers"
        headers = self.get_headers()
        data = {
            "name": device_name or self._device_name,
            "groups": groups or self._groups,
        }
        
        try:
            response = requests.post(url, headers=self.get_headers(), json=data, timeout=30)
            if response.status_code == 201:
                data = response.json()
                device = NetBirdDevice(
                    device_id=data.get("id", ""),
                    name=data.get("name", ""),
                    ip=data.get("ip", ""),
                    groups=data.get("groups", []),
                    status="connected",
                    created_at=time.time(),
                )
                self._device_id = device.device_id
                return device
            else:
                raise NetBirdAPIError(
                    f"Error registrando dispositivo: {response.status_code}",
                    response.status_code,
                    response.json() if response.content else {}
                )
        except requests.RequestException as e:
            raise NetBirdAPIError(f"Error de red registrando dispositivo: {e}")
    
    def get_device_list(self) -> List[NetBirdDevice]:
        """Obtiene lista de dispositivos registrados."""
        if not self.ensure_valid_token():
            raise NetBirdAuthError("Token inválido")
        
        url = f"{self.config.api_url}/api/peers"
        headers = self.get_headers()
        
        try:
            response = requests.get(url, headers=headers, timeout=30)
            if response.status_code == 200:
                devices = []
                for item in response.json():
                    devices.append(NetBirdDevice(
                        device_id=item.get("id", ""),
                        name=item.get("name", ""),
                        ip=item.get("ip", ""),
                        groups=item.get("groups", []),
                        status=item.get("status", "unknown"),
                        last_seen=item.get("last_seen", 0),
                        created_at=item.get("created_at", 0),
                    ))
                return devices
            else:
                raise NetBirdAPIError(
                    f"Error obteniendo dispositivos: {response.status_code}",
                    response.status_code,
                    response.json() if response.content else {}
                )
        except requests.RequestException as e:
            raise NetBirdAPIError(f"Error de red: {e}")
    
    def get_device(self, device_id: str) -> Optional[NetBirdDevice]:
        """Obtiene información de un dispositivo específico."""
        if not self.ensure_valid_token():
            return None
        
        url = f"{self.config.api_url}/api/peers/{device_id}"
        headers = self.get_headers()
        
        try:
            response = requests.get(url, headers=self.get_headers(), timeout=30)
            if response.status_code == 200:
                data = response.json()
                return NetBirdDevice(
                    device_id=data.get("id", ""),
                    name=data.get("name", ""),
                    ip=data.get("ip", ""),
                    groups=data.get("groups", []),
                    status=data.get("status", "unknown"),
                    last_seen=data.get("last_seen", 0),
                    created_at=data.get("created_at", 0),
                )
            return None
        except requests.RequestException:
            return None
    
    def remove_device(self, device_id: str) -> bool:
        """Elimina un dispositivo."""
        if not self.ensure_valid_token():
            return False
        
        url = f"{self.config.api_url}/api/peers/{device_id}"
        headers = self.get_headers()
        
        try:
            response = requests.delete(url, headers=self.get_headers(), timeout=30)
            return response.status_code in (200, 204)
        except requests.RequestException:
            return False
    
    # ===== GRUPOS =====
    
    def fetch_groups(self) -> List[NetBirdGroup]:
        """Obtiene lista de grupos."""
        if not self.ensure_valid_token():
            return []
        
        url = f"{self.config.api_url}/api/groups"
        headers = self.get_headers()
        
        try:
            response = requests.get(url, headers=self.get_headers(), timeout=30)
            if response.status_code == 200:
                groups = []
                for item in response.json():
                    groups.append(NetBirdGroup(
                        group_id=item.get("id", ""),
                        name=item.get("name", ""),
                        description=item.get("description", ""),
                        peers=item.get("peers", []),
                    ))
                return groups
            return []
        except requests.RequestException:
            return []
    
    def create_group(self, name: str, description: str = "") -> Optional[NetBirdGroup]:
        """Crea un nuevo grupo."""
        if not self.ensure_valid_token():
            return None
        
        url = f"{self.config.api_url}/api/groups"
        headers = self.get_headers()
        data = {"name": name, "description": description}
        
        try:
            response = requests.post(url, headers=headers, json=data, timeout=30)
            if response.status_code == 201:
                data = response.json()
                return NetBirdGroup(
                    group_id=data.get("id", ""),
                    name=data.get("name", ""),
                    description=data.get("description", ""),
                    peers=data.get("peers", []),
                )
            return None
        except requests.RequestException:
            return None
    
    def add_peer_to_group(self, group_id: str, peer_id: str) -> bool:
        """Añade peer a grupo."""
        if not self.ensure_valid_token():
            return False
        
        url = f"{self.config.api_url}/api/groups/{group_id}/peers"
        headers = self.get_headers()
        data = {"peer_id": peer_id}
        
        try:
            response = requests.post(url, headers=headers, json=data, timeout=30)
            return response.status_code in (200, 201)
        except requests.RequestException:
            return False
    
    # ===== SETUP KEYS =====
    
    def create_setup_key(self, name: str = "", reusable: bool = True,
                         expires_in_days: int = 365, 
                         groups: List[str] = None) -> Optional[str]:
        """
        Crea una nueva setup key.
        
        Returns:
            str: Setup key generada, o None si falla
        """
        if not self.ensure_valid_token():
            return None
        
        url = f"{self.config.api_url}/api/setup-keys"
        headers = self.get_headers()
        data = {
            "name": name or f"setup-key-{int(time.time())}",
            "reusable": reusable,
            "expires_in_days": expires_in_days,
            "groups": groups or self._groups,
        }
        
        try:
            response = requests.post(f"{self.config.api_url}/api/setup-keys",
                                    headers=self.get_headers(), json=data, timeout=30)
            if response.status_code == 201:
                return response.json().get("key", "")
            return None
        except requests.RequestException:
            return None
    
    def list_setup_keys(self) -> List[Dict]:
        """Lista setup keys existentes."""
        if not self.ensure_valid_token():
            return []
        
        url = f"{self.config.api_url}/api/setup-keys"
        headers = self.get_headers()
        
        try:
            response = requests.get(url, headers=headers, timeout=30)
            if response.status_code == 200:
                return response.json()
            return []
        except requests.RequestException:
            return []
    
    def revoke_setup_key(self, key_id: str) -> bool:
        """Revoca una setup key."""
        if not self.ensure_valid_token():
            return False
        
        url = f"{self.config.api_url}/api/setup-keys/{key_id}"
        headers = self.get_headers()
        
        try:
            response = requests.delete(url, headers=headers, timeout=30)
            return response.status_code in (200, 204)
        except requests.RequestException:
            return False
    
    # ===== SETUP KEY AUTOMATION =====
    
    def create_setup_key_for_worker(self, worker_name: str, 
                                     groups: List[str] = None) -> Optional[str]:
        """Crea setup key para worker node."""
        return self.create_setup_key(
            name=f"worker-{worker_name}",
            reusable=True,
            expires_in_days=365,
            groups=groups or ["cerebro-workers"]
        )
    
    def create_setup_key_for_service(self, service_name: str) -> Optional[str]:
        """Crea setup key para servicio (no reusable, expira en 30 días)."""
        return self.create_setup_key(
            name=f"service-{service_name}",
            reusable=False,
            expires_in_days=30,
            groups=["cerebro-services"]
        )
    
    # ===== NETWORK POLICIES =====
    
    def create_network_policy(self, name: str, 
                              ingress_rules: List[Dict] = None,
                              egress_rules: List[Dict] = None) -> bool:
        """
        Crea política de red en NetBird (requiere API admin).
        """
        if not self.ensure_valid_token():
            return False
        
        url = f"{self.config.api_url}/api/policies"
        headers = self.get_headers()
        data = {
            "name": name,
            "ingress_rules": ingress_rules or [],
            "egress_rules": egress_rules or [],
        }
        
        try:
            response = requests.post(url, headers=headers, json=data, timeout=30)
            return response.status_code == 201
        except requests.RequestException:
            return False
    
    # ===== UTILIDADES =====
    
    def get_headers(self) -> Dict[str, str]:
        """Obtiene headers de autorización para API calls."""
        if not self.ensure_valid_token():
            raise NetBirdAuthError("No se pudo obtener token válido")
        return {
            "Authorization": f"{self.tokens.token_type} {self.tokens.access_token}",
            "Content-Type": "application/json",
        }
    
    def ensure_valid_token(self) -> bool:
        """Asegura que hay un token válido, refrescando si necesario."""
        if not self.tokens or self.tokens.is_expired():
            return self._refresh_token()
        return True
    
    def get_status(self) -> Dict:
        """Estado actual de la autenticación."""
        return {
            "authenticated": self.tokens is not None and not self.tokens.is_expired(),
            "device_id": self._device_id,
            "device_name": self._device_name,
            "groups": self._groups,
            "setup_key_configured": bool(self._setup_key),
            "token_expired": self.tokens.is_expired() if self.tokens else True,
            "token_expires_at": self.tokens.expires_at if self.tokens else 0,
        }
    
    def is_connected(self) -> bool:
        """Verifica si hay conexión válida con NetBird."""
        return self.tokens is not None and not self.tokens.is_expired()
    
    def disconnect(self):
        """Desconecta y limpia recursos."""
        self.stop_token_refresh()
        self.tokens = None
        self._device_id = None
    
    # ===== INTEGRACIÓN K3S =====
    
    def create_netbird_daemonset(self) -> str:
        """Genera DaemonSet YAML para NetBird en K3s."""
        return f"""
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: netbird
  namespace: kube-system
  labels:
    app: netbird
spec:
  selector:
    matchLabels:
      app: netbird
  template:
    metadata:
      labels:
        app: netbird
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "9090"
    spec:
      hostNetwork: true
      dnsPolicy: ClusterFirstWithHostNet
      tolerations:
      - operator: Exists
        effect: NoSchedule
      containers:
      - name: netbird
        image: netbirdio/netbird:latest
        args:
        - "up"
        - "--management-url"
        - "{self.config.api_url}"
        - "--setup-key"
        - "$(NETBIRD_SETUP_KEY)"
        env:
        - name: NETBIRD_SETUP_KEY
          valueFrom:
            secretKeyRef:
              name: netbird-setup-key
              key: setup-key
        - name: NETBIRD_MANAGEMENT_URL
          value: "{self.config.api_url}"
        securityContext:
          privileged: true
          capabilities:
            add: ["NET_ADMIN", "SYS_MODULE"]
        volumeMounts:
        - name: netbird-config
          mountPath: /etc/netbird
        - name: netbird-data
          mountPath: /var/lib/netbird
        - name: modules
          mountPath: /lib/modules
        - name: dev-net-tun
          mountPath: /dev/net/tun
      volumes:
      - name: netbird-config
        emptyDir: {{}}
      - name: netbird-data
        hostPath:
          path: /var/lib/netbird
          type: DirectoryOrCreate
      - name: modules
        hostPath:
          path: /lib/modules
      - name: dev-net-tun
        hostPath:
          path: /dev/net/tun
---
apiVersion: v1
kind: Secret
metadata:
  name: netbird-setup-key
  namespace: kube-system
type: Opaque
stringData:
  setup-key: "<SETUP_KEY>"
"""
    
    def deploy_to_k3s(self, k3s_manager, setup_key: str = None) -> bool:
        """Despliega NetBird en clúster K3s."""
        try:
            setup_key = setup_key or self._setup_key
            if not setup_key:
                print("Warning: No setup key provided, generating new one")
                setup_key = self.create_setup_key_for_worker("k3s-worker")
            
            # Create secret
            secret_yaml = f"""
apiVersion: v1
kind: Secret
metadata:
  name: netbird-setup-key
  namespace: kube-system
type: Opaque
stringData:
  setup-key: {setup_key}
"""
            # Apply secret
            rc, _, _ = self._run_kubectl_apply(secret_yaml)
            if rc != 0:
                return False
            
            # Apply daemonset
            daemonset_yaml = self.create_netbird_daemonset()
            rc, _, _ = self._run_kubectl_apply(daemonset_yaml)
            
            return rc == 0
        except Exception as e:
            print(f"Error deploying NetBird to K3s: {e}")
            return False
    
    def _run_kubectl_apply(self, yaml_content: str) -> Tuple[int, str, str]:
        """Aplica YAML via kubectl apply -f -."""
        import subprocess
        try:
            result = subprocess.run(
                ["kubectl", "apply", "-f", "-"],
                input=yaml_content,
                capture_output=True,
                text=True,
                timeout=60
            )
            return result.returncode, result.stdout, result.stderr
        except Exception as e:
            return -1, "", str(e)
    
    # ===== KUBECTL HELPERS =====
    
    def _run_kubectl(self, args: List[str]) -> Tuple[int, str, str]:
        """Ejecuta kubectl con args."""
        import subprocess
        try:
            result = subprocess.run(
                ["kubectl"] + args,
                capture_output=True,
                text=True,
                timeout=60
            )
            return result.returncode, result.stdout, result.stderr
        except Exception as e:
            return -1, "", str(e)


# ===== FACTORY FUNCTIONS =====

def create_netbird_config(api_url: str = "https://api.netbird.io",
                          client_id: str = "",
                          client_secret: str = "",
                          setup_key: str = "",
                          auth_method: str = "interactive",
                          device_name: str = "",
                          groups: List[str] = None) -> NetBirdConfig:
    """Factory para crear NetBirdConfig."""
    return NetBirdConfig(
        api_url=api_url,
        client_id=client_id,
        client_secret=client_secret,
        setup_key=setup_key,
        auth_method=auth_method,
        device_name=device_name,
        groups=groups or [],
    )


def create_netbird_mesh(config: NetBirdConfig = None) -> NetBirdMeshManager:
    """Factory para crear NetBirdMeshManager."""
    return NetBirdMeshManager(config)


# ===== KUBERNETES INTEGRATION HELPERS =====

def create_netbird_daemonset(setup_key: str, 
                             api_url: str = "https://api.netbird.io",
                             image: str = "netbirdio/netbird:latest") -> str:
    """Genera DaemonSet YAML para NetBird."""
    return f"""
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: netbird
  namespace: kube-system
  labels:
    app: netbird
spec:
  selector:
    matchLabels:
      app: netbird
  template:
    metadata:
      labels:
        app: netbird
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "9090"
    spec:
      hostNetwork: true
      dnsPolicy: ClusterFirstWithHostNet
      tolerations:
      - operator: Exists
        effect: NoSchedule
      containers:
      - name: netbird
        image: {image}
        args:
          - "up"
          - "--management-url"
          - "{api_url}"
          - "--setup-key"
          - "$(NETBIRD_SETUP_KEY)"
        env:
          - name: NETBIRD_MANAGEMENT_URL
            value: "{api_url}"
          - name: NETBIRD_SETUP_KEY
            valueFrom:
              secretKeyRef:
                name: netbird-setup-key
                key: setup-key
        securityContext:
          privileged: true
          capabilities:
            add: ["NET_ADMIN", "SYS_MODULE"]
        volumeMounts:
        - name: netbird-config
          mountPath: /etc/netbird
        - name: netbird-data
          mountPath: /var/lib/netbird
        - name: modules
          mountPath: /lib/modules
        - name: dev-net-tun
          mountPath: /dev/net/tun
      volumes:
      - name: netbird-config
        emptyDir: {{}}
      - name: netbird-data
        hostPath:
          path: /var/lib/netbird
          type: DirectoryOrCreate
      - name: modules
        hostPath:
          path: /lib/modules
      - name: dev-net-tun
        hostPath:
          path: /dev/net/tun
---
apiVersion: v1
kind: Secret
metadata:
  name: netbird-setup-key
  namespace: kube-system
type: Opaque
stringData:
  setup-key: "<SETUP_KEY>"
"""


if __name__ == "__main__":
    import tempfile
    import os
    
    # Test básico
    print("=== Test NetBird Mesh Manager ===")
    
    config = NetBirdConfig(
        api_url="https://api.netbird.io",
        client_id="test_client",
        client_secret="test_secret",
    )
    
    manager = create_netbird_mesh(config)
    print("✅ NetBirdMeshManager creado")
    print(f"Estado: {manager.get_status()}")
    
    # Test daemonset generation
    daemonset_yaml = create_netbird_daemonset("test-setup-key")
    print(f"✅ DaemonSet YAML generado ({len(daemonset_yaml)} chars)")
    
    print("\n✅ NetBird Mesh module cargado correctamente")