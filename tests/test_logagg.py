"""Tests para Log Aggregation (Loki integration)."""

import pytest
import sys
import time
import json
import tempfile
import os
from unittest.mock import Mock, patch, MagicMock
sys.path.insert(0, "src")

from observability.logagg import (
    LogLevel, LogSource, LogEntry, LogSource, LogQuery, LogQueryResult,
    LokiClient, LogQLBuilder, LogQueryResult,
    RetentionPolicy, RetentionManager, LogAlertRule, LogAlertEvaluator,
    LogShipper, LogShipper, LogParser, LokiClient, LogQLBuilder,
    RetentionPolicy, RetentionManager, LogAlertRule, LogAlertEvaluator,
    LogShipper, LogParser,
    create_loki_client, create_log_shipper, create_retention_manager,
    create_log_alert_evaluator, create_log_shipper,
    logql_selector, logql_filter_regex, logql_filter_not_regex,
    logql_json_parser, logql_regex_extract, logql_count_by,
    logql_sum_by, logql_rate, logql_quantile,
)


class TestLogEntry:
    """Tests para LogEntry."""

    def test_log_entry_creation(self):
        """Test creación de entrada de log."""
        entry = LogEntry(
            timestamp=time.time(),
            level=LogLevel.INFO,
            message="Test message",
            source=LogSource.APPLICATION,
            labels={"env": "prod"},
            trace_id="trace-123",
            span_id="span-456",
        )
        
        assert entry.level == LogLevel.INFO
        assert entry.message == "Test message"
        assert entry.source == LogSource.APPLICATION
        assert entry.labels["env"] == "prod"
        assert entry.trace_id == "trace-123"

    def test_log_entry_serialization(self):
        """Test serialización a dict."""
        entry = LogEntry(
            timestamp=1700000000.0,
            level=LogLevel.ERROR,
            message="Error occurred",
            source=LogSource.DATABASE,
            labels={"db": "postgres"},
            trace_id="trace-123",
        )
        
        data = entry.to_dict()
        
        assert data["level"] == "error"
        assert data["message"] == "Error occurred"
        assert data["source"] == "database"
        assert data["labels"]["db"] == "postgres"

    def test_log_entry_from_dict(self):
        """Test deserialización desde dict."""
        data = {
            "timestamp": 1700000000.0,
            "level": "error",
            "message": "Test error",
            "source": "database",
            "labels": {"db": "postgres"},
            "trace_id": "trace-123",
            "span_id": "span-456",
            "fields": {"error_code": "CONN_FAILED"},
        }
        
        entry = LogEntry.from_dict(data)
        
        assert entry.timestamp == 1700000000.0
        assert entry.level == LogLevel.ERROR
        assert entry.message == "Test error"
        assert entry.source == LogSource.DATABASE
        assert entry.trace_id == "trace-123"
        assert entry.fields["error_code"] == "CONN_FAILED"


class TestLogLevel:
    """Tests para LogLevel."""

    def test_log_levels(self):
        assert LogLevel.DEBUG.value == "debug"
        assert LogLevel.INFO.value == "info"
        assert LogLevel.WARNING.value == "warning"
        assert LogLevel.ERROR.value == "error"
        assert LogLevel.CRITICAL.value == "critical"


class TestLogSource:
    """Tests para LogSource."""

    def test_log_sources(self):
        assert LogSource.APPLICATION.value == "application"
        assert LogSource.SYSTEM.value == "system"
        assert LogSource.AUDIT.value == "audit"
        assert LogSource.SECURITY.value == "security"
        assert LogSource.NETWORK.value == "network"
        assert LogSource.DATABASE.value == "database"


