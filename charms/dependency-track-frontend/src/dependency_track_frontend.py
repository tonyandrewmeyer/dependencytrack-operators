# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

"""Workload logic for the Dependency-Track frontend.

The frontend is a static single-page application served by nginx. Its only
runtime configuration is a ``config.json`` file fetched by the browser, which
the charm renders from relation and configuration data. This module holds the
pure, charm-independent logic for rendering that file and the Pebble layer.
"""

from __future__ import annotations

import json
import re
from typing import Any, cast

import ops

CONTAINER_NAME = "frontend"
SERVICE_NAME = "nginx"

# Where the SPA is served from in the rock, and the runtime config file the
# browser fetches (paths match the upstream image layout).
APP_DIR = "/opt/owasp/dependency-track-frontend"
CONFIG_JSON_PATH = f"{APP_DIR}/static/config.json"
INDEX_HTML_PATH = f"{APP_DIR}/index.html"

_BASE_HREF_RE = re.compile(r"<base href=[^>]*>")

PORT = 8080

# Feature flags default to the upstream values; they are not currently exposed
# as charm configuration but are kept here so config.json is complete.
DEFAULT_FEATURE_FLAGS = {
    "GLOBAL_POLICY_VIOLATION_AUDIT": True,
    "GLOBAL_VULNERABILITY_AUDIT": True,
}


def render_config_json(
    api_url: str,
    api_with_credentials: bool,
    oidc: dict[str, str] | None = None,
) -> str:
    """Render the frontend's runtime ``config.json``.

    ``api_url`` is the browser-reachable base URL of the API server. ``oidc`` may
    contain ``issuer``, ``client-id``, ``flow``, ``scope`` and ``login-button-text``.
    """
    oidc = oidc or {}
    config: dict[str, Any] = {
        "API_BASE_URL": api_url,
        "API_WITH_CREDENTIALS": bool(api_with_credentials),
        "FEATURE_FLAGS": DEFAULT_FEATURE_FLAGS,
        "OIDC_ISSUER": oidc.get("issuer", ""),
        "OIDC_CLIENT_ID": oidc.get("client-id", ""),
        "OIDC_FLOW": oidc.get("flow", ""),
        "OIDC_SCOPE": oidc.get("scope", "openid profile email"),
        "OIDC_LOGIN_BUTTON_TEXT": oidc.get("login-button-text", ""),
    }
    return json.dumps(config, indent=2, sort_keys=True)


def base_path_from_url(url: str | None) -> str:
    """Return the SPA base path for an ingress URL.

    When the ingress routes by path (e.g. ``http://host/model-app``), the SPA is
    served under that prefix and its ``<base href>`` must point at it so the
    browser requests assets at the prefixed paths. With host-based (subdomain)
    routing there is no prefix and the base path is ``/``.
    """
    if not url:
        return "/"
    from urllib.parse import urlparse

    path = urlparse(url).path.rstrip("/")
    return f"{path}/" if path else "/"


def rewrite_base_href(index_html: str, base_path: str) -> str:
    """Rewrite the SPA entrypoint's ``<base href>`` to ``base_path``.

    Idempotent: it replaces whatever base href is present, so it can be applied
    on every reconcile regardless of the file's current state.
    """
    return _BASE_HREF_RE.sub(f"<base href={base_path}>", index_html, count=1)


def pebble_layer() -> ops.pebble.LayerDict:
    """Build the Pebble layer that runs and supervises nginx."""
    layer = {
        "summary": "Dependency-Track frontend",
        "description": "nginx serving the Dependency-Track single-page application.",
        "services": {
            SERVICE_NAME: {
                "override": "replace",
                "summary": "nginx serving the Dependency-Track SPA",
                # daemon off keeps nginx in the foreground so Pebble supervises
                # it directly; the rock provides /etc/nginx/nginx.conf.
                "command": "nginx -g 'daemon off;'",
                "startup": "enabled",
                "on-check-failure": {"online": "restart"},
            }
        },
        "checks": {
            "online": {
                "override": "replace",
                "level": "ready",
                "startup": "enabled",
                "period": "30s",
                "timeout": "5s",
                "threshold": 3,
                "http": {"url": f"http://localhost:{PORT}/"},
            }
        },
    }
    return cast("ops.pebble.LayerDict", layer)
