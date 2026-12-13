"""Tests para Dashboard de Observabilidad (Grafana dashboards as code)."""

import pytest
import sys
import json
import tempfile
import os
from unittest.mock import Mock, patch
sys.path.insert(0, "src")

from observability.dashboard import (
    PanelType, Unit, GridPos, Target, DashboardPanel, DashboardRow,
    Dashboard, PanelBuilder, DashboardRow, DashboardTemplating,
    DashboardAnnotation, DashboardTemplating, DashboardAnnotation,
    graph_panel, stat_panel, gauge_panel, table_panel, heatmap_panel,
    logs_panel, row, create_red_panels, create_use_panels,
    create_slo_panels, create_paes_panels, create_system_overview_panels,
    create_cerebro_overview_dashboard, create_paes_dashboard,
    create_slo_dashboard, create_system_dashboard, create_dashboard,
    create_grafana_datasource_config, create_grafana_dashboard_configmap,
    export_all_dashboards,
    PanelType, Unit, GridPos, Target,
    DashboardPanel, DashboardRow, Dashboard, PanelBuilder,
    create_cerebro_overview_dashboard, create_paes_dashboard,
    create_slo_dashboard, create_system_dashboard, create_dashboard,
)
from observability.slo import get_cerebro_default_slos


class TestGridPos:
    """Tests para GridPos."""

    def test_grid_pos_creation(self):
        """Test creación de GridPos."""
        gp = GridPos(x=0, y=0, w=12, h=8)
        assert gp.x == 0
        assert gp.y == 0
        assert gp.w == 12
        assert gp.h == 8


class TestTarget:
    """Tests para Target."""

    def test_target_creation(self):
        """Test creación de Target."""
        target = Target(expr='up', legendFormat="Up", refId="A")
        assert target.expr == 'up'
        assert target.legendFormat == "Up"
        assert target.refId == "A"


class TestPanelBuilder:
    """Tests para PanelBuilder."""

    def test_graph_panel_builder(self):
        """Test builder para graph panel."""
        panel = graph_panel("Test Graph") \
            .grid_pos(0, 0, 12, 8) \
            .target('up', "Up", "A") \
            .unit(Unit.REQUESTSPERSEC) \
            .build()
        
        assert panel.title == "Test Graph"
        assert panel.type == PanelType.GRAPH
        assert panel.gridPos.x == 0
        assert panel.gridPos.y == 0
        assert panel.gridPos.w == 12
        assert panel.gridPos.h == 8
        assert len(panel.targets) == 1
        assert panel.targets[0].expr == 'up'
        assert panel.fieldConfig.defaults.get("unit") == "reqps"

    def test_stat_panel_builder(self):
        """Test builder para stat panel."""
        panel = stat_panel("Test Stat") \
            .grid_pos(0, 0, 6, 4) \
            .target('up', "Up", "A") \
            .build()
        
        assert panel.type == PanelType.STAT

    def test_gauge_panel_builder(self):
        """Test builder para gauge panel."""
        panel = gauge_panel("Test Gauge") \
            .grid_pos(0, 0, 6, 4) \
            .target('up', "Up", "A") \
            .threshold(0.95, "red") \
            .build()
        
        assert panel.type == PanelType.GAUGE
        assert len(panel.thresholds) == 1

    def test_table_panel_builder(self):
        """Test builder para table panel."""
        panel = table_panel("Test Table") \
            .grid_pos(0, 0, 12, 8) \
            .build()
        
        assert panel.type == PanelType.TABLE


class TestDashboardPanel:
    """Tests para DashboardPanel."""

    def test_panel_creation(self):
        """Test creación de panel."""
        panel = DashboardPanel(
            id=1,
            title="Test Panel",
            type=PanelType.GRAPH,
            gridPos=GridPos(0, 0, 12, 8),
        )
        
        assert panel.id == 1
        assert panel.title == "Test Panel"
        assert panel.type == PanelType.GRAPH
        assert panel.gridPos.w == 12


class TestDashboardRow:
    """Tests para DashboardRow."""

    def test_row_creation(self):
        """Test creación de fila."""
        panel = DashboardPanel(id=1, title="Test", type=PanelType.GRAPH)
        row = DashboardRow(title="Test Row", panels=[panel])
        
        assert row.title == "Test Row"
        assert len(row.panels) == 1


