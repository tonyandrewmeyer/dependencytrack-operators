# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

"""Unit tests for the frontend workload logic."""

import json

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


class TestPebbleLayer:
    def test_service(self):
        layer = workload.pebble_layer()
        service = layer["services"][workload.SERVICE_NAME]
        assert "nginx" in service["command"]
        assert service["startup"] == "enabled"

    def test_check(self):
        layer = workload.pebble_layer()
        url = layer["checks"]["online"]["http"]["url"]
        assert url == f"http://localhost:{workload.PORT}/"