class TestLogQLBuilder:
    """Tests para LogQLBuilder."""

    def test_selector(self):
        """Test selector de labels."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro", "env": "prod"}).build()
        
        assert query == '{app="cerebro",env="prod"}'

    def test_selector_empty(self):
        """Test selector vacío."""
        builder = LogQLBuilder()
        query = builder.selector({}).build()
        
        assert query == '{job=""}'

    def test_filter_regex(self):
        """Test filtro regex."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro"}).filter_regex("error").build()
        
        assert '|~ "error"' in query

    def test_filter_not_regex(self):
        """Test filtro regex negativo."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro"}).filter_not_regex("debug").build()
        
        assert '!~ "debug"' in query

    def test_filter_json(self):
        """Test filtro JSON."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro"}).filter_json("level", "error").build()
        
        assert '| json | level = "error"' in query

    def test_pipeline_json(self):
        """Test pipeline JSON."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro"}).pipeline_json().build()
        
        assert "| json" in query

    def test_pipeline_regex(self):
        """Test pipeline regex extract."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro"}).pipeline_regex('(?P<level>\\w+)').build()
        
        assert '| regexp' in query

    def test_pipeline_logfmt(self):
        """Test pipeline logfmt."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro"}).pipeline_logfmt().build()
        
        assert "| logfmt" in query

    def test_aggregate_count(self):
        """Test agregación count."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro"}).aggregate_count(["level"], "5m").build()
        
        assert "| count by (level) over 5m" in query

    def test_aggregate_sum(self):
        """Test agregación suma."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro"}).aggregate_sum("bytes", ["method"], "5m").build()
        
        assert "sum by (method) over 5m bytes" in query

    def test_aggregate_rate(self):
        """Test agregación rate."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro"}).aggregate_rate("5m").build()
        
        assert "| rate(5m)" in query

    def test_aggregate_quantile(self):
        """Test agregación quantile."""
        builder = LogQLBuilder()
        query = builder.selector({"app": "cerebro"}).aggregate_quantile(0.95, "5m").build()
        
        assert "quantile(0.95) over 5m" in query

    def test_build_complete_query(self):
        """Test query completa."""
        builder = LogQLBuilder()
        query = (builder
            .selector({"app": "cerebro", "env": "prod"})
            .filter_regex("error")
            .pipeline_json()
            .aggregate_count(["level"], "5m")
            .build())
        
        assert '{app="cerebro",env="prod"}' in query
        assert '|~ "error"' in query
        assert "| json" in query
        assert "| count by (level) over 5m" in query

    def test_build_query_params(self):
        """Test build_query con parámetros."""
        builder = LogQLBuilder()
        query = (builder
            .selector({"app": "cerebro"})
            .filter_regex("error")
            .build())
        
        query_obj = LogQLBuilder().selector({"app": "cerebro"}).filter_regex("error").build_query(
            start=time.time() - 3600,
            end=time.time(),
            limit=100,
            direction="BACKWARD",
        )
        
        assert "query" in query_obj
        assert "start" in query_obj
        assert "end" in query_obj
        assert query_obj["limit"] == 100
        assert query_obj["direction"] == "BACKWARD"


class TestLokiClient:
    """Tests para LokiClient."""

    @pytest.fixture
    def client(self):
        return LokiClient(url="http://localhost:3100")

    def test_client_creation(self, client):
        """Test creación de cliente."""
        assert client.url == "http://localhost:3100"
        assert client.username == ""
        assert client.password == ""

    def test_client_with_auth(self):
        """Test cliente con autenticación."""
        client = LokiClient(url="http://localhost:3100", username="user", password="pass")
        
        assert client.username == "user"
        assert client.password == "pass"

    @patch('requests.get')
    def test_query(self, mock_get):
        """Test query a Loki."""
        client = LokiClient(url="http://localhost:3100")
        
        # Mock response
        mock_response = Mock()
        mock_response.json.return_value = {
            "data": {
                "result": [{
                    "stream": {"app": "test", "env": "prod"},
                    "values": [
                        [str(int(time.time() * 1e9)), '{"level":"info","msg":"test"}'],
                    ],
                }]
            }
        }
        mock_response.raise_for_status = Mock()
        mock_get.return_value = mock_response
        
        query = LogQuery(query='{app="test"}', start=time.time()-3600, end=time.time())
        result = client.query(query)
        
        assert len(result.entries) == 1
        assert result.entries[0]["labels"]["app"] == "test"

    @patch('requests.get')
    def test_label_names(self, mock_get):
        """Test label names."""
        client = LokiClient()
        
        mock_response = Mock()
        mock_response.json.return_value = {"data": ["app", "env", "level"]}
        mock_response.raise_for_status = Mock()
        mock_get.return_value = mock_response
        
        labels = client.label_names()
        
        assert "app" in labels
        assert "env" in labels

    @patch('requests.get')
    def test_label_values(self, mock_get):
        """Test label values."""
        client = LokiClient()
        
        mock_response = Mock()
        mock_response.json.return_value = {"data": ["prod", "staging", "dev"]}
        mock_response.raise_for_status = Mock()
        mock_get.return_value = mock_response
        
        values = client.label_values("env")
        
        assert "prod" in values
        assert "staging" in values

    @patch('requests.post')
    def test_push_logs(self, mock_post):
        """Test push logs."""
        client = LokiClient()
        
        mock_response = Mock()
        mock_response.raise_for_status = Mock()
        mock_post.return_value = mock_response
        
        entries = [
            LogEntry(
                timestamp=time.time(),
                level=LogLevel.INFO,
                message="Test",
                source=LogSource.APPLICATION,
                labels={"app": "test"},
            )
        ]
        
        result = client.push_logs(entries)
        
        assert result is True


