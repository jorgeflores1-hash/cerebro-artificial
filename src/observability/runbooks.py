"""
Runbooks y Incident Response - Runbooks accionables, escalation policies, postmortems, chaos engineering
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable
from enum import Enum
import time
import json
import threading
from datetime import datetime, timedelta
from pathlib import Path
import uuid


class IncidentSeverity(Enum):
    P1_CRITICAL = "p1_critical"      # Immediate response, pages on-call
    P2_HIGH = "p2_high"              # Alert within 15min, Slack + email
    P3_MEDIUM = "p3_medium"          # Alert within 1hr, Slack only
    P4_LOW = "p4_low"                # Log only, daily digest


class IncidentStatus(Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    INVESTIGATING = "investigating"
    MITIGATING = "mitigating"
    RESOLVED = "resolved"
    CLOSED = "closed"


class RunbookType(Enum):
    INCIDENT = "incident"
    OPERATIONAL = "operational"
    MAINTENANCE = "maintenance"
    SECURITY = "security"


@dataclass
class RunbookStep:
    """Paso individual de un runbook."""
    step_id: str
    title: str
    description: str
    command: str = ""           # Comando a ejecutar (opcional)
    expected_output: str = ""   # Resultado esperado
    timeout_seconds: int = 300  # Timeout en segundos
    requires_confirmation: bool = False
    rollback_command: str = ""  # Comando de rollback si falla
    links: List[str] = field(default_factory=list)  # Links a docs/wiki


@dataclass
class Runbook:
    """Runbook accionable para un incidente o procedimiento."""
    runbook_id: str
    title: str
    description: str
    runbook_type: RunbookType
    severity: str = "p2_high"
    labels: Dict[str, str] = field(default_factory=dict)
    steps: List[RunbookStep] = field(default_factory=list)
    prerequisites: List[str] = field(default_factory=list)
    estimated_duration_minutes: int = 30
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    version: str = "1.0"
    owner: str = ""
    tags: List[str] = field(default_factory=list)


@dataclass
class Incident:
    """Incidente activo."""
    incident_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    title: str = ""
    description: str = ""
    severity: IncidentSeverity = IncidentSeverity.P2_HIGH
    status: IncidentStatus = IncidentStatus.OPEN
    labels: Dict[str, str] = field(default_factory=dict)
    annotations: Dict[str, str] = field(default_factory=dict)
    runbook_id: str = ""
    created_at: float = field(default_factory=time.time)
    acknowledged_at: Optional[float] = None
    acknowledged_by: str = ""
    resolved_at: Optional[float] = None
    resolved_by: str = ""
    closed_at: Optional[float] = None
    assignee: str = ""
    timeline: List[Dict] = field(default_factory=list)  # {timestamp, action, user, details}
    runbook_steps_completed: List[str] = field(default_factory=list)
    current_step_index: int = -1
    postmortem_required: bool = True
    postmortem_url: str = ""


@dataclass
class EscalationPolicy:
    """Política de escalación para alertas."""
    policy_id: str
    name: str
    severity: IncidentSeverity
    steps: List[Dict] = field(default_factory=list)  # {delay_minutes, targets, action}
    repeat_interval_minutes: int = 60
    max_escalations: int = 3


@dataclass
class Postmortem:
    """Postmortem de un incidente."""
    postmortem_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    incident_id: str = ""
    title: str = ""
    summary: str = ""
    timeline: List[Dict] = field(default_factory=list)  # {timestamp, event, user}
    root_cause: str = ""
    contributing_factors: List[str] = field(default_factory=list)
    impact: str = ""
    action_items: List[Dict] = field(default_factory=list)  # {action, owner, due_date, status}
    lessons_learned: str = ""
    created_at: float = field(default_factory=time.time)
    created_by: str = ""
    status: str = "draft"  # draft, review, published


class RunbookManager:
    """Gestor de runbooks e incidentes."""
    
    def __init__(self, runbooks_dir: str = "docs/runbooks"):
        self.runbooks_dir = Path(runbooks_dir)
        self.runbooks_dir.mkdir(parents=True, exist_ok=True)
        self.runbooks: Dict[str, Runbook] = {}
        self.incidents: Dict[str, Incident] = {}
        self.postmortems: Dict[str, Postmortem] = {}
        self.escalation_policies: Dict[str, EscalationPolicy] = {}
        self._lock = threading.RLock()
        self._load_runbooks()
    
    def _load_runbooks(self):
        """Carga runbooks desde archivos JSON."""
        for file_path in self.runbooks_dir.glob("*.json"):
            try:
                with open(file_path, 'r') as f:
                    data = json.load(f)
                    runbook = Runbook(**data)
                    self.runbooks[runbook.runbook_id] = runbook
            except Exception as e:
                print(f"Error loading runbook {file_path}: {e}")
    
    def create_runbook(self, runbook: Runbook) -> Runbook:
        """Crea un nuevo runbook."""
        with self._lock:
            self.runbooks[runbook.runbook_id] = runbook
            self._save_runbook(runbook)
            return runbook
    
    def get_runbook(self, runbook_id: str) -> Optional[Runbook]:
        return self.runbooks.get(runbook_id)
    
    def list_runbooks(self, runbook_type: RunbookType = None) -> List[Runbook]:
        runbooks = list(self.runbooks.values())
        if runbook_type:
            runbooks = [r for r in runbooks if r.runbook_type == runbook_type]
        return sorted(runbooks, key=lambda r: r.title)
    
    def _save_runbook(self, runbook: Runbook):
        runbook.updated_at = time.time()
        file_path = self.runbooks_dir / f"{runbook.runbook_id}.json"
        with open(file_path, 'w') as f:
            json.dump(self._runbook_to_dict(runbook), f, indent=2)
    
    def _runbook_to_dict(self, runbook: Runbook) -> Dict:
        return {
            "runbook_id": runbook.runbook_id,
            "title": runbook.title,
            "description": runbook.description,
            "runbook_type": runbook.runbook_type.value,
            "severity": runbook.severity,
            "labels": runbook.labels,
            "steps": [self._step_to_dict(s) for s in runbook.steps],
            "prerequisites": runbook.prerequisites,
            "estimated_duration_minutes": runbook.estimated_duration_minutes,
            "created_at": runbook.created_at,
            "updated_at": runbook.updated_at,
            "version": runbook.version,
            "owner": runbook.owner,
            "tags": runbook.tags,
        }
    
    def _step_to_dict(self, step: RunbookStep) -> Dict:
        return {
            "step_id": step.step_id,
            "title": step.title,
            "description": step.description,
            "command": step.command,
            "expected_output": step.expected_output,
            "timeout_seconds": step.timeout_seconds,
            "requires_confirmation": step.requires_confirmation,
            "rollback_command": step.rollback_command,
            "links": step.links,
        }


class IncidentManager:
    """Gestor de incidentes activos."""
    
    def __init__(self, runbook_manager: RunbookManager):
        self.runbook_manager = runbook_manager
        self.incidents: Dict[str, Incident] = {}
        self._lock = threading.RLock()
    
    def create_incident(
        self,
        title: str,
        description: str,
        severity: IncidentSeverity,
        labels: Dict[str, str] = None,
        annotations: Dict[str, str] = None,
        runbook_id: str = "",
        assignee: str = ""
    ) -> Incident:
        """Crea un nuevo incidente."""
        incident = Incident(
            title=title,
            description=description,
            severity=severity,
            labels=labels or {},
            annotations=annotations or {},
            runbook_id=runbook_id,
            assignee=assignee,
        )
        
        incident.timeline.append({
            "timestamp": time.time(),
            "action": "created",
            "user": "system",
            "details": f"Incident created: {title}"
        })
        
        with self._lock:
            self.incidents[incident.incident_id] = incident
        
        # If runbook linked, start it
        if runbook_id:
            self._start_runbook(incident.incident_id)
        
        return incident
    
    def _start_runbook(self, incident_id: str):
        """Inicia el runbook asociado al incidente."""
        incident = self.incidents.get(incident_id)
        if not incident or not incident.runbook_id:
            return
        
        runbook = self.runbook_manager.get_runbook(incident.runbook_id)
        if not runbook:
            return
        
        incident.status = IncidentStatus.INVESTIGATING
        incident.current_step_index = 0
        incident.timeline.append({
            "timestamp": time.time(),
            "action": "runbook_started",
            "user": "system",
            "details": f"Started runbook: {runbook.title}"
        })
    
    def execute_step(self, incident_id: str, step_index: int, user: str, confirmed: bool = True) -> bool:
        """Ejecuta un paso del runbook."""
        incident = self.incidents.get(incident_id)
        if not incident or not incident.runbook_id:
            return False
        
        runbook = self.runbook_manager.get_runbook(incident.runbook_id)
        if not runbook or step_index >= len(runbook.steps):
            return False
        
        step = runbook.steps[step_index]
        
        # Check confirmation requirement
        if step.requires_confirmation and not confirmed:
            return False
        
        # Execute command if provided
        output = ""
        if step.command:
            # In real implementation, execute command
            output = f"Executed: {step.command}"
        
        # Record step completion
        incident.runbook_steps_completed.append(step.step_id)
        incident.current_step_index = step_index + 1
        incident.timeline.append({
            "timestamp": time.time(),
            "action": "step_completed",
            "user": "system",
            "details": f"Step {step_index + 1}: {step.title} - {output}"
        })
        
        return True
    
    def acknowledge(self, incident_id: str, user: str) -> bool:
        incident = self.incidents.get(incident_id)
        if not incident:
            return False
        
        incident.status = IncidentStatus.ACKNOWLEDGED
        incident.acknowledged_at = time.time()
        incident.acknowledged_by = user
        incident.timeline.append({
            "timestamp": time.time(),
            "action": "acknowledged",
            "user": user,
            "details": f"Acknowledged by {user}"
        })
        return True
    
    def resolve(self, incident_id: str, resolved_by: str, resolution: str = "") -> bool:
        incident = self.incidents.get(incident_id)
        if not incident:
            return False
        
        incident.status = IncidentStatus.RESOLVED
        incident.resolved_at = time.time()
        incident.resolved_by = resolved_by
        if resolution:
            incident.annotations["resolution"] = resolution
        incident.timeline.append({
            "timestamp": time.time(),
            "action": "resolved",
            "user": resolved_by,
            "details": resolution or "Resolved"
        })
        return True
    
    def close(self, incident_id: str, user: str) -> bool:
        incident = self.incidents.get(incident_id)
        if not incident or incident.status != IncidentStatus.RESOLVED:
            return False
        
        incident.status = IncidentStatus.CLOSED
        incident.closed_at = time.time()
        incident.timeline.append({
            "timestamp": time.time(),
            "action": "closed",
            "user": user,
            "details": "Closed by " + user
        })
        return True
    
    def add_timeline_entry(self, incident_id: str, action: str, user: str, details: str) -> bool:
        incident = self.incidents.get(incident_id)
        if not incident:
            return False
        incident.timeline.append({
            "timestamp": time.time(),
            "action": action,
            "user": user,
            "details": details
        })
        return True
    
    def get_incident(self, incident_id: str) -> Optional[Incident]:
        return self.incidents.get(incident_id)
    
    def list_incidents(self, status: IncidentStatus = None, severity: IncidentSeverity = None) -> List[Incident]:
        with self._lock:
            incidents = list(self.incidents.values())
            if status:
                incidents = [i for i in incidents if i.status == status]
            if severity:
                incidents = [i for i in incidents if i.severity == severity]
            return sorted(incidents, key=lambda i: i.created_at, reverse=True)
    
    def create_postmortem(self, incident_id: str, created_by: str) -> Optional[Postmortem]:
        incident = self.incidents.get(incident_id)
        if not incident:
            return None
        
        postmortem = Postmortem(
            incident_id=incident_id,
            title=f"Postmortem: {incident.title}",
            summary=f"Incident {incident.incident_id}: {incident.title}",
            timeline=incident.timeline,
            created_by=created_by,
        )
        
        # Auto-generate action items from timeline
        for entry in incident.timeline:
            if entry["action"] in ["mitigating", "investigating"]:
                pass  # Could extract action items
        
        self.postmortems[postmortem.postmortem_id] = postmortem
        incident.postmortem_url = f"/postmortems/{postmortem.postmortem_id}"
        incident.postmortem_required = False
        
        return postmortem


# =========================================================================
# DEFAULT RUNBOOKS
# =========================================================================

def create_default_runbooks() -> List[Runbook]:
    """Crea runbooks por defecto para Cerebro."""

    runbooks = []

    # Runbook: High Error Rate
    runbooks.append(Runbook(
    runbook_id="rb-high-error-rate",
    title="High Error Rate",
    description="Handle sudden spike in error rates",
    runbook_type=RunbookType.INCIDENT,
    severity="p1_critical",
    labels={"component": "api", "type": "error_rate"},
    estimated_duration_minutes=30,
    owner="platform-team",
    tags=["api", "error_rate", "p1"],
    prerequisites=[
        "Access to monitoring dashboard",
        "Access to logs (Loki/Grafana)",
        "Access to deployment pipeline"
    ],
    steps=[
        RunbookStep(
            step_id="step1",
            title="Verify alert is real",
            description="Check if error rate is actually elevated or false positive",
            command="curl -s http://prometheus:9090/api/v1/query?query=rate(http_requests_total{status=~\"5..\"}[5m])",
            expected_output="Error rate percentage",
            timeout_seconds=60,
        ),
        RunbookStep(
            step_id="step2",
            title="Check recent deployments",
            description="Check if recent deployment correlates with error spike",
            command="kubectl rollout history deployment/cerebro-api -n cerebro",
            expected_output="Recent deployments list",
            timeout_seconds=60,
        ),
        RunbookStep(
            step_id="step3",
            title="Check logs for error patterns",
            description="Search logs for common error patterns",
            command="logcli query '{app=\"cerebro-api\"} |~ \"error\"' --since=1h --limit=100",
            expected_output="Error log entries",
            timeout_seconds=120,
        ),
        RunbookStep(
            step_id="step4",
            title="Rollback if recent deployment",
            description="Rollback to previous version if deployment caused issue",
            command="kubectl rollout undo deployment/cerebro-api -n cerebro",
            expected_output="Rollback initiated",
            timeout_seconds=120,
            requires_confirmation=True,
            rollback_command="kubectl rollout undo deployment/cerebro-api -n cerebro",
        ),
        RunbookStep(
            step_id="step5",
            title="Verify recovery",
            description="Verify error rate returned to normal",
            command="curl -s http://prometheus:9090/api/v1/query?query=rate(http_requests_total{status=~\"5..\"}[5m])",
            expected_output="Error rate back to baseline",
            timeout_seconds=300,
        ),
    ],
    ))
    
    # Runbook: High Latency
    runbooks.append(Runbook(
    runbook_id="rb-high-latency",
    title="High Latency (p99)",
    description="Handle high latency alerts",
    runbook_type=RunbookType.INCIDENT,
    severity="p2_high",
    labels={"component": "api", "type": "latency"},
    estimated_duration_minutes=45,
    owner="platform-team",
    tags=["api", "latency", "p2"],
    prerequisites=[
        "Access to Grafana dashboards",
        "Access to profiling tools"
    ],
    steps=[
        RunbookStep(
            step_id="step1",
            title="Identify slow endpoints",
            description="Check which endpoints have high latency",
            command="curl -s http://prometheus:9090/api/v1/query?query=histogram_quantile(0.99,rate(http_request_duration_seconds_bucket[5m]))",
            expected_output="Endpoint latency breakdown",
        ),
        RunbookStep(
            step_id="step2",
            title="Check database query performance",
            description="Check for slow queries",
            command="kubectl exec -n cerebro deploy/postgres -- psql -c \"SELECT query, mean_time FROM pg_stat_statements ORDER BY mean_time DESC LIMIT 10\"",
            expected_output="Top 10 slow queries",
        ),
        RunbookStep(
            step_id="step3",
            title="Check resource utilization",
            description="Check CPU, memory, disk I/O",
            command="kubectl top pods -n cerebro",
            expected_output="Resource usage per pod",
        ),
        RunbookStep(
            step_id="step4",
            title="Scale horizontally if needed",
            description="Scale up API pods if CPU/memory saturated",
            command="kubectl scale deployment cerebro-api --replicas=5 -n cerebro",
            expected_output="Scaled to 5 replicas",
            timeout_seconds=120,
            requires_confirmation=True,
        ),
        RunbookStep(
            step_id="step5",
            title="Verify latency recovery",
            description="Verify p99 latency returned to normal",
            command="curl -s http://prometheus:9090/api/v1/query?query=histogram_quantile(0.99,rate(http_request_duration_seconds_bucket[5m]))",
            expected_output="p99 latency < 500ms",
            timeout_seconds=300,
        ),
    ],
    ))
    
    # Runbook: Database Connection Issues
    runbooks.append(Runbook(
    runbook_id="rb-db-connection",
    title="Database Connection Issues",
    description="Handle database connectivity problems",
    runbook_type=RunbookType.INCIDENT,
    severity="p1_critical",
    labels={"component": "database", "type": "connection"},
    estimated_duration_minutes=20,
    owner="platform-team",
    tags=["database", "connection", "p1"],
    prerequisites=[
        "Access to database",
        "Access to Kubernetes"
    ],
    steps=[
        RunbookStep(
            step_id="step1",
            title="Check database pod status",
            description="Verify database pod is running",
            command="kubectl get pods -n cerebro -l app=postgres",
            expected_output="Pod in Running state",
        ),
        RunbookStep(
            step_id="step2",
            title="Check connection pool",
            description="Check connection pool exhaustion",
            command="kubectl exec -n cerebro deploy/postgres -- psql -c \"SELECT count(*) FROM pg_stat_activity WHERE state='active'\"",
            expected_output="Active connections count",
        ),
        RunbookStep(
            step_id="step3",
            title="Check connection pool settings",
            description="Verify max_connections setting",
            command="kubectl exec -n cerebro deploy/postgres -- psql -c \"SHOW max_connections\"",
            expected_output="max_connections value",
        ),
        RunbookStep(
            step_id="step4",
            title="Restart database if needed",
            description="Restart database pod if stuck",
            command="kubectl delete pod -n cerebro -l app=postgres",
            expected_output="Pod restarted",
            timeout_seconds=120,
            requires_confirmation=True,
            rollback_command="kubectl rollout status deployment/postgres -n cerebro",
        ),
    ],
    ))
    
    # Runbook: Disk Space Critical
    runbooks.append(Runbook(
    runbook_id="rb-disk-full",
    title="Disk Space Critical",
    description="Handle critical disk space alerts",
    runbook_type=RunbookType.INCIDENT,
    severity="p1_critical",
    labels={"component": "disk", "type": "capacity"},
    estimated_duration_minutes=30,
    owner="platform-team",
    tags=["disk", "capacity", "p1"],
    prerequisites=["SSH access to nodes", "kubectl access"],
    steps=[
        RunbookStep(
            step_id="step1",
            title="Identify full partitions",
            description="Find which partitions are full",
            command="df -h",
            expected_output="Disk usage per partition",
        ),
        RunbookStep(
            step_id="step2",
            title="Find large files",
            description="Find largest files/directories",
            command="du -h /var/log | sort -hr | head -20",
            expected_output="Top 20 largest log directories",
        ),
        RunbookStep(
            step_id="step3",
            title="Clean old logs",
            description="Compress and remove old logs",
            command="find /var/log -name '*.log' -mtime +30 -delete",
            expected_output="Old logs removed",
            requires_confirmation=True,
        ),
        RunbookStep(
            step_id="step4",
            title="Clean Docker images",
            description="Remove unused Docker images",
            command="docker system prune -a -f --volumes",
            expected_output="Freed space",
            requires_confirmation=True,
        ),
        RunbookStep(
            step_id="step5",
            title="Verify space recovered",
            description="Verify disk space recovered",
            command="df -h",
            expected_output="Disk usage below threshold",
        ),
    ],
    ))
    
    # Runbook: Database Backup
    runbooks.append(Runbook(
    runbook_id="rb-db-backup",
    title="Database Backup",
    description="Create database backup",
    runbook_type=RunbookType.OPERATIONAL,
    severity="p3_medium",
    labels={"component": "database", "type": "backup"},
    estimated_duration_minutes=30,
    owner="platform-team",
    tags=["database", "backup", "operational"],
    prerequisites=["Access to database", "Storage space for backup"],
    steps=[
        RunbookStep(
            step_id="step1",
            title="Create backup",
            description="Create PostgreSQL dump",
            command="kubectl exec -n cerebro deploy/postgres -- pg_dump -U postgres cerebro > /backup/cerebro_$(date +%Y%m%d_%H%M%S).sql",
            expected_output="Backup file created",
        ),
        RunbookStep(
            step_id="step2",
            title="Verify backup",
            description="Verify backup file exists and is valid",
            command="ls -lh /backup/cerebro_*.sql | tail -1",
            expected_output="Backup file listed with size",
        ),
        RunbookStep(
            step_id="step3",
            title="Upload to remote storage",
            description="Upload backup to S3/GCS",
            command="aws s3 cp /backup/cerebro_$(date +%Y%m%d_%H%M%S).sql s3://cerebro-backups/",
            expected_output="Upload complete",
        ),
        RunbookStep(
            step_id="step4",
            title="Clean old backups",
            description="Remove backups older than 30 days",
            command="find /backup -name 'cerebro_*.sql' -mtime +30 -delete",
            expected_output="Old backups removed",
        ),
    ],
    ))
    
    # Runbook: Rolling Update
    runbooks.append(Runbook(
    runbook_id="rb-rolling-update",
    title="Rolling Update",
    description="Perform rolling update of application",
    runbook_type=RunbookType.OPERATIONAL,
    severity="p3_medium",
    labels={"component": "application", "type": "deployment"},
    estimated_duration_minutes=60,
    owner="platform-team",
    tags=["deployment", "rolling_update", "operational"],
    prerequisites=["Access to Kubernetes", "Docker image available"],
    steps=[
        RunbookStep(
            step_id="step1",
            title="Pre-deployment checks",
            description="Verify current deployment health",
            command="kubectl get pods -n cerebro -l app=cerebro-api",
            expected_output="All pods Running",
        ),
        RunbookStep(
            step_id="step2",
            title="Update image",
            description="Update deployment image",
            command="kubectl set image deployment/cerebro-api cerebro-api=cerebro/ai:v1.2.3 -n cerebro",
            expected_output="Image updated",
            requires_confirmation=True,
        ),
        RunbookStep(
            step_id="step3",
            title="Monitor rollout",
            description="Watch rollout progress",
            command="kubectl rollout status deployment/cerebro-api -n cerebro --timeout=5m",
            expected_output="Rollout complete",
            timeout_seconds=300,
        ),
        RunbookStep(
            step_id="step4",
            title="Post-deployment verification",
            description="Verify new version is healthy",
            command="curl -f http://cerebro-api:8080/health",
            expected_output="Healthy response",
        ),
        RunbookStep(
            step_id="step5",
            title="Rollback if unhealthy",
            description="Rollback if health checks fail",
            command="kubectl rollout undo deployment/cerebro-api -n cerebro",
            expected_output="Rollback complete",
            rollback_command="kubectl rollout undo deployment/cerebro-api -n cerebro",
            requires_confirmation=True,
        ),
    ],
    ))
    
    # Runbook: Certificate Renewal
    runbooks.append(Runbook(
    runbook_id="rb-cert-renewal",
    title="TLS Certificate Renewal",
    description="Renew TLS certificates",
    runbook_type=RunbookType.MAINTENANCE,
    severity="p2_high",
    labels={"component": "tls", "type": "certificate"},
    estimated_duration_minutes=30,
    owner="platform-team",
    tags=["tls", "certificate", "security", "maintenance"],
    prerequisites=["Access to cert-manager", "DNS access"],
    steps=[
        RunbookStep(
            step_id="step1",
            title="Check certificate expiry",
            description="Check certificate expiry dates",
            command="kubectl get certificates -A -o wide",
            expected_output="Certificate expiry dates",
        ),
        RunbookStep(
            step_id="step2",
            title="Trigger renewal",
            description="Force certificate renewal",
            command="kubectl annotate certificate cerebro-tls cert-manager.io/force-renewal=$(date +%s) --overwrite",
            expected_output="Certificate annotated for renewal",
        ),
        RunbookStep(
            step_id="step3",
            title="Verify renewal",
            description="Verify certificate renewed",
            command="kubectl get certificates -A -o wide",
            expected_output="Certificate renewed with new expiry",
            timeout_seconds=300,
        ),
    ],
    ))
    return runbooks


# =========================================================================
# ESCALATION POLICIES
# =========================================================================

def create_default_escalation_policies() -> List[EscalationPolicy]:
    """Crea políticas de escalación por defecto."""
    
    return [
        EscalationPolicy(
            policy_id="ep-p1-critical",
            name="P1 Critical Escalation",
            severity=IncidentSeverity.P1_CRITICAL,
            steps=[
                {"delay_minutes": 0, "targets": ["oncall-primary"], "action": "page"},
                {"delay_minutes": 5, "targets": ["oncall-secondary"], "action": "page"},
                {"delay_minutes": 15, "targets": ["team-lead"], "action": "call"},
                {"delay_minutes": 30, "targets": ["manager"], "action": "call"},
            ],
            repeat_interval_minutes=60,
            max_escalations=3,
        ),
        EscalationPolicy(
            policy_id="ep-p2-high",
            name="P2 High Escalation",
            severity=IncidentSeverity.P2_HIGH,
            steps=[
                {"delay_minutes": 5, "targets": ["oncall-primary"], "action": "slack"},
                {"delay_minutes": 15, "targets": ["oncall-secondary"], "action": "slack"},
                {"delay_minutes": 60, "targets": ["team-lead"], "action": "email"},
            ],
            repeat_interval_minutes=120,
            max_escalations=2,
        ),
        EscalationPolicy(
            policy_id="ep-p3-medium",
            name="P3 Medium Escalation",
            severity=IncidentSeverity.P3_MEDIUM,
            steps=[
                {"delay_minutes": 15, "targets": ["oncall-primary"], "action": "slack"},
                {"delay_minutes": 60, "targets": ["team-channel"], "action": "slack"},
            ],
            repeat_interval_minutes=240,
            max_escalations=2,
        ),
        EscalationPolicy(
            policy_id="ep-p4-low",
            name="P4 Low Escalation",
            severity=IncidentSeverity.P4_LOW,
            steps=[
                {"delay_minutes": 60, "targets": ["team-channel"], "action": "slack"},
            ],
            repeat_interval_minutes=1440,
            max_escalations=1,
        ),
    ]


# =========================================================================
# FACTORY FUNCTIONS
# =========================================================================

def create_runbook_manager(runbooks_dir: str = "docs/runbooks") -> RunbookManager:
    """Factory para RunbookManager con runbooks por defecto."""
    manager = RunbookManager(runbooks_dir)
    for runbook in create_default_runbooks():
        manager.create_runbook(runbook)
    return manager


def create_incident_manager(runbook_manager: RunbookManager = None) -> IncidentManager:
    """Factory para IncidentManager."""
    if runbook_manager is None:
        runbook_manager = create_runbook_manager()
    return IncidentManager(runbook_manager)


def create_default_escalation_policies() -> List[EscalationPolicy]:
    """Factory para políticas de escalación por defecto."""
    return create_default_escalation_policies()


# =========================================================================
# DEMO
# =========================================================================

if __name__ == "__main__":
    # Demo
    runbook_manager = create_runbook_manager()
    incident_manager = create_incident_manager()
    
    print("=== Runbooks cargados ===")
    for rb in runbook_manager.list_runbooks():
        print(f"  {rb.runbook_id}: {rb.title} ({rb.runbook_type.value}) - {len(rb.steps)} steps")
    
    print("\n=== Crear incidente de prueba ===")
    incident = IncidentManager(create_runbook_manager()).create_incident(
        title="High Error Rate",
        description="Error rate > 5% for cerebro-api",
        severity=IncidentSeverity.P2_HIGH,
        source="prometheus",
        slo_name="api_availability",
        labels={"job": "cerebro-api", "env": "prod"},
    )
    print(f"Incidente creado: {incident.incident_id} - {incident.title}")
    
    print("\n=== Acknowledge ===")
    IncidentManager(create_runbook_manager()).acknowledge(incident.incident_id, "oncall-engineer")
    
    print("\n=== Resolver ===")
    IncidentManager(create_runbook_manager()).resolve_incident(incident.incident_id, "oncall-engineer")
    
    print("\n=== Postmortem ===")
    postmortem = IncidentManager(create_runbook_manager()).create_postmortem(incident.incident_id, "oncall-engineer")
    print(f"Postmortem creado: {postmortem.postmortem_id}")
    
    print("\n=== Runbooks disponibles ===")
    for rb in create_default_runbooks():
        print(f"  {rb.runbook_id}: {rb.title} ({len(rb.steps)} pasos)")