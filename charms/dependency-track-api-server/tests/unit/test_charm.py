# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

"""Unit tests for the Dependency-Track API server charm.

See https://documentation.ubuntu.com/ops/latest/explanation/testing/
"""

import ops
import pytest
from ops import testing

import dependency_track_api_server as workload
from charm import DependencyTrackApiServerCharm

CONTAINER = workload.CONTAINER_NAME
VERSION_JSON = '{"version": "5.0.1", "timestamp": "2026-06-14T00:00:00Z"}'

# The layer the charm installs; provided in the input state so that the
# readiness CheckInfo is consistent with the container's plan.
_LAYER = ops.pebble.Layer(workload.pebble_layer({}))


def _container(*, ready: bool = True) -> testing.Container:
    """Build a connectable workload container with a passing readiness check."""
    status = ops.pebble.CheckStatus.UP if ready else ops.pebble.CheckStatus.DOWN
    check = testing.CheckInfo("online", level=ops.pebble.CheckLevel.READY, status=status)
    return testing.Container(
        CONTAINER,
        can_connect=True,
        layers={"api-server": _LAYER},
        service_statuses={workload.SERVICE_NAME: ops.pebble.ServiceStatus.ACTIVE},
        check_infos={check},
        execs={testing.Exec(["curl"], stdout=VERSION_JSON)},
    )


def _database() -> testing.Relation:
    """Build a database relation with provider-supplied credentials."""
    return testing.Relation(
        "database",
        remote_app_name="postgresql-k8s",
        remote_app_data={
            "endpoints": "10.0.0.1:5432",
            "username": "dtrack",
            "password": "s3kret",
            "database": "dtrack",
        },
    )


@pytest.fixture
def ctx() -> testing.Context:
    return testing.Context(DependencyTrackApiServerCharm)


def _service_environment(state: testing.State) -> dict[str, str]:
    plan = state.get_container(CONTAINER).plan
    return dict(plan.services[workload.SERVICE_NAME].environment)