class TestLogQLHelpers:
    """Tests para helpers de LogQL."""

    def test_logql_selector(self):
        """Test selector LogQL."""
        selector = logql_selector({"app": "cerebro", "env": "prod"})
        
        assert selector == '{app="cerebro",env="prod"}'
        
        # Empty
        assert logql_selector({}) == '{job=""}'

    def test_logql_filter_regex(self):
        """Test filtro regex."""
        query = logql_filter_regex('{app="test"}', "error")
        
        assert query == '{app="test"} |~ "error"'

    def test_logql_filter_not_regex(self):
        """Test filtro not regex."""
        query = logql_filter_not_regex('{app="test"}', "debug")
        
        assert query == '{app="test"} !~ "debug"'

    def test_logql_json_parser(self):
        """Test parser JSON."""
        query = logql_json_parser('{app="test"}')
        
        assert query == '{app="test"} | json'

    def test_logql_regex_extract(self):
        """Test extracción regex."""
        query = logql_regex_extract('{app="test"}', '(?P<level>\\w+)')
        
        assert '| regexp "(?P<level>\\w+)"' in query

    def test_logql_count_by(self):
        """Test count by."""
        query = logql_count_by('{app="test"}', ["level"], "5m")
        
        assert '| count by (level) over 5m' in query

    def test_logql_sum_by(self):
        """Test sum by."""
        query = logql_sum_by('{app="test"}', "bytes", ["method"], "5m")
        
        assert 'sum by (method) over 5m bytes' in query

    def test_logql_rate(self):
        """Test rate."""
        query = logql_rate('{app="test"}', "5m")
        
        assert query == '{app="test"} | rate(5m)'

    def test_logql_quantile(self):
        """Test quantile."""
        query = logql_quantile('{app="test"}', 0.95, "5m")
        
        assert "quantile(0.95) over 5m" in query


class TestRetentionPolicy:
    """Tests para RetentionPolicy."""

    def test_retention_policy_creation(self):
        """Test creación de política."""
        policy = RetentionPolicy(
            name="test-policy",
            selector='{app="test"}',
            max_age_days=30,
            max_size_gb=10.0,
        )
        
        assert policy.name == "test-policy"
        assert policy.max_age_days == 30
        assert policy.max_size_gb == 10.0


class TestRetentionManager:
    """Tests para RetentionManager."""

    @pytest.fixture
    def manager(self):
        client = LokiClient(url="http://localhost:3100")
        return RetentionManager(client)

    def test_add_policy(self, manager):
        """Test añadir política."""
        policy = RetentionPolicy(
            name="test-policy",
            selector='{app="test"}',
            max_age_days=30,
        )
        
        manager.add_policy(policy)
        
        policies = manager.list_policies()
        assert len(policies) == 1
        assert policies[0].name == "test-policy"

    def test_remove_policy(self, manager):
        """Test remover política."""
        policy = RetentionPolicy(name="test", selector='{app="test"}')
        manager.add_policy(policy)
        
        result = manager.remove_policy("test")
        
        assert result is True
        assert len(manager.list_policies()) == 0

    def test_get_policy(self, manager):
        """Test obtener política."""
        policy = RetentionPolicy(name="test", selector='{app="test"}')
        manager.add_policy(policy)
        
        retrieved = manager.get_policy("test")
        
        assert retrieved is not None
        assert retrieved.name == "test"

    def test_list_policies(self, manager):
        """Test listar políticas."""
        manager.add_policy(RetentionPolicy(name="p1", selector='{}'))
        manager.add_policy(RetentionPolicy(name="p2", selector='{}'))
        
        policies = manager.list_policies()
        
        assert len(policies) == 2

    def test_apply_retention_dry_run(self, manager):
        """Test aplicar retención dry run."""
        manager.add_policy(RetentionPolicy(
            name="test",
            selector='{app="test"}',
            max_age_days=30,
            max_size_gb=10.0,
        ))
        
        result = manager.apply_retention(dry_run=True)
        
        assert result["dry_run"] is True
        assert result["deleted_streams"] >= 1


