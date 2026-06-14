# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.
#
# The integration tests use the Jubilant library.
# See https://documentation.ubuntu.com/jubilant/

import logging
import pathlib

import jubilant
import yaml

logger = logging.getLogger(__name__)

METADATA = yaml.safe_load(pathlib.Path("charmcraft.yaml").read_text())
APP = "dependency-track-api-server"
POSTGRESQL = "postgresql-k8s"


def test_deploy_and_relate(charm: pathlib.Path, juju: jubilant.Juju):
    """Deploy the API server with PostgreSQL and check it becomes active."""
    image = METADATA["resources"]["api-server-image"]["upstream-source"]

    juju.deploy(POSTGRESQL, channel="14/stable", trust=True)
    juju.deploy(charm.resolve(), app=APP, resources={"api-server-image": image})

    # Without a database the API server is blocked, by design.
    juju.wait(lambda status: status.apps[APP].app_status.current == "blocked")

    juju.integrate(f"{APP}:database", POSTGRESQL)
    juju.wait(jubilant.all_active, timeout=900)


def test_workload_version_is_set(juju: jubilant.Juju):
    """The charm reports the running Dependency-Track version."""
    version = juju.status().apps[APP].version
    assert version.startswith("5."), f"unexpected workload version: {version!r}"