class TestStatus:
    def test_blocked_without_database(self, ctx: testing.Context):
        state_in = testing.State(leader=True, containers={_container()})
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.BlockedStatus)
        assert "PostgreSQL" in state_out.unit_status.message

    def test_waiting_when_database_data_absent(self, ctx: testing.Context):
        relation = testing.Relation("database", remote_app_name="postgresql-k8s")
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={relation, testing.PeerRelation("peers")},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.WaitingStatus)

    def test_waiting_when_container_unavailable(self, ctx: testing.Context):
        container = testing.Container(CONTAINER, can_connect=False)
        state_in = testing.State(leader=True, containers={container}, relations={_database()})
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.WaitingStatus)

    def test_invalid_file_storage_blocks(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True, containers={_container()}, config={"file-storage": "bogus"}
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.BlockedStatus)
        assert "file-storage" in state_out.unit_status.message

    def test_oidc_without_issuer_blocks(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True, containers={_container()}, config={"oidc-enabled": True}
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.BlockedStatus)
        assert "oidc-issuer" in state_out.unit_status.message

    def test_active_when_ready(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers")},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert state_out.unit_status == testing.ActiveStatus()
        assert state_out.workload_version == "5.0.1"

    def test_maintenance_while_not_ready(self, ctx: testing.Context):
        # Service running but the readiness check still DOWN (e.g. first-start
        # schema migration / NVD mirror): the unit waits, it does not go active.
        state_in = testing.State(
            leader=True,
            containers={_container(ready=False)},
            relations={_database(), testing.PeerRelation("peers")},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.MaintenanceStatus)
        assert "ready" in state_out.unit_status.message

    def test_check_recovered_goes_active(self, ctx: testing.Context):
        # When the readiness check recovers, the charm reconciles immediately
        # rather than waiting for the next update-status.
        container = _container()
        (check,) = container.check_infos
        state_in = testing.State(
            leader=True,
            containers={container},
            relations={_database(), testing.PeerRelation("peers")},
        )
        state_out = ctx.run(
            ctx.on.pebble_check_recovered(container=container, info=check), state_in
        )
        assert state_out.unit_status == testing.ActiveStatus()


class TestEnvironment:
    def _run_active(self, ctx: testing.Context, **config) -> dict[str, str]:
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers")},
            config=config,
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        return _service_environment(state_out)

    def test_database_url(self, ctx: testing.Context):
        env = self._run_active(ctx)
        assert env["DT_DATASOURCE_URL"].startswith("jdbc:postgresql://10.0.0.1:5432/dtrack")
        assert env["DT_DATASOURCE_USERNAME"] == "dtrack"
        assert env["DT_DATASOURCE_PASSWORD"] == "s3kret"

    def test_kek_present_and_base64(self, ctx: testing.Context):
        import base64

        env = self._run_active(ctx)
        kek = env["DT_SECRET_MANAGEMENT_DATABASE_KEK"]
        # 32 raw bytes base64-encoded.
        assert len(base64.b64decode(kek)) == 32

    def test_defaults(self, ctx: testing.Context):
        env = self._run_active(ctx)
        assert env["DT_METRICS_ENABLED"] == "true"
        assert env["DT_TELEMETRY_SUBMISSION_DEFAULT_ENABLED"] == "false"
        assert env["DT_FILE_STORAGE_PROVIDER"] == "local"
        assert env["DT_OIDC_ENABLED"] == "false"
        assert env["DT_LDAP_ENABLED"] == "false"
        assert "logback.configurationFile" in env["EXTRA_JAVA_OPTIONS"]

    def test_session_timeout_conversion(self, ctx: testing.Context):
        env = self._run_active(ctx, **{"session-timeout-minutes": 60})
        assert env["DT_AUTH_SESSION_TIMEOUT_MS"] == "3600000"

    def test_oidc_enabled(self, ctx: testing.Context):
        env = self._run_active(
            ctx,
            **{
                "oidc-enabled": True,
                "oidc-issuer": "https://idp.example.com",
                "oidc-client-id": "dtrack",
            },
        )
        assert env["DT_OIDC_ENABLED"] == "true"
        assert env["DT_OIDC_ISSUER"] == "https://idp.example.com"
        assert env["DT_OIDC_CLIENT_ID"] == "dtrack"

    def test_extra_config_overrides(self, ctx: testing.Context):
        env = self._run_active(
            ctx,
            **{
                "cors-allowed-origins": "https://a.example.com",
                "extra-config": "dt.cors.allowed-origins=https://override.example.com",
            },
        )
        assert env["DT_CORS_ALLOWED_ORIGINS"] == "https://override.example.com"

    def test_jvm_extra_options_appended(self, ctx: testing.Context):
        env = self._run_active(ctx, **{"jvm-extra-options": "-Xmx2g"})
        assert env["EXTRA_JAVA_OPTIONS"].endswith("-Xmx2g")


class TestStorage:
    def test_s3_storage_requires_relation(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers")},
            config={"file-storage": "s3"},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.BlockedStatus)
        assert "s3" in state_out.unit_status.message.lower()


class TestFrontendRelation:
    def test_publishes_oidc_disabled_by_default(self, ctx: testing.Context):
        frontend = testing.Relation("dependency-track", remote_app_name="frontend")
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers"), frontend},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        data = state_out.get_relation(frontend.id).local_app_data
        assert data["oidc-enabled"] == "false"
        # An empty value clears the databag key (Juju semantics); the frontend
        # treats a missing api-url as "not yet available".
        assert data.get("api-url", "") == ""

    def test_publishes_oidc_settings(self, ctx: testing.Context):
        frontend = testing.Relation("dependency-track", remote_app_name="frontend")
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers"), frontend},
            config={
                "oidc-enabled": True,
                "oidc-issuer": "https://idp.example.com",
                "oidc-client-id": "dtrack",
            },
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        data = state_out.get_relation(frontend.id).local_app_data
        assert data["oidc-enabled"] == "true"
        assert data["oidc-issuer"] == "https://idp.example.com"
        assert data["oidc-client-id"] == "dtrack"


class TestKek:
    def test_kek_secret_created_by_leader(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers")},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        # The leader should have created exactly one application secret for the KEK.
        assert len(list(state_out.secrets)) == 1

    def test_non_leader_waits_for_kek(self, ctx: testing.Context):
        state_in = testing.State(
            leader=False,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers")},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.WaitingStatus)

    def test_configured_kek_wins(self, ctx: testing.Context):
        # An operator-provided KEK (the 'kek' config secret, used for restore)
        # is used verbatim and takes precedence over a generated one.
        secret = testing.Secret({"kek": "cHJvdmlkZWQ="}, id="secret:abcdefghij0123456789")
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers")},
            secrets={secret},
            config={"kek": secret.id},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        env = _service_environment(state_out)
        assert env["DT_SECRET_MANAGEMENT_DATABASE_KEK"] == "cHJvdmlkZWQ="

    def test_configured_kek_ungranted_blocks(self, ctx: testing.Context):
        # The 'kek' config references a secret that has not been granted to this
        # app (so it is absent from the unit's view): the charm blocks clearly.
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers")},
            config={"kek": "secret:zyxwvutsrq9876543210"},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.BlockedStatus)
        assert "kek" in state_out.unit_status.message

    def test_get_kek_action_returns_generated_key(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers")},
        )
        # Generate and store the KEK first, then read it back via the action.
        state_mid = ctx.run(ctx.on.config_changed(), state_in)
        ctx.run(ctx.on.action("get-kek"), state_mid)
        import base64

        assert ctx.action_results is not None
        assert len(base64.b64decode(ctx.action_results["kek"])) == 32

    def test_get_kek_action_fails_before_init(self, ctx: testing.Context):
        state_in = testing.State(
            leader=False,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers")},
        )
        with pytest.raises(testing.ActionFailed) as exc:
            ctx.run(ctx.on.action("get-kek"), state_in)
        assert "not been initialised" in exc.value.message


class TestConfigValidation:
    def test_api_key_prefix_too_long_blocks(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_database(), testing.PeerRelation("peers")},
            config={"api-key-prefix": "x" * 252},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.BlockedStatus)
        assert "api-key-prefix" in state_out.unit_status.message