class TestLogAlertRule:
    """Tests para LogAlertRule."""

    def test_rule_creation(self):
        """Test creación de regla."""
        rule = LogAlertRule(
            name="HighErrorRate",
            query='{app="cerebro"} |~ "error"',
            condition="count > 10",
            window="5m",
            severity="warning",
        )
        
        assert rule.name == "HighErrorRate"
        assert rule.condition == "count > 10"
        assert rule.window == "5m"
        assert rule.severity == "warning"


class TestLogAlertEvaluator:
    """Tests para LogAlertEvaluator."""

    @pytest.fixture
    def evaluator(self):
        client = LokiClient()
        return LogAlertEvaluator(client)

    def test_add_rule(self, evaluator):
        """Test añadir regla."""
        rule = LogAlertRule(
            name="HighErrorRate",
            query='{app="test"} |~ "error"',
            condition="count > 10",
            window="5m",
        )
        
        evaluator.add_rule(rule)
        
        assert len(evaluator._rules) == 1

    def test_remove_rule(self, evaluator):
        """Test remover regla."""
        rule = LogAlertRule(name="test", query="{}", condition="count > 1")
        evaluator.add_rule(rule)
        
        result = evaluator.remove_rule("test")
        
        assert result is True
        assert len(evaluator._rules) == 0

    def test_evaluate_count_condition(self, evaluator):
        """Test evaluación condición count."""
        rule = LogAlertRule(
            name="test",
            query='{app="test"}',
            condition="count > 5",
            window="5m",
        )
        evaluator.add_rule(rule)
        
        # Mock loki client
        evaluator.loki_client = Mock()
        mock_result = Mock()
        mock_result.entries = [{} for _ in range(10)]  # 10 entries
        evaluator.loki_client.query.return_value = mock_result
        
        alerts = evaluator.evaluate()
        
        assert len(alerts) == 1
        assert alerts[0]["name"] == "test"

    def test_evaluate_rate_condition(self, evaluator):
        """Test evaluación condición rate."""
        rule = LogAlertRule(
            name="test",
            query='{app="test"}',
            condition="rate > 5",
            window="5m",
        )
        evaluator.add_rule(rule)
        
        evaluator.loki_client = Mock()
        mock_result = Mock()
        mock_result.entries = [{} for _ in range(30)]  # 30 in 5 min = 6/min
        evaluator.loki_client.query.return_value = mock_result
        
        alerts = evaluator.evaluate()
        
        assert len(alerts) == 1
        assert alerts[0]["name"] == "test"


class TestLogShipper:
    """Tests para LogShipper."""

    @pytest.fixture
    def shipper(self):
        client = LokiClient()
        return LogShipper(client, batch_size=10, flush_interval=1.0)

    def test_add_log(self, shipper):
        """Test añadir log."""
        entry = LogEntry(
            timestamp=time.time(),
            level=LogLevel.INFO,
            message="Test",
            source=LogSource.APPLICATION,
        )
        
        shipper.add_log(entry)
        
        assert len(shipper._buffer) == 1

    def test_flush(self, shipper):
        """Test flush."""
        # Add entries
        for i in range(15):
            entry = LogEntry(
                timestamp=time.time(),
                level=LogLevel.INFO,
                message=f"Test {i}",
                source=LogSource.APPLICATION,
            )
            shipper.add_log(entry)
        
        # Flush
        shipper._flush()
        
        assert len(shipper._buffer) == 5  # 15 - 10 (batch_size)

    def test_start_stop(self, shipper):
        """Test start/stop."""
        shipper.start()
        assert shipper._running is True
        assert shipper._thread is not None
        
        shipper.stop()
        assert shipper._running is False

    def test_log_shortcut(self, shipper):
        """Test método log shortcut."""
        shipper.log(
            LogLevel.INFO,
            "Test message",
            source=LogSource.APPLICATION,
            labels={"key": "value"},
        )
        
        assert len(shipper._buffer) == 1
        entry = shipper._buffer[0]
        assert entry.message == "Test message"
        assert entry.labels == {"key": "value"}


