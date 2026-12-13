"""Tests para NetBird Authentication."""

import pytest
import sys
import tempfile
import os
import time
import json
import threading
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
sys.path.insert(0, "src")

from installation.netbird_auth import (
    NetBirdAuth, NetBirdConfig, NetBirdTokens, NetBirdDevice,
    NetBirdGroup, AuthMethod, NetBirdError, NetBirdAuthError, NetBirdAPIError,
    NetBirdDevice, NetBirdGroup, create_netbird_auth
)


# Helper function for tests
def _create_mock_tokens(expired=False):
    return NetBirdTokens(
        access_token="mock_access",
        refresh_token="mock_refresh",
        expires_at=time.time() - 3600 if expired else time.time() + 3600,
    )


# Monkey patch for tests - applied at module level
import installation.netbird_auth
installation.netbird_auth.NetBirdAuth._create_mock_tokens = lambda self, expired=False: NetBirdTokens(
    access_token="mock_access",
    refresh_token="mock_refresh",
    expires_at=time.time() - 3600 if expired else time.time() + 3600,
)


class TestNetBirdTokens:
    """Tests para NetBirdTokens."""

    def test_token_creation(self):
        """Test creación de tokens."""
        tokens = NetBirdTokens(
            access_token="access_123",
            refresh_token="refresh_456",
            expires_at=time.time() + 3600,
        )
        
        assert tokens.access_token == "access_123"
        assert tokens.refresh_token == "refresh_456"
        assert not tokens.is_expired()

    def test_token_expired(self):
        """Test token expirado."""
        tokens = NetBirdTokens(
            access_token="access_123",
            expires_at=time.time() - 100,  # Expirado hace 100s
        )
        
        assert tokens.is_expired() is True

    def test_token_not_expired(self):
        """Test token no expirado."""
        tokens = NetBirdTokens(
            access_token="access_123",
            expires_at=time.time() + 3600,  # Expira en 1 hora
        )
        
        assert tokens.is_expired() is False

    def test_token_serialization(self):
        """Test serialización/deserialización."""
        tokens = NetBirdTokens(
            access_token="access_123",
            refresh_token="refresh_456",
            expires_at=time.time() + 3600,
            token_type="Bearer",
            scope="openid profile",
        )
        
        # Serializar
        data = tokens.to_dict()
        
        # Deserializar
        restored = NetBirdTokens.from_dict(data)
        
        assert restored.access_token == "access_123"
        assert restored.refresh_token == "refresh_456"
        assert abs(tokens.expires_at - restored.expires_at) < 1
        assert tokens.token_type == restored.token_type
        assert tokens.scope == restored.scope


class TestNetBirdConfig:
    """Tests para NetBirdConfig."""

    def test_default_config(self):
        """Test configuración por defecto."""
        config = NetBirdConfig()
        
        assert config.api_url == "https://api.netbird.io"
        assert config.auth_method == AuthMethod.INTERACTIVE
        assert config.token_storage_path == "data/netbird_tokens.json"

    def test_custom_config(self):
        """Test configuración personalizada."""
        config = NetBirdConfig(
            api_url="https://custom.netbird.io",
            client_id="custom_client",
            client_secret="secret",
            setup_key="sk-test123",
            auth_method=AuthMethod.SETUP_KEY,
            device_name="test-device",
            groups=["group1", "group2"],
        )
        
        assert config.api_url == "https://custom.netbird.io"
        assert config.client_id == "custom_client"
        assert config.setup_key == "sk-test123"
        assert config.auth_method == AuthMethod.SETUP_KEY
        assert config.device_name == "test-device"
        assert config.groups == ["group1", "group2"]


def create_mock_tokens(expired=False):
    """Helper para crear tokens mock."""
    return NetBirdTokens(
        access_token="mock_access",
        refresh_token="mock_refresh",
        expires_at=time.time() - 3600 if expired else time.time() + 3600,
    )


