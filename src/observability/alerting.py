"""
Alerting SLO-based - Alerting inteligente basado en SLOs con multi-window burn rate,
routing por severidad, silencing, grouping, y runbooks enlazados.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable, Set
from enum import Enum
import time
import threading
import uuid
import json
import math
import hashlib
from collections import defaultdict, deque
from datetime import datetime, timedelta
from abc import ABC, abstractmethod
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import urllib.request
import urllib.error


class AlertSeverity(Enum):
    P1_CRITICAL = "p1_critical"      # Pages immediately, pages on-call
    P2_HIGH = "p2_high"              # Alerts within 15min, Slack + email
    P3_MEDIUM = "p3_medium"          # Alerts within 1hr, Slack only
    P4_LOW = "p4_low"                # Log only, daily digest


class AlertState(Enum):
    FIRING = "firing"
    RESOLVED = "resolved"
    ACKNOWLEDGED = "acknowledged"
    SILENCED = "silenced"


class BurnRateWindow(Enum):
    ONE_MINUTE = "1m"
    FIVE_MINUTES = "5m"
    FIFTEEN_MINUTES = "15m"
    ONE_HOUR = "1h"
    SIX_HOURS = "6h"
    TWENTY_FOUR_HOURS = "24h"


@dataclass
class SLO:
    """Service Level Objective definition."""
    name: str
    description: str
    service: str
    # SLI: Service Level Indicator (e.g., latency_p99, availability, error_rate)
    sli_query: str
    # Target: e.g., 0.999 for 99.9% availability, 0.5 for 500ms p99
    target: float
    # Comparison: "gte" (>= target), "lte" (<= target)
    comparison: str = "gte"
    # Time window for evaluation
    window: str = "24h"
    # Burn rate thresholds for alerting
    burn_rate_thresholds: Dict[str, float] = field(default_factory=lambda: {
        "1h": 14.4,      # 2% budget in 1h
        "6h": 6.0,       # 5% budget in 6h
        "24h": 1.0,      # 100% budget in 24h
    })
    # Metadata
    owner: str = ""
    runbook_url: str = ""
    labels: Dict[str, str] = field(default_factory=dict)
    
    def calculate_budget_consumed(self, current_sli: float, window_seconds: float) -> float:
        """Calcula % de error budget consumido."""
        if self.comparison == "gte":
            # For availability/latency: budget = target, consumed = (target - current) / target
            if self.target == 0:
                return 1.0
            consumed = max(0, (self.target - current_sli) / self.target)
        else:
            # For error rate: budget = 1 - target, consumed = (current - target) / (1 - target)
            if self.target >= 1:
                return 1.0
            consumed = max(0, (current_sli - self.target) / (1 - self.target))
        return min(1.0, consumed)


@dataclass
class BurnRateAlert:
    """Alerta de burn rate calculada."""
    slo_name: str
    window: str
    burn_rate: float
    threshold: float
    budget_consumed: float
    current_sli: float
    severity: AlertSeverity
    message: str
    timestamp: float = field(default_factory=time.time)


@dataclass
class Alert:
    """Alerta completa."""
    alert_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = ""
    severity: AlertSeverity = AlertSeverity.P3_MEDIUM
    state: AlertState = AlertState.FIRING
    message: str = ""
    description: str = ""
    source: str = ""  # e.g., "slo_burn_rate", "metric_threshold"
    slo_name: str = ""
    labels: Dict[str, str] = field(default_factory=dict)
    annotations: Dict[str, str] = field(default_factory=dict)
    starts_at: float = field(default_factory=time.time)
    ends_at: Optional[float] = None
    acknowledged_at: Optional[float] = None
    acknowledged_by: str = ""
    silenced_until: Optional[float] = None
    runbook_url: str = ""
    generator_url: str = ""
    fingerprint: str = field(default="")
    
    def __post_init__(self):
        if not self.fingerprint:
            self.fingerprint = self._generate_fingerprint()
    
    def _generate_fingerprint(self) -> str:
        parts = [
            self.name,
            self.source,
            self.slo_name,
            json.dumps(self.labels, sort_keys=True),
        ]
        return hashlib.md5("|".join(parts).encode()).hexdigest()[:12]
    
    def to_dict(self) -> Dict:
        annotations = dict(self.annotations)
        if self.runbook_url:
            annotations["runbook"] = self.runbook_url
        if self.generator_url:
            annotations["generator_url"] = self.generator_url
        
        return {
            "alert_id": self.alert_id,
            "name": self.name,
            "severity": self.severity.value,
            "state": self.state.value,
            "message": self.message,
            "description": self.description,
            "source": self.source,
            "slo_name": self.slo_name,
            "labels": self.labels,
            "annotations": annotations,
            "starts_at": datetime.fromtimestamp(self.starts_at).isoformat(),
            "ends_at": datetime.fromtimestamp(self.ends_at).isoformat() if self.ends_at else None,
            "acknowledged_at": datetime.fromtimestamp(self.acknowledged_at).isoformat() if self.acknowledged_at else None,
            "silenced_until": datetime.fromtimestamp(self.silenced_until).isoformat() if self.silenced_until else None,
            "runbook_url": self.runbook_url,
            "generator_url": self.generator_url,
            "fingerprint": self.fingerprint,
        }


class NotificationChannel(ABC):
    """Canal de notificación abstracto."""
    
    @abstractmethod
    def send(self, alert: Alert) -> bool:
        pass
    
    @abstractmethod
    def get_name(self) -> str:
        pass


class SlackNotifier(NotificationChannel):
    """Notificador Slack via webhook."""
    
    def __init__(self, webhook_url: str, channel: str = "#alerts", username: str = "Cerebro Alerts"):
        self.webhook_url = webhook_url
        self.channel = channel
        self.username = username
    
    def get_name(self) -> str:
        return "slack"
    
    def send(self, alert: Alert) -> bool:
        try:
            color_map = {
                AlertSeverity.P1_CRITICAL: "#FF0000",
                AlertSeverity.P2_HIGH: "#FFA500",
                AlertSeverity.P3_MEDIUM: "#FFFF00",
                AlertSeverity.P4_LOW: "#00FF00",
            }
            
            payload = {
                "channel": self.channel,
                "username": self.username,
                "icon_emoji": ":warning:",
                "attachments": [{
                    "color": color_map.get(alert.severity, "#808080"),
                    "title": f"[{alert.severity.value.upper()}] {alert.name}",
                    "text": alert.message,
                    "fields": [
                        {"title": "Severity", "value": alert.severity.value, "short": True},
                        {"title": "State", "value": alert.state.value, "short": True},
                        {"title": "Source", "value": alert.source, "short": True},
                        {"title": "SLO", "value": alert.slo_name or "N/A", "short": True},
                        {"title": "Runbook", "value": alert.runbook_url or "N/A", "short": True},
                    ],
                    "footer": "Cerebro Alerting",
                    "ts": int(alert.starts_at),
                }]
            }
            
            data = json.dumps(payload).encode('utf-8')
            req = urllib.request.Request(
                self.webhook_url,
                data=data,
                headers={'Content-Type': 'application/json'}
            )
            urllib.request.urlopen(req, timeout=10)
            return True
        except Exception as e:
            print(f"Slack notification failed: {e}")
            return False


class EmailNotifier(NotificationChannel):
    """Notificador Email via SMTP."""
    
    def __init__(self, smtp_host: str, smtp_port: int, username: str, password: str,
                 from_addr: str, to_addrs: List[str], use_tls: bool = True):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.from_addr = from_addr
        self.to_addrs = to_addrs
        self.use_tls = use_tls
    
    def get_name(self) -> str:
        return "email"
    
    def send(self, alert: Alert) -> bool:
        try:
            msg = MIMEMultipart()
            msg['From'] = self.from_addr
            msg['To'] = ", ".join(self.to_addrs)
            msg['Subject'] = f"[{alert.severity.value.upper()}] {alert.name}"
            
            body = f"""