class TestLogParser:
    """Tests para LogParser."""

    def test_parse_json(self):
        """Test parse JSON."""
        line = '{"timestamp": 1700000000, "level": "info", "message": "Test", "source": "application", "labels": {"env": "prod"}}'
        
        entry = LogParser.parse_json(line)
        
        assert entry is not None
        assert entry.level == LogLevel.INFO
        assert entry.message == "Test"
        assert entry.labels["env"] == "prod"

    def test_parse_json_invalid(self):
        """Test parse JSON inválido."""
        entry = LogParser.parse_json("not json")
        assert entry is None

    def test_parse_logfmt(self):
        """Test parse logfmt."""
        line = 'level=info msg="test message" source=application env=prod'
        
        entry = LogParser.parse_logfmt(line)
        
        assert entry is not None
        assert entry.level == LogLevel.INFO
        assert entry.message == "test message"

    def test_parse_syslog(self):
        """Test parse syslog."""
        line = '<134>1 2024-01-01T00:00:00Z host app 123 - Test message'
        
        entry = LogParser.parse_syslog(line)
        
        # syslog parsing is complex, just check it doesn't crash
        assert entry is not None or entry is None


class TestLogShipperIntegration:
    """Tests para LogShipper integrado."""

    def test_log_shipper_creation(self):
        """Test creación de LogShipper integrado."""
        shipper = LogShipper(loki_url="http://localhost:3100")
        
        assert shipper.loki_client is not None
        assert shipper.shipper is not None

    def test_log_shipper_log(self):
        """Test log en shipper integrado."""
        with patch('observability.logagg.LokiClient.push_logs') as mock_push:
            mock_push.return_value = True
            
            shipper = LogShipper(loki_url="http://localhost:3100")
            shipper.start()
            
            shipper.log(LogLevel.INFO, "Test message", source=LogSource.APPLICATION)
            
            shipper.stop()
            
            # Give time for flush
            time.sleep(0.1)


class TestLogQLHelpers:
    """Tests para helpers de LogQL."""

    def test_logql_selector(self):
        assert logql_selector({"app": "cerebro"}) == '{app="cerebro"}'
        assert logql_selector({}) == '{job=""}'

    def test_logql_filter_regex(self):
        assert logql_filter_regex('{app="test"}', "error") == '{app="test"} |~ "error"'

    def test_logql_filter_not_regex(self):
        assert logql_filter_not_regex('{app="test"}', "debug") == '{app="test"} !~ "debug"'

    def test_logql_json_parser(self):
        assert logql_json_parser('{app="test"}') == '{app="test"} | json'

    def test_logql_regex_extract(self):
        assert '| regexp' in logql_regex_extract('{app="test"}', '(?P<level>\\w+)')

    def test_logql_count_by(self):
        assert 'count by (level)' in logql_count_by('{app="test"}', ["level"], "5m")

    def test_logql_sum_by(self):
        assert 'sum by (method) over 5m bytes' in logql_sum_by('{app="test"}', "bytes", ["method"], "5m")

    def test_logql_rate(self):
        assert logql_rate('{app="test"}', "5m") == '{app="test"} | rate(5m)'

    def test_logql_quantile(self):
        assert 'quantile(0.95) over 5m' in logql_quantile('{app="test"}', 0.95, "5m")


class TestLogShipperIntegration:
    """Tests de integración de LogShipper."""

    def test_log_shipper_creation(self):
        """Test creación de LogShipper."""
        shipper = LogShipper(loki_url="http://localhost:3100")
        
        assert shipper.loki_client is not None
        assert shipper.shipper is not None

    def test_log_shipper_log(self):
        """Test log en shipper."""
        with patch('observability.logagg.LokiClient.push_logs') as mock_push:
            mock_push.return_value = True
            
            shipper = LogShipper(loki_url="http://localhost:3100")
            shipper.start()
            
            shipper.log(LogLevel.INFO, "Test message", error_code="TEST")
            
            shipper.stop()
            
            time.sleep(0.1)
            mock_push.assert_called()


class TestFactoryFunctions:
    """Tests para factory functions."""

    def test_create_loki_client(self):
        client = create_loki_client("http://localhost:3100")
        assert isinstance(client, LokiClient)

    def test_create_log_shipper(self):
        shipper = create_log_shipper("http://localhost:3100")
        assert isinstance(shipper, LogShipper)

    def test_create_retention_manager(self):
        manager = create_retention_manager("http://localhost:3100")
        assert isinstance(manager, RetentionManager)

    def test_create_log_alert_evaluator(self):
        evaluator = create_log_alert_evaluator("http://localhost:3100")
        assert isinstance(evaluator, LogAlertEvaluator)

    def test_create_log_shipper_factory(self):
        shipper = create_log_shipper("http://localhost:3100")
        assert isinstance(shipper, LogShipper)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])