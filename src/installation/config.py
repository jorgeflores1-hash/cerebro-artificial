"""
Configuración de Instalación
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import os
import json


@dataclass
class InstallationConfig:
    """Configuración de instalación."""
    version: str = "1.0.0"
    install_path: str = "/opt/cerebro"
    data_path: str = "/var/lib/cerebro"
    config_path: str = "/etc/cerebro"
    auto_start: bool = True
    enable_netbird: bool = True
    enable_k3s: bool = False

    # Red
    http_port: int = 80
    https_port: int = 443
    wireguard_port: int = 51820
    k3s_port: int = 6443

    # Recursos
    memory_limit: str = "2g"
    cpu_limit: str = "2"
    disk_limit: str = "10g"

    # NetBird
    netbird_setup_key: str = ""
    netbird_groups: List[str] = field(default_factory=list)

    # Base de datos
    db_path: str = "/var/lib/cerebro/cerebro.db"
    db_backup_interval: int = 3600

    # Logs
    log_level: str = "INFO"
    log_path: str = "/var/log/cerebro"
    log_max_size: str = "100M"
    log_max_files: int = 10

    def to_dict(self) -> Dict:
        return {
            "version": self.version,
            "install_path": self.install_path,
            "data_path": self.data_path,
            "config_path": self.config_path,
            "auto_start": self.auto_start,
            "enable_netbird": self.enable_netbird,
            "enable_k3s": self.enable_k3s,
            "http_port": self.http_port,
            "https_port": self.https_port,
            "wireguard_port": self.wireguard_port,
            "k3s_port": self.k3s_port,
            "memory_limit": self.memory_limit,
            "cpu_limit": self.cpu_limit,
            "disk_limit": self.disk_limit,
            "netbird_setup_key": self.netbird_setup_key,
            "netbird_groups": self.netbird_groups,
            "db_path": self.db_path,
            "db_backup_interval": self.db_backup_interval,
            "log_level": self.log_level,
            "log_path": self.log_path,
            "log_max_size": self.log_max_size,
            "log_max_files": self.log_max_files,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> 'InstallationConfig':
        return cls(**{k: v for k, v in data.items() if hasattr(cls, k)})

    def save(self, path: str):
        """Guarda configuración a archivo."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load(cls, path: str) -> 'InstallationConfig':
        with open(path, 'r') as f:
            data = json.load(f)
        return cls.from_dict(data)

    @classmethod
    def default(cls) -> 'InstallationConfig':
        return cls()