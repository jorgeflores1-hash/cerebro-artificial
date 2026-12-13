"""
Grafana Dashboards as Code - Dashboards como código para observabilidad
Genera dashboards JSON para Grafana con paneles RED, SLO, PAES, sistema, etc.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Union
from enum import Enum
import json
import uuid
import os
from datetime import datetime

from observability.slo import get_cerebro_default_slos


class PanelType(Enum):
    GRAPH = "graph"
    STAT = "stat"
    GAUGE = "gauge"
    TABLE = "table"
    HEATMAP = "heatmap"
    LOGS = "logs"
    ALERTLIST = "alertlist"
    TEXT = "text"
    ROW = "row"


class Unit(Enum):
    SHORT = "short"
    SECONDS = "seconds"
    MILLISECONDS = "ms"
    BYTES = "bytes"
    BITSPERSEC = "Bps"
    PERCENT = "percent"
    COUNT = "count"
    OPSPERSEC = "ops"
    REQUESTSPERSEC = "reqps"


@dataclass
class GridPos:
    """Posición en grid del dashboard."""
    x: int = 0
    y: int = 0
    w: int = 12
    h: int = 8


@dataclass
class Target:
    """Target para query de Prometheus."""
    expr: str
    legendFormat: str = ""
    refId: str = "A"
    interval: str = ""
    legendFormat: str = ""
    step: int = 0


@dataclass
class PanelOptions:
    """Opciones de visualización del panel."""
    pass


@dataclass
class FieldConfig:
    """Configuración de campos."""
    defaults: Dict[str, Any] = field(default_factory=dict)
    overrides: List[Dict] = field(default_factory=list)


@dataclass
class DashboardPanel:
    """Panel individual del dashboard."""
    id: int = 0
    title: str = ""
    type: PanelType = PanelType.GRAPH
    gridPos: GridPos = field(default_factory=GridPos)
    targets: List[Target] = field(default_factory=list)
    options: PanelOptions = field(default_factory=PanelOptions)
    fieldConfig: FieldConfig = field(default_factory=FieldConfig)
    description: str = ""
    repeat: Optional[str] = None
    repeatDirection: str = "h"
    maxDataPoints: int = 100
    interval: str = ""
    transparent: bool = False
    fillOpacity: int = 10
    lineWidth: int = 1
    stack: bool = False
    lineInterpolation: str = "linear"
    showPoints: str = "never"
    tooltip: Dict = field(default_factory=dict)
    xaxis: Dict = field(default_factory=dict)
    yaxes: List[Dict] = field(default_factory=list)
    legend: Dict = field(default_factory=dict)
    thresholds: List = field(default_factory=list)
    mappings: List = field(default_factory=list)
    color: Dict = field(default_factory=dict)
    options: Dict = field(default_factory=dict)


@dataclass
class DashboardRow:
    """Fila del dashboard."""
    id: int = 0
    title: str = ""
    collapsed: bool = False
    panels: List[DashboardPanel] = field(default_factory=list)
    gridPos: GridPos = field(default_factory=lambda: GridPos(x=0, y=0, w=24, h=1))


@dataclass
class DashboardTemplating:
    """Variables de templating del dashboard."""
    list: List[Dict] = field(default_factory=list)


@dataclass
class DashboardAnnotation:
    """Anotaciones del dashboard."""
    list: List[Dict] = field(default_factory=list)


@dataclass
class Dashboard:
    """Dashboard completo de Grafana."""
    uid: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    title: str = ""
    description: str = ""
    tags: List[str] = field(default_factory=list)
    timezone: str = "browser"
    panels: List[DashboardPanel] = field(default_factory=list)
    rows: List[DashboardRow] = field(default_factory=list)
    templating: DashboardTemplating = field(default_factory=DashboardTemplating)
    annotations: DashboardAnnotation = field(default_factory=DashboardAnnotation)
    timezone: str = "utc"
    refresh: str = "30s"
    time: Dict = field(default_factory=lambda: {"from": "now-1h", "to": "now"})
    version: int = 0
    schemaVersion: int = 38
    version: int = 1
    links: List[Dict] = field(default_factory=list)
    editable: bool = True
    gnetId: Optional[int] = None
    graphiteEnabled: bool = False
    liveNow: bool = False
    panels: List[DashboardPanel] = field(default_factory=list)
    rows: List[DashboardRow] = field(default_factory=list)
    schemaVersion: int = 38
    style: str = "dark"
    tags: List[str] = field(default_factory=list)
    templating: DashboardTemplating = field(default_factory=DashboardTemplating)
    time: Dict = field(default_factory=lambda: {"from": "now-1h", "to": "now"})
    timezone: str = "utc"
    uid: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    version: int = 1

    def to_json(self) -> str:
        """Serializa dashboard a JSON para Grafana."""
        return json.dumps(self.to_dict(), indent=2)

    def to_dict(self) -> Dict:
        return {
            "uid": self.uid,
            "title": self.title,
            "description": self.description,
            "tags": self.tags,
            "timezone": self.timezone,
            "panels": [self._panel_to_dict(p) for p in self.panels],
            "rows": [self._row_to_dict(r) for r in self.rows],
            "templating": self.templating.__dict__,
            "annotations": self.annotations.__dict__,
            "refresh": self.refresh,
            "time": self.time,
            "schemaVersion": self.schemaVersion,
            "version": self.version,
            "links": self.links,
            "editable": self.editable,
            "gnetId": self.gnetId,
            "style": self.style,
        }

    def _panel_to_dict(self, panel: DashboardPanel) -> Dict:
        d = {
            "id": panel.id,
            "title": panel.title,
            "type": panel.type.value,
            "gridPos": panel.gridPos.__dict__,
            "targets": [t.__dict__ for t in panel.targets],
            "datasource": "${DS_PROMETHEUS}",
        }
        
        # Add optional fields
        if panel.description:
            d["description"] = panel.description
        if panel.repeat:
            d["repeat"] = panel.repeat
            d["repeatDirection"] = panel.repeatDirection
        
        # Type-specific fields
        if panel.type == PanelType.GRAPH:
            d.update({
                "lines": True,
                "fill": panel.fillOpacity / 100,
                "linewidth": panel.lineWidth,
                "stack": panel.stack,
                "lineInterpolation": panel.lineInterpolation,
                "showPoints": panel.showPoints,
                "tooltip": panel.tooltip or {"mode": "multi", "sort": "desc"},
                "legend": panel.legend or {"show": True, "displayMode": "list", "placement": "bottom"},
                "thresholds": panel.thresholds or [],
                "mappings": panel.mappings or [],
                "xaxis": panel.xaxis or {"mode": "time"},
                "yaxes": panel.yaxes or [
                    {"format": "short", "label": ""},
                    {"format": "short", "label": ""}
                ],
            })
        elif panel.type == PanelType.STAT:
            d.update({
                "colorMode": "value",
                "graphMode": "area",
                "justifyMode": "auto",
                "orientation": "auto",
                "reduceOptions": {"values": [], "calcs": ["lastNotNull"], "fields": ""},
                "textMode": "auto",
                "text": {},
            })
        elif panel.type == PanelType.GAUGE:
            d.update({
                "showThresholdLabels": True,
                "showThresholdMarkers": True,
                "thresholds": panel.thresholds or [],
            })
        
        return d

    def _row_to_dict(self, row: DashboardRow) -> Dict:
        return {
            "id": row.id,
            "title": row.title,
            "collapsed": row.collapsed,
            "panels": [self._panel_to_dict(p) for p in row.panels],
            "gridPos": row.gridPos.__dict__,
        }


# =========================================================================
# PANEL BUILDERS
# =========================================================================

class PanelBuilder:
    """Builder fluido para crear paneles."""
    
    def __init__(self, panel_type: PanelType, title: str):
        self.panel = DashboardPanel(
            id=0,
            title=title,
            type=panel_type,
        )
    
    def grid_pos(self, x: int, y: int, w: int, h: int) -> 'PanelBuilder':
        self.panel.gridPos = GridPos(x=x, y=y, w=w, h=h)
        return self
    
    def target(self, expr: str, legend: str = "", ref_id: str = "A") -> 'PanelBuilder':
        self.panel.targets.append(Target(expr=expr, legendFormat=legend, refId=ref_id))
        return self
    
    def datasource(self, ds: str) -> 'PanelBuilder':
        self.panel.datasource = ds
        return self
    
    def description(self, desc: str) -> 'PanelBuilder':
        self.panel.description = desc
        return self
    
    def unit(self, unit: Unit) -> 'PanelBuilder':
        self.panel.fieldConfig.defaults["unit"] = unit.value
        return self
    
    def threshold(self, value: float, color: str = "red", op: str = "gt") -> 'PanelBuilder':
        self.panel.thresholds.append({
            "value": value,
            "color": color,
            "op": op,
        })
        return self
    
    def build(self) -> DashboardPanel:
        return self.panel


def graph_panel(title: str) -> PanelBuilder:
    return PanelBuilder(PanelType.GRAPH, title)


def stat_panel(title: str) -> PanelBuilder:
    return PanelBuilder(PanelType.STAT, title)


def gauge_panel(title: str) -> PanelBuilder:
    return PanelBuilder(PanelType.GAUGE, title)


def table_panel(title: str) -> PanelBuilder:
    return PanelBuilder(PanelType.TABLE, title)


def heatmap_panel(title: str) -> PanelBuilder:
    return PanelBuilder(PanelType.HEATMAP, title)


def logs_panel(title: str) -> PanelBuilder:
    return PanelBuilder(PanelType.LOGS, title)


def row(title: str, panels: List[DashboardPanel] = None) -> DashboardRow:
    return DashboardRow(title=title, panels=panels or [])


# =========================================================================
# PREDEFINED PANELS
# =========================================================================

def create_red_panels(prefix: str = "", service: str = "cerebro") -> List[DashboardPanel]:
    """Crea paneles RED (Rate, Errors, Duration)."""
    panels = []
    
    # Rate
    panels.append(
        graph_panel(f"{prefix}Request Rate")
        .grid_pos(0, 0, 8, 8)
        .target(
            f'sum(rate(http_requests_total{{job="{service}"}}[5m]))',
            "Total Rate",
            "A"
        )
        .target(
            f'sum(rate(http_requests_total{{job="{service}",status=~"2.."}}[5m]))',
            "Success Rate",
            "B"
        )
        .target(
            f'sum(rate(http_requests_total{{job="{service}",status=~"5.."}}[5m]))',
            "Error Rate",
            "C"
        )
        .unit(Unit.REQUESTSPERSEC)
        .build()
    )
    
    # Errors
    panels.append(
        graph_panel(f"{prefix}Error Rate")
        .grid_pos(8, 0, 8, 8)
        .target(
            f'sum(rate(http_requests_total{{job="{service}",status=~"5.."}}[5m]))',
            "5xx Errors",
            "A"
        )
        .target(
            f'sum(rate(http_requests_total{{job="{service}",status=~"4.."}}[5m]))',
            "4xx Errors",
            "B"
        )
        .unit(Unit.REQUESTSPERSEC)
        .build()
    )
    
    # Duration
    panels.append(
        graph_panel(f"{prefix}Latency (p99)")
        .grid_pos(16, 0, 8, 8)
        .target(
            f'histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket{{job="{service}"}}[5m])) by (le))',
            "p99",
            "A"
        )
        .target(
            f'histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket{{job="{service}"}}[5m])) by (le))',
            "p95",
            "B"
        )
        .target(
            f'histogram_quantile(0.50, sum(rate(http_request_duration_seconds_bucket{{job="{service}"}}[5m])) by (le))',
            "p50",
            "C"
        )
        .unit(Unit.SECONDS)
        .build()
    )
    
    return panels


def create_use_panels(prefix: str = "", component: str = "system") -> List[DashboardPanel]:
    """Crea paneles USE (Utilization, Saturation, Errors)."""
    panels = []
    
    # CPU
    panels.append(
        graph_panel(f"{prefix}CPU Usage")
        .grid_pos(0, 0, 8, 8)
        .target('system_cpu_usage_percent', "CPU %", "A")
        .unit(Unit.PERCENT)
        .threshold(0.95, "red")
        .threshold(0.8, "yellow")
        .build()
    )
    
    # Memory
    panels.append(
        graph_panel(f"{prefix}Memory Usage")
        .grid_pos(8, 0, 8, 8)
        .target('system_memory_usage_percent', "Memory %", "A")
        .unit(Unit.PERCENT)
        .threshold(0.95, "red")
        .threshold(0.8, "yellow")
        .build()
    )
    
    # Disk
    panels.append(
        graph_panel(f"{prefix}Disk Usage")
        .grid_pos(16, 0, 8, 8)
        .target('system_disk_usage_percent', "Disk %", "A")
        .unit(Unit.PERCENT)
        .threshold(0.95, "red")
        .threshold(0.8, "yellow")
        .build()
    )
    
    return panels


def create_slo_panels(slo_name: str, service: str = "cerebro") -> List[DashboardPanel]:
    """Crea paneles para un SLO."""
    panels = []
    
    # SLI Current vs Target
    panels.append(
        stat_panel(f"{slo_name} - Current vs Target")
        .grid_pos(0, 0, 6, 4)
        .target(f'slo_current{{slo="{slo_name}"}}', "Current", "A")
        .target(f'slo_target{{slo="{slo_name}"}}', "Target", "B")
        .unit(Unit.SHORT)
        .threshold(0.999, "green", "lt")
        .build()
    )
    
    # Error Budget Remaining
    panels.append(
        gauge_panel(f"{slo_name} - Error Budget Remaining")
        .grid_pos(6, 0, 6, 4)
        .target(f'slo_error_budget_remaining{{slo="{slo_name}"}}', "Budget %", "A")
        .unit(Unit.PERCENT)
        .threshold(10, "red", "lt")
        .threshold(50, "yellow", "lt")
        .build()
    )
    
    # Burn Rate
    panels.append(
        graph_panel(f"{slo_name} - Burn Rate")
        .grid_pos(12, 0, 12, 8)
        .target(
            f'slo_burn_rate{{slo="{slo_name}",window="1h"}}',
            "1h Burn Rate",
            "A"
        )
        .target(
            f'slo_burn_rate{{slo="{slo_name}",window="6h"}}',
            "6h Burn Rate",
            "B"
        )
        .target(
            f'slo_burn_rate{{slo="{slo_name}",window="24h"}}',
            "24h Burn Rate",
            "C"
        )
        .target(
            f'slo_burn_rate_threshold{{slo="{slo_name}",window="1h"}}',
            "1h Threshold",
            "D"
        )
        .target(
            f'slo_burn_rate_threshold{{slo="{slo_name}",window="6h"}}',
            "6h Threshold",
            "E"
        )
        .target(
            f'slo_burn_rate_threshold{{slo="{slo_name}",window="24h"}}',
            "24h Threshold",
            "F"
        )
        .unit(Unit.SHORT)
        .build()
    )
    
    # Error Budget Remaining
    panels.append(
        graph_panel(f"{slo_name} - Error Budget Remaining")
        .grid_pos(0, 4, 24, 8)
        .target(
            f'slo_error_budget_remaining{{slo="{slo_name}"}}',
            "Error Budget Remaining %",
            "A"
        )
        .unit(Unit.PERCENT)
        .threshold(0, "red")
        .threshold(10, "yellow", "lt")
        .threshold(50, "green", "lt")
        .build()
    )
    
    return panels


def create_paes_panels() -> List[DashboardPanel]:
    """Crea paneles específicos para PAES."""
    panels = []
    
    # Exam metrics
    panels.append(
        stat_panel("Active Exams")
        .grid_pos(0, 0, 6, 4)
        .target('paes_exams_active', "Active", "A")
        .unit(Unit.COUNT)
        .build()
    )
    
    panels.append(
        stat_panel("Completed Exams (24h)")
        .grid_pos(6, 0, 6, 4)
        .target('increase(paes_exams_completed_total[24h])', "Completed", "A")
        .unit(Unit.COUNT)
        .build()
    )
    
    panels.append(
        stat_panel("Diagnostic Accuracy")
        .grid_pos(12, 0, 6, 4)
        .target('paes_diagnostic_accuracy', "Accuracy", "A")
        .unit(Unit.PERCENT)
        .threshold(0.85, "green", "lt")
        .build()
    )
    
    panels.append(
        stat_panel("Avg Exam Duration")
        .grid_pos(18, 0, 6, 4)
        .target('paes_exam_duration_seconds', "Duration (s)", "A")
        .unit(Unit.SECONDS)
        .build()
    )
    
    # Accuracy over time
    panels.append(
        graph_panel("Diagnostic Accuracy Trend")
        .grid_pos(0, 4, 12, 8)
        .target('paes_diagnostic_accuracy', "Accuracy", "A")
        .target('paes_diagnostic_confidence', "Confidence", "B")
        .unit(Unit.PERCENT)
        .build()
    )
    
    # Questions served
    panels.append(
        graph_panel("Questions Served Rate")
        .grid_pos(12, 4, 12, 8)
        .target('rate(paes_questions_served_total[5m])', "Questions/sec", "A")
        .unit(Unit.OPSPERSEC)
        .build()
    )
    
    # Adaptation events
    panels.append(
        graph_panel("Adaptation Events")
        .grid_pos(0, 12, 12, 8)
        .target('rate(paes_adaptation_events_total[5m])', "Events/sec", "A")
        .unit(Unit.OPSPERSEC)
        .build()
    )
    
    # Learning efficiency
    panels.append(
        stat_panel("Learning Efficiency")
        .grid_pos(18, 4, 6, 4)
        .target('paes_learning_efficiency', "Efficiency", "A")
        .unit(Unit.PERCENT)
        .build()
    )
    
    return panels


def create_system_overview_panels() -> List[DashboardPanel]:
    """Paneles de vista general del sistema."""
    panels = []
    
    # System overview row
    panels.extend(create_use_panels("System ", "system"))
    
    # Network
    panels.append(
        graph_panel("Network Traffic")
        .grid_pos(0, 8, 12, 8)
        .target('rate(system_network_bytes_sent_total[5m])', "Sent", "A")
        .target('rate(system_network_bytes_received_total[5m])', "Received", "B")
        .unit(Unit.BITSPERSEC)
        .build()
    )
    
    panels.append(
        graph_panel("Network Packets")
        .grid_pos(12, 8, 12, 8)
        .target('rate(system_network_packets_sent_total[5m])', "Sent", "A")
        .target('rate(system_network_packets_received_total[5m])', "Received", "B")
        .unit(Unit.OPSPERSEC)
        .build()
    )
    
    return panels


def create_dashboard(
    title: str,
    panels: List[DashboardPanel] = None,
    rows: List[DashboardRow] = None,
    uid: str = None,
    tags: List[str] = None,
    refresh: str = "30s",
    time_from: str = "now-1h",
    time_to: str = "now",
) -> Dashboard:
    """Crea un dashboard completo."""
    uid = uid or str(uuid.uuid4())[:8]
    
    dashboard = Dashboard(
        uid=uid,
        title=title,
        panels=panels or [],
        rows=[] if panels else [],
        tags=tags or ["cerebro", "observability"],
        refresh="30s",
        time={"from": time_from, "to": time_to},
    )
    
    # Assign panel IDs
    panel_id = 1
    for panel in dashboard.panels:
        panel.id = panel_id
        panel_id += 1
    
    return dashboard


# =========================================================================
# PREDEFINED DASHBOARDS
# =========================================================================

def create_cerebro_overview_dashboard() -> Dashboard:
    """Dashboard principal de Cerebro."""
    panels = []
    
    # Title row
    # System overview
    panels.extend(create_system_overview_panels())
    
    # RED metrics
    panels.extend(create_red_panels("", "cerebro-api"))
    
    # SLO panels
    panels.extend(create_slo_panels("api_availability", "cerebro-api"))
    panels.extend(create_slo_panels("api_latency_p99", "cerebro-api"))
    
    # PAES panels
    panels.extend(create_paes_panels())
    
    # System metrics
    panels.extend(create_system_overview_panels())
    
    return create_dashboard(
        title="Cerebro - System Overview",
        panels=panels,
        tags=["cerebro", "overview", "production"],
    )


def create_paes_dashboard() -> Dashboard:
    """Dashboard específico para PAES."""
    panels = create_paes_panels()
    
    return create_dashboard(
        title="Cerebro - PAES Module",
        panels=panels,
        tags=["cerebro", "paes", "education"],
    )


def create_slo_dashboard() -> Dashboard:
    """Dashboard de SLOs."""
    panels = []
    
    # Add all SLO panels
    for slo in get_cerebro_default_slos():
        panels.extend(create_slo_panels(slo.name, slo.service))
    
    return create_dashboard(
        title="Cerebro - SLOs & Error Budgets",
        panels=panels,
        tags=["cerebro", "slo", "error-budget", "reliability"],
    )


def create_system_dashboard() -> Dashboard:
    """Dashboard de métricas de sistema."""
    panels = create_system_overview_panels()
    panels.extend(create_use_panels("", "system"))
    
    return create_dashboard(
        title="Cerebro - System Metrics",
        panels=panels,
        tags=["cerebro", "system", "infrastructure"],
    )


def create_paes_dashboard() -> Dashboard:
    """Dashboard específico para PAES."""
    panels = create_paes_panels()
    
    return create_dashboard(
        title="Cerebro - PAES Module",
        panels=panels,
        tags=["cerebro", "paes", "education"],
    )


def create_slo_dashboard() -> Dashboard:
    """Dashboard de SLOs."""
    panels = []
    
    # Add all SLO panels
    for slo in get_cerebro_default_slos():
        panels.extend(create_slo_panels(slo.name, slo.service))
    
    return create_dashboard(
        title="Cerebro - SLOs & Error Budgets",
        panels=panels,
        tags=["cerebro", "slo", "error-budget", "reliability"],
    )


def create_business_dashboard() -> Dashboard:
    """Dashboard de métricas de negocio PAES."""
    panels = create_paes_panels()
    
    return create_dashboard(
        title="Cerebro - PAES Business Metrics",
        panels=panels,
        tags=["cerebro", "paes", "business", "education"],
    )


# =========================================================================
# EXPORT FUNCTIONS
# =========================================================================

def export_all_dashboards(output_dir: str = "dashboards") -> Dict[str, str]:
    """Exporta todos los dashboards a archivos JSON."""
    import os
    os.makedirs(output_dir, exist_ok=True)
    
    dashboards = {
        "cerebro-overview": create_cerebro_overview_dashboard(),
        "cerebro-paes": create_paes_dashboard(),
        "cerebro-slo": create_slo_dashboard(),
        "cerebro-system": create_system_dashboard(),
        "cerebro-paes-business": create_business_dashboard(),
    }
    
    result = {}
    for name, dashboard in dashboards.items():
        filepath = os.path.join(output_dir, f"{name}.json")
        with open(filepath, 'w') as f:
            f.write(dashboard.to_json())
        result[name] = filepath
    
    return result


def create_grafana_datasource_config() -> Dict:
    """Configuración de datasource para Grafana."""
    return {
        "apiVersion": 1,
        "datasources": [
            {
                "name": "DS_PROMETHEUS",
                "type": "prometheus",
                "url": "http://prometheus:9090",
                "access": "proxy",
                "isDefault": True,
                "editable": False,
            },
            {
                "name": "DS_LOKI",
                "type": "loki",
                "url": "http://loki:3100",
                "access": "proxy",
                "editable": False,
            },
        ]
    }


def create_grafana_dashboard_configmap(dashboards_dir: str = "dashboards") -> Dict:
    """Genera ConfigMap de Kubernetes para dashboards de Grafana."""
    import os
    
    configmap = {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {
            "name": "grafana-dashboards",
            "namespace": "monitoring",
            "labels": {
                "grafana_dashboard": "1",
            }
        },
        "data": {}
    }
    
    if os.path.exists(dashboards_dir):
        for filename in os.listdir(dashboards_dir):
            if filename.endswith(".json"):
                with open(os.path.join(dashboards_dir, filename), 'r') as f:
                    configmap["data"][filename] = f.read()
    
    return configmap


if __name__ == "__main__":
    # Generate all dashboards
    output_dir = "dashboards"
    files = export_all_dashboards("dashboards")
    print(f"Generated {len(files)} dashboards in {output_dir}/")
    for name, path in files.items():
        print(f"  {name}: {path}")
    
    # Generate datasource config
    ds_config = create_grafana_datasource_config()
    with open("datasources.yaml", "w") as f:
        import yaml
        yaml.dump(ds_config, f)
    print("Generated datasources.yaml")