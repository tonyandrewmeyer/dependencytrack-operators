# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

"""Unit tests for the frontend workload logic."""

import json

import ops

import dependency_track_frontend as workload


class TestRenderConfigJson:
    def test_api_url(self):
        config = json.loads(workload.render_config_json("https://dt.example.com", False))
        assert config["API_BASE_URL"] == "https://dt.example.com"
        assert config["API_WITH_CREDENTIALS"] is False

    def test_credentials_flag(self):
        config = json.loads(workload.render_config_json("https://dt.example.com", True))
        assert config["API_WITH_CREDENTIALS"] is True

    def test_oidc_absent_by_default(self):
        config = json.loads(workload.render_config_json("https://dt.example.com", False))
        assert config["OIDC_ISSUER"] == ""
        assert config["OIDC_CLIENT_ID"] == ""

    def test_oidc_values(self):
        oidc = {
            "issuer": "https://idp.example.com",
            "client-id": "dtrack",
            "flow": "code",
            "login-button-text": "Login with SSO",
        }
        config = json.loads(workload.render_config_json("https://dt.example.com", False, oidc))
        assert config["OIDC_ISSUER"] == "https://idp.example.com"
        assert config["OIDC_CLIENT_ID"] == "dtrack"
        assert config["OIDC_FLOW"] == "code"
        assert config["OIDC_LOGIN_BUTTON_TEXT"] == "Login with SSO"

    def test_feature_flags_present(self):
        config = json.loads(workload.render_config_json("", False))
        assert config["FEATURE_FLAGS"]["GLOBAL_VULNERABILITY_AUDIT"] is True


class TestBasePath:
    def test_no_url(self):
        assert workload.base_path_from_url(None) == "/"

    def test_subdomain_routing(self):
        assert workload.base_path_from_url("https://dt.example.com") == "/"

    def test_path_routing(self):
        assert (
            workload.base_path_from_url("http://10.0.0.1/model-dependency-track-frontend")
            == "/model-dependency-track-frontend/"
        )


class TestRewriteBaseHref:
    def test_rewrite_to_prefix(self):
        html = "<head><base href=/ ><title>x</title></head>"
        out = workload.rewrite_base_href(html, "/model-app/")
        assert "<base href=/model-app/>" in out
        assert "<base href=/ >" not in out

    def test_idempotent(self):
        html = "<head><base href=/model-app/></head>"
        once = workload.rewrite_base_href(html, "/model-app/")
        twice = workload.rewrite_base_href(once, "/model-app/")
        assert once == twice

    def test_no_base_tag_unchanged(self):
        html = "<head><title>x</title></head>"
        assert workload.rewrite_base_href(html, "/p/") == html


class TestPebbleLayer:
    def test_service(self):
        layer = ops.pebble.Layer(workload.pebble_layer())
        service = layer.services[workload.SERVICE_NAME]
        assert "nginx" in service.command
        assert service.startup == "enabled"

    def test_check(self):
        layer = ops.pebble.Layer(workload.pebble_layer())
        http = layer.checks["online"].http
        assert http is not None
        url = http.get("url")
        assert url == f"http://localhost:{workload.PORT}/"