class TestDashboard:
    """Tests para Dashboard."""

    def test_dashboard_creation(self):
        """Test creación de dashboard."""
        dashboard = Dashboard(
            title="Test Dashboard",
            tags=["test", "cerebro"],
        )
        
        assert dashboard.title == "Test Dashboard"
        assert dashboard.tags == ["test", "cerebro"]
        assert dashboard.uid is not None

    def test_dashboard_to_json(self):
        """Test serialización a JSON."""
        panel = DashboardPanel(id=1, title="Test", type=PanelType.GRAPH)
        dashboard = Dashboard(title="Test", panels=[panel])
        
        json_str = dashboard.to_json()
        data = json.loads(json_str)
        
        assert data["title"] == "Test"
        assert len(data["panels"]) == 1
        assert data["panels"][0]["title"] == "Test"

    def test_dashboard_to_dict(self):
        """Test conversión a dict."""
        panel = DashboardPanel(id=1, title="Test", type=PanelType.GRAPH)
        dashboard = Dashboard(title="Test", panels=[panel])
        
        data = dashboard.to_dict()
        
        assert data["title"] == "Test"
        assert len(data["panels"]) == 1


class TestPanelBuilders:
    """Tests para panel builders."""

    def test_create_red_panels(self):
        """Test creación de paneles RED."""
        panels = create_red_panels("", "cerebro-api")
        
        assert len(panels) == 3
        assert panels[0].title == "Request Rate"
        assert panels[1].title == "Error Rate"
        assert panels[2].title == "Latency (p99)"

    def test_create_use_panels(self):
        """Test creación de paneles USE."""
        panels = create_use_panels("", "system")
        
        assert len(panels) == 3
        assert panels[0].title == "CPU Usage"
        assert panels[1].title == "Memory Usage"
        assert panels[2].title == "Disk Usage"

    def test_create_slo_panels(self):
        """Test paneles SLO."""
        panels = create_slo_panels("api_availability", "cerebro-api")
        
        assert len(panels) == 4
        assert panels[0].title == "api_availability - Current vs Target"
        assert panels[1].title == "api_availability - Error Budget Remaining"
        assert panels[2].title == "api_availability - Burn Rate"
        assert panels[3].title == "api_availability - Error Budget Remaining"

    def test_create_paes_panels(self):
        """Test paneles PAES."""
        panels = create_paes_panels()
        
        assert len(panels) >= 6
        titles = [p.title for p in panels]
        assert "Active Exams" in titles
        assert "Completed Exams (24h)" in titles
        assert "Diagnostic Accuracy" in titles

    def test_create_system_overview_panels(self):
        """Test paneles de vista general del sistema."""
        panels = create_system_overview_panels()
        
        assert len(panels) >= 5  # CPU, Memory, Disk, Network Traffic, Network Packets


class TestDashboardCreation:
    """Tests para creación de dashboards."""

    def test_create_dashboard(self):
        """Test creación de dashboard."""
        panel = DashboardPanel(id=1, title="Test", type=PanelType.GRAPH)
        dashboard = create_dashboard("Test Dashboard", panels=[panel])
        
        assert dashboard.title == "Test Dashboard"
        assert len(dashboard.panels) == 1

    def test_create_cerebro_overview_dashboard(self):
        """Test dashboard overview de Cerebro."""
        dashboard = create_cerebro_overview_dashboard()
        
        assert dashboard.title == "Cerebro - System Overview"
        assert "cerebro" in dashboard.tags
        assert "overview" in dashboard.tags
        assert len(dashboard.panels) > 0

    def test_create_paes_dashboard(self):
        """Test dashboard PAES."""
        dashboard = create_paes_dashboard()
        
        assert dashboard.title == "Cerebro - PAES Module"
        assert "paes" in dashboard.tags

    def test_create_slo_dashboard(self):
        """Test dashboard SLO."""
        dashboard = create_slo_dashboard()
        
        assert dashboard.title == "Cerebro - SLOs & Error Budgets"
        assert "slo" in dashboard.tags

    def test_create_system_dashboard(self):
        """Test dashboard de sistema."""
        dashboard = create_system_dashboard()
        
        assert dashboard.title == "Cerebro - System Metrics"
        assert "system" in dashboard.tags

    def test_create_paes_dashboard_alt(self):
        """Test dashboard PAES alternativo."""
        dashboard = create_paes_dashboard()
        
        assert "paes" in [t.lower() for t in dashboard.tags]

    def test_create_business_dashboard(self):
        """Test dashboard de negocio."""
        from observability.dashboard import create_business_dashboard
        dashboard = create_business_dashboard()
        
        assert "business" in dashboard.tags or "paes" in dashboard.tags


