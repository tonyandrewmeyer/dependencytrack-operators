#!/usr/bin/env python3
# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

"""Charmed operator for the Dependency-Track frontend.

Like the API server charm, this follows a holistic "reconcile" pattern: every
relevant event converges the workload. The frontend's only state is the rendered
config.json (the API URL and OIDC settings, learned from the API server) plus the
nginx Pebble service.
"""

from __future__ import annotations

import logging

import ops
from charms.loki_k8s.v1.loki_push_api import LogForwarder
from charms.traefik_k8s.v2.ingress import IngressPerAppRequirer

import dependency_track_frontend as workload

logger = logging.getLogger(__name__)

API_ENDPOINT = "dependency-track"


class DependencyTrackFrontendCharm(ops.CharmBase):
    """Charm the Dependency-Track frontend."""

    def __init__(self, framework: ops.Framework):
        super().__init__(framework)
        self.container = self.unit.get_container(workload.CONTAINER_NAME)
        self.ingress = IngressPerAppRequirer(
            self, relation_name="ingress", port=workload.PORT, strip_prefix=True
        )
        self.logging = LogForwarder(self, relation_name="logging")

        framework.observe(self.on.config_changed, self._reconcile)
        framework.observe(self.on.update_status, self._reconcile)
        framework.observe(self.on.upgrade_charm, self._reconcile)
        framework.observe(self.on[workload.CONTAINER_NAME].pebble_ready, self._reconcile)
        framework.observe(self.on[API_ENDPOINT].relation_changed, self._reconcile)
        framework.observe(self.on[API_ENDPOINT].relation_broken, self._reconcile)
        framework.observe(self.ingress.on.ready, self._reconcile)
        framework.observe(self.ingress.on.revoked, self._reconcile)

    def _reconcile(self, _: ops.EventBase) -> None:
        """Converge the workload with the desired state."""
        self.unit.set_ports(workload.PORT)

        if not self.container.can_connect():
            self.unit.status = ops.WaitingStatus("waiting for the workload container")
            return

        api_url, oidc = self._api_settings()
        config_json = workload.render_config_json(
            api_url, bool(self.config["api-with-credentials"]), oidc
        )
        self.container.push(workload.CONFIG_JSON_PATH, config_json, make_dirs=True)
        self._set_base_path()
        self.container.add_layer("frontend", workload.pebble_layer(), combine=True)
        self.container.replan()

        if not api_url:
            if self.model.get_relation(API_ENDPOINT) is None:
                self.unit.status = ops.BlockedStatus(
                    "Integrate with dependency-track-api-server, or set the 'api-url' config"
                )
            else:
                self.unit.status = ops.WaitingStatus(
                    "waiting for the API server's external URL (does it have ingress?)"
                )
            return

        if not self._is_ready():
            self.unit.status = ops.MaintenanceStatus("starting the frontend")
            return
        self.unit.status = ops.ActiveStatus()

    def _is_ready(self) -> bool:
        """Return whether the workload's readiness check is passing."""
        checks = self.container.get_checks(level=ops.pebble.CheckLevel.READY)
        return all(check.status == ops.pebble.CheckStatus.UP for check in checks.values())

    def _set_base_path(self) -> None:
        """Point the SPA's <base href> at the ingress path prefix, if any.

        With Traefik's default path-based routing the SPA is served under a
        prefix; without this the browser would request assets from the domain
        root and they would 404.
        """
        base_path = workload.base_path_from_url(self.ingress.url)
        try:
            index = self.container.pull(workload.INDEX_HTML_PATH).read()
        except ops.pebble.PathError:
            logger.warning("%s not found; cannot set base path", workload.INDEX_HTML_PATH)
            return
        rewritten = workload.rewrite_base_href(str(index), base_path)
        if rewritten != index:
            self.container.push(workload.INDEX_HTML_PATH, rewritten)

    def _api_settings(self) -> tuple[str, dict[str, str]]:
        """Resolve the API base URL and OIDC settings.

        A non-empty 'api-url' config option always wins; otherwise the values are
        taken from the dependency-track relation with the API server.
        """
        override = str(self.config["api-url"]).strip()
        relation = self.model.get_relation(API_ENDPOINT)
        data = relation.data[relation.app] if relation and relation.app else {}

        api_url = override or data.get("api-url", "")
        oidc: dict[str, str] = {}
        if data.get("oidc-enabled") == "true":
            oidc = {
                "issuer": data.get("oidc-issuer", ""),
                "client-id": data.get("oidc-client-id", ""),
                "flow": data.get("oidc-flow", ""),
                "scope": data.get("oidc-scope", "openid profile email"),
                "login-button-text": data.get("oidc-login-button-text", ""),
            }
        return api_url, oidc


if __name__ == "__main__":  # pragma: nocover
    ops.main(DependencyTrackFrontendCharm)
