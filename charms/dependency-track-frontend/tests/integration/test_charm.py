# Copyright 2026 Tony Meyer
# See LICENSE file for licensing details.
#
# The integration tests use the Jubilant library.
# See https://documentation.ubuntu.com/jubilant/

import logging
import os
import pathlib

import jubilant
import yaml

logger = logging.getLogger(__name__)

METADATA = yaml.safe_load(pathlib.Path("charmcraft.yaml").read_text())
APP = "dependency-track-frontend"


def test_deploy(charm: pathlib.Path, juju: jubilant.Juju):
    """Deploy the frontend and check it serves once it has an API URL.

    This charm runs the Dependency-Track frontend rock; set FRONTEND_IMAGE to a
    reference for the rock that is available to the cluster (the upstream-source
    in charmcraft.yaml is used as a fallback). The 'api-url' override stands in
    for the dependency-track relation so the test does not need the API server.
    """
    image = os.environ.get(
        "FRONTEND_IMAGE", METADATA["resources"]["frontend-image"]["upstream-source"]
    )
    juju.deploy(
        charm.resolve(),
        app=APP,
        resources={"frontend-image": image},
        config={"api-url": "http://dependency-track.example.com"},
    )
    juju.wait(jubilant.all_active, timeout=600)