class TestNetBirdAuth:
    """Tests para NetBirdAuth."""

    @pytest.fixture
    def temp_token_file(self):
        """Archivo temporal para tokens."""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            path = f.name
        yield path
        if os.path.exists(path):
            os.unlink(path)

    @pytest.fixture
    def auth(self, temp_token_file):
        """Instancia de NetBirdAuth para tests."""
        config = NetBirdConfig(
            client_id="test_client",
            client_secret="test_secret",
            token_storage_path=temp_token_file,
        )
        auth = NetBirdAuth(config)
        yield auth
        auth.stop_token_refresh()

    def test_auth_creation(self, auth):
        """Test creación de instancia."""
        assert auth is not None
        assert auth.config is not None
        assert auth.tokens is None

    def test_get_setup_key(self, auth):
        """Test generación de setup key."""
        key = auth.get_setup_key()
        assert key.startswith("sk-")
        assert len(key) == 19  # "sk-" + 16 chars

    def test_get_status(self, auth):
        """Test obtención de estado."""
        status = auth.get_status()
        
        assert "authenticated" in status
        assert "device_id" in status
        assert "device_name" in status
        assert "groups" in status
        assert "setup_key_configured" in status
        assert "token_expired" in status
        assert "token_expires_at" in status

    def test_set_device_name(self, auth):
        """Test establecer nombre de dispositivo."""
        auth.set_device_name("test-device")
        assert auth.get_device_name() == "test-device"

    def test_set_groups(self, auth):
        """Test establecer grupos."""
        auth.set_groups(["group1", "group2"])
        assert auth.get_groups() == ["group1", "group2"]

    def test_set_setup_key(self, auth):
        """Test establecer setup key."""
        auth.set_setup_key("sk-test123")
        assert auth.get_setup_key() == "sk-test123"

    def test_get_status_unauthenticated(self, auth):
        """Test estado sin autenticar."""
        status = auth.get_status()
        
        assert status["authenticated"] is False
        assert status["token_expired"] is True
        assert status["token_expires_at"] == 0

    def test_disconnect(self, auth):
        """Test desconexión."""
        # Simular tokens
        auth.tokens = auth._create_mock_tokens()
        auth.disconnect()
        
        assert auth.tokens is None
        assert auth._device_id is None

    def test_is_connected(self, auth):
        """Test verificación de conexión."""
        assert auth.is_connected() is False
        
        auth.tokens = auth._create_mock_tokens(expired=False)
        assert auth.is_connected() is True
        
        auth.tokens.expires_at = time.time() - 100
        assert auth.is_connected() is False

    def _create_mock_tokens(self, expired=False):
        return NetBirdTokens(
            access_token="mock_access",
            refresh_token="mock_refresh",
            expires_at=time.time() - 3600 if expired else time.time() + 3600,
        )

    def test_get_setup_key(self, auth):
        """Test generación de setup key."""
        key = auth.get_setup_key()
        assert key.startswith("sk-")
        assert len(key) == 19  # "sk-" + 16 chars

    def test_get_status(self, auth):
        """Test obtención de estado."""
        status = auth.get_status()
        
        assert "authenticated" in status
        assert "device_id" in status
        assert "device_name" in status
        assert "groups" in status
        assert "setup_key_configured" in status
        assert "token_expired" in status
        assert "token_expires_at" in status

    def test_set_device_name(self, auth):
        """Test establecer nombre de dispositivo."""
        auth.set_device_name("test-device")
        assert auth.get_device_name() == "test-device"

    def test_set_groups(self, auth):
        """Test establecer grupos."""
        auth.set_groups(["group1", "group2"])
        assert auth.get_groups() == ["group1", "group2"]

    def test_set_setup_key(self, auth):
        """Test establecer setup key."""
        auth.set_setup_key("sk-test123")
        assert auth.get_setup_key() == "sk-test123"

    def test_get_status_unauthenticated(self, auth):
        """Test estado sin autenticar."""
        status = auth.get_status()
        
        assert status["authenticated"] is False
        assert status["token_expired"] is True
        assert status["token_expires_at"] == 0

    def test_disconnect(self, auth):
        """Test desconexión."""
        # Simular tokens
        auth.tokens = auth._create_mock_tokens()
        auth.disconnect()
        
        assert auth.tokens is None
        assert auth._device_id is None

    def test_is_connected(self, auth):
        """Test verificación de conexión."""
        assert auth.is_connected() is False
        
        auth.tokens = auth._create_mock_tokens(expired=False)
        assert auth.is_connected() is True
        
        auth.tokens.expires_at = time.time() - 100
        assert auth.is_connected() is False

    def _create_mock_tokens(self, expired=False):
        return NetBirdTokens(
            access_token="mock_access",
            refresh_token="mock_refresh",
            expires_at=time.time() - 3600 if expired else time.time() + 3600,
        )


