# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

"""Unit tests for the pure workload logic (no charming concerns)."""

import ops

import dependency_track_api_server as workload


class TestPropertyToEnv:
    def test_simple(self):
        assert workload.property_to_env("dt.datasource.url") == "DT_DATASOURCE_URL"

    def test_hyphens_and_dots(self):
        assert workload.property_to_env("dt.oidc.client-id") == "DT_OIDC_CLIENT_ID"

    def test_strips_whitespace(self):
        assert workload.property_to_env("  dt.metrics.enabled ") == "DT_METRICS_ENABLED"


class TestParseExtraProperties:
    def test_basic(self):
        env = workload.parse_extra_properties("dt.cors.allowed-methods=GET,POST")
        assert env == {"DT_CORS_ALLOWED_METHODS": "GET,POST"}

    def test_ignores_comments_and_blanks(self):
        text = "\n# a comment\n\ndt.a.b=1\n  \n"
        assert workload.parse_extra_properties(text) == {"DT_A_B": "1"}

    def test_ignores_invalid_lines(self):
        assert workload.parse_extra_properties("not-a-property") == {}

    def test_value_with_equals(self):
        env = workload.parse_extra_properties("dt.x=a=b=c")
        assert env == {"DT_X": "a=b=c"}

    def test_multiple(self):
        env = workload.parse_extra_properties("dt.a=1\ndt.b-c=2")
        assert env == {"DT_A": "1", "DT_B_C": "2"}


class TestRenderLogback:
    def test_applies_level(self):
        xml = workload.render_logback("DEBUG")
        assert '<logger name="org.dependencytrack" level="DEBUG"' in xml
        assert '<logger name="alpine" level="DEBUG"' in xml

    def test_invalid_level_falls_back_to_info(self):
        xml = workload.render_logback("BOGUS")
        assert '<logger name="org.dependencytrack" level="INFO"' in xml

    def test_lowercase_accepted(self):
        xml = workload.render_logback("warn")
        assert 'level="WARN"' in xml

    def test_keeps_upstream_pattern(self):
        xml = workload.render_logback("INFO")
        assert "%date %level [%logger{0}]" in xml


class TestParseVersion:
    def test_valid(self):
        assert workload.parse_version('{"version": "5.0.1"}') == "5.0.1"

    def test_missing_key(self):
        assert workload.parse_version('{"framework": "x"}') is None

    def test_invalid_json(self):
        assert workload.parse_version("not json") is None

    def test_empty(self):
        assert workload.parse_version("") is None


class TestPebbleLayer:
    def test_service_command_and_workdir(self):
        layer = ops.pebble.Layer(
            workload.pebble_layer({"DT_DATASOURCE_URL": "jdbc:postgresql://x/y"})
        )
        service = layer.services[workload.SERVICE_NAME]
        assert service.working_dir == workload.APP_DIR
        assert "org.dependencytrack.Application" in service.command
        assert service.startup == "enabled"

    def test_environment_passed_through(self):
        env = {"DT_DATASOURCE_URL": "jdbc:postgresql://x/y", "DT_METRICS_ENABLED": "true"}
        layer = ops.pebble.Layer(workload.pebble_layer(env))
        assert layer.services[workload.SERVICE_NAME].environment == env

    def test_health_check_targets_management_port(self):
        layer = ops.pebble.Layer(workload.pebble_layer({}))
        http = layer.checks["online"].http
        assert http is not None
        url = http.get("url")
        assert url is not None
        assert str(workload.MANAGEMENT_PORT) in url
        assert url.endswith("/health")
