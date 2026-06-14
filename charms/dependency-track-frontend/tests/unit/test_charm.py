# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.

"""Unit tests for the Dependency-Track frontend charm."""

import json

import ops
import pytest
from ops import testing

import dependency_track_frontend as workload
from charm import DependencyTrackFrontendCharm

CONTAINER = workload.CONTAINER_NAME
_LAYER = ops.pebble.Layer(workload.pebble_layer())


def _container(*, ready: bool = True) -> testing.Container:
    """Build a connectable frontend container with a passing readiness check."""
    status = ops.pebble.CheckStatus.UP if ready else ops.pebble.CheckStatus.DOWN
    check = testing.CheckInfo("online", level=ops.pebble.CheckLevel.READY, status=status)
    return testing.Container(
        CONTAINER,
        can_connect=True,
        layers={"frontend": _LAYER},
        service_statuses={workload.SERVICE_NAME: ops.pebble.ServiceStatus.ACTIVE},
        check_infos={check},
    )


def _api_relation(api_url: str = "https://dt.example.com", **extra: str) -> testing.Relation:
    data = {"api-url": api_url, "oidc-enabled": "false", **extra}
    return testing.Relation("dependency-track", remote_app_name="api", remote_app_data=data)


@pytest.fixture
def ctx() -> testing.Context:
    return testing.Context(DependencyTrackFrontendCharm)


def _pushed_config(ctx: testing.Context, state: testing.State) -> dict:
    root = state.get_container(CONTAINER).get_filesystem(ctx)
    path = root / workload.CONFIG_JSON_PATH.lstrip("/")
    return json.loads(path.read_text())


class TestStatus:
    def test_waiting_without_container(self, ctx: testing.Context):
        container = testing.Container(CONTAINER, can_connect=False)
        state_out = ctx.run(ctx.on.config_changed(), testing.State(containers={container}))
        assert isinstance(state_out.unit_status, ops.WaitingStatus)

    def test_blocked_without_api(self, ctx: testing.Context):
        state_out = ctx.run(
            ctx.on.config_changed(), testing.State(leader=True, containers={_container()})
        )
        assert isinstance(state_out.unit_status, ops.BlockedStatus)
        assert "api-server" in state_out.unit_status.message

    def test_waiting_when_api_url_empty(self, ctx: testing.Context):
        relation = _api_relation(api_url="")
        state_in = testing.State(leader=True, containers={_container()}, relations={relation})
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert isinstance(state_out.unit_status, ops.WaitingStatus)

    def test_active_with_api(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True, containers={_container()}, relations={_api_relation()}
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert state_out.unit_status == testing.ActiveStatus()

    def test_active_with_config_override(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True,
            containers={_container()},
            config={"api-url": "https://override.example.com"},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        assert state_out.unit_status == testing.ActiveStatus()


class TestConfigJson:
    def test_api_url_from_relation(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True, containers={_container()}, relations={_api_relation()}
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        config = _pushed_config(ctx, state_out)
        assert config["API_BASE_URL"] == "https://dt.example.com"

    def test_config_override_wins(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True,
            containers={_container()},
            relations={_api_relation(api_url="https://relation.example.com")},
            config={"api-url": "https://override.example.com"},
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        config = _pushed_config(ctx, state_out)
        assert config["API_BASE_URL"] == "https://override.example.com"

    def test_oidc_propagated(self, ctx: testing.Context):
        relation = _api_relation(
            **{
                "oidc-enabled": "true",
                "oidc-issuer": "https://idp.example.com",
                "oidc-client-id": "dtrack",
                "oidc-flow": "code",
            }
        )
        state_in = testing.State(leader=True, containers={_container()}, relations={relation})
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        config = _pushed_config(ctx, state_out)
        assert config["OIDC_ISSUER"] == "https://idp.example.com"
        assert config["OIDC_CLIENT_ID"] == "dtrack"
        assert config["OIDC_FLOW"] == "code"

    def test_oidc_absent_when_disabled(self, ctx: testing.Context):
        state_in = testing.State(
            leader=True, containers={_container()}, relations={_api_relation()}
        )
        state_out = ctx.run(ctx.on.config_changed(), state_in)
        config = _pushed_config(ctx, state_out)
        assert config["OIDC_ISSUER"] == ""