class TestNetBirdAuthWithMocks:
    """Tests con mocks para APIs reales."""

    @pytest.fixture
    def auth(self):
        """Auth con mocks para API calls."""
        auth = NetBirdAuth(NetBirdConfig(
            client_id="test_client",
            client_secret="test_secret",
            token_storage_path=tempfile.mktemp(suffix=".json"),
        ))
        yield auth
        auth.stop_token_refresh()
        for f in [auth.config.token_storage_path]:
            if os.path.exists(f):
                os.unlink(f)

    def _create_mock_tokens(self, expired=False):
        return NetBirdTokens(
            access_token="mock_access",
            refresh_token="mock_refresh",
            expires_at=time.time() - 3600 if expired else time.time() + 3600,
        )

    @patch('requests.post')
    def test_authenticate_with_setup_key(self, mock_post, auth):
        """Test autenticación con setup key."""
        # Mock response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "access_token": "new_access_token",
            "refresh_token": "new_refresh_token",
            "expires_in": 3600,
            "token_type": "Bearer",
            "scope": "openid profile",
        }
        mock_post.return_value = mock_response
        
        result = auth.authenticate_with_setup_key("sk-test123")
        
        assert result is True
        assert auth.tokens is not None
        assert auth.tokens.access_token == "new_access_token"
        mock_post.assert_called_once()

    @patch('requests.post')
    def test_authenticate_with_setup_key_failure(self, mock_post, auth):
        """Test fallo de autenticación con setup key."""
        mock_response = Mock()
        mock_response.status_code = 401
        mock_post.return_value = mock_response
        
        with pytest.raises(NetBirdAuthError):
            auth.authenticate_with_setup_key("sk-invalid")
        
        mock_post.assert_called_once()

    @patch('requests.post')
    def test_device_registration(self, mock_post, auth):
        """Test registro de dispositivo."""
        mock_response = Mock()
        mock_response.status_code = 201
        mock_response.json.return_value = {
            "id": "device_123",
            "name": "test-device",
            "ip": "10.0.0.1",
            "groups": ["group1"],
        }
        mock_post.return_value = mock_response
        
        auth.tokens = auth._create_mock_tokens(expired=False)
        device = auth.register_device("test-device", ["group1"])
        
        assert isinstance(device, NetBirdDevice)
        assert device.device_id == "device_123"
        assert device.name == "test-device"

    @patch('requests.get')
    def test_get_device_list(self, mock_get, auth):
        """Test listado de dispositivos."""
        auth.tokens = auth._create_mock_tokens(expired=False)
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {"id": "dev1", "name": "device1", "ip": "10.0.0.1", "groups": ["g1"], "status": "connected", "last_seen": time.time()},
            {"id": "dev2", "name": "device2", "ip": "10.0.0.2", "groups": ["g2"], "status": "disconnected", "last_seen": time.time() - 3600},
        ]
        mock_get.return_value = mock_response
        
        devices = auth.get_device_list()
        
        assert len(devices) == 2
        assert devices[0].device_id == "dev1"
        assert devices[1].device_id == "dev2"
        assert devices[0].status == "connected"
        assert devices[1].status == "disconnected"

    @patch('requests.get')
    def test_get_device(self, mock_get, auth):
        """Test obtener dispositivo específico."""
        auth.tokens = auth._create_mock_tokens(expired=False)
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "id": "dev123",
            "name": "my-device",
            "ip": "10.0.0.1",
            "groups": ["group1"],
            "status": "connected",
            "last_seen": time.time(),
        }
        mock_get.return_value = mock_response
        
        device = auth.get_device("dev123")
        
        assert device is not None
        assert device.device_id == "dev123"
        assert device.name == "my-device"

    @patch('requests.delete')
    def test_remove_device(self, mock_delete, auth):
        """Test eliminar dispositivo."""
        auth.tokens = auth._create_mock_tokens(expired=False)
        
        mock_response = Mock()
        mock_response.status_code = 204
        mock_delete.return_value = mock_response
        
        result = auth.remove_device("dev123")
        assert result is True

    @patch('installation.netbird_auth.requests.get')
    @patch('installation.netbird_auth.requests.post')
    def test_group_management(self, mock_post, mock_get, auth):
        """Test gestión de grupos."""
        auth.tokens = auth._create_mock_tokens(expired=False)
        
        # List groups
        mock_get.return_value = Mock(
            status_code=200,
            json=lambda: [
                {"id": "g1", "name": "group1", "description": "Group 1", "peers": ["dev1"]},
                {"id": "g2", "name": "group2", "description": "Group 2", "peers": []},
            ]
        )
        
        groups = auth.fetch_groups()
        assert len(groups) == 2
        assert groups[0].name == "group1"
        
        # Create group
        mock_post.return_value = Mock(
            status_code=201,
            json=lambda: {"id": "g3", "name": "group3", "description": "New group", "peers": []},
        )
        
        new_group = auth.create_group("group3", "New group")
        assert new_group is not None
        assert new_group.name == "group3"
        
        # Add peer to group
        mock_post.return_value = Mock(status_code=200)
        result = auth.add_peer_to_group("g1", "dev123")
        assert result is True

    def test_setup_key_management(self, auth):
        """Test gestión de setup keys."""
        auth.tokens = auth._create_mock_tokens(expired=False)
        
        with patch('requests.post') as mock_post, \
             patch('requests.get') as mock_get, \
             patch('requests.delete') as mock_delete:
            
            # Create setup key
            mock_post.return_value = Mock(
                status_code=201,
                json=lambda: {"key": "sk-newkey123", "name": "test-key"},
            )
            
            key = auth.create_setup_key("test-key", reusable=True, expires_in_days=30, groups=["g1"])
            assert key == "sk-newkey123"
            
            # List keys
            mock_get.return_value = Mock(
                status_code=200,
                json=lambda: [
                    {"id": "k1", "name": "key1", "key": "sk-key1", "reusable": True},
                    {"id": "k2", "name": "key2", "key": "sk-key2", "reusable": False},
                ]
            )
            
            keys = auth.list_setup_keys()
            assert len(keys) == 2
            
            # Revoke key
            auth.revoke_setup_key("k1")
            # No exception = success

    def test_token_persistence(self, auth):
        """Test persistencia de tokens."""
        auth.tokens = auth._create_mock_tokens(expired=False)
        auth._save_tokens()
        
        # Verificar archivo
        token_file = Path(auth.config.token_storage_path)
        assert token_file.exists()
        
        with open(auth.config.token_storage_path, 'r') as f:
            data = json.load(f)
            assert data["access_token"] == "mock_access"
            assert data["refresh_token"] == "mock_refresh"

    def test_token_refresh_loop(self, auth):
        """Test loop de refresh de tokens."""
        auth.tokens = auth._create_mock_tokens(expired=False)
        auth._start_token_refresh()
        
        time.sleep(0.1)
        auth.stop_token_refresh()
        assert auth._stop_refresh.is_set()

    def _create_mock_tokens(self, expired=False):
        return NetBirdTokens(
            access_token="mock_access",
            refresh_token="mock_refresh",
            expires_at=time.time() - 3600 if expired else time.time() + 3600,
        )


class TestNetBirdDevice:
    """Tests para NetBirdDevice."""

    def test_device_creation(self):
        device = NetBirdDevice(
            device_id="dev123",
            name="test-device",
            ip="10.0.0.1",
            groups=["group1"],
        )
        
        assert device.device_id == "dev123"
        assert device.name == "test-device"
        assert device.ip == "10.0.0.1"
        assert device.groups == ["group1"]

    def test_device_defaults(self):
        device = NetBirdDevice(device_id="dev123")
        assert device.device_id == "dev123"
        assert device.name == ""
        assert device.ip == ""
        assert device.groups == []
        assert device.status == "unknown"
        assert device.created_at > 0


class TestNetBirdGroup:
    """Tests para NetBirdGroup."""

    def test_group_creation(self):
        group = NetBirdGroup(
            group_id="g1",
            name="group1",
            description="Test group",
            peers=["dev1", "dev2"],
        )
        
        assert group.group_id == "g1"
        assert group.name == "group1"
        assert group.peers == ["dev1", "dev2"]


class TestNetBirdConfig:
    def test_create_netbird_auth(self):
        auth = create_netbird_auth()
if __name__ == "__main__":
    pytest.main([__file__, "-v"])