class TestDashboardExport:
    """Tests de exportación de dashboards."""

    def test_dashboard_to_json(self):
        """Test exportación a JSON."""
        panel = DashboardPanel(id=1, title="Test", type=PanelType.GRAPH)
        dashboard = create_dashboard("Test", panels=[panel])
        
        json_str = dashboard.to_json()
        data = json.loads(json_str)
        
        assert data["title"] == "Test"
        assert data["uid"] is not None

    def test_dashboard_to_dict(self):
        """Test conversión a dict."""
        panel = DashboardPanel(id=1, title="Test", type=PanelType.GRAPH)
        dashboard = create_dashboard("Test", panels=[panel])
        
        data = dashboard.to_dict()
        
        assert data["title"] == "Test"
        assert len(data["panels"]) == 1
        assert data["panels"][0]["title"] == "Test"

    def test_panel_to_dict(self):
        """Test conversión de panel a dict."""
        from observability.dashboard import Dashboard
        
        panel = DashboardPanel(
            id=1,
            title="Test Panel",
            type=PanelType.GRAPH,
            gridPos=GridPos(0, 0, 12, 8),
            targets=[Target(expr="up", legendFormat="Up", refId="A")],
        )
        
        dashboard = Dashboard(title="Test", panels=[panel])
        panel_dict = dashboard._panel_to_dict(panel)
        
        assert panel_dict["id"] == 1
        assert panel_dict["title"] == "Test Panel"
        assert panel_dict["type"] == "graph"
        assert panel_dict["gridPos"]["x"] == 0
        assert panel_dict["targets"][0]["expr"] == "up"


class TestPredefinedDashboards:
    """Tests para dashboards predefinidos."""

    def test_create_cerebro_overview_dashboard(self):
        """Test dashboard overview."""
        dashboard = create_cerebro_overview_dashboard()
        
        assert dashboard.title == "Cerebro - System Overview"
        assert "cerebro" in dashboard.tags
        assert "overview" in dashboard.tags
        assert len(dashboard.panels) > 0

    def test_create_paes_dashboard(self):
        """Test dashboard PAES."""
        dashboard = create_paes_dashboard()
        
        assert dashboard.title == "Cerebro - PAES Module"
        assert "paes" in dashboard.tags

    def test_create_slo_dashboard(self):
        """Test dashboard SLO."""
        dashboard = create_slo_dashboard()
        
        assert dashboard.title == "Cerebro - SLOs & Error Budgets"
        assert "slo" in dashboard.tags

    def test_create_system_dashboard(self):
        """Test dashboard de sistema."""
        dashboard = create_system_dashboard()
        
        assert dashboard.title == "Cerebro - System Metrics"
        assert "system" in dashboard.tags

    def test_create_paes_dashboard_alt(self):
        """Test dashboard PAES."""
        dashboard = create_paes_dashboard()
        
        assert "paes" in dashboard.tags

    def test_create_slo_dashboard(self):
        """Test dashboard SLO."""
        dashboard = create_slo_dashboard()
        
        assert dashboard.title == "Cerebro - SLOs & Error Budgets"
        assert "slo" in dashboard.tags

    def test_create_system_dashboard(self):
        """Test dashboard de sistema."""
        dashboard = create_system_dashboard()
        
        assert dashboard.title == "Cerebro - System Metrics"
        assert "system" in dashboard.tags