Alert: {alert.name}
Severity: {alert.severity.value}
State: {alert.state.value}
Source: {alert.source}
SLO: {alert.slo_name or 'N/A'}

Message: {alert.message}

Description: {alert.description}

Runbook: {alert.runbook_url or 'N/A'}
Generator: {alert.generator_url or 'N/A'}

Labels: {json.dumps(alert.labels, indent=2)}

Fired at: {datetime.fromtimestamp(alert.starts_at).isoformat()}
Alert ID: {alert.alert_id}
"""
            
            msg.attach(MIMEText(body, 'plain'))
            
            server = smtplib.SMTP(self.smtp_host, self.smtp_port)
            if self.use_tls:
                server.starttls()
            server.login(self.username, self.password)
            server.send_message(msg)
            server.quit()
            return True
        except Exception as e:
            print(f"Email notification failed: {e}")
            return False


class PagerDutyNotifier(NotificationChannel):
    """Notificador PagerDuty via Events API v2."""
    
    def __init__(self, integration_key: str, routing_key: str = ""):
        self.integration_key = integration_key
        self.routing_key = routing_key
    
    def get_name(self) -> str:
        return "pagerduty"
    
    def send(self, alert: Alert) -> bool:
        try:
            event_action = "trigger" if alert.state == AlertState.FIRING else "resolve"
            
            payload = {
                "routing_key": self.routing_key or self.integration_key,
                "event_action": event_action,
                "dedup_key": alert.fingerprint or alert.alert_id,
                "payload": {
                    "summary": alert.name,
                    "source": alert.source,
                    "severity": alert.severity.value,
                    "component": alert.slo_name or "unknown",
                    "group": "cerebro",
                    "class": alert.source,
                    "custom_details": {
                        "message": alert.message,
                        "description": alert.description,
                        "labels": alert.labels,
                        "annotations": alert.annotations,
                        "runbook_url": alert.runbook_url,
                        "generator_url": alert.generator_url,
                    }
                }
            }
            
            if alert.state == AlertState.RESOLVED:
                payload["event_action"] = "resolve"
            
            data = json.dumps(payload).encode('utf-8')
            req = urllib.request.Request(
                "https://events.pagerduty.com/v2/enqueue",
                data=data,
                headers={'Content-Type': 'application/json'}
            )
            urllib.request.urlopen(req, timeout=10)
            return True
        except Exception as e:
            print(f"PagerDuty notification failed: {e}")
            return False


class WebhookNotifier(NotificationChannel):
    """Notificador webhook genérico."""
    
    def __init__(self, url: str, headers: Dict[str, str] = None, timeout: int = 10):
        self.url = url
        self.headers = headers or {'Content-Type': 'application/json'}
        self.timeout = timeout
    
    def get_name(self) -> str:
        return "webhook"
    
    def send(self, alert: Alert) -> bool:
        try:
            data = json.dumps(alert.to_dict()).encode('utf-8')
            req = urllib.request.Request(
                self.url,
                data=data,
                headers=self.headers
            )
            urllib.request.urlopen(req, timeout=self.timeout)
            return True
        except Exception as e:
            print(f"Webhook notification failed: {e}")
            return False


class SilenceManager:
    """Gestor de silenciamientos de alertas."""
    
    def __init__(self):
        self._silences: Dict[str, Dict] = {}
        self._lock = threading.Lock()
    
    def add_silence(self, matcher: Dict[str, str], duration_seconds: float,
                    created_by: str = "system", comment: str = "") -> str:
        """Añade un silencio. Retorna ID del silencio."""
        silence_id = str(uuid.uuid4())[:12]
        until = time.time() + duration_seconds
        
        with self._lock:
            self._silences[silence_id] = {
                "id": silence_id,
                "matcher": matcher,
                "until": until,
                "created_by": created_by,
                "comment": comment,
                "created_at": time.time(),
            }
        return silence_id
    
    def remove_silence(self, silence_id: str) -> bool:
        with self._lock:
            if silence_id in self._silences:
                del self._silences[silence_id]
                return True
        return False
    
    def is_silenced(self, alert: Alert) -> bool:
        with self._lock:
            now = time.time()
            for silence in self._silences.values():
                if silence["until"] < now:
                    continue
                # Check matcher
                match = True
                for key, value in silence["matcher"].items():
                    if key == "alertname":
                        if alert.name != value:
                            match = False
                            break
                    elif key == "severity":
                        if alert.severity.value != value:
                            match = False
                            break
                    elif key == "source":
                        if alert.source != value:
                            match = False
                            break
                    elif key == "slo_name":
                        if alert.slo_name != value:
                            match = False
                            break
                    elif key in alert.labels and alert.labels[key] != value:
                        match = False
                        break
                    elif key not in alert.labels:
                        # Allow matching on alert attributes
                        attr_value = getattr(alert, key, None)
                        if attr_value != value:
                            match = False
                            break
                if match:
                    return True
            return False
    
    def get_active_silences(self) -> List[Dict]:
        with self._lock:
            now = time.time()
            return [
                {**s, "remaining_seconds": max(0, s["until"] - time.time())}
                for s in self._silences.values()
                if s["until"] > time.time()
            ]


class AlertGrouping:
    """Agrupación de alertas para reducir ruido."""
    
    def __init__(self, group_by: List[str] = None, group_wait: float = 30,
                 group_interval: float = 300, repeat_interval: float = 3600):
        self.group_by = group_by or ["alertname", "slo_name"]
        self.group_wait = group_wait
        self.group_interval = group_interval
        self.repeat_interval = repeat_interval
        
        self._pending: Dict[str, List[Alert]] = defaultdict(list)
        self._first_alert_time: Dict[str, float] = {}
        self._last_sent: Dict[str, float] = {}
        self._lock = threading.Lock()
    
    def _get_group_key(self, alert: Alert) -> str:
        parts = []
        for key in self.group_by:
            if key == "alertname":
                parts.append(alert.name)
            elif key == "slo_name":
                parts.append(alert.slo_name or "no-slo")
            elif key in alert.labels:
                parts.append(f"{key}={alert.labels[key]}")
            else:
                parts.append(key + "=unknown")
        return "|".join(parts)
    
    def add(self, alert: Alert) -> Optional[Alert]:
        """Añade alerta al grupo. Retorna alerta agrupada si debe enviarse."""
        group_key = self._get_group_key(alert)
        
        with self._lock:
            now = time.time()
            
            # Track first alert time for this group
            if group_key not in self._first_alert_time:
                self._first_alert_time[group_key] = now
            
            self._pending[group_key].append(alert)
            
            # Check if should send based on first alert arrival
            first_time = self._first_alert_time.get(group_key, now)
            if now - first_time >= self.group_wait:
                # Send grouped alert
                grouped = self._create_grouped_alert(self._pending[group_key])
                self._pending[group_key] = []
                self._last_sent[group_key] = now
                self._first_alert_time.pop(group_key, None)
                return grouped
        return None
    
    def _create_grouped_alert(self, alerts: List[Alert]) -> Alert:
        if not alerts:
            return None
        
        # Use highest severity
        severity_order = [AlertSeverity.P1_CRITICAL, AlertSeverity.P2_HIGH,
                         AlertSeverity.P3_MEDIUM, AlertSeverity.P4_LOW]
        max_severity = max((a.severity for a in alerts), key=lambda s: severity_order.index(s))
        
        first = alerts[0]
        return Alert(
            name=f"grouped:{first.name} ({len(alerts)} alerts)",
            severity=max_severity,
            state=AlertState.FIRING,
            message=f"{len(alerts)} alerts grouped: {', '.join(a.name for a in alerts[:5])}",
            source="alert_grouping",
            labels=first.labels,
            annotations={"count": str(len(alerts)), "alerts": ", ".join(a.name for a in alerts[:10])},
            fingerprint=f"grouped:{first.fingerprint}",
        )
    
    def flush(self) -> List[Alert]:
        """Fuerza envío de todos los pendientes."""
        with self._lock:
            results = []
            for group_key, alerts in self._pending.items():
                if alerts:
                    grouped = self._create_grouped_alert(alerts)
                    results.append(grouped)
            self._pending.clear()
            return results


class AlertManager:
    """Gestor principal de alertas."""
    
    def __init__(self, config: Dict = None):
        self.config = config or {}
        
        self._alerts: Dict[str, Alert] = {}
        self._silences = SilenceManager()
        self._grouping = AlertGrouping()
        self._channels: List[NotificationChannel] = []
        self._slo_definitions: Dict[str, SLO] = {}
        self._burn_rate_history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=1000))
        
        self._lock = threading.Lock()
        self._running = False
        self._eval_thread: Optional[threading.Thread] = None
        
        # Default channel
        self._default_channels = {
            AlertSeverity.P1_CRITICAL: ["pagerduty", "slack", "email"],
            AlertSeverity.P2_HIGH: ["slack", "email"],
            AlertSeverity.P3_MEDIUM: ["slack"],
            AlertSeverity.P4_LOW: ["slack"],
        }
    
    def add_channel(self, channel: NotificationChannel):
        self._channels.append(channel)
    
    def add_slo(self, slo: SLO):
        with self._lock:
            self._slo_definitions[slo.name] = slo
    
    def get_slo(self, name: str) -> Optional[SLO]:
        return self._slo_definitions.get(name)
    
    def list_slos(self) -> List[SLO]:
        return list(self._slo_definitions.values())
    
    def fire_alert(self, alert: Alert) -> Alert:
        """Dispara una alerta."""
        with self._lock:
            # Check if already firing
            existing = self._alerts.get(alert.fingerprint)
            if existing and existing.state == AlertState.FIRING:
                # Update existing
                existing.message = alert.message
                existing.annotations.update(alert.annotations)
                existing.labels.update(alert.labels)
                return existing
            
            # Generate fingerprint if not provided
            if not alert.fingerprint:
                alert.fingerprint = self._generate_fingerprint(alert)
            
            # Check silencing
            if self._silences.is_silenced(alert):
                alert.state = AlertState.SILENCED
                alert.silenced_until = self._get_silence_until(alert)
            
            # Apply grouping
            grouped = self._grouping.add(alert)
            if grouped:
                alert = grouped
            
            self._alerts[alert.fingerprint] = alert
            self._send_notifications(alert)
            
            return alert
    
    def resolve_alert(self, fingerprint: str, resolved_by: str = "system") -> bool:
        with self._lock:
            alert = self._alerts.get(fingerprint)
            if not alert or alert.state == AlertState.RESOLVED:
                return False
            
            alert.state = AlertState.RESOLVED
            alert.ends_at = time.time()
            alert.acknowledged_by = resolved_by
            alert.acknowledged_at = time.time()
            self._send_notifications(alert)
            return True
    
    def acknowledge_alert(self, fingerprint: str, acknowledged_by: str) -> bool:
        with self._lock:
            alert = self._alerts.get(fingerprint)
            if not alert or alert.state != AlertState.FIRING:
                return False
            
            alert.state = AlertState.ACKNOWLEDGED
            alert.acknowledged_by = acknowledged_by
            alert.acknowledged_at = time.time()
            return True
    
    def silence_alert(self, fingerprint: str, duration_seconds: float,
                     silenced_by: str, comment: str = "") -> bool:
        with self._lock:
            alert = self._alerts.get(fingerprint)
            if not alert:
                return False
            
            matcher = {"fingerprint": alert.fingerprint}
            silence_id = self._silences.add_silence(matcher, duration_seconds, silenced_by)
            alert.state = AlertState.SILENCED
            alert.silenced_until = time.time() + duration_seconds
            return True
    
    def get_active_alerts(self, severity: AlertSeverity = None) -> List[Alert]:
        with self._lock:
            alerts = [a for a in self._alerts.values() if a.state == AlertState.FIRING]
            if severity:
                alerts = [a for a in alerts if a.severity == severity]
            return alerts
    
    def get_alert(self, fingerprint: str) -> Optional[Alert]:
        return self._alerts.get(fingerprint)
    
    def evaluate_slo_burn_rate(self, slo_name: str, current_sli: float) -> Optional[BurnRateAlert]:
        """Evalúa burn rate para un SLO."""
        slo = self._slo_definitions.get(slo_name)
        if not slo:
            return None
        
        # Calculate budget consumed
        budget_consumed = slo.calculate_budget_consumed(current_sli, 24*3600)
        
        # Calculate burn rate for each window
        max_burn_rate = 0
        worst_window = ""
        
        for window_str, threshold in slo.burn_rate_thresholds.items():
            window_seconds = self._parse_window(window_str)
            if window_seconds == 0:
                continue
            
            # For simplicity, use current budget consumed rate
            # In reality, you'd track budget consumption over time
            time_fraction = window_seconds / (24 * 3600)
            if time_fraction > 0:
                burn_rate = (budget_consumed / time_fraction) if time_fraction > 0 else 0
            else:
                burn_rate = 0
            
            if burn_rate > max_burn_rate:
                max_burn_rate = burn_rate
                worst_window = window_str
        
        if max_burn_rate == 0:
            return None
        
        # Determine severity based on burn rate
        if max_burn_rate >= 14.4:  # 2% budget in 1h
            severity = AlertSeverity.P1_CRITICAL
        elif max_burn_rate >= 6.0:  # 5% budget in 6h
            severity = AlertSeverity.P2_HIGH
        elif max_burn_rate >= 1.0:  # 100% budget in 24h
            severity = AlertSeverity.P3_MEDIUM
        else:
            severity = AlertSeverity.P4_LOW
        
        return BurnRateAlert(
            slo_name=slo_name,
            window=worst_window,
            burn_rate=max_burn_rate,
            threshold=slo.burn_rate_thresholds.get(worst_window, 0),
            budget_consumed=budget_consumed,
            current_sli=current_sli,
            severity=severity,
            message=f"SLO {slo_name} burn rate {max_burn_rate:.1f}x in {worst_window} (threshold: {slo.burn_rate_thresholds.get(worst_window, 0)}x)",
        )
    
    def record_sli(self, slo_name: str, sli_value: float):
        """Registra valor SLI para evaluación de burn rate."""
        self._burn_rate_history[slo_name].append({
            "timestamp": time.time(),
            "value": sli_value,
        })
    
    def start_evaluation(self, interval: float = 60):
        """Inicia evaluación periódica de SLOs."""
        if self._running:
            return
        self._running = True
        self._eval_thread = threading.Thread(target=self._evaluation_loop, args=(interval,), daemon=True)
        self._eval_thread.start()
    
    def stop_evaluation(self):
        self._running = False
        if self._eval_thread:
            self._eval_thread.join(timeout=5)
    
    def _evaluation_loop(self, interval: float):
        while self._running:
            time.sleep(interval)
            if not self._running:
                break
            try:
                self._evaluate_all_slos()
            except Exception as e:
                print(f"SLO evaluation error: {e}")
    
    def _evaluate_all_slos(self):
        for slo_name, slo in self._slo_definitions.items():
            # Get latest SLI value (would come from metrics in real impl)
            # For now, skip actual evaluation
            pass
    
    def _get_silence_until(self, alert: Alert) -> Optional[float]:
        for silence in self._silences._silences.values():
            if silence["until"] > time.time():
                match = True
                for key, value in silence["matcher"].items():
                    if key == "fingerprint" and alert.fingerprint != value:
                        return None
                return silence["until"]
        return None
    
    def _send_notifications(self, alert: Alert):
        if alert.state == AlertState.SILENCED:
            return
        
        # Determine channels based on severity
        channel_names = self._default_channels.get(alert.severity, ["slack"])
        
        for channel in self._channels:
            if channel.get_name() in channel_names:
                try:
                    channel.send(alert)
                except Exception as e:
                    print(f"Notification failed for {channel.get_name()}: {e}")
    
    def _parse_window(self, window: str) -> float:
        """Parse window string to seconds."""
        if window.endswith("m"):
            return float(window[:-1]) * 60
        elif window.endswith("h"):
            return float(window[:-1]) * 3600
        elif window.endswith("d"):
            return float(window[:-1]) * 86400
        return 0


def create_alert_manager(config: Dict = None) -> AlertManager:
    """Factory para crear AlertManager."""
    return AlertManager(config)


# =========================================================================
# SLO DEFINITIONS FOR CEREBRO
# =========================================================================

def get_default_slos() -> List[SLO]:
    """SLOs por defecto para Cerebro."""
    return [
        SLO(
            name="api_availability",
            description="API availability (HTTP 2xx/3xx)",
            service="cerebro-api",
            sli_query="rate(http_requests_total{status=~'2..|3..'}[5m]) / rate(http_requests_total[5m])",
            target=0.999,  # 99.9%
            comparison="gte",
            window="24h",
            burn_rate_thresholds={"1h": 14.4, "6h": 6.0, "24h": 1.0},
            owner="platform-team",
            runbook_url="https://runbooks.cerebro.ai/api-availability",
            labels={"team": "platform", "tier": "1"},
        ),
        SLO(
            name="api_latency_p99",
            description="API p99 latency",
            service="cerebro-api",
            sli_query="histogram_quantile(0.99, rate(http_request_duration_seconds_bucket[5m]))",
            target=0.5,  # 500ms
            comparison="lte",
            window="24h",
            burn_rate_thresholds={"1h": 14.4, "6h": 6.0, "24h": 1.0},
            owner="platform-team",
            runbook_url="https://runbooks.cerebro.ai/api-latency",
            labels={"team": "platform", "tier": "1"},
        ),
        SLO(
            name="paes_diagnostic_accuracy",
            description="PAES diagnostic accuracy",
            service="cerebro-paes",
            sli_query="avg(paes_diagnostic_accuracy)",
            target=0.85,  # 85%
            comparison="gte",
            window="7d",
            burn_rate_thresholds={"1h": 14.4, "6h": 6.0, "24h": 1.0, "7d": 0.5},
            owner="paes-team",
            runbook_url="https://runbooks.cerebro.ai/paes-accuracy",
            labels={"team": "paes", "tier": "2"},
        ),
        SLO(
            name="gene_bank_availability",
            description="Gene Bank availability",
            service="cerebro-gene-bank",
            sli_query="up{job='gene-bank'}",
            target=0.9995,  # 99.95%
            comparison="gte",
            window="24h",
            burn_rate_thresholds={"1h": 14.4, "6h": 6.0, "24h": 1.0},
            owner="platform-team",
            runbook_url="https://runbooks.cerebro.ai/gene-bank",
            labels={"team": "platform", "tier": "1"},
        ),
    ]


def create_alert_manager_with_defaults(config: Dict = None) -> AlertManager:
    """Crea AlertManager con SLOs por defecto y canales configurados."""
    manager = AlertManager(config)
    
    # Add default SLOs
    for slo in get_default_slos():
        manager.add_slo(slo)
    
    return manager


# =========================================================================
# EXAMPLE USAGE
# =========================================================================

if __name__ == "__main__":
    # Demo
    manager = create_alert_manager_with_defaults()
    
    # Add notification channels
    manager.add_channel(SlackNotifier("https://hooks.slack.com/services/XXX/YYY/ZZZ"))
    manager.add_channel(EmailNotifier("smtp.gmail.com", 587, "alerts@cerebro.ai", "password", 
                                       "alerts@cerebro.ai", ["oncall@cerebro.ai"]))
    
    # Fire test alert
    alert = Alert(
        name="HighErrorRate",
        severity=AlertSeverity.P2_HIGH,
        message="Error rate above 5% for cerebro-api",
        source="prometheus",
        slo_name="api_availability",
        labels={"job": "cerebro-api", "instance": "prod-1"},
        annotations={"runbook": "https://runbooks.cerebro.ai/high-error-rate"},
        generator_url="https://prometheus.cerebro.ai/alerts/123",
    )
    
    fired = manager.fire_alert(alert)
    print(f"Fired alert: {fired.alert_id}")
    
    # Acknowledge
    manager.acknowledge_alert(fired.fingerprint, "oncall-engineer")
    
    # Resolve
    manager.resolve_alert(fired.fingerprint, "oncall-engineer")
    
    print("Alert lifecycle test completed")