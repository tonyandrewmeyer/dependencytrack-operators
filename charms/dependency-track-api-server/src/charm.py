#!/usr/bin/env python3
# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

"""Charmed operator for the Dependency-Track API server.

The charm follows a holistic "reconcile" pattern: nearly every Juju event routes
to :meth:`_reconcile`, which reads the full desired state (configuration and
relation data), renders it into the workload's environment and files, and
converges the Pebble service. This keeps behaviour identical regardless of which
event fired and avoids order-dependent bugs.
"""

from __future__ import annotations

import base64
import logging
import secrets

import ops
from charms.data_platform_libs.v0.data_interfaces import DatabaseRequires
from charms.data_platform_libs.v0.s3 import S3Requirer
from charms.grafana_k8s.v0.grafana_dashboard import GrafanaDashboardProvider
from charms.loki_k8s.v1.loki_push_api import LogForwarder
from charms.prometheus_k8s.v0.prometheus_scrape import MetricsEndpointProvider
from charms.traefik_k8s.v2.ingress import IngressPerAppRequirer

import dependency_track_api_server as workload

logger = logging.getLogger(__name__)

DATABASE_NAME = "dtrack"
PEERS = "peers"
KEK_SECRET_LABEL = "kek"  # noqa: S105 (this is a label, not a secret value)
FRONTEND_ENDPOINT = "dependency-track"


class DependencyTrackApiServerCharm(ops.CharmBase):
    """Charm the Dependency-Track API server."""

    def __init__(self, framework: ops.Framework):
        super().__init__(framework)
        self.container = self.unit.get_container(workload.CONTAINER_NAME)

        # Relation interface libraries.
        self.database = DatabaseRequires(
            self, relation_name="database", database_name=DATABASE_NAME
        )
        self.ingress = IngressPerAppRequirer(
            self,
            relation_name="ingress",
            port=workload.APP_PORT,
            # The API server serves its REST API under /api at the web root, so
            # Traefik must strip the per-app path prefix it adds.
            strip_prefix=True,
        )
        self.s3 = S3Requirer(self, relation_name="s3", bucket_name="dependency-track")
        self.metrics = MetricsEndpointProvider(
            self,
            relation_name="metrics-endpoint",
            jobs=[
                {
                    "metrics_path": workload.METRICS_PATH,
                    "static_configs": [{"targets": [f"*:{workload.MANAGEMENT_PORT}"]}],
                }
            ],
            refresh_event=[self.on.config_changed],
        )
        self.grafana = GrafanaDashboardProvider(self, relation_name="grafana-dashboard")
        # Forward all of the workload container's logs to Loki via Pebble.
        self.logging = LogForwarder(self, relation_name="logging")

        # Route everything that can change desired state to the reconciler.
        framework.observe(self.on.config_changed, self._reconcile)
        framework.observe(self.on.update_status, self._reconcile)
        framework.observe(self.on.upgrade_charm, self._reconcile)
        framework.observe(self.on.secret_changed, self._reconcile)
        framework.observe(self.on[workload.CONTAINER_NAME].pebble_ready, self._reconcile)
        # The API server's readiness check can take minutes to pass on first
        # start (schema migration, NVD mirror). Reconcile as soon as the check
        # changes state so the unit reflects readiness promptly, rather than
        # waiting for the next update-status.
        framework.observe(self.on[workload.CONTAINER_NAME].pebble_check_recovered, self._reconcile)
        framework.observe(self.on[workload.CONTAINER_NAME].pebble_check_failed, self._reconcile)
        framework.observe(self.on[PEERS].relation_created, self._reconcile)
        framework.observe(self.on[PEERS].relation_changed, self._reconcile)
        framework.observe(self.database.on.database_created, self._reconcile)
        framework.observe(self.database.on.endpoints_changed, self._reconcile)
        framework.observe(self.on["database"].relation_broken, self._reconcile)
        framework.observe(self.ingress.on.ready, self._reconcile)
        framework.observe(self.ingress.on.revoked, self._reconcile)
        framework.observe(self.s3.on.credentials_changed, self._reconcile)
        framework.observe(self.s3.on.credentials_gone, self._reconcile)
        framework.observe(self.on[FRONTEND_ENDPOINT].relation_joined, self._reconcile)
        framework.observe(self.on[FRONTEND_ENDPOINT].relation_changed, self._reconcile)
        framework.observe(self.on.get_kek_action, self._on_get_kek)

    # -- Main reconciliation ------------------------------------------------

    def _reconcile(self, _: ops.EventBase) -> None:
        """Converge the workload with the desired state."""
        invalid = self._invalid_config()
        if invalid:
            self.unit.status = ops.BlockedStatus(invalid)
            return

        # These are safe to do regardless of workload readiness.
        self.unit.set_ports(workload.APP_PORT)
        try:
            provided_kek = self._configured_kek()
        except (ops.SecretNotFoundError, ops.model.ModelError):
            self.unit.status = ops.BlockedStatus(
                "the kek secret was not found or has not been granted to this app"
            )
            return
        kek = self._ensure_kek(provided_kek)
        self._publish_to_frontend()

        if not self.container.can_connect():
            self.unit.status = ops.WaitingStatus("waiting for the workload container")
            return

        prerequisites = self._prerequisites(kek)
        if prerequisites is None:
            # _prerequisites has set an appropriate blocked/waiting status.
            return
        database, s3_config, ldap_password = prerequisites
        assert kek is not None  # noqa: S101 — guaranteed non-None by _prerequisites

        if self.config["file-storage"] == "local" and self.app.planned_units() > 1:
            logger.warning(
                "Running multiple units with 'local' file storage: uploaded files are not "
                "shared between units. Switch 'file-storage' to 's3' for multi-unit deployments."
            )

        environment = self._build_environment(database, kek, s3_config, ldap_password)
        self.container.push(
            workload.LOGBACK_PATH,
            workload.render_logback(str(self.config["log-level"])),
            make_dirs=True,
        )
        self.container.add_layer("api-server", workload.pebble_layer(environment), combine=True)
        self.container.replan()
        self._assess_workload()

    def _prerequisites(
        self, kek: str | None
    ) -> tuple[dict[str, str], dict[str, str] | None, str | None] | None:
        """Gather and validate everything needed to run the workload.

        Returns ``(database, s3_config, ldap_password)`` when the workload can be
        configured, or ``None`` after setting a blocked/waiting status describing
        what is missing.
        """
        database = self._database_config()
        if database is None:
            if self.model.get_relation("database") is None:
                self.unit.status = ops.BlockedStatus(
                    "Integrate with PostgreSQL over the 'database' endpoint"
                )
            else:
                self.unit.status = ops.WaitingStatus("waiting for database credentials")
            return None

        if kek is None:
            self.unit.status = ops.WaitingStatus(
                "waiting for the leader to initialise the encryption key"
            )
            return None

        s3_config = None
        if self.config["file-storage"] == "s3":
            s3_config = self._s3_config()
            if s3_config is None:
                if self.model.get_relation("s3") is None:
                    self.unit.status = ops.BlockedStatus(
                        "file-storage=s3: integrate with an s3 provider over the 's3' endpoint"
                    )
                else:
                    self.unit.status = ops.WaitingStatus("waiting for S3 credentials")
                return None

        try:
            ldap_password = self._ldap_bind_password()
        except (ops.SecretNotFoundError, ops.model.ModelError):
            self.unit.status = ops.BlockedStatus(
                "the ldap-bind-password secret was not found or has not been granted to this app"
            )
            return None

        return database, s3_config, ldap_password

    def _assess_workload(self) -> None:
        """Set unit status (and workload version) based on the running service."""
        service = self.container.get_services().get(workload.SERVICE_NAME)
        if service is None or not service.is_running():
            self.unit.status = ops.MaintenanceStatus("starting the API server")
            return
        if not self._is_ready():
            # The service is up but not yet serving (e.g. running database
            # migrations on first start, which can take a while).
            self.unit.status = ops.MaintenanceStatus("waiting for the API server to become ready")
            return
        version = self._workload_version()
        if version:
            self.unit.set_workload_version(version)
        self.unit.status = ops.ActiveStatus()

    def _is_ready(self) -> bool:
        """Return whether the workload's readiness check is passing."""
        checks = self.container.get_checks(level=ops.pebble.CheckLevel.READY)
        return all(check.status == ops.pebble.CheckStatus.UP for check in checks.values())

    def _workload_version(self) -> str | None:
        """Query the API server for its version, for display in 'juju status'."""
        try:
            process = self.container.exec(["curl", "-sf", "--max-time", "5", workload.VERSION_URL])
            stdout, _ = process.wait_output()
        except (ops.pebble.Error, ops.pebble.ExecError):
            return None
        return workload.parse_version(stdout)

    # -- Configuration validation ------------------------------------------

    def _invalid_config(self) -> str | None:
        """Return a human-readable reason the config is invalid, or None."""
        log_level = str(self.config["log-level"]).upper()
        if log_level not in workload.LOG_LEVELS:
            return (
                f"invalid log-level {self.config['log-level']!r}; "
                f"expected one of {', '.join(workload.LOG_LEVELS)}"
            )
        file_storage = str(self.config["file-storage"])
        if file_storage not in ("local", "s3", "memory"):
            return f"invalid file-storage {file_storage!r}; expected 'local', 's3' or 'memory'"
        if int(self.config["bcrypt-rounds"]) < 4:
            return "bcrypt-rounds must be at least 4"
        if len(str(self.config["api-key-prefix"])) > 251:
            return "api-key-prefix must be at most 251 characters"
        if self.config["oidc-enabled"] and not self.config["oidc-issuer"]:
            return "oidc-enabled is true but oidc-issuer is not set"
        if self.config["ldap-enabled"] and not self.config["ldap-server-url"]:
            return "ldap-enabled is true but ldap-server-url is not set"
        return None

    # -- Database ----------------------------------------------------------

    def _database_config(self) -> dict[str, str] | None:
        """Return database connection settings, or None if not yet available."""
        relations = self.database.fetch_relation_data()
        for data in relations.values():
            endpoints = data.get("endpoints")
            username = data.get("username")
            password = data.get("password")
            if not (endpoints and username and password):
                continue
            host = endpoints.split(",")[0]
            database = data.get("database", DATABASE_NAME)
            url = f"jdbc:postgresql://{host}/{database}?reWriteBatchedInserts=true"
            return {"url": url, "username": username, "password": password}
        return None

    # -- Encryption key (KEK) ----------------------------------------------

    def _ensure_kek(self, provided: str | None) -> str | None:
        """Return the shared key-encryption-key, creating it on the leader.

        The KEK encrypts secrets that Dependency-Track stores in the database and
        must be identical across all units. An operator-provided KEK (the ``kek``
        config secret, used to restore a backup) always wins. Otherwise the
        leader generates one once and stores it in an application Juju secret;
        every unit reads it from there.
        """
        if provided:
            return provided
        stored = self._stored_kek()
        if stored is not None:
            return stored
        peer = self.model.get_relation(PEERS)
        if peer is None or not self.unit.is_leader():
            return None
        # openssl rand -base64 32, in Python.
        kek = base64.b64encode(secrets.token_bytes(32)).decode()
        secret = self.app.add_secret({"kek": kek}, label=KEK_SECRET_LABEL)
        peer.data[self.app]["kek-secret-id"] = secret.id or ""
        return kek

    def _stored_kek(self) -> str | None:
        """Return the charm-generated KEK from the peer-shared secret, if any.

        Read-only: unlike :meth:`_ensure_kek` it never generates a new key, so a
        transient failure to read the secret cannot rotate (and thereby orphan)
        the operator's encrypted data.
        """
        peer = self.model.get_relation(PEERS)
        if peer is None:
            return None
        secret_id = peer.data[self.app].get("kek-secret-id")
        if not secret_id:
            return None
        try:
            return self.model.get_secret(id=secret_id).get_content(refresh=True)["kek"]
        except (ops.SecretNotFoundError, ops.model.ModelError):
            return None

    def _configured_kek(self) -> str | None:
        """Return the operator-provided KEK from the ``kek`` user secret, if set."""
        secret_id = self.config.get("kek")
        if not secret_id:
            return None
        content = self.model.get_secret(id=str(secret_id)).get_content(refresh=True)
        # Prefer a 'kek' key; otherwise accept any single value.
        return content.get("kek") or next(iter(content.values()), None)

    def _on_get_kek(self, event: ops.ActionEvent) -> None:
        """Reveal the KEK currently in use, for backup."""
        try:
            kek = self._configured_kek() or self._stored_kek()
        except (ops.SecretNotFoundError, ops.model.ModelError):
            event.fail("the kek config secret could not be read")
            return
        if not kek:
            event.fail("the encryption key has not been initialised yet")
            return
        event.set_results({"kek": kek})

    # -- S3 ----------------------------------------------------------------

    def _s3_config(self) -> dict[str, str] | None:
        """Return S3 environment settings, or None if not yet available."""
        info = self.s3.get_s3_connection_info()
        access_key = info.get("access-key")
        secret_key = info.get("secret-key")
        bucket = info.get("bucket")
        if not (access_key and secret_key and bucket):
            return None
        config = {
            "DT_FILE_STORAGE_S3_ACCESS_KEY": access_key,
            "DT_FILE_STORAGE_S3_SECRET_KEY": secret_key,
            "DT_FILE_STORAGE_S3_BUCKET": bucket,
        }
        if endpoint := info.get("endpoint"):
            config["DT_FILE_STORAGE_S3_ENDPOINT"] = endpoint
        if region := info.get("region"):
            config["DT_FILE_STORAGE_S3_REGION"] = region
        return config

    # -- LDAP secret -------------------------------------------------------

    def _ldap_bind_password(self) -> str | None:
        """Return the LDAP bind password from its Juju user secret, if set."""
        secret_id = self.config.get("ldap-bind-password")
        if not secret_id:
            return None
        secret = self.model.get_secret(id=str(secret_id))
        content = secret.get_content(refresh=True)
        # Prefer a 'password' key; otherwise accept any single value.
        return content.get("password") or next(iter(content.values()), None)

    # -- Frontend relation -------------------------------------------------

    def _publish_to_frontend(self) -> None:
        """Share the API server's external URL and OIDC settings with the frontend."""
        if not self.unit.is_leader():
            return
        url = self.ingress.url
        for relation in self.model.relations[FRONTEND_ENDPOINT]:
            data = relation.data[self.app]
            data["api-url"] = url or ""
            oidc_enabled = bool(self.config["oidc-enabled"])
            data["oidc-enabled"] = str(oidc_enabled).lower()
            data["oidc-issuer"] = str(self.config["oidc-issuer"]) if oidc_enabled else ""
            data["oidc-client-id"] = str(self.config["oidc-client-id"]) if oidc_enabled else ""
            data["oidc-flow"] = str(self.config["oidc-flow"]) if oidc_enabled else ""
            data["oidc-scope"] = str(self.config["oidc-scope"]) if oidc_enabled else ""
            data["oidc-login-button-text"] = (
                str(self.config["oidc-login-button-text"]) if oidc_enabled else ""
            )

    # -- Environment assembly ----------------------------------------------

    def _build_environment(
        self,
        database: dict[str, str],
        kek: str,
        s3_config: dict[str, str] | None,
        ldap_password: str | None,
    ) -> dict[str, str]:
        """Assemble the full set of environment variables for the workload."""
        config = self.config
        session_ms = int(config["session-timeout-minutes"]) * 60_000
        java_options = f"-Dlogback.configurationFile={workload.LOGBACK_PATH}"
        if extra := str(config["jvm-extra-options"]).strip():
            java_options = f"{java_options} {extra}"

        env: dict[str, str] = {
            "DT_DATASOURCE_URL": database["url"],
            "DT_DATASOURCE_USERNAME": database["username"],
            "DT_DATASOURCE_PASSWORD": database["password"],
            "DT_SECRET_MANAGEMENT_DATABASE_KEK": kek,
            "DT_METRICS_ENABLED": _bool(config["metrics-enabled"]),
            "DT_BCRYPT_ROUNDS": str(int(config["bcrypt-rounds"])),
            "DT_API_KEY_PREFIX": str(config["api-key-prefix"]),
            "DT_AUTH_SESSION_TIMEOUT_MS": str(session_ms),
            "DT_TELEMETRY_SUBMISSION_DEFAULT_ENABLED": _bool(config["telemetry-enabled"]),
            "DT_CORS_ENABLED": "true",
            "DT_CORS_ALLOWED_ORIGINS": str(config["cors-allowed-origins"]),
            "DT_FILE_STORAGE_PROVIDER": str(config["file-storage"]),
            "EXTRA_JAVA_OPTIONS": java_options,
        }

        # OpenID Connect.
        if config["oidc-enabled"]:
            env.update(
                {
                    "DT_OIDC_ENABLED": "true",
                    "DT_OIDC_ISSUER": str(config["oidc-issuer"]),
                    "DT_OIDC_CLIENT_ID": str(config["oidc-client-id"]),
                    "DT_OIDC_USERNAME_CLAIM": str(config["oidc-username-claim"]),
                    "DT_OIDC_TEAMS_CLAIM": str(config["oidc-teams-claim"]),
                    "DT_OIDC_USER_PROVISIONING": _bool(config["oidc-user-provisioning"]),
                    "DT_OIDC_TEAM_SYNCHRONIZATION": _bool(config["oidc-team-synchronization"]),
                }
            )
            if teams_default := str(config["oidc-teams-default"]).strip():
                env["DT_OIDC_TEAMS_DEFAULT"] = teams_default
        else:
            env["DT_OIDC_ENABLED"] = "false"

        # LDAP.
        if config["ldap-enabled"]:
            env.update(
                {
                    "DT_LDAP_ENABLED": "true",
                    "DT_LDAP_SERVER_URL": str(config["ldap-server-url"]),
                    "DT_LDAP_BASE_DN": str(config["ldap-base-dn"]),
                    "DT_LDAP_SECURITY_AUTH": str(config["ldap-security-auth"]),
                    "DT_LDAP_BIND_USERNAME": str(config["ldap-bind-username"]),
                    "DT_LDAP_NAME_ATTRIBUTE": str(config["ldap-name-attribute"]),
                    "DT_LDAP_MAIL_ATTRIBUTE": str(config["ldap-mail-attribute"]),
                    "DT_LDAP_USER_PROVISIONING": _bool(config["ldap-user-provisioning"]),
                    "DT_LDAP_TEAM_SYNCHRONIZATION": _bool(config["ldap-team-synchronization"]),
                }
            )
            if username_format := str(config["ldap-username-format"]).strip():
                env["DT_LDAP_USERNAME_FORMAT"] = username_format
            if ldap_password:
                env["DT_LDAP_BIND_PASSWORD"] = ldap_password
        else:
            env["DT_LDAP_ENABLED"] = "false"

        # S3 object storage.
        if s3_config:
            env.update(s3_config)

        # The escape hatch is merged last so it can override anything above.
        env.update(workload.parse_extra_properties(str(config["extra-config"])))
        return env


def _bool(value: object) -> str:
    """Render a boolean config value as the lowercase string the workload expects."""
    return "true" if value else "false"


if __name__ == "__main__":  # pragma: nocover
    ops.main(DependencyTrackApiServerCharm)