class TestExportFunctions:
    """Tests para funciones de exportación."""

    def test_export_all_dashboards(self):
        """Test exportación de todos los dashboards."""
        with tempfile.TemporaryDirectory() as tmpdir:
            from observability.dashboard import export_all_dashboards
            files = export_all_dashboards(tmpdir)
            
            assert len(files) >= 5
            for name, path in files.items():
                assert os.path.exists(path)
                # Verify valid JSON
                with open(path, 'r') as f:
                    data = json.load(f)
                    assert "title" in data
                    assert "panels" in data

    def test_grafana_datasource_config(self):
        """Test configuración de datasource."""
        config = create_grafana_datasource_config()
        
        assert "apiVersion" in config
        assert "datasources" in config
        assert len(config["datasources"]) >= 2
        assert config["datasources"][0]["name"] == "DS_PROMETHEUS"
        assert config["datasources"][0]["type"] == "prometheus"

    def test_grafana_dashboard_configmap(self):
        """Test ConfigMap de dashboards para Grafana."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a dummy dashboard file
            dashboard_file = os.path.join(tmpdir, "test-dashboard.json")
            with open(dashboard_file, 'w') as f:
                f.write('{"title": "Test", "panels": []}')
            
            configmap = create_grafana_dashboard_configmap(tmpdir)
            
            assert configmap["apiVersion"] == "v1"
            assert configmap["kind"] == "ConfigMap"
            assert "test-dashboard.json" in configmap["data"]


class TestPanelTypes:
    """Tests para tipos de paneles."""

    def test_panel_types(self):
        """Test tipos de panel."""
        assert PanelType.GRAPH.value == "graph"
        assert PanelType.STAT.value == "stat"
        assert PanelType.GAUGE.value == "gauge"
        assert PanelType.TABLE.value == "table"
        assert PanelType.HEATMAP.value == "heatmap"
        assert PanelType.LOGS.value == "logs"

    def test_units(self):
        """Test unidades."""
        assert Unit.SHORT.value == "short"
        assert Unit.SECONDS.value == "seconds"
        assert Unit.MILLISECONDS.value == "ms"
        assert Unit.BYTES.value == "bytes"
        assert Unit.PERCENT.value == "percent"
        assert Unit.REQUESTSPERSEC.value == "reqps"


class TestSLOPanels:
    """Tests para paneles SLO."""

    def test_create_slo_panels(self):
        """Test creación de paneles SLO."""
        panels = create_slo_panels("api_availability", "cerebro-api")
        
        assert len(panels) == 4
        titles = [p.title for p in panels]
        assert "api_availability - Current vs Target" in titles
        assert "api_availability - Error Budget Remaining" in titles
        assert "api_availability - Burn Rate" in titles
        assert "api_availability - Error Budget Remaining" in titles

    def test_slo_panels_have_correct_targets(self):
        """Test que paneles SLO tienen targets correctos."""
        panels = create_slo_panels("test_slo", "test-service")
        
        # Current vs Target
        current_panel = [p for p in panels if "Current vs Target" in p.title][0]
        assert len(current_panel.targets) == 2
        
        # Burn rate
        burn_panel = [p for p in panels if "Burn Rate" in p.title][0]
        assert len(burn_panel.targets) >= 3


class TestPAESPanels:
    """Tests para paneles PAES."""

    def test_paes_panels_exist(self):
        """Test que paneles PAES existen."""
        panels = create_paes_panels()
        
        titles = [p.title for p in panels]
        assert "Active Exams" in titles
        assert "Completed Exams (24h)" in titles
        assert "Diagnostic Accuracy" in titles
        assert "Questions Served Rate" in titles


class TestSystemOverviewPanels:
    """Tests para paneles de vista general del sistema."""

    def test_system_overview_has_cpu_memory_disk(self):
        """Test que vista general tiene CPU, memoria, disco."""
        panels = create_system_overview_panels()
        
        titles = [p.title for p in panels]
        assert "System CPU Usage" in titles
        assert "System Memory Usage" in titles
        assert "System Disk Usage" in titles


class TestPAESPanels:
    """Tests para paneles PAES."""

    def test_paes_panels_business_metrics(self):
        """Test métricas de negocio PAES."""
        panels = create_paes_panels()
        
        titles = [p.title for p in panels]
        assert "Active Exams" in titles
        assert "Completed Exams (24h)" in titles
        assert "Diagnostic Accuracy" in titles


class TestSLOPanelsIntegration:
    """Tests de integración para paneles SLO."""

    def test_slo_panels_with_cerebro_slos(self):
        """Test paneles SLO con SLOs de Cerebro."""
        slos = get_cerebro_default_slos()
        
        all_panels = []
        for slo in slos:
            panels = create_slo_panels(slo.name, slo.service)
            all_panels.extend(panels)
        
        assert len(all_panels) >= 24  # 6 SLOs * 4 panels each


if __name__ == "__main__":
    pytest.main([__file__, "-v"])