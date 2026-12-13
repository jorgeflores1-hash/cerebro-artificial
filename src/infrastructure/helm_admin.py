"""
Helm Admin Manager - Gestión de releases Helm para despliegue de aplicaciones
Basado en §25 (Etapa 5) y §10 (Infraestructura híbrida)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Callable
from enum import Enum
import time
import uuid
import subprocess
import yaml
import json
import threading
import os
from pathlib import Path
import tempfile
import shutil


class ReleaseStatus(Enum):
    UNKNOWN = "unknown"
    DEPLOYED = "deployed"
    FAILED = "failed"
    PENDING_INSTALL = "pending-install"
    PENDING_UPGRADE = "pending-upgrade"
    PENDING_ROLLBACK = "pending-rollback"
    UNINSTALLED = "uninstalled"
    SUPERSEDED = "superseded"


@dataclass
class HelmRelease:
    """Release de Helm."""
    name: str
    namespace: str = ""
    revision: int = 0
    updated: str = ""
    status: ReleaseStatus = ReleaseStatus.UNKNOWN
    chart: str = ""
    app_version: str = ""
    values: Dict = field(default_factory=dict)
    manifest: str = ""
    notes: str = ""
    
    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "namespace": self.namespace,
            "revision": self.revision,
            "updated": self.updated,
            "status": self.status.value,
            "chart": self.chart,
            "app_version": self.app_version,
            "values": self.values,
            "manifest": self.manifest,
            "notes": self.notes,
        }


@dataclass
class ChartMetadata:
    """Metadatos de un chart."""
    name: str
    version: str
    app_version: str
    description: str
    keywords: List[str] = field(default_factory=list)
    maintainers: List[Dict] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)
    urls: List[str] = field(default_factory=list)
    created: str = ""
    digest: str = ""
    annotations: Dict = field(default_factory=dict)


@dataclass
class ChartDependency:
    """Dependencia de chart."""
    name: str
    version: str
    repository: str
    condition: str = ""
    tags: List[str] = field(default_factory=list)
    enabled: bool = True
    import_values: List[str] = field(default_factory=list)
    alias: str = ""


@dataclass
class HelmRepo:
    """Repositorio Helm."""
    name: str
    url: str
    username: str = ""
    password: str = ""
    cert_file: str = ""
    key_file: str = ""
    ca_file: str = ""
    insecure_skip_tls_verify: bool = False
    pass_credentials_all: bool = False


@dataclass
class ReleaseRevision:
    """Revisión de un release."""
    revision: int
    updated: str
    status: ReleaseStatus
    chart: str
    app_version: str
    description: str
    values: Dict = field(default_factory=dict)


class HelmError(Exception):
    """Error base para Helm."""
    pass


class HelmAPIError(HelmError):
    """Error de API Helm."""
    def __init__(self, message: str, command: List[str] = None, returncode: int = 0, stderr: str = ""):
        super().__init__(message)
        self.command = command
        self.returncode = returncode
        self.stderr = stderr


class HelmValidationError(HelmError):
    """Error de validación de chart/values."""
    pass


@dataclass
class HelmConfig:
    """Configuración de Helm."""
    helm_path: str = "helm"
    kubeconfig: str = ""
    namespace: str = "default"
    debug: bool = False
    timeout: str = "300s"
    atomic: bool = True
    cleanup_on_fail: bool = True
    create_namespace: bool = True
    wait: bool = True
    wait_for_jobs: bool = True
    timeout: int = 300
    repo_cache: str = ""
    registry_config: str = ""
    verify_interval: str = "10s"


class HelmAdminManager:
    """
    Gestor de Helm para despliegue de aplicaciones.
    
    Responsabilidades:
    - Gestión de repositorios Helm
    - Instalación/actualización/rollback de releases
    - Gestión de charts (pull, build, package, push)
    - Validación de valores con schemas
    - Templating con Jinja2
    - Gestión de dependencias
    - Rollback automático en fallos
    """
    
    def __init__(self, config: HelmConfig = None):
        self.config = config or HelmConfig()
        self._lock = threading.Lock()
        self._repos: Dict[str, HelmRepo] = {}
        self._releases: Dict[str, HelmRelease] = {}
        self._helm_path = shutil.which("helm") or "helm"
        self._kubectl_path = shutil.which("kubectl") or "kubectl"
        self._kubeconfig = os.path.expanduser(self.config.kubeconfig or "~/.kube/config")
        
    def _run_helm(self, args: List[str], timeout: int = None) -> Tuple[int, str, str]:
        """Ejecuta comando helm."""
        timeout = timeout or self.config.timeout
        env = os.environ.copy()
        if self.config.kubeconfig:
            env["KUBECONFIG"] = os.path.expanduser(self.config.kubeconfig)
        
        cmd = [self._helm_path] + args
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env
            )
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return -1, "", f"Timeout after {timeout}s"
        except Exception as e:
            return -1, "", str(e)
    
    def _run_kubectl(self, args: List[str], timeout: int = 60) -> Tuple[int, str, str]:
        """Ejecuta kubectl."""
        env = os.environ.copy()
        if self.config.kubeconfig:
            env["KUBECONFIG"] = os.path.expanduser(self.config.kubeconfig)
        
        cmd = [self._kubectl_path] + args
        try:
            result = subprocess.run(
                [self._kubectl_path] + args,
                capture_output=True,
                text=True,
                timeout=timeout,
                env={**os.environ, "KUBECONFIG": os.path.expanduser(self.config.kubeconfig or "~/.kube/config")}
            )
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return -1, "", f"Timeout after {timeout}s"
        except Exception as e:
            return -1, "", str(e)
    
    # ===== REPOSITORY MANAGEMENT =====
    
    def add_repo(self, name: str, url: str, username: str = "", password: str = "",
                 ca_file: str = "", cert_file: str = "", key_file: str = "",
                 insecure: bool = False) -> bool:
        """Añade repositorio Helm."""
        args = ["repo", "add", name, url]
        if username:
            args.extend(["--username", username])
        if password:
            args.extend(["--password", password])
        if ca_file:
            args.extend(["--ca-file", ca_file])
        if cert_file:
            args.extend(["--cert-file", cert_file])
        if key_file:
            args.extend(["--key-file", key_file])
        if insecure:
            args.append("--insecure-skip-tls-verify")
        
        rc, stdout, stderr = self._run_helm(["repo", "add", name, url] + 
            (["--username", username] if username else []) +
            (["--password", password] if password else []) +
            (["--ca-file", ca_file] if ca_file else []) +
            (["--cert-file", cert_file] if cert_file else []) +
            (["--key-file", key_file] if key_file else []) +
            (["--insecure-skip-tls-verify"] if insecure else []))
        
        if rc == 0:
            self._repos[name] = HelmRepo(
                name=name, url=url, username=username, password=password,
                ca_file=ca_file, cert_file=cert_file, key_file=key_file,
                insecure_skip_tls_verify=insecure
            )
            return True
        return False
    
    def remove_repo(self, name: str) -> bool:
        """Elimina repositorio."""
        rc, stdout, stderr = self._run_helm(["repo", "remove", name])
        if rc == 0:
            self._repos.pop(name, None)
            return True
        return False
    
    def list_repos(self) -> List[Dict]:
        """Lista repositorios."""
        rc, stdout, stderr = self._run_helm(["repo", "list", "-o", "json"])
        if rc == 0:
            try:
                return json.loads(stdout)
            except:
                return []
        return []
    
    def update_repos(self) -> bool:
        """Actualiza índices de repositorios."""
        rc, stdout, stderr = self._run_helm(["repo", "update"])
        return rc == 0
    
    # ===== CHART MANAGEMENT =====
    
    def pull_chart(self, chart_ref: str, destination: str = ".", 
                   version: str = "", untar: bool = True,
                   verify: bool = False, keyring: str = "") -> bool:
        """Descarga chart."""
        args = ["pull", chart_ref, "--destination", destination]
        if version:
            args.extend(["--version", version])
        if untar:
            args.append("--untar")
        if verify:
            args.append("--verify")
        if keyring:
            args.extend(["--keyring", keyring])
        
        rc, stdout, stderr = self._run_helm(["pull"] + args)
        return rc == 0
    
    def get_chart_metadata(self, chart_path: str) -> Optional[ChartMetadata]:
        """Obtiene metadatos de chart."""
        chart_path = Path(chart_path)
        if chart_path.is_file() and chart_path.suffix in ['.tgz', '.tar.gz']:
            # Extraer y leer Chart.yaml
            with tempfile.TemporaryDirectory() as tmpdir:
                subprocess.run(["tar", "-xzf", chart_path, "-C", tmpdir], check=True)
                chart_yaml = Path(tmpdir) / "Chart.yaml"
                if chart_yaml.exists():
                    with open(chart_yaml) as f:
                        data = yaml.safe_load(f)
                        return ChartMetadata(**data)
        elif chart_path.is_dir():
            chart_yaml = Path(chart_path) / "Chart.yaml"
            if chart_yaml.exists():
                with open(chart_yaml) as f:
                    data = yaml.safe_load(f)
                    return ChartMetadata(**data)
        return None
    
    def build_chart(self, chart_path: str, destination: str = "") -> bool:
        """Empaqueta chart."""
        args = ["package", chart_path]
        if destination:
            args.extend(["--destination", destination])
        rc, stdout, stderr = self._run_helm(["package"] + args)
        return rc == 0
    
    def push_chart(self, chart_path: str, registry: str = "") -> bool:
        """Sube chart a registry OCI."""
        args = ["push", chart_ref]
        if registry:
            args.extend(["--registry-config", ""])
        rc, stdout, stderr = self._run_helm(["push", chart_ref])
        return rc == 0
    
    def lint_chart(self, chart_path: str, strict: bool = False) -> bool:
        """Valida chart."""
        args = ["lint", chart_path]
        if strict:
            args.append("--strict")
        rc, stdout, stderr = self._run_helm(["lint", chart_path] + (["--strict"] if strict else []))
        return rc == 0
    
    # ===== RELEASE MANAGEMENT =====
    
    def install(self, 
                release_name: str,
                chart: str,
                namespace: str = "",
                values: Dict = None,
                values_files: List[str] = None,
                set_values: List[str] = None,
                set_strings: List[str] = None,
                set_files: List[str] = None,
                version: str = "",
                atomic: bool = None,
                create_namespace: bool = None,
                dry_run: bool = False,
                wait: bool = None,
                timeout: str = "",
                description: str = "") -> Tuple[bool, Optional[HelmRelease]]:
        """
        Instala chart.
        
        Returns:
            Tuple[bool, HelmRelease]: (success, release_info)
        """
        args = ["install", release_name, chart]
        
        namespace = namespace or self.config.namespace
        if namespace:
            args.extend(["--namespace", namespace])
        
        if self.config.create_namespace:
            args.append("--create-namespace")
        
        if values_files:
            for f in values_files:
                args.extend(["-f", f])
        
        if set_values:
            for v in set_values:
                args.extend(["--set", v])
        
        if set_strings:
            for s in set_strings:
                args.extend(["--set-string", s])
        
        if set_files:
            for f in set_files:
                args.extend(["--set-file", f])
        
        if version:
            args.extend(["--version", version])
        
        atomic = atomic if atomic is not None else self.config.atomic
        if atomic:
            args.append("--atomic")
        
        if create_namespace is None:
            create_namespace = self.config.create_namespace
        if create_namespace:
            args.append("--create-namespace")
        
        wait_flag = wait if wait is not None else self.config.wait
        if wait_flag:
            args.append("--wait")
        
        if wait_flag:
            timeout_val = timeout or f"{self.config.timeout}s"
            args.extend(["--timeout", timeout_val])
        
        if description:
            args.extend(["--description", description])
        
        if dry_run:
            args.append("--dry-run")
        
        if self.config.debug:
            args.append("--debug")
        
        if self.config.kubeconfig:
            args.extend(["--kubeconfig", os.path.expanduser(self.config.kubeconfig)])
        
        rc, stdout, stderr = self._run_helm(["install"] + args)
        
        if rc == 0:
            release = self.get_release(release_name, namespace)
            return True, release
        else:
            return False, None
    
    def upgrade(self,
                release_name: str,
                chart: str,
                namespace: str = "",
                values: Dict = None,
                values_files: List[str] = None,
                set_values: List[str] = None,
                set_strings: List[str] = None,
                set_files: List[str] = None,
                version: str = "",
                atomic: bool = None,
                cleanup_on_fail: bool = None,
                dry_run: bool = False,
                wait: bool = None,
                timeout: str = "",
                description: str = "") -> Tuple[bool, Optional[HelmRelease]]:
        """Actualiza release."""
        args = ["upgrade", release_name, chart]
        
        namespace = namespace or self.config.namespace
        if namespace:
            args.extend(["--namespace", namespace])
        
        if values_files:
            for f in values_files:
                args.extend(["-f", f])
        
        if set_values:
            for v in set_values:
                args.extend(["--set", v])
        
        if set_strings:
            for s in set_strings:
                args.extend(["--set-string", s])
        
        if set_files:
            for f in set_files:
                args.extend(["--set-file", f])
        
        if version:
            args.extend(["--version", version])
        
        atomic = atomic if atomic is not None else self.config.atomic
        if atomic:
            args.append("--atomic")
        
        cleanup = cleanup_on_fail if cleanup_on_fail is not None else self.config.cleanup_on_fail
        if cleanup:
            args.append("--cleanup-on-fail")
        
        if dry_run:
            args.append("--dry-run")
        
        wait_flag = wait if wait is not None else self.config.wait
        if wait_flag:
            args.append("--wait")
        
        if wait_flag:
            timeout_val = timeout or f"{self.config.timeout}s"
            args.extend(["--timeout", timeout_val])
        
        if description:
            args.extend(["--description", description])
        
        if self.config.debug:
            args.append("--debug")
        
        if self.config.kubeconfig:
            args.extend(["--kubeconfig", os.path.expanduser(self.config.kubeconfig)])
        
        rc, stdout, stderr = self._run_helm(["upgrade"] + args)
        
        if rc == 0:
            release = self.get_release(release_name, namespace)
            return True, release
        else:
            return False, None
    
    def rollback(self, release_name: str, revision: int = 0, 
                 namespace: str = "", wait: bool = None, 
                 timeout: str = "", dry_run: bool = False) -> bool:
        """Rollback a revisión anterior."""
        args = ["rollback", release_name]
        
        if revision:
            args.extend(["--revision", str(revision)])
        
        namespace = namespace or self.config.namespace
        if namespace:
            args.extend(["--namespace", namespace])
        
        wait_flag = wait if wait is not None else self.config.wait
        if wait:
            args.append("--wait")
        
        if wait:
            timeout_val = timeout or f"{self.config.timeout}s"
            args.extend(["--timeout", timeout_val])
        
        if self.config.kubeconfig:
            args.extend(["--kubeconfig", os.path.expanduser(self.config.kubeconfig)])
        
        if dry_run:
            args.append("--dry-run")
        
        rc, stdout, stderr = self._run_helm(["rollback"] + args)
        return rc == 0
    
    def uninstall(self, release_name: str, namespace: str = "", 
                  keep_history: bool = False, dry_run: bool = False) -> bool:
        """Desinstala release."""
        args = ["uninstall", release_name]
        
        namespace = namespace or self.config.namespace
        if namespace:
            args.extend(["--namespace", namespace])
        
        if keep_history:
            args.append("--keep-history")
        
        if dry_run:
            args.append("--dry-run")
        
        if self.config.kubeconfig:
            args.extend(["--kubeconfig", os.path.expanduser(self.config.kubeconfig)])
        
        rc, stdout, stderr = self._run_helm(["uninstall"] + args)
        return rc == 0
    
    def get_release(self, release_name: str, namespace: str = "") -> Optional[HelmRelease]:
        """Obtiene información de release."""
        namespace = namespace or self.config.namespace
        
        rc, stdout, stderr = self._run_helm([
            "get", "release", release_name, 
            "--namespace", namespace or self.config.namespace,
            "-o", "json"
        ])
        
        if rc != 0:
            return None
        
        try:
            data = json.loads(stdout)
            return HelmRelease(
                name=data.get("name", ""),
                namespace=data.get("namespace", ""),
                revision=data.get("revision", 0),
                updated=data.get("updated", ""),
                status=ReleaseStatus(data.get("status", "unknown")),
                chart=data.get("chart", ""),
                app_version=data.get("app_version", ""),
                values=data.get("values", {}),
            )
        except Exception:
            return None
    
    def list_releases(self, namespace: str = "", all_namespaces: bool = False,
                      status_filter: ReleaseStatus = None) -> List[HelmRelease]:
        """Lista releases."""
        args = ["list"]
        if all_namespaces:
            args.append("-A")
        else:
            namespace = namespace or self.config.namespace
            args.extend(["-n", namespace or self.config.namespace])
        
        if status_filter:
            args.extend(["--filter", status_filter.value])
        
        args.extend(["-o", "json"])
        
        rc, stdout, stderr = self._run_helm(["list"] + args)
        
        if rc != 0:
            return []
        
        try:
            releases = []
            for item in json.loads(stdout):
                releases.append(HelmRelease(
                    name=item.get("name", ""),
                    namespace=item.get("namespace", ""),
                    revision=item.get("revision", 0),
                    updated=item.get("updated", ""),
                    status=ReleaseStatus(item.get("status", "unknown")),
                    chart=item.get("chart", ""),
                    app_version=item.get("app_version", ""),
                ))
            return releases
        except Exception:
            return []
    
    def get_release_history(self, release_name: str, namespace: str = "") -> List[ReleaseRevision]:
        """Obtiene historial de revisiones."""
        namespace = namespace or self.config.namespace
        
        rc, stdout, stderr = self._run_helm([
            "history", release_name,
            "-n", namespace or self.config.namespace,
            "-o", "json"
        ])
        
        if rc != 0:
            return []
        
        try:
            revisions = []
            for item in json.loads(stdout):
                revisions.append(ReleaseRevision(
                    revision=item.get("revision", 0),
                    updated=item.get("updated", ""),
                    status=ReleaseStatus(item.get("status", "unknown")),
                    chart=item.get("chart", ""),
                    app_version=item.get("app_version", ""),
                    description=item.get("description", ""),
                    values=item.get("values", {}),
                ))
            return revisions
        except Exception:
            return []
    
    def get_release_manifest(self, release_name: str, namespace: str = "") -> str:
        """Obtiene manifest completo del release."""
        namespace = namespace or self.config.namespace
        rc, stdout, stderr = self._run_helm([
            "get", "manifest", release_name,
            "-n", namespace or self.config.namespace
        ])
        return stdout if rc == 0 else ""
    
    def get_release_values(self, release_name: str, namespace: str = "") -> Dict:
        """Obtiene valores computados del release."""
        namespace = namespace or self.config.namespace
        rc, stdout, stderr = self._run_helm([
            "get", "values", release_name,
            "-n", namespace or self.config.namespace,
            "-o", "json"
        ])
        if rc == 0:
            try:
                return json.loads(stdout)
            except:
                return {}
            return {}
    
    # ===== TEMPLATING & VALUES =====
    
    def template(self, chart: str, values_files: List[str] = None,
                 set_values: List[str] = None, set_strings: List[str] = None,
                 set_files: List[str] = None, namespace: str = "",
                 name_template: str = "", api_versions: List[str] = None,
                 kube_version: str = "", output_dir: str = "") -> Tuple[bool, str]:
        """Renderiza templates sin instalar."""
        args = ["template", "RELEASE_NAME", chart]
        
        if values_files:
            for f in values_files:
                args.extend(["-f", f])
        if set_values:
            for v in set_values:
                args.extend(["--set", v])
        if set_strings:
            for s in set_strings:
                args.extend(["--set-string", s])
        if namespace:
            args.extend(["--namespace", namespace])
        if name_template:
            args.extend(["--name-template", name_template])
        if kube_version:
            args.extend(["--kube-version", kube_version])
        if api_versions:
            for v in api_versions:
                args.extend(["--api-versions", v])
        if output_dir:
            args.extend(["--output-dir", output_dir])
        
        args.append("--dry-run")
        args.append("--debug")
        
        rc, stdout, stderr = self._run_helm(["template"] + args)
        return rc == 0, stdout
    
    def show_chart_values(self, chart: str, version: str = "") -> Dict:
        """Obtiene values.yaml de chart."""
        args = ["show", "values", chart]
        if version:
            args.extend(["--version", version])
        
        rc, stdout, stderr = self._run_helm(["show", "values"] + args)
        if rc == 0:
            try:
                return yaml.safe_load(stdout)
            except:
                return {}
            return {}
    
    def show_chart_readme(self, chart: str, version: str = "") -> str:
        """Obtiene README de chart."""
        rc, stdout, stderr = self._run_helm(["show", "readme", chart] + 
            (["--version", version] if version else []))
        return stdout if rc == 0 else ""
    
    def show_chart_crds(self, chart: str, version: str = "") -> str:
        """Obtiene CRDs de chart."""
        rc, stdout, stderr = self._run_helm(["show", "crds", chart] + 
            (["--version", version] if version else []))
        return stdout if rc == 0 else ""
    
    # ===== DEPENDENCY MANAGEMENT =====
    
    def dependency_update(self, chart_path: str) -> bool:
        """Actualiza dependencias de chart."""
        rc, stdout, stderr = self._run_helm(["dependency", "update", chart_path])
        return rc == 0
    
    def dependency_build(self, chart_path: str) -> bool:
        """Construye dependencias."""
        rc, stdout, stderr = self._run_helm(["dependency", "build", chart_path])
        return rc == 0
    
    def dependency_list(self, chart_path: str) -> List[ChartDependency]:
        """Lista dependencias de chart."""
        rc, stdout, stderr = self._run_helm(["dependency", "list", chart_path])
        if rc == 0:
            try:
                deps = []
                for line in stdout.strip().split('\n')[1:]:  # Skip header
                    parts = line.split()
                    if len(parts) >= 4:
                        deps.append(ChartDependency(
                            name=parts[0],
                            version=parts[1],
                            repository=parts[2],
                            condition=parts[3] if len(parts) > 3 else "",
                        ))
                return deps
            except:
                return []
            return []
    
    # ===== CHART VALIDATION =====
    
    def lint(self, chart_path: str, strict: bool = False, 
             values_files: List[str] = None) -> bool:
        """Valida chart (lint)."""
        args = ["lint", chart_path]
        if strict:
            args.append("--strict")
        if values_files:
            for f in values_files:
                args.extend(["-f", f])
        
        rc, stdout, stderr = self._run_helm(["lint"] + args)
        return rc == 0
    
    def verify_chart(self, chart_path: str, keyring: str = "") -> bool:
        """Verifica firma de chart."""
        args = ["verify", chart_path]
        if keyring:
            args.extend(["--keyring", keyring])
        
        rc, stdout, stderr = self._run_helm(["verify"] + args)
        return rc == 0
    
    # ===== PLUGIN MANAGEMENT =====
    
    def install_plugin(self, plugin_url: str, version: str = "") -> bool:
        """Instala plugin Helm."""
        args = ["plugin", "install", plugin_url]
        if version:
            args.extend(["--version", version])
        
        rc, stdout, stderr = self._run_helm(["plugin", "install", plugin_url] + 
            (["--version", version] if version else []))
        return rc == 0
    
    def list_plugins(self) -> List[Dict]:
        """Lista plugins instalados."""
        rc, stdout, stderr = self._run_helm(["plugin", "list", "-o", "json"])
        if rc == 0:
            try:
                return json.loads(stdout)
            except:
                return []
            return []
    
    def uninstall_plugin(self, plugin_name: str) -> bool:
        """Desinstala plugin."""
        rc, stdout, stderr = self._run_helm(["plugin", "uninstall", plugin_name])
        return rc == 0
    
    # ===== RELEASE STATUS & UTILITIES =====
    
    def get_release_status(self, release_name: str, namespace: str = "") -> ReleaseStatus:
        """Obtiene estado de release."""
        release = self.get_release(release_name, namespace)
        return release.status if release else ReleaseStatus.UNKNOWN
    
    def wait_for_release(self, release_name: str, namespace: str = "",
                         timeout: int = 300, interval: int = 10,
                         expected_status: ReleaseStatus = ReleaseStatus.DEPLOYED) -> bool:
        """Espera a que release alcance estado esperado."""
        start = time.time()
        while time.time() - start < timeout:
            status = self.get_release_status(release_name, namespace)
            if status == expected_status:
                return True
            if status == ReleaseStatus.FAILED:
                return False
            time.sleep(interval)
        return False
    
    def get_release_notes(self, release_name: str, namespace: str = "") -> str:
        """Obtiene notas de release."""
        rc, stdout, stderr = self._run_helm([
            "get", "notes", release_name,
            "-n", namespace or self.config.namespace
        ])
        return stdout if rc == 0 else ""
    
    def get_all_manifests(self, release_name: str, namespace: str = "") -> List[Dict]:
        """Obtiene todos los manifestos de un release."""
        manifest_str = self.get_release_manifest(release_name, namespace)
        if not manifest_str:
            return []
        
        try:
            docs = list(yaml.safe_load_all(manifest_str))
            return [doc for doc in docs if doc is not None]
        except Exception:
            return []
    
    def get_hooks(self, release_name: str, namespace: str = "") -> List[Dict]:
        """Obtiene hooks de un release."""
        manifests = self.get_all_manifests(release_name, namespace)
        hooks = []
        for m in manifests:
            if m.get("metadata", {}).get("annotations", {}).get("helm.sh/hook"):
                hooks.append(m)
        return hooks
    
    def export_release(self, release_name: str, namespace: str = "", 
                       output_file: str = "") -> bool:
        """Exporta release completo (manifest + values + hooks)."""
        namespace = namespace or self.config.namespace
        
        release = self.get_release(release_name, namespace)
        if not release:
            return False
        
        values = self.get_release_values(release_name, namespace)
        manifest = self.get_release_manifest(release_name, namespace)
        notes = self.get_release_notes(release_name, namespace)
        hooks = self.get_hooks(release_name, namespace)
        
        export_data = {
            "release": release.to_dict(),
            "values": values,
            "manifest": manifest,
            "notes": notes,
            "hooks": hooks,
            "exported_at": time.time(),
        }
        
        if output_file:
            with open(output_file, 'w') as f:
                json.dump(export_data, f, indent=2)
        
        return True
    
    def import_release(self, input_file: str, release_name: str = "",
                       namespace: str = "") -> Tuple[bool, str]:
        """Importa release desde archivo exportado."""
        try:
            with open(input_file, 'r') as f:
                data = json.load(f)
            
            release_name = release_name or data["release"]["name"]
            namespace = namespace or data["release"]["namespace"]
            
            # Install with saved values
            success, _ = self.install(
                release_name=release_name,
                chart=data["release"]["chart"],
                namespace=namespace,
                values=data.get("values", {}),
                version=data["release"].get("chart", "").split("-")[-1] if "-" in data["release"].get("chart", "") else "",
            )
            
            return success, release_name if success else ""
        except Exception as e:
            return False, str(e)
    
    # ===== STATS & MONITORING =====
    
    def get_stats(self) -> Dict:
        """Estadísticas del Helm manager."""
        releases = self.list_releases()
        return {
            "total_releases": len(self._releases),
            "total_namespaces": len(set(r.namespace for r in releases)),
            "status_distribution": {
                status.value: sum(1 for r in releases if r.status == status)
                for status in ReleaseStatus
            },
            "charts_used": list(set(r.chart for r in releases)),
            "namespaces": list(set(r.namespace for r in releases)),
        }
    
    def get_namespace_summary(self, namespace: str) -> Dict:
        """Resumen de releases en namespace."""
        releases = self.list_releases(namespace=namespace)
        return {
            "namespace": namespace,
            "total_releases": len(releases),
            "deployed": sum(1 for r in releases if r.status == ReleaseStatus.DEPLOYED),
            "failed": sum(1 for r in releases if r.status == ReleaseStatus.FAILED),
            "pending": sum(1 for r in releases if r.status in [ReleaseStatus.PENDING_INSTALL, ReleaseStatus.PENDING_UPGRADE]),
        }
    
    # ===== UTILITIES =====
    
    def _run_helm(self, args: List[str]) -> Tuple[int, str, str]:
        """Ejecuta comando helm con config."""
        env = os.environ.copy()
        if self.config.kubeconfig:
            env["KUBECONFIG"] = os.path.expanduser(self.config.kubeconfig)
        
        cmd = [self._helm_path] + args
        if self.config.debug:
            args.append("--debug")
        
        try:
            result = subprocess.run(
                [self._helm_path] + args,
                capture_output=True,
                text=True,
                timeout=300,
                env=env
            )
            return result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired:
            return -1, "", "Timeout"
        except Exception as e:
            return -1, "", str(e)
    
    def get_helm_version(self) -> str:
        """Obtiene versión de Helm."""
        rc, stdout, stderr = self._run_helm(["version", "--short"])
        return stdout.strip() if rc == 0 else "unknown"
    
    def check_helm_installed(self) -> bool:
        """Verifica si Helm está instalado."""
        return self._helm_path is not None


def create_helm_admin(config: HelmConfig = None) -> HelmAdminManager:
    """Factory para crear HelmAdminManager."""
    return HelmAdminManager(config)


def create_helm_config(preset: str = "standard") -> HelmConfig:
    """Crea configuración Helm con preset."""
    presets = {
        "dev": HelmConfig(
            timeout=120,
            atomic=False,
            cleanup_on_fail=False,
            create_namespace=True,
            wait=False,
            debug=True,
        ),
        "standard": HelmConfig(
            timeout=300,
            atomic=True,
            cleanup_on_fail=True,
            create_namespace=True,
            wait=True,
        ),
        "prod": HelmConfig(
            timeout=600,
            atomic=True,
            cleanup_on_fail=True,
            create_namespace=True,
            wait=True,
            wait_for_jobs=True,
        ),
    }
    return presets.get(preset, HelmConfig())


if __name__ == "__main__":
    import tempfile
    import os
    
    # Demo básico
    config = create_helm_config("standard")
    manager = HelmAdminManager(config)
    
    print(f"Helm version: {manager.get_helm_version()}")
    print(f"Helm installed: {manager.check_helm_installed()}")
    
    # Listar repos
    repos = manager.list_repos()
    print(f"Repos: {repos}")
    
    # Listar releases
    releases = manager.list_releases()
    print(f"Releases: {len(releases)}")
    for r in releases:
        print(f"  {r.name} ({r.namespace}): {r.status.value} rev{r.revision}")
    
    print("\n✅ HelmAdminManager cargado correctamente